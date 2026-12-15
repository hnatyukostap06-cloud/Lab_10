"""Однопотокові числові реалізації та генерація відтворюваних даних."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from store_api.analytics import generate_product_columns

from .models import Product

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


def inventory_value_python(prices: Sequence[float], quantities: Sequence[int]) -> float:
    if len(prices) != len(quantities):
        raise ValueError("Масиви цін і кількостей мають однакову довжину")
    total = 0.0
    for price, quantity in zip(prices, quantities):
        total += price * quantity
    return total


def inventory_value_numpy(prices: FloatArray, quantities: IntArray) -> float:
    if prices.ndim != 1 or quantities.ndim != 1 or len(prices) != len(quantities):
        raise ValueError("Потрібні одновимірні масиви однакової довжини")
    return float(np.dot(prices, quantities))


def reprice_python(prices: Sequence[float], multiplier: float) -> list[float]:
    if multiplier < 0:
        raise ValueError("Множник ціни не може бути від'ємним")
    return [price * multiplier for price in prices]


def reprice_numpy(prices: FloatArray, multiplier: float) -> FloatArray:
    if multiplier < 0:
        raise ValueError("Множник ціни не може бути від'ємним")
    return prices * multiplier


def numeric_columns(size: int) -> tuple[list[float], list[int]]:
    return generate_product_columns(size)


def generate_catalog(size: int) -> list[Product]:
    if size < 0:
        raise ValueError("Розмір набору не може бути від'ємним")
    categories = ("Електроніка", "Дім", "Одяг", "Книги", "Спорт")
    prices, quantities = numeric_columns(size)
    return [
        Product(
            sku=f"SKU-{index:07d}",
            name=f"Товар {index:07d}",
            category=categories[index % len(categories)],
            price=prices[index],
            quantity=quantities[index],
        )
        for index in range(size)
    ]


def numpy_columns(
    prices: Sequence[float], quantities: Sequence[int]
) -> tuple[FloatArray, IntArray]:
    if len(prices) != len(quantities):
        raise ValueError("Масиви цін і кількостей мають однакову довжину")
    return np.asarray(prices, dtype=np.float64), np.asarray(quantities, dtype=np.int64)
