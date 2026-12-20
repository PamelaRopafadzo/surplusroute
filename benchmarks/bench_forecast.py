"""Forecast benchmark: automatic Holt-Winters fitting (grid search) as history grows.

Run from services/forecast-service (run.py does this)."""
import math
import os
import random
import sys

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "benchmark")
os.environ.setdefault("CONSUME_EVENTS", "false")
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.forecasting import forecast_sales
from common import report, timed


def weekly_sales(days: int, seed: int = 4) -> list[float]:
    r = random.Random(seed)
    return [max(0.0, 40 + 12 * math.sin(2 * math.pi * d / 7) + 0.05 * d + r.gauss(0, 4)) for d in range(days)]


if __name__ == "__main__":
    for days in [28, 90, 365]:
        sales = weekly_sales(days)
        median, worst, result = timed(lambda: forecast_sales(sales), 5)
        report("forecast_sales", f"{days} days", median, worst, 5, method=result.method,
               validation_mae=result.validation_mae, baseline_mae=result.baseline_mae)
