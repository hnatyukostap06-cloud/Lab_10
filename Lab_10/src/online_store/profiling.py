"""Вимірювання timeit, профілювання cProfile та пам'яті tracemalloc."""

from __future__ import annotations

import argparse
import cProfile
import pstats
import tracemalloc
from pathlib import Path
from time import perf_counter
from timeit import Timer
from typing import cast

import numpy as np

from .analytics import generate_catalog, numeric_columns, reprice_numpy, reprice_python
from .store import InventoryStore


def _catalog_workload(store: InventoryStore) -> dict[str, object]:
    products = store.products()
    prices = [product.price for product in products]
    python_prices = reprice_python(prices, 1.05)
    numpy_prices = reprice_numpy(np.asarray(prices), 1.05)
    if not np.allclose(python_prices, numpy_prices, rtol=1e-12):
        raise AssertionError("Python і NumPy перерахували ціни по-різному")
    return {
        "inventory_value": store.inventory_value(),
        "category_stats": store.category_stats("Електроніка"),
        "search_results": len(store.find("SKU-0000999")),
        "repriced_products": len(python_prices),
        "numpy_repriced_products": len(numpy_prices),
        "sorted_products": len(store.sorted_by_price()),
    }


def profile_and_measure(
    size: int = 100_000, output_dir: str | Path = "results"
) -> dict[str, int | float | str]:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    tracemalloc.start()
    catalog = generate_catalog(size)
    store = InventoryStore(catalog)
    catalog_current_bytes, catalog_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    profile_path = destination / "cprofile.txt"
    profiler = cProfile.Profile()
    profiler.enable()
    result = _catalog_workload(store)
    profiler.disable()
    with profile_path.open("w", encoding="utf-8") as file:
        pstats.Stats(profiler, stream=file).strip_dirs().sort_stats(
            "cumtime"
        ).print_stats(25)

    prices, quantities = numeric_columns(size)
    numpy_prices = np.asarray(prices, dtype=np.float64)
    numpy_quantities = np.asarray(quantities, dtype=np.int64)
    tracemalloc.start()
    started = perf_counter()
    from .analytics import inventory_value_numpy, inventory_value_python

    python_value = inventory_value_python(prices, quantities)
    elapsed = perf_counter() - started
    python_current_bytes, python_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    inventory_value = cast(float, result["inventory_value"])
    if not np.isclose(python_value, inventory_value, rtol=1e-12):
        raise AssertionError("Профільований запуск повернув інший результат")

    timeit_number = 3
    timeit_runs = Timer(lambda: inventory_value_python(prices, quantities)).repeat(
        repeat=5, number=timeit_number
    )
    python_timeit_mean = sum(timeit_runs) / (len(timeit_runs) * timeit_number)

    tracemalloc.start()
    numpy_value = inventory_value_numpy(numpy_prices, numpy_quantities)
    numpy_current_bytes, numpy_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if not np.isclose(numpy_value, python_value, rtol=1e-12):
        raise AssertionError("NumPy повернув іншу вартість залишків")

    electronic_product = next(
        product for product in catalog if product.category == "Електроніка"
    )
    store.update_quantity(electronic_product.sku, electronic_product.quantity + 1)
    started = perf_counter()
    store.category_stats("Електроніка")
    cache_cold_seconds = perf_counter() - started
    started = perf_counter()
    store.category_stats("Електроніка")
    cache_warm_seconds = perf_counter() - started

    return {
        "profile_file": str(profile_path),
        "records": size,
        "inventory_value": python_value,
        "search_results": cast(int, result["search_results"]),
        "sorted_products": cast(int, result["sorted_products"]),
        "repriced_products": cast(int, result["repriced_products"]),
        "tracemalloc_seconds": elapsed,
        "python_timeit_mean_seconds": python_timeit_mean,
        "catalog_current_bytes": catalog_current_bytes,
        "catalog_peak_bytes": catalog_peak_bytes,
        "python_current_bytes": python_current_bytes,
        "python_peak_bytes": python_peak_bytes,
        "numpy_current_bytes": numpy_current_bytes,
        "numpy_peak_bytes": numpy_peak_bytes,
        "category_cache_cold_seconds": cache_cold_seconds,
        "category_cache_warm_seconds": cache_warm_seconds,
        "category_cache_speedup": cache_cold_seconds / cache_warm_seconds,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="cProfile і tracemalloc інтернет-магазину"
    )
    parser.add_argument("--size", type=int, default=100_000)
    parser.add_argument("--output-dir", default="results")
    args = parser.parse_args()
    for key, value in profile_and_measure(args.size, args.output_dir).items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
