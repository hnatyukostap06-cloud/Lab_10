"""Підготовка числових колонок для аналітики товарів магазину."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from store_api.models import Product


def product_columns(
    products: Iterable[Product],
) -> tuple[list[float], list[int]]:
    prices: list[float] = []
    quantities: list[int] = []
    for product in products:
        prices.append(float(product.price))
        quantities.append(product.stock)
    return prices, quantities


def generate_product_columns(size: int) -> tuple[list[float], list[int]]:
    if size < 0:
        raise ValueError("Розмір набору не може бути від'ємним")
    prices = [((index * 37) % 20_000 + 100) / 100 for index in range(size)]
    quantities = [(index * 17) % 5_000 for index in range(size)]
    return prices, quantities


def decimal_inventory_value(products: Iterable[Product]) -> Decimal:
    return sum(
        (product.price * product.stock for product in products),
        start=Decimal("0"),
    )
