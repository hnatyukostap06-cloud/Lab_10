"""Потокова, процесна та I/O-паралельна обробка."""

from __future__ import annotations

import json
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from threading import Barrier, Lock, Thread
from typing import Any


def _sum_chunk(chunk: tuple[Sequence[float], Sequence[int]]) -> float:
    prices, quantities = chunk
    total = 0.0
    for price, quantity in zip(prices, quantities):
        total += price * quantity
    return total


def split_columns(
    prices: Sequence[float], quantities: Sequence[int], workers: int
) -> list[tuple[Sequence[float], Sequence[int]]]:
    if workers < 1:
        raise ValueError("Кількість workers має бути додатною")
    if len(prices) != len(quantities):
        raise ValueError("Масиви цін і кількостей мають однакову довжину")
    chunk_size = max(1, (len(prices) + workers - 1) // workers)
    return [
        (prices[start : start + chunk_size], quantities[start : start + chunk_size])
        for start in range(0, len(prices), chunk_size)
    ]


def inventory_value_threaded(
    prices: Sequence[float], quantities: Sequence[int], workers: int = 4
) -> float:
    chunks = split_columns(prices, quantities, workers)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        return sum(executor.map(_sum_chunk, chunks))


def inventory_value_processes(
    prices: Sequence[float], quantities: Sequence[int], workers: int = 4
) -> float:
    chunks = split_columns(prices, quantities, workers)
    with ProcessPoolExecutor(max_workers=workers) as executor:
        return sum(executor.map(_sum_chunk, chunks))


def process_sum_demo(values: Sequence[int]) -> int:
    """Запускає один окремий процес і повертає результат через shared Value."""
    context = get_context("spawn")
    result = context.Value("q", 0)
    process = context.Process(target=_write_sum, args=(values, result))
    process.start()
    process.join(timeout=15)
    if process.is_alive():
        process.terminate()
        process.join()
        raise TimeoutError("Дочірній процес не завершив обчислення за 15 секунд")
    if process.exitcode != 0:
        raise RuntimeError(f"Дочірній процес завершився з кодом {process.exitcode}")
    return result.value


def _write_sum(values: Sequence[int], result: Any) -> None:
    result.value = sum(values)


def read_products(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8") as file:
        payload = json.load(file)
    if not isinstance(payload, list) or not all(
        isinstance(row, dict) for row in payload
    ):
        raise ValueError(f"Файл {path} має містити JSON-масив об'єктів")
    return payload


def read_products_sequential(paths: Sequence[str | Path]) -> list[dict[str, Any]]:
    return [product for path in paths for product in read_products(path)]


def read_products_threaded(
    paths: Sequence[str | Path], workers: int = 4
) -> list[dict[str, Any]]:
    if workers < 1:
        raise ValueError("Кількість workers має бути додатною")
    with ThreadPoolExecutor(max_workers=workers) as executor:
        batches = executor.map(read_products, paths)
        return [product for batch in batches for product in batch]


def run_threading_demo(workers: int = 4, increments: int = 100) -> dict[str, int]:
    """Показує lost updates і виправляє їх критичною секцією під Lock."""
    if workers < 2 or increments < 1:
        raise ValueError("Потрібно щонайменше 2 потоки та 1 інкремент")

    barrier = Barrier(workers)
    unsafe_product = {"product_id": 1, "quantity": 0}

    def unsafe_increment() -> None:
        for _ in range(increments):
            previous_quantity = unsafe_product["quantity"]
            barrier.wait()
            unsafe_product["quantity"] = previous_quantity + 1
            barrier.wait()

    threads = [Thread(target=unsafe_increment) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    safe_product = {"product_id": 1, "quantity": 0}
    lock = Lock()

    def safe_increment() -> None:
        for _ in range(increments):
            with lock:
                safe_product["quantity"] += 1

    threads = [Thread(target=safe_increment) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    return {
        "expected": workers * increments,
        "without_lock": unsafe_product["quantity"],
        "with_lock": safe_product["quantity"],
    }
