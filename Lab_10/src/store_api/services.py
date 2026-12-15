import asyncio
from decimal import Decimal
from typing import TypeAlias, TypedDict

from sqlalchemy.ext.asyncio import AsyncSession

from store_api.models import Product
from store_api.repositories import ProductRepository
from store_api.schemas import (
    ProductCreate,
    ProductSortField,
    ProductUpdate,
    SortOrder,
)


class CategoryStatisticsData(TypedDict):
    category_id: int
    product_count: int
    stock_units: int
    inventory_value: Decimal
    average_price: Decimal


class PurchaseReceiptData(TypedDict):
    product_id: int
    quantity: int
    unit_price: Decimal
    total: Decimal
    remaining_stock: int


class NotFoundError(Exception):
    pass


class InsufficientStockError(Exception):
    pass


CategoryStatisticsValue: TypeAlias = tuple[int, int, Decimal, Decimal]


class ProductService:
    def __init__(
        self,
        session: AsyncSession,
        category_statistics_cache: dict[int, CategoryStatisticsValue] | None = None,
        category_statistics_lock: asyncio.Lock | None = None,
    ) -> None:
        self.session = session
        self.repository = ProductRepository(session)
        self.category_statistics_cache = (
            category_statistics_cache if category_statistics_cache is not None else {}
        )
        self.category_statistics_lock = (
            category_statistics_lock
            if category_statistics_lock is not None
            else asyncio.Lock()
        )

    async def list_products(
        self,
        *,
        category_id: int | None,
        search: str | None,
        min_price: Decimal | None,
        max_price: Decimal | None,
        sort_by: ProductSortField,
        sort_order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Product], int]:
        return await self.repository.list_products(
            category_id=category_id,
            search=search,
            min_price=min_price,
            max_price=max_price,
            sort_by=sort_by,
            sort_order=sort_order,
            offset=(page - 1) * page_size,
            limit=page_size,
        )

    async def list_low_stock(
        self, *, threshold: int, page: int, page_size: int
    ) -> tuple[list[Product], int]:
        return await self.repository.list_low_stock(
            threshold=threshold,
            offset=(page - 1) * page_size,
            limit=page_size,
        )

    async def get_product(self, product_id: int) -> Product:
        product = await self.repository.get(product_id)
        if product is None:
            raise NotFoundError("Product not found")
        return product

    async def create_product(self, data: ProductCreate) -> Product:
        async with self.category_statistics_lock:
            async with self.session.begin():
                if not await self.repository.category_exists(data.category_id):
                    raise NotFoundError("Category not found")
                product = await self.repository.add(Product(**data.model_dump()))
            self.category_statistics_cache.pop(data.category_id, None)
            return product

    async def update_product(self, product_id: int, data: ProductUpdate) -> Product:
        async with self.category_statistics_lock:
            async with self.session.begin():
                product = await self.repository.get(product_id)
                if product is None:
                    raise NotFoundError("Product not found")
                previous_category_id = product.category_id
                updates = data.model_dump(exclude_unset=True)
                category_id = updates.get("category_id")
                if (
                    category_id is not None
                    and not await self.repository.category_exists(category_id)
                ):
                    raise NotFoundError("Category not found")
                for field, value in updates.items():
                    setattr(product, field, value)
                await self.session.flush()
                updated_product = product
                updated_category_id = product.category_id
            self.category_statistics_cache.pop(previous_category_id, None)
            self.category_statistics_cache.pop(updated_category_id, None)
            return updated_product

    async def delete_product(self, product_id: int) -> None:
        async with self.category_statistics_lock:
            async with self.session.begin():
                product = await self.repository.get(product_id)
                if product is None:
                    raise NotFoundError("Product not found")
                category_id = product.category_id
                await self.repository.delete(product)
            self.category_statistics_cache.pop(category_id, None)

    async def get_category_products(self, category_id: int) -> list[Product]:
        if not await self.repository.category_exists(category_id):
            raise NotFoundError("Category not found")
        return await self.repository.list_category_products(category_id)

    async def get_category_statistics(self, category_id: int) -> CategoryStatisticsData:
        async with self.category_statistics_lock:
            cached = self.category_statistics_cache.get(category_id)
            if cached is None:
                if not await self.repository.category_exists(category_id):
                    raise NotFoundError("Category not found")
                cached = await self.repository.category_statistics(category_id)
                self.category_statistics_cache[category_id] = cached
            count, stock_units, inventory_value, average_price = cached
            return {
                "category_id": category_id,
                "product_count": count,
                "stock_units": stock_units,
                "inventory_value": inventory_value,
                "average_price": average_price,
            }

    async def purchase(self, product_id: int, quantity: int) -> PurchaseReceiptData:
        async with self.category_statistics_lock:
            async with self.session.begin():
                purchase = await self.repository.purchase_if_available(
                    product_id, quantity
                )
                if purchase is None:
                    if await self.repository.get(product_id) is None:
                        raise NotFoundError("Product not found")
                    raise InsufficientStockError("Insufficient stock")
                unit_price, remaining_stock, category_id = purchase
            self.category_statistics_cache.pop(category_id, None)
            return {
                "product_id": product_id,
                "quantity": quantity,
                "unit_price": unit_price,
                "total": unit_price * quantity,
                "remaining_stock": remaining_stock,
            }

    async def get_statistics(self) -> tuple[int, Decimal, Product | None]:
        return await self.repository.statistics()
