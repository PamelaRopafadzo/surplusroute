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

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build inventory-service`, then open http://localhost:8002/docs.
