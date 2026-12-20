# Testing

| Level | Where | How to run |
|---|---|---|
| Unit tests (each service, SQLite and a fake RabbitMQ) | `services/<service>/tests` | in the service folder: `pip install -r requirements-dev.txt`, then `python -m pytest` |
| Algorithm checks (each fast algorithm against a slow, obviously correct method) | part of the unit tests | as above |
| Integration tests (the running system, through the gateway) | `tests/integration` | `docker compose up -d --build`, `pip install -r tests/integration/requirements.txt`, `python -m pytest tests/integration` |
| Failure tests (stop RabbitMQ, Redis, Consul-registered services) | `tests/integration/test_failures.py` | add `SURPLUSROUTE_FAILURE_TESTS=1` (they stop and restart containers) |
| Latency (time until a change reaches the other user) | `tests/integration/test_latency.py` | part of the integration tests |
| Benchmarks (algorithms on growing inputs) | `benchmarks/` | `python benchmarks/run.py --label my-run` |
| Lint and type checks | whole repository | `ruff check .`; in a service folder `mypy app --ignore-missing-imports` |

GitHub Actions runs everything except the benchmarks on every push, including the
whole system in Docker with the failure tests.

## What the integration tests cover

- The M1 workflow end to end: offer → matching → the charity sees it → claim →
  pickup route on the road network → pickup → stock goes down → route cleared.
- Two charities claiming the same offer: exactly one succeeds, the other gets 409.
- An offer larger than one charity's capacity is split between two charities.
- Access rules: no token, a forged token, wrong roles, another store's data.
- Invalid input: locations outside Warsaw, zero or negative quantities, bad dates, impossible coordinates.
- Service discovery: every service is registered in Consul with a passing health check.
- Failures: RabbitMQ down (events wait in the outbox), matching down (offers shown
  to every charity, matched once it is back), inventory down (pickups wait in
  RabbitMQ), forecast down (the rest keeps working), Redis down (travel times
  without the cache), a stopped service leaves Consul and comes back, and a broken
  event ends up in the dead-letter queue.

Every integration run creates its own store and charities on the north-western
edge of Warsaw and uses a food type no demo charity accepts, so runs can be
repeated without disturbing each other or the demo data.

## Results

Benchmark results are in `benchmarks/results` (see `benchmarks/README.md`).
Latency in CI, through Docker and Traefik: every update reached the other user
within 0.1 seconds (95% within 0.05 s), against the 2-second target.
