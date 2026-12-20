# notification-service

Live updates for SurplusRoute dashboards and the charity map, over WebSockets. It has no database: it forwards selected RabbitMQ events to connected browsers.

| Endpoint | Purpose |
|---|---|
| `WS /ws?token=<JWT>` | Open a live connection (browsers cannot send headers on WebSockets, so the token is a query parameter) |
| `GET /health` | Health check, including the number of open connections |

## Who receives what

| Event | Received by |
|---|---|
| `surplus.detected`, `surplus.cleared` | Staff of the store the product belongs to |
| `offer.created` | That store only |
| `offer.matched` | That store, and the charities matching-service chose (every charity if nobody fits) |
| `offer.claimed`, `offer.cancelled` | That store, and every charity (the pin changes or disappears) |
| `pickup.completed` | That store, and the charity that collected |
| `route.planned` | The charity whose pickup route it is |

The rules mirror the access rules of the REST services, so a live update can never reveal something the APIs would hide. Delivery checks each open connection once: O(c) for c connections.

Live notifications are best-effort: the service uses a temporary queue, and after a restart clients reload the current state through the REST APIs.

## Try it
With the stack running, open the browser console on any page and run:

```js
const ws = new WebSocket("ws://localhost:8005/ws?token=PASTE_JWT_HERE");
ws.onmessage = (m) => console.log(JSON.parse(m.data));
```
Then create an offer in the donation-service (`http://localhost:8004/docs`) and watch it arrive.

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m pytest
```


## Service discovery (M6)

On start-up the service registers itself in Consul (`app/discovery.py`): its address, a health check on `/health` every 5 seconds and its gateway routes as tags. Traefik routes to it only while that check passes, and it removes itself from Consul when it stops. Without `CONSUL_URL` (tests, running on its own) registration is skipped.
