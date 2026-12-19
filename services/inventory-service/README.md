# inventory-service

Products and the stock event log for SurplusRoute. Owns the `inventory_db` database (tables `products`, `stock_events`).

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /products` | manager | Add a product to the shop's catalogue |
| `GET /products` | any role | List the shop's own products |
| `POST /stock-events` | manager, staff | Record STOCK_IN, SALE or WASTE (append-only) |
| `GET /products/{id}/events` | any role | Event history of one product |
| `GET /health` | anyone | Health check |

Design decisions: stock is stored as an **append-only event log** (rows are never updated), so every change is auditable; quantities are sent as positive numbers and the event type decides the sign; every query is filtered by the organisation in the JWT, so one shop can never see another shop's data; the service checks the JWT signature itself instead of calling auth-service.

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build inventory-service`, then open http://localhost:8002/docs.
