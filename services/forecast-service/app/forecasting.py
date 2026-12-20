"""Sales forecasting (M2, algorithm 6.1).

Additive Holt-Winters exponential smoothing with a weekly season (m = 7).
It keeps three pieces of state per product:

    level   L  - the "normal" daily sales right now
    trend   T  - how much the level changes per day
    season  S  - one adjustment per weekday (weekend peaks, quiet Mondays)

For each new day of sales y_t:
    L_t = a (y_t - S_{t-m}) + (1 - a)(L_{t-1} + T_{t-1})
    T_t = b (L_t - L_{t-1}) + (1 - b) T_{t-1}
    S_t = g (y_t - L_t)     + (1 - g) S_{t-m}
Forecast h days ahead:  L + h*T + S[(t + h) mod m]

Time:  O(n) to fit n days, O(1) per new day.   Space: O(m) per product.
Products with less than two full seasons of history fall back to a
moving average, because the seasonal pattern cannot be estimated yet.
"""
from dataclasses import dataclass
from itertools import product

SEASON = 7
GRID = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
TREND_GRID = (0.05, 0.1, 0.2, 0.3)


@dataclass
class HoltWintersState:
    level: float
    trend: float
    season: list[float]
    n: int            # number of observations seen
    m: int = SEASON

    def forecast(self, horizon: int) -> list[float]:
        return [max(0.0, self.level + h * self.trend + self.season[(self.n + h - 1) % self.m])
                for h in range(1, horizon + 1)]


def fit_holt_winters(sales: list[float], alpha: float, beta: float, gamma: float,
                     m: int = SEASON) -> HoltWintersState:
    """Fit on the full history. Needs at least 2*m observations."""
    if len(sales) < 2 * m:
        raise ValueError(f"Holt-Winters needs at least {2 * m} days of history")
    level = sum(sales[:m]) / m
    trend = (sum(sales[m:2 * m]) - sum(sales[:m])) / (m * m)
    season = [sales[i] - level for i in range(m)]
    for t in range(m, len(sales)):
        y, s = sales[t], season[t % m]
        previous_level = level
        level = alpha * (y - s) + (1 - alpha) * (level + trend)
        trend = beta * (level - previous_level) + (1 - beta) * trend
        season[t % m] = gamma * (y - level) + (1 - gamma) * s
    return HoltWintersState(level=level, trend=trend, season=season, n=len(sales), m=m)


def moving_average_forecast(sales: list[float], horizon: int, window: int = SEASON) -> list[float]:
    recent = sales[-window:] if sales else [0.0]
    average = sum(recent) / len(recent)
    return [average] * horizon


def seasonal_naive_forecast(sales: list[float], horizon: int, m: int = SEASON) -> list[float]:
    """Baseline: the same weekday last week."""
    return [sales[len(sales) - m + (h % m)] for h in range(horizon)]


def mae(actual: list[float], predicted: list[float]) -> float:
    return sum(abs(a - p) for a, p in zip(actual, predicted)) / len(actual)


@dataclass
class ForecastResult:
    method: str
    forecast: list[float]
    alpha: float | None = None
    beta: float | None = None
    gamma: float | None = None
    validation_mae: float | None = None
    baseline_mae: float | None = None


def forecast_sales(sales: list[float], horizon: int = 3, m: int = SEASON) -> ForecastResult:
    """Choose the method and weights automatically.

    With at least 3*m days, the last m days are held out: every weight
    combination in the grid is fitted on the rest and scored by mean absolute
    error (MAE) on the held-out week. The best weights are refitted on all data.
    Holt-Winters is used only if it beats the seasonal-naive baseline;
    otherwise the baseline is used. Grid search costs O(g * n) for g combinations.
    """
    if len(sales) < 2 * m:
        return ForecastResult("moving_average", [round(x, 2) for x in moving_average_forecast(sales, horizon)])
    if len(sales) < 3 * m:
        state = fit_holt_winters(sales, 0.4, 0.1, 0.3, m)
        return ForecastResult("holt_winters", [round(x, 2) for x in state.forecast(horizon)], 0.4, 0.1, 0.3)

    train, test = sales[:-m], sales[-m:]
    baseline = mae(test, seasonal_naive_forecast(train, m, m))
    best = None
    for a, b, g in product(GRID, TREND_GRID, GRID):
        error = mae(test, fit_holt_winters(train, a, b, g, m).forecast(m))
        if best is None or error < best[0]:
            best = (error, a, b, g)
    assert best is not None                  # the grid is never empty
    error, a, b, g = best
    if error >= baseline:
        return ForecastResult("seasonal_naive", [round(x, 2) for x in seasonal_naive_forecast(sales, horizon, m)],
                              validation_mae=round(error, 3), baseline_mae=round(baseline, 3))
    state = fit_holt_winters(sales, a, b, g, m)
    return ForecastResult("holt_winters", [round(x, 2) for x in state.forecast(horizon)], a, b, g,
                          round(error, 3), round(baseline, 3))
