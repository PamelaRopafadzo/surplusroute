"""Shared helpers: timing and one JSON line per measurement."""
import json
import random
import statistics
import time

# Random points are drawn from this box, which covers most of Warsaw.
LAT_RANGE = (52.10, 52.36)
LON_RANGE = (20.85, 21.20)
CATEGORIES = ["bakery", "produce", "dairy", "prepared_meals"]


def random_point(r: random.Random) -> tuple[float, float]:
    return r.uniform(*LAT_RANGE), r.uniform(*LON_RANGE)


def timed(fn, runs: int) -> tuple[float, float, object]:
    """Median and max wall time of `runs` calls; also returns the last result."""
    times, result = [], None
    for _ in range(runs):
        start = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - start)
    return statistics.median(times), max(times), result


def report(benchmark: str, size: str, median_s: float, max_s: float, runs: int, **extra) -> None:
    print(json.dumps({"benchmark": benchmark, "size": size, "median_s": round(median_s, 4),
                      "max_s": round(max_s, 4), "runs": runs, **extra}), flush=True)
