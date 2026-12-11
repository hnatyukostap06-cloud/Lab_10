"""Побудова графіків із CSV-результатів benchmark."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt


def plot_benchmarks(
    csv_path: str | Path = "results/benchmark.csv",
    output_dir: str | Path = "results",
) -> tuple[Path, Path]:
    with Path(csv_path).open("r", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise ValueError(f"Файл {csv_path} не містить результатів")

    sizes = sorted({int(row["dataset_size"]) for row in rows})
    methods = sorted({row["method"] for row in rows})
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    execution_path = destination / "execution_time.png"
    figure, axis = plt.subplots(figsize=(11, 6))
    for method in methods:
        for workers in sorted(
            {int(row["workers"]) for row in rows if row["method"] == method}
        ):
            selected = {
                int(row["dataset_size"]): float(row["mean_seconds"])
                for row in rows
                if row["method"] == method and int(row["workers"]) == workers
            }
            if selected:
                label = (
                    method
                    if method in {"Python loops", "NumPy"}
                    else (f"{method} ({workers} workers)")
                )
                axis.plot(
                    [size for size in sizes if size in selected],
                    [selected[size] for size in sizes if size in selected],
                    marker="o",
                    label=label,
                )
    axis.set(
        title="Вартість залишків: час обчислення",
        xlabel="Кількість товарів",
        ylabel="Секунди",
    )
    axis.set_xscale("log")
    axis.set_yscale("log")
    axis.grid(True, which="both", alpha=0.25)
    axis.legend(fontsize="small", ncol=2)
    figure.tight_layout()
    figure.savefig(execution_path, dpi=180)
    plt.close(figure)

    speedup_path = destination / "speedup.png"
    figure, axis = plt.subplots(figsize=(11, 6))
    for method in methods:
        for workers in sorted(
            {int(row["workers"]) for row in rows if row["method"] == method}
        ):
            selected = {
                int(row["dataset_size"]): float(row["speedup"])
                for row in rows
                if row["method"] == method and int(row["workers"]) == workers
            }
            if selected:
                label = (
                    method
                    if method in {"Python loops", "NumPy"}
                    else (f"{method} ({workers} workers)")
                )
                axis.plot(
                    [size for size in sizes if size in selected],
                    [selected[size] for size in sizes if size in selected],
                    marker="o",
                    label=label,
                )
    axis.axhline(1.0, color="black", linewidth=1, linestyle="--")
    axis.set(
        title="Прискорення відносно Python loops (steady-state)",
        xlabel="Кількість товарів",
        ylabel="Speedup",
    )
    axis.set_xscale("log")
    axis.set_yscale("log")
    axis.grid(True, which="both", alpha=0.25)
    axis.legend(fontsize="small", ncol=2)
    figure.tight_layout()
    figure.savefig(speedup_path, dpi=180)
    plt.close(figure)
    return execution_path, speedup_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Графіки benchmark магазину")
    parser.add_argument("--csv", default="results/benchmark.csv")
    parser.add_argument("--output-dir", default="results")
    args = parser.parse_args()
    for path in plot_benchmarks(args.csv, args.output_dir):
        print(path)


if __name__ == "__main__":
    main()
