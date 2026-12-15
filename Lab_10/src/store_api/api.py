import asyncio
import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from decimal import Decimal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from store_api.config import get_settings
from store_api.external_api import fetch_products
from store_api.models import Base, Category
from store_api.schemas import (
    CategoryRead,
    CategoryStatistics,
    ProductBatchRequest,
    ProductCreate,
    ProductPage,
    ProductRead,
    ProductStatistics,
    ProductUpdate,
    PurchaseReceipt,
    PurchaseRequest,
    ProductSortField,
    SortOrder,
)
from store_api.services import (
    InsufficientStockError,
    NotFoundError,
    ProductService,
)

DEFAULT_CATEGORIES = ("Electronics", "Clothing", "Books")


def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client  # type: ignore[no-any-return]


def create_app(database_url: str | None = None) -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger = logging.getLogger(__name__)
    logger.info(
        "Starting Online Store API in %s environment",
        settings.environment,
    )
    resolved_database_url = database_url or settings.database_url
    engine = create_async_engine(resolved_database_url)
    if resolved_database_url.startswith("sqlite"):

        @event.listens_for(engine.sync_engine, "connect")
        def enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    category_statistics_cache: dict[int, tuple[int, int, Decimal, Decimal]] = {}
    category_statistics_lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            async with session.begin():
                existing = set((await session.scalars(select(Category.name))).all())
                session.add_all(
                    Category(name=name)
                    for name in DEFAULT_CATEGORIES
                    if name not in existing
                )
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
            application.state.http_client = client
            application.state.session_factory = session_factory
            application.state.engine = engine
            yield
        await engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        description=(
            "Асинхронний REST API інтернет-магазину: товари, категорії, "
            "покупки та паралельне отримання даних."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.category_statistics_cache = category_statistics_cache
    application.state.category_statistics_lock = category_statistics_lock

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "environment": settings.environment,
        }

    async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
        async with request.app.state.session_factory() as session:
            yield session

    def get_service(
        request: Request,
        session: AsyncSession = Depends(get_session),
    ) -> ProductService:
        return ProductService(
            session,
            request.app.state.category_statistics_cache,
            request.app.state.category_statistics_lock,
        )

    @application.get("/", tags=["health"])
    async def root() -> dict[str, str]:
        return {"message": "Online Store API is running"}

    @application.get(
        "/categories", response_model=list[CategoryRead], tags=["categories"]
    )
    async def list_categories(
        session: AsyncSession = Depends(get_session),
    ) -> list[Category]:
        return list(
            (await session.scalars(select(Category).order_by(Category.name))).all()
        )

    @application.get(
        "/categories/{category_id}/products",
        response_model=list[ProductRead],
        tags=["categories"],
    )
    async def list_category_products(
        category_id: int,
        service: ProductService = Depends(get_service),
    ) -> list[ProductRead]:
        try:
            products = await service.get_category_products(category_id)
            return [ProductRead.model_validate(product) for product in products]
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @application.get(
        "/categories/{category_id}/statistics",
        response_model=CategoryStatistics,
        tags=["categories"],
    )
    async def category_statistics(
        category_id: int,
        service: ProductService = Depends(get_service),
    ) -> CategoryStatistics:
        try:
            statistics = await service.get_category_statistics(category_id)
            return CategoryStatistics(
                category_id=statistics["category_id"],
                product_count=statistics["product_count"],
                stock_units=statistics["stock_units"],
                inventory_value=statistics["inventory_value"],
                average_price=statistics["average_price"],
            )
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @application.get(
        "/products/statistics",
        response_model=ProductStatistics,
        tags=["products"],
    )
    async def product_statistics(
        service: ProductService = Depends(get_service),
    ) -> ProductStatistics:
        count, value, most_expensive = await service.get_statistics()
        return ProductStatistics(
            product_count=count,
            inventory_value=value,
            most_expensive=(
                ProductRead.model_validate(most_expensive)
                if most_expensive is not None
                else None
            ),
        )

    @application.get("/products", response_model=ProductPage, tags=["products"])
    async def list_products(
        category_id: int | None = Query(default=None, gt=0),
        search: str | None = Query(default=None, min_length=1, max_length=150),
        min_price: Decimal | None = Query(default=None, ge=0),
        max_price: Decimal | None = Query(default=None, ge=0),
        sort_by: ProductSortField = "name",
        sort_order: SortOrder = "asc",
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        service: ProductService = Depends(get_service),
    ) -> ProductPage:
        if search is not None:
            search = search.strip()
            if not search:
                raise HTTPException(status_code=422, detail="search must not be blank")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise HTTPException(
                status_code=422, detail="min_price must not exceed max_price"
            )
        products, total = await service.list_products(
            category_id=category_id,
            search=search,
            min_price=min_price,
            max_price=max_price,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )
        return ProductPage(
            items=[ProductRead.model_validate(product) for product in products],
            total=total,
            page=page,
            page_size=page_size,
        )

    @application.get(
        "/products/low-stock", response_model=ProductPage, tags=["products"]
    )
    async def list_low_stock_products(
        threshold: int = Query(
            default=settings.low_stock_threshold, ge=0, le=1_000_000
        ),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        service: ProductService = Depends(get_service),
    ) -> ProductPage:
        products, total = await service.list_low_stock(
            threshold=threshold,
            page=page,
            page_size=page_size,
        )
        return ProductPage(
            items=[ProductRead.model_validate(product) for product in products],
            total=total,
            page=page,
            page_size=page_size,
        )

    @application.post(
        "/products",
        response_model=ProductRead,
        status_code=status.HTTP_201_CREATED,
        tags=["products"],
    )
    async def create_product(
        data: ProductCreate,
        service: ProductService = Depends(get_service),
    ) -> ProductRead:
        try:
            product = await service.create_product(data)
            return ProductRead.model_validate(product)
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @application.post(
        "/products/batch",
        response_model=list[ProductRead],
        tags=["products"],
    )
    async def batch_get_products(
        data: ProductBatchRequest,
        request: Request,
        client: httpx.AsyncClient = Depends(get_http_client),
    ) -> list[ProductRead]:
        base_url = str(request.base_url).rstrip("/")
        try:
            results = await asyncio.wait_for(
                fetch_products(client, base_url, data.product_ids),
                timeout=10.0,
            )
        except TimeoutError as error:
            raise HTTPException(
                status_code=504, detail="Batch product request timed out"
            ) from error
        except httpx.HTTPStatusError as error:
            raise HTTPException(
                status_code=error.response.status_code,
                detail="A product in the batch could not be fetched",
            ) from error
        except httpx.RequestError as error:
            raise HTTPException(
                status_code=502, detail="Product service is unavailable"
            ) from error
        return [ProductRead.model_validate(product) for product in results]

    @application.get(
        "/products/{product_id}", response_model=ProductRead, tags=["products"]
    )
    async def get_product(
        product_id: int,
        service: ProductService = Depends(get_service),
    ) -> ProductRead:
        try:
            product = await service.get_product(product_id)
            return ProductRead.model_validate(product)
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @application.patch(
        "/products/{product_id}", response_model=ProductRead, tags=["products"]
    )
    async def update_product(
        product_id: int,
        data: ProductUpdate,
        service: ProductService = Depends(get_service),
    ) -> ProductRead:
        try:
            product = await service.update_product(product_id, data)
            return ProductRead.model_validate(product)
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @application.delete(
        "/products/{product_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["products"],
    )
    async def delete_product(
        product_id: int,
        service: ProductService = Depends(get_service),
    ) -> Response:
        try:
            await service.delete_product(product_id)
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.post(
        "/products/{product_id}/purchase",
        response_model=PurchaseReceipt,
        tags=["purchases"],
    )
    async def purchase_product(
        product_id: int,
        data: PurchaseRequest,
        service: ProductService = Depends(get_service),
    ) -> PurchaseReceipt:
        try:
            receipt = await service.purchase(product_id, data.quantity)
            return PurchaseReceipt(
                product_id=receipt["product_id"],
                quantity=receipt["quantity"],
                unit_price=receipt["unit_price"],
                total=receipt["total"],
                remaining_stock=receipt["remaining_stock"],
            )
        except NotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except InsufficientStockError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    return application


app = create_app()
