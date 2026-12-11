"""Моделі даних магазину."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class Product:
    sku: str
    name: str
    category: str
    price: float
    quantity: int

    def __post_init__(self) -> None:
        if not self.sku.strip():
            raise ValueError("SKU не може бути порожнім")
        if not self.name.strip():
            raise ValueError("Назва товару не може бути порожньою")
        if not self.category.strip():
            raise ValueError("Категорія не може бути порожньою")
        if not isfinite(self.price) or self.price < 0:
            raise ValueError("Ціна має бути скінченним невід'ємним числом")
        if self.quantity < 0:
            raise ValueError("Кількість не може бути від'ємною")


@dataclass(frozen=True, slots=True)
class CategoryStats:
    category: str
    product_count: int
    stock_units: int
    inventory_value: float
    average_price: float
