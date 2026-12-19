# SurplusRoute

A real-time food surplus intelligence and redistribution platform. SurplusRoute collects stock and sales data from food businesses, shows it on live dashboards and a live map, forecasts which products will become surplus, matches surplus to the most suitable charities and plans pickup routes that arrive before the food expires.

## Algorithm core
Holt-Winters forecasting · heap-based risk ranking · k-d tree spatial search · min-cost max-flow matching · Dijkstra shortest paths · 2-opt routing with time windows · optimistic locking

## Planned stack
Python 3.12 · FastAPI · PostgreSQL · Redis · RabbitMQ · Consul · Traefik · React + Leaflet · Docker Compose · GitHub Actions · AWS

## Data
Synthetic data only. Road network from public OpenStreetMap data. No real personal or business data is used.

## Repository structure
```
surplusroute/
├── services/
│   ├── _template/             starting point for every new service
│   ├── auth-service/          login, JWT, roles
│   ├── inventory-service/     products and stock event log
│   ├── forecast-service/      forecasts, risk scores, alerts
│   ├── donation-service/      donation offers and claims
│   ├── matching-service/      charity search and matching
│   ├── routing-service/       travel times and pickup routes
│   └── notification-service/  live WebSocket updates
├── frontend/                  React web app
├── infra/                     gateway, discovery and deployment config
└── scripts/                   helper scripts (demo data)
```

## Getting started
Prerequisites: Python 3.12, Docker Desktop and Git.

```bash
git clone https://github.com/PamelaRopafadzo/surplusroute.git
cd surplusroute
```

Create your local environment file and start the infrastructure:

```bash
cp .env.example .env        # on Windows PowerShell: copy .env.example .env
docker compose up -d
docker compose ps           # all three containers should show "healthy"
```

| Component | Purpose | Address |
|---|---|---|
| PostgreSQL 16 | One database per service | localhost:5432 |
| RabbitMQ 3.13 | Event bus between services | localhost:5672 (management UI: http://localhost:15672) |
| Redis 7 | Cache | localhost:6379 |

Stop everything with `docker compose down` (add `-v` to also delete the database data).

Further setup steps are added as each service is built.
