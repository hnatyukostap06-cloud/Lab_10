"""Операції інтернет-магазину та потокобезпечний кеш статистики."""

from __future__ import annotations

from collections.abc import Iterable
from threading import RLock

from .models import CategoryStats, Product


class InventoryStore:
    def __init__(self, products: Iterable[Product] = ()) -> None:
        self._lock = RLock()
        self._products: dict[str, Product] = {}
        self._search_fields: list[tuple[str, str, str]] = []
        self._category_cache: dict[str, CategoryStats] = {}
        for product in products:
            self.add_product(product)

    def add_product(self, product: Product) -> None:
        with self._lock:
            if product.sku in self._products:
                raise ValueError(f"Товар з SKU {product.sku!r} вже існує")
            self._products[product.sku] = product
            self._search_fields.append(
                (
                    product.sku.casefold(),
                    product.name.casefold(),
                    product.category.casefold(),
                )
            )
            self._category_cache.clear()

    def update_quantity(self, sku: str, quantity: int) -> None:
        if quantity < 0:
            raise ValueError("Кількість не може бути від'ємною")
        with self._lock:
            product = self._get_product(sku)
            self._products[sku] = Product(
                sku, product.name, product.category, product.price, quantity
            )
            self._category_cache.pop(product.category, None)

    def update_price(self, sku: str, price: float) -> None:
        with self._lock:
            product = self._get_product(sku)
            self._products[sku] = Product(
                sku, product.name, product.category, price, product.quantity
            )
            self._category_cache.pop(product.category, None)

    def products(self) -> tuple[Product, ...]:
        with self._lock:
            return tuple(self._products.values())

    def find(self, query: str) -> tuple[Product, ...]:
        needle = query.casefold()
        with self._lock:
            return tuple(
                product
                for product, fields in zip(self._products.values(), self._search_fields)
                if needle in fields[0] or needle in fields[1] or needle in fields[2]
            )

    def by_category(self, category: str) -> tuple[Product, ...]:
        with self._lock:
            return tuple(
                product
                for product in self._products.values()
                if product.category == category
            )

    def most_expensive(self) -> Product | None:
        with self._lock:
            return max(
                self._products.values(), key=lambda item: item.price, default=None
            )

    def sorted_by_price(self, descending: bool = False) -> tuple[Product, ...]:
        with self._lock:
            return tuple(
                sorted(
                    self._products.values(),
                    key=lambda item: item.price,
                    reverse=descending,
                )
            )

    def inventory_value(self) -> float:
        with self._lock:
            return sum(
                product.price * product.quantity for product in self._products.values()
            )

    def category_stats(self, category: str) -> CategoryStats:
        with self._lock:
            cached = self._category_cache.get(category)
            if cached is not None:
                return cached
            products = [
                product
                for product in self._products.values()
                if product.category == category
            ]
            stats = CategoryStats(
                category=category,
                product_count=len(products),
                stock_units=sum(product.quantity for product in products),
                inventory_value=sum(
                    product.price * product.quantity for product in products
                ),
                average_price=(
                    sum(product.price for product in products) / len(products)
                    if products
                    else 0.0
                ),
            )
            self._category_cache[category] = stats
            return stats

    def _get_product(self, sku: str) -> Product:
        try:
            return self._products[sku]
        except KeyError:
            raise KeyError(f"Товар з SKU {sku!r} не знайдено") from None
