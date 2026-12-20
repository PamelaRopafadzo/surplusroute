"""Tests for Holt-Winters forecasting (M2, algorithm 6.1)."""
import math
import random

import pytest

from app.forecasting import (
    fit_holt_winters, forecast_sales, mae, moving_average_forecast, seasonal_naive_forecast,
)

# 14 days of bread sales from the M2 worked example (Monday first)
BREAD = [20, 22, 21, 23, 30, 38, 35, 22, 24, 23, 25, 32, 40, 37]


def weekly_series(weeks, base=25.0, growth=0.2, noise=1.5, seed=1):
    pattern = [-5, -3, -4, -2, 5, 12, 9]
    rng = random.Random(seed)
    return [max(0.0, base + growth * t + pattern[t % 7] + rng.gauss(0, noise)) for t in range(7 * weeks)]


def test_m2_worked_example():
    state = fit_holt_winters(BREAD, alpha=0.4, beta=0.1, gamma=0.3)
    assert state.level == pytest.approx(29.44, abs=0.01)
    assert state.trend == pytest.approx(0.29, abs=0.01)
    assert [round(x, 1) for x in state.forecast(3)] == [23.0, 25.1, 24.3]


def test_moving_average_is_flat():
    assert moving_average_forecast(BREAD, 3) == [29.0, 29.0, 29.0]


def test_holt_winters_captures_weekly_pattern_better_than_average():
    history, next_week = BREAD, [24, 26, 25, 27, 34, 42, 39]
    hw = fit_holt_winters(history, 0.4, 0.1, 0.3).forecast(7)
    assert mae(next_week, hw) < mae(next_week, moving_average_forecast(history, 7))


def test_constant_sales_forecast_constant():
    state = fit_holt_winters([10.0] * 21, 0.3, 0.1, 0.3)
    assert all(math.isclose(x, 10.0, abs_tol=1e-9) for x in state.forecast(5))


def test_forecast_is_never_negative():
    falling = [max(0, 30 - 2 * t) for t in range(21)]
    assert min(fit_holt_winters(falling, 0.5, 0.3, 0.3).forecast(14)) >= 0


def test_too_little_history_falls_back_to_moving_average():
    result = forecast_sales([5, 6, 7], horizon=2)
    assert result.method == "moving_average"
    assert result.forecast == [6.0, 6.0]


def test_holt_winters_needs_two_seasons():
    with pytest.raises(ValueError):
        fit_holt_winters(BREAD[:10], 0.4, 0.1, 0.3)


def test_grid_search_beats_seasonal_naive_on_seasonal_data():
    sales = weekly_series(weeks=6)
    result = forecast_sales(sales, horizon=7)
    assert result.method == "holt_winters"
    assert result.validation_mae < result.baseline_mae


def test_seasonal_naive_repeats_last_week():
    assert seasonal_naive_forecast(BREAD, 7) == BREAD[-7:]


def test_preview_endpoint():
    from fastapi.testclient import TestClient

    from app.main import app
    response = TestClient(app).post("/forecasts/preview", json={"daily_sales": BREAD, "horizon": 3})
    assert response.status_code == 200
    assert response.json()["method"] == "holt_winters"
    assert response.json()["forecast"] == [23.04, 25.14, 24.3]
