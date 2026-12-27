# SurplusRoute

A real-time food surplus intelligence and redistribution platform. SurplusRoute collects stock and sales data from food businesses, shows it on live dashboards and a live map, forecasts which products will become surplus, matches surplus to the most suitable charities and plans pickup routes that arrive before the food expires.

![CI](https://github.com/PamelaRopafadzo/surplusroute/actions/workflows/ci.yml/badge.svg)

## What it does

| Role | Can |
|---|---|
| **Store manager / staff** | record deliveries, sales and waste; see surplus alerts ranked by risk, sales charts with a 3-day forecast and weekly trends; publish surplus as a donation offer |
| **Charity coordinator** | set the charity's location, daily capacity and accepted food; see only the offers matched to the charity, live on a map; claim its share; follow a pickup route on real Warsaw roads |
| **Admin** | see every organisation, the live event feed, and the health of all seven services |

Everything updates live: a new offer reaches the matched charity's map in well under a second.

## Algorithm core

Holt-Winters forecasting · heap-based risk ranking · k-d tree spatial search · min-cost max-flow matching · Dijkstra shortest paths · 2-opt routing with time windows · optimistic locking · event log with snapshots

How each works, its complexity and what it measured: [docs/algorithms.md](docs/algorithms.md).

## Architecture

![Architecture](docs/architecture.png)

Seven FastAPI services, each with its own PostgreSQL database, connected only by RabbitMQ events. Services register themselves in Consul; the Traefik gateway routes to the healthy ones. Details: [docs/architecture.md](docs/architecture.md).

## Stack

Python 3.12 · FastAPI · PostgreSQL 16 · RabbitMQ · Redis · Consul · Traefik · React + Leaflet · OpenStreetMap · Docker Compose · GitHub Actions

## Getting started

Prerequisites: Docker Desktop (running), Git, and Python 3.10 or newer for the helper scripts.

```bash
git clone https://github.com/PamelaRopafadzo/surplusroute.git
cd surplusroute
cp .env.example .env                       # Windows PowerShell: copy .env.example .env
docker compose up -d --build               # first build takes a few minutes
python scripts/seed_demo.py --publish-offers   # demo stores, charities, four weeks of sales, offers
```

Open **http://localhost:3000** and sign in with a demo account (password `Demo-Pass-2026`):

| Account | Role |
|---|---|
| `anna@mkcafe.pl` | manager, MK Café Mokotów |
| `tomasz@piekarniazabkowska.pl` | manager, Piekarnia Ząbkowska (bakery) |
| `kasia@warsawfoodbank.pl` | coordinator, Warsaw Food Bank |
| `piotr@shelterbemowo.pl` | coordinator, Night Shelter Bemowo |

The admin account comes from `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`.

| Address | What |
|---|---|
| http://localhost:3000 | The app, through the Traefik gateway |
| http://localhost:8080 | Traefik dashboard (routes and services) |
| http://localhost:8500 | Consul (registered services and their health) |
| http://localhost:15672 | RabbitMQ management |
| http://localhost:8001 … 8007/docs | Interactive API docs of each service |

The Warsaw road network is included (`services/routing-service/data`). To download a fresh copy: `pip install osmnx` and `python scripts/fetch_road_graph.py`.

Stop everything with `docker compose down` (add `-v` to also delete the data).

## Testing

```bash
pip install -r tests/integration/requirements.txt
python -m pytest tests/integration                                 # against the running system
SURPLUSROUTE_FAILURE_TESTS=1 python -m pytest tests/integration    # also stops and restarts services
python benchmarks/run.py --label my-run                            # algorithm benchmarks
```

Each service's unit tests: `pip install -r requirements-dev.txt`, then `python -m pytest` in its folder. GitHub Actions runs lint, type checks, every service's tests, the front-end build and the whole system in Docker with the integration and failure tests on every push. More: [docs/testing.md](docs/testing.md).

## CI/CD

GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) is the pipeline:

1. **Continuous integration**, on every push and pull request: lint, type checks, every service's tests, the front-end build, then the whole system in Docker with the integration and failure tests.
2. **Continuous delivery**, only when all of that passes on `main`: a Docker image of every service is published to GitHub Container Registry, tagged `latest` and with the commit (for example `b4c286c`).
3. **Releases**: pushing a version tag (`git tag v1.0.0 && git push origin v1.0.0`) publishes images tagged `1.0.0` and creates a GitHub Release with the run instructions.

Run the published images instead of building them:

```bash
docker compose -f docker-compose.yml -f docker-compose.release.yml pull
docker compose -f docker-compose.yml -f docker-compose.release.yml up -d --no-build
```

`SURPLUSROUTE_VERSION=1.0.0` (or a commit) chooses the version; the default is `latest`.

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | services, events, gateway and discovery, reliability, technology choices |
| [docs/algorithms.md](docs/algorithms.md) | the eight algorithms, complexity, correctness, measurements |
| [docs/api.md](docs/api.md) | every endpoint (full OpenAPI files in `docs/api/`) |
| [docs/testing.md](docs/testing.md) | test levels and what they cover |
| `services/<service>/README.md` | what each service does, its endpoints and events |
| [benchmarks/README.md](benchmarks/README.md) | benchmark method and results |

## Repository structure

```
surplusroute/
├── services/
│   ├── _template/             starting point for a new service
│   ├── auth-service/          registration, login, JWT, roles
│   ├── inventory-service/     products and the stock event log
│   ├── forecast-service/      forecasts, risk scores, alerts, sales charts
│   ├── donation-service/      offers, claims, pickups
│   ├── matching-service/      charity profiles and matching
│   ├── routing-service/       travel times and pickup routes
│   └── notification-service/  live WebSocket updates
├── frontend/                  React web app (served by nginx)
├── tests/integration/         integration, failure and latency tests
├── benchmarks/                algorithm benchmarks and results
├── docs/                      architecture, algorithms, API, testing
├── infra/                     database set-up
├── scripts/                   demo data, road network, dead letters, API export
├── docker-compose.yml         the whole system, built from source
├── docker-compose.release.yml the same system from the published images
└── .github/workflows/ci.yml   CI/CD pipeline
```

## Data

Synthetic data only. Road network from public OpenStreetMap data. No real personal or business data is used.

## Limitations

- Runs on one machine with Docker Compose and in GitHub Actions; it is not deployed to a cloud server.
- No load test with many users at once yet.
- Travel times use speed limits, not live traffic.
- Forecasts are tested on generated sales, not real store data.
