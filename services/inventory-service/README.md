# inventory-service

Products and the stock event log for SurplusRoute. Owns the `inventory_db` database (tables `products`, `stock_events`).

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /products` | manager | Add a product to the shop's catalogue |
| `GET /products` | any role | List the shop's own products |
| `POST /stock-events` | manager, staff | Record STOCK_IN, SALE or WASTE (append-only) |
| `GET /products/{id}/events` | any role | Event history of one product |
| `GET /products/{id}/stock` | any role | Current stock, rebuilt from the event log |
| `GET /health` | anyone | Health check |

Design decisions: stock is stored as an **append-only event log** (rows are never updated), so every change is auditable; quantities are sent as positive numbers and the event type decides the sign; every query is filtered by the organisation in the JWT, so one shop can never see another shop's data; the service checks the JWT signature itself instead of calling auth-service.

## Current stock (M2, algorithm 6.3)
Stock is the sum of all event quantities. Every 100 events a snapshot of the running total is saved in `stock_snapshots`, so a read only replays the events after the last snapshot: O(e) time with e ≤ 100, O(1) extra space. Because addition is associative, snapshot + later events always equals a full replay, which `tests/test_stock.py` checks. Sales and waste that would make stock negative are rejected with 409.

## Events (RabbitMQ)
After every accepted stock event the service publishes `stock.updated` to the topic exchange `surplus.events`:

```json
{"event_id": "uuid", "event_type": "stock.updated", "source": "inventory-service",
 "occurred_at": "2026-12-20T10:00:00+00:00",
 "data": {"organisation_id": "...", "product_id": "...", "product_name": "Sourdough bread",
          "category": "bakery", "stock_event_id": 12, "type": "SALE", "quantity": -8,
          "expiry_date": null, "current_stock": 42}}
```
If RabbitMQ is unavailable the stock event is still saved and the request succeeds (the failure is logged). A transactional outbox in M4 will guarantee delivery. Watch events live with `python scripts/watch_events.py` from the repository root.

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build inventory-service`, then open http://localhost:8002/docs.


## Donations (M4)

inventory-service listens to `pickup.completed`. Collected food is recorded as a `DONATION` stock event (never taking stock below zero, and counted once even if the event is delivered twice) and announced with `stock.updated`, so forecast-service recalculates and publishes `surplus.cleared` when the product is no longer at risk.


## Transactional outbox (M4)

Every stock.updated event is saved in the `outbox` table in the same database transaction as the change it describes, then published straight away. If RabbitMQ is down the request still succeeds, the event waits in the table and a background relay retries every 3 seconds, in order, until it is sent. Consumers ignore duplicates by `event_id`, so at-least-once delivery is safe.


## Service discovery (M6)

On start-up the service registers itself in Consul (`app/discovery.py`): its address, a health check on `/health` every 5 seconds and its gateway routes as tags. Traefik routes to it only while that check passes, and it removes itself from Consul when it stops. Without `CONSUL_URL` (tests, running on its own) registration is skipped.

## Events that cannot be processed (M5)

If processing an event fails, it is retried once; if it fails again it is moved to the `surplus.dead-letters` queue with the error, instead of being dropped. `python scripts/dead_letters.py` lists them; `--replay` sends them back after a fix.
