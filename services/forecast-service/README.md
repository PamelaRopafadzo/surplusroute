# forecast-service

Sales forecasting (M2, algorithm 6.1) and surplus risk scores with top-k alerts (M2, algorithm 6.2) for SurplusRoute.

| Endpoint | Purpose |
|---|---|
| `POST /forecasts/preview` | Forecast from a list of daily sales (try it in `/docs`) |
| `POST /risk/preview` | Score a list of products and return the k riskiest, with alerts |
| `GET /alerts?top=10` | The riskiest products of the logged-in user's organisation (JWT required) |
| `GET /forecasts` | Every product of the user's organisation: last 28 days of sales, 3-day forecast and the change against the week before, for the dashboard charts (M6) |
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

## How the risk score works
For each product, expected demand is the forecast sales from today until expiry, expected surplus is `max(0, stock − demand)` and the risk score is `surplus ÷ stock` (0 = safe, 1 = nothing will sell). A product is flagged as an alert from a score of 0.3 (setting `ALERT_THRESHOLD`). The k riskiest products are found in one pass with a min-heap of size k: O(p log k) time and O(k) memory, instead of sorting everything in O(p log p). With the M2 example the top 3 are Croissant 0.76, Salad 0.68 and Bread 0.58, which `tests/test_risk.py` checks against a full sort.

## Event pipeline (first end-to-end slice)
`stock.updated` (from inventory-service) → update this service's own sales history and stock copy → Holt-Winters forecast → risk score → if the product **becomes** an alert, publish `surplus.detected`.

- The service keeps its own data in `forecast_db` (`product_state`, `daily_sales`, `risk_scores`), so it never reads another service's database.
- The queue `forecast-service.stock-updated` is durable, and events are acknowledged only after they are processed.
- Each `event_id` is stored in `processed_events`, so an event delivered twice is applied only once (idempotent consumer).
- A product is only flagged once it has sales history and a known expiry date; otherwise every new product would look 100% at risk.
- `surplus.detected` is published once, when a product crosses the alert threshold, not on every update.
- Simplification for M3: the expiry date is taken from the latest `STOCK_IN`; batch-level expiry is planned for M4.

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build forecast-service`, then open http://localhost:8003/docs.


## Service discovery (M6)

On start-up the service registers itself in Consul (`app/discovery.py`): its address, a health check on `/health` every 5 seconds and its gateway routes as tags. Traefik routes to it only while that check passes, and it removes itself from Consul when it stops. Without `CONSUL_URL` (tests, running on its own) registration is skipped.

## Events that cannot be processed (M5)

If processing an event fails, it is retried once; if it fails again it is moved to the `surplus.dead-letters` queue with the error, instead of being dropped. `python scripts/dead_letters.py` lists them; `--replay` sends them back after a fix.
