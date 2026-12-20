# Architecture

![SurplusRoute architecture](architecture.png)

SurplusRoute is seven Python (FastAPI) services behind a Traefik gateway. Each
service owns its own PostgreSQL database and talks to the others only through
events on RabbitMQ: no service reads another service's tables, and no service
calls another service over HTTP. The React app talks only to the gateway.

## Services

| Service | Owns | Publishes | Listens to |
|---|---|---|---|
| auth-service | users, organisations | – | – |
| inventory-service | products, stock event log, snapshots | `stock.updated` | `pickup.completed` |
| forecast-service | daily sales, risk records | `surplus.detected`, `surplus.cleared`, `risk.updated` | `stock.updated` |
| donation-service | offers, matches, planned shares | `offer.created`, `offer.claimed`, `offer.reduced`, `offer.cancelled`, `pickup.completed` | `offer.matched` |
| matching-service | charity profiles, open offers, claimed units | `offer.matched`, `charity.updated` | `offer.created`, `offer.reduced`, `offer.claimed`, `offer.cancelled` |
| routing-service | charity locations, pickups, routes | `route.planned` | `charity.updated`, `offer.claimed`, `offer.cancelled`, `pickup.completed` |
| notification-service | open WebSocket connections | – | the events users should see live |

Every service checks the user's JWT itself (HS256, claims `sub`, `role`, `org`)
and only returns data of the user's own organisation.

## The main workflow as events

1. A store records deliveries and sales → inventory publishes `stock.updated`.
2. forecast-service updates the product's daily sales, forecasts demand
   (Holt-Winters) and scores the surplus risk. Above 30% it publishes `surplus.detected`.
3. The manager publishes an offer → donation publishes `offer.created`.
4. matching-service plans all open offers together (k-d tree + min-cost max-flow)
   and publishes `offer.matched` with the chosen charities and units each.
5. notification-service forwards it to those charities' browsers; the offer appears on their map.
6. A charity claims its share (optimistic locking) → `offer.claimed` (and
   `offer.reduced` if part of the offer is left for others).
7. routing-service plans the charity's pickup route on the road network
   (Dijkstra + 2-opt) → `route.planned`.
8. Pickup confirmed → `pickup.completed`: inventory takes the units out of stock,
   forecast recalculates and clears the alert (`surplus.cleared`).

## Gateway and service discovery

- **Traefik** is the only entry point (`localhost:3000`). `/api/<path>` goes to the
  service that owns `<path>` with `/api` removed; `/ws` goes to notification-service;
  `/api/health/<service>` goes to that service's `/health`; everything else is the React app.
- **Consul** is the service registry. On start-up each service registers itself
  (`app/discovery.py`): its address on the Docker network, a health check that
  Consul calls every 5 seconds, and its gateway routes as tags. Traefik reads the
  Consul catalog and routes only to instances whose check passes. A stopped
  service therefore disappears from the gateway by itself; a second instance of a
  service would be added to the gateway without any configuration change.
- When a service's routes disappear, its requests fall through to the front end's
  nginx, which answers **503** for known service paths (the app then shows
  "temporarily unavailable") and **404** for paths that do not exist.

## Reliability

- **Outbox** (inventory and donation): an event is saved in the same database
  transaction as the change and sent by a relay thread. If RabbitMQ is down the
  user's action still succeeds; the event is sent when RabbitMQ is back.
- **Durable queues with manual acknowledgement**: a consumer acknowledges an event
  only after processing it, so events wait in RabbitMQ while a service is down.
- **Idempotency**: every consumer records the event ids it processed and ignores duplicates.
- **Dead-letter queue**: an event that fails is retried once; if it fails again it
  is moved to `surplus.dead-letters` with the error (`scripts/dead_letters.py` lists
  or replays them).
- **Fallbacks**: if matching is down, unmatched offers are shown to every charity;
  if Redis is down, travel times are calculated without the cache; if the road
  network file is missing, routing uses straight-line estimates.

## Technology choices

| Technology | Why |
|---|---|
| Python 3.12 + FastAPI | Typed request validation (Pydantic), automatic OpenAPI docs, async WebSockets; one language for all services and algorithms |
| PostgreSQL, one database per service | Services stay independent: each can change its tables without breaking the others |
| RabbitMQ (topic exchange) | Durable queues and acknowledgements, so events survive a service being down; routing keys let each service subscribe to exactly what it needs |
| Traefik | Gateway with a Consul provider: routes appear and disappear with the services' health |
| Consul | Service registry with health checks; required concept in the microservices course |
| Redis | Cache for travel-time matrices, the most expensive calculation (24 h expiry) |
| OpenStreetMap (OSMnx) | Free, real road network of Warsaw (19,848 nodes, 44,788 road segments) |
| React + Leaflet | Live map for charities; plain SVG charts for the store dashboard |
| Docker Compose | The whole system (13 containers) starts with one command |
| GitHub Actions | Lint, type checks, unit tests, front-end build, and the whole system in Docker with the integration, failure and latency tests on every push |
