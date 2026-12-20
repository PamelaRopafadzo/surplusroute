# forecast-service

Sales forecasting for SurplusRoute (M2, algorithm 6.1). From step 9 it also calculates surplus risk scores.

| Endpoint | Purpose |
|---|---|
| `POST /forecasts/preview` | Forecast from a list of daily sales (try it in `/docs`) |
| `GET /health` | Health check |

## How the forecast works
Additive **Holt-Winters** exponential smoothing with a weekly season keeps a level, a trend and seven weekday factors per product, and updates them in O(1) per new day (O(n) to fit n days, O(m) memory).

The service picks the method automatically:

| History | Method |
|---|---|
| fewer than 14 days | 7-day moving average (season cannot be estimated yet) |
| 14–20 days | Holt-Winters with default weights α=0.4, β=0.1, γ=0.3 |
| 21 days or more | Grid search over α, β, γ scored by MAE on the last week; Holt-Winters is used only if it beats the seasonal-naive baseline ("same weekday last week") |

The M2 worked example (14 days of bread sales) gives level 29.44, trend 0.29 and a forecast of 23.0, 25.1, 24.3 for the next Monday–Wednesday; `tests/test_forecasting.py` checks these numbers.

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build forecast-service`, then open http://localhost:8003/docs.
