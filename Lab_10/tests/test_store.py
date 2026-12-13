from __future__ import annotations

import json

import pytest

from online_store import InventoryStore, Product
from online_store.parallel import (
    process_sum_demo,
    read_products_sequential,
    read_products_threaded,
    run_threading_demo,
)


def sample_store() -> InventoryStore:
    return InventoryStore(
        [
            Product("A-1", "Ноутбук", "Електроніка", 25_000, 2),
            Product("B-1", "Миша", "Електроніка", 800, 5),
            Product("C-1", "Кава", "Продукти", 250, 10),
        ]
    )


def test_basic_shop_operations() -> None:
    store = sample_store()
    assert store.inventory_value() == 56_500
    assert len(store.find("НОУТ")) == 1
    assert len(store.by_category("Електроніка")) == 2
    assert store.most_expensive().sku == "A-1"
    assert [product.price for product in store.sorted_by_price()] == [250, 800, 25_000]
    store.add_product(Product("D-1", "Чай", "Продукти", 100, 4))
    assert store.inventory_value() == 56_900


def test_search_index_preserves_case_insensitive_field_search() -> None:
    store = InventoryStore(
        [
            Product("A-1", "Alpha Beta", "Books", 10, 1),
            Product("B-1", "Gamma", "Electronics", 20, 2),
        ]
    )

    assert [product.sku for product in store.find("ALPHA")] == ["A-1"]
    assert [product.sku for product in store.find("electronics")] == ["B-1"]
    assert store.find("beta books") == ()

    store.add_product(Product("C-1", "Delta", "Garden", 30, 3))
    assert [product.sku for product in store.find("GARDEN")] == ["C-1"]


def test_category_cache_is_invalidated_after_stock_and_price_changes() -> None:
    store = sample_store()
    before = store.category_stats("Електроніка")
    assert store.category_stats("Електроніка") is before

    store.update_quantity("A-1", 3)
    after_quantity = store.category_stats("Електроніка")
    assert after_quantity is not before
    assert after_quantity.inventory_value == 79_000

    store.update_price("B-1", 1_000)
    after_price = store.category_stats("Електроніка")
    assert after_price is not after_quantity
    assert after_price.inventory_value == 80_000


def test_store_rejects_invalid_or_duplicate_products() -> None:
    with pytest.raises(ValueError):
        Product("X", "", "Категорія", 1, 0)
    with pytest.raises(ValueError):
        Product("X", "Назва", "Категорія", -1, 0)
    store = sample_store()
    with pytest.raises(ValueError, match="вже існує"):
        store.add_product(Product("A-1", "Дублікат", "Категорія", 1, 1))
    with pytest.raises(KeyError, match="не знайдено"):
        store.update_quantity("missing", 1)


def test_parallel_and_vectorized_analytics_match_baseline() -> None:
    from online_store.analytics import (
        inventory_value_numpy,
        inventory_value_python,
        numpy_columns,
        reprice_numpy,
        reprice_python,
    )
    from online_store.parallel import (
        inventory_value_processes,
        inventory_value_threaded,
    )

    prices = [12.5, 50.0, 3.25, 0.0]
    quantities = [2, 1, 4, 20]
    expected = inventory_value_python(prices, quantities)
    numpy_prices, numpy_quantities = numpy_columns(prices, quantities)
    assert inventory_value_numpy(numpy_prices, numpy_quantities) == pytest.approx(
        expected
    )
    assert inventory_value_threaded(prices, quantities, 2) == pytest.approx(expected)
    assert inventory_value_processes(prices, quantities, 2) == pytest.approx(expected)
    assert reprice_numpy(numpy_prices, 1.1).tolist() == pytest.approx(
        reprice_python(prices, 1.1)
    )


def test_thread_lock_prevents_lost_updates() -> None:
    result = run_threading_demo(workers=4, increments=25)
    assert result["without_lock"] < result["expected"]
    assert result["with_lock"] == result["expected"]


def test_explicit_multiprocessing_process() -> None:
    assert process_sum_demo([1, 2, 3, 4]) == 10


def test_threaded_json_import_matches_sequential(tmp_path) -> None:
    paths = []
    for index in range(3):
        path = tmp_path / f"products-{index}.json"
        path.write_text(
            json.dumps([{"sku": f"{index}-{row}"} for row in range(index + 1)]),
            encoding="utf-8",
        )
        paths.append(path)
    assert read_products_threaded(paths, workers=2) == read_products_sequential(paths)


def test_benchmark_rejects_one_repeat() -> None:
    from online_store.benchmark import run_benchmarks, run_search_benchmarks

    with pytest.raises(ValueError, match="щонайменше два"):
        run_benchmarks(sizes=(10,), workers_list=(1,), repeats=1)
    with pytest.raises(ValueError, match="щонайменше два"):
        run_search_benchmarks(sizes=(10,), repeats=1)


def test_search_benchmark_compares_equivalent_results() -> None:
    from online_store.benchmark import run_search_benchmarks

    rows = run_search_benchmarks(sizes=(100,), repeats=2)

    assert [row["method"] for row in rows] == [
        "Python search baseline",
        "Precomputed casefold fields",
    ]
    assert all(row["speedup"] > 0 for row in rows)
