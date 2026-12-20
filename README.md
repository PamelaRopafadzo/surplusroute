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
Prerequisites: Docker Desktop (running), Git, and Python 3.10 or newer for the helper scripts.

```bash
git clone https://github.com/PamelaRopafadzo/surplusroute.git
cd surplusroute
cp .env.example .env                 # on Windows PowerShell: copy .env.example .env
docker compose up -d --build         # first build takes a few minutes
python scripts/seed_demo.py          # demo accounts, charities and four weeks of sales
```

Then open **http://localhost:3000**. Demo accounts use the password `Demo-Pass-2026` (see `scripts/seed_demo.py`); the admin account comes from `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`.

Real travel times need Warsaw's road network, downloaded once from OpenStreetMap:

```bash
pip install osmnx
python scripts/fetch_road_graph.py   # then: docker compose up -d --build routing-service
```

Without it, routing-service estimates travel times from straight-line distance.

| Address | What |
|---|---|
| http://localhost:3000 | The app, through the Traefik gateway |
| http://localhost:8080 | Traefik dashboard (routes and services) |
| http://localhost:8001 … 8007/docs | API docs of each service (auth, inventory, forecast, donation, notification, matching, routing) |
| http://localhost:15672 | RabbitMQ management |

Run a service's tests inside its folder: `pip install -r requirements-dev.txt` then `python -m pytest`. GitHub Actions runs all of them on every push.

Stop everything with `docker compose down` (add `-v` to also delete the database data).
