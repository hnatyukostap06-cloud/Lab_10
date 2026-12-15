from decimal import Decimal

from sqlalchemy import String, cast, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from store_api.models import Category, Product
from store_api.schemas import ProductSortField, SortOrder


class ProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, product_id: int) -> Product | None:
        return await self.session.get(Product, product_id)

    async def category_exists(self, category_id: int) -> bool:
        return await self.session.get(Category, category_id) is not None

    async def list_products(
        self,
        *,
        category_id: int | None,
        search: str | None,
        min_price: Decimal | None,
        max_price: Decimal | None,
        sort_by: ProductSortField,
        sort_order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Product], int]:
        statement = select(Product)
        count_statement = select(func.count()).select_from(Product)
        filters: list[ColumnElement[bool]] = []
        if category_id is not None:
            filters.append(Product.category_id == category_id)
        if search:
            normalized_search = search.strip()
            search_filters: list[ColumnElement[bool]] = [
                Product.name.ilike(f"%{normalized_search}%")
            ]
            if normalized_search.isdecimal():
                search_filters.append(Product.id == int(normalized_search))
                search_filters.append(
                    cast(Product.id, String).ilike(f"%{normalized_search}%")
                )
            filters.append(or_(*search_filters))
        if min_price is not None:
            filters.append(Product.price >= min_price)
        if max_price is not None:
            filters.append(Product.price <= max_price)
        if filters:
            statement = statement.where(*filters)
            count_statement = count_statement.where(*filters)

        sort_column = getattr(Product, sort_by)
        ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        statement = statement.order_by(ordering, Product.id.asc())
        statement = statement.offset(offset).limit(limit)
        products = list((await self.session.scalars(statement)).all())
        total = await self.session.scalar(count_statement)
        return products, int(total or 0)

    async def list_low_stock(
        self, *, threshold: int, offset: int, limit: int
    ) -> tuple[list[Product], int]:
        filter_condition = Product.stock <= threshold
        statement = (
            select(Product)
            .where(filter_condition)
            .order_by(Product.stock.asc(), Product.id.asc())
            .offset(offset)
            .limit(limit)
        )
        count_statement = (
            select(func.count()).select_from(Product).where(filter_condition)
        )
        products = list((await self.session.scalars(statement)).all())
        total = await self.session.scalar(count_statement)
        return products, int(total or 0)

    async def add(self, product: Product) -> Product:
        self.session.add(product)
        await self.session.flush()
        return product

    async def delete(self, product: Product) -> None:
        await self.session.delete(product)
        await self.session.flush()

    async def statistics(self) -> tuple[int, Decimal, Product | None]:
        count = await self.session.scalar(select(func.count()).select_from(Product))
        value = await self.session.scalar(
            select(func.coalesce(func.sum(Product.price * Product.stock), 0))
        )
        most_expensive = await self.session.scalar(
            select(Product).order_by(Product.price.desc(), Product.id.asc()).limit(1)
        )
        return int(count or 0), Decimal(value or 0), most_expensive

    async def category_statistics(
        self, category_id: int
    ) -> tuple[int, int, Decimal, Decimal]:
        statement = select(
            func.count(Product.id),
            func.coalesce(func.sum(Product.stock), 0),
            func.coalesce(func.sum(Product.price * Product.stock), 0),
            func.coalesce(func.avg(Product.price), 0),
        ).where(Product.category_id == category_id)
        count, stock_units, inventory_value, average_price = (
            await self.session.execute(statement)
        ).one()
        return (
            int(count),
            int(stock_units),
            Decimal(inventory_value).quantize(Decimal("0.01")),
            Decimal(average_price).quantize(Decimal("0.01")),
        )

    async def list_category_products(self, category_id: int) -> list[Product]:
        statement = (
            select(Product)
            .where(Product.category_id == category_id)
            .order_by(Product.name, Product.id)
        )
        return list((await self.session.scalars(statement)).all())

    async def purchase_if_available(
        self, product_id: int, quantity: int
    ) -> tuple[Decimal, int, int] | None:
        result = await self.session.execute(
            update(Product)
            .where(Product.id == product_id, Product.stock >= quantity)
            .values(stock=Product.stock - quantity)
            .returning(Product.price, Product.stock, Product.category_id)
        )
        row = result.one_or_none()
        if row is None:
            return None
        return row.price, row.stock, row.category_id
