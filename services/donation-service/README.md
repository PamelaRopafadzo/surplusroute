# donation-service

Surplus offers and their lifecycle for SurplusRoute. Owns the `donation_db` database (table `offers`).

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /offers` | store manager | Publish surplus as an offer (publishes `offer.created`) |
| `GET /offers?status=` | any role | Stores see their own offers; charities see available offers and the ones they claimed |
| `GET /offers/{id}` | any role | One offer, if visible to the user |
| `POST /offers/{id}/claim` | charity coordinator | Claim with the version you saw; 409 if someone was faster (publishes `offer.claimed`) |
| `POST /offers/{id}/complete` | claiming charity or store manager | Confirm pickup (publishes `pickup.completed`) |
| `POST /offers/{id}/cancel` | store manager | Withdraw an offer that is still available |

Lifecycle: `AVAILABLE → CLAIMED → COMPLETED`, or `AVAILABLE → CANCELLED`.

## Safe claiming: optimistic locking (M2, algorithm 6.8)
Each offer has a `version` number. A claim is one atomic statement:

```sql
UPDATE offers SET status = 'CLAIMED', claimed_by_org = :charity, version = version + 1
WHERE id = :id AND version = :seen_version AND status = 'AVAILABLE'
```

If it changes 1 row, the claim succeeded (200). If it changes 0 rows, another charity was faster and the API returns 409 Conflict. The database guarantees that only one of two simultaneous claims can match, no locks are held while people decide, and each claim costs O(1) (primary-key lookup).

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build donation-service`, then open http://localhost:8004/docs.


## Transactional outbox (M4)

Every offer events event is saved in the `outbox` table in the same database transaction as the change it describes, then published straight away. If RabbitMQ is down the request still succeeds, the event waits in the table and a background relay retries every 3 seconds, in order, until it is sent. Consumers ignore duplicates by `event_id`, so at-least-once delivery is safe.
