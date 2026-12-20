# donation-service

Surplus offers and their lifecycle for SurplusRoute. Owns the `donation_db` database (tables `offers`, `offer_matches`, `planned_shares`, `outbox`).

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /offers` | store manager | Publish surplus as an offer (publishes `offer.created`) |
| `GET /offers?status=` | any role | Stores see their own offers; charities see available offers and the ones they claimed |
| `GET /offers/{id}` | any role | One offer, if visible to the user |
| `POST /offers/{id}/claim` | charity coordinator | Claim with the version you saw; 409 if someone was faster (publishes `offer.claimed`). Optional `quantity`; by default the charity's planned share |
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

## Claims are limited to the planned share (M5)

matching-service decides how many units each charity should get (`offer.matched` carries a `plan`); they are stored in `planned_shares`, and charities see theirs as `planned_units`. A claim takes the planned share by default and never more (409 otherwise), so no charity goes over its daily capacity. If the share is smaller than the offer, the offer is **split** with the same version check: the claimed part becomes a new `CLAIMED` offer (`offer.claimed`), and the original keeps the rest (`offer.reduced`) for the other charities. The claimed part is published first, so matching already counts the charity as full when it re-plans the rest. A charity shown an offer with 0 planned units (its capacity is used up, but nobody else takes this food) may still claim it, so food is not wasted.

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

Every offer event is saved in the `outbox` table in the same database transaction as the change it describes, then published straight away. If RabbitMQ is down the request still succeeds, the event waits in the table and a background relay retries every 3 seconds, in order, until it is sent. Consumers ignore duplicates by `event_id`, so at-least-once delivery is safe.


## Service discovery (M6)

On start-up the service registers itself in Consul (`app/discovery.py`): its address, a health check on `/health` every 5 seconds and its gateway routes as tags. Traefik routes to it only while that check passes, and it removes itself from Consul when it stops. Without `CONSUL_URL` (tests, running on its own) registration is skipped.

## Events that cannot be processed (M5)

If processing an event fails, it is retried once; if it fails again it is moved to the `surplus.dead-letters` queue with the error, instead of being dropped. `python scripts/dead_letters.py` lists them; `--replay` sends them back after a fix.
