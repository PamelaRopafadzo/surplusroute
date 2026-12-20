# Benchmarks

Timings for every algorithm in SurplusRoute on growing, randomly generated
inputs. The random seeds are fixed, so every run uses the same data.

```
pip install -r services/matching-service/requirements-dev.txt \
            -r services/routing-service/requirements-dev.txt \
            -r services/forecast-service/requirements-dev.txt
python benchmarks/run.py --label my-run          # about 3 minutes
python benchmarks/run.py --label check --quick   # smaller sizes, about 30 seconds
```

Results are saved to `results/<label>.csv`, with the machine and Python
version on the first line. Only compare runs from the same machine.

| Script | What it measures |
|---|---|
| `bench_matching.py` | `matching.plan()` end to end (database read, k-d tree, min-cost max-flow) for 100x50 up to 1000x400 offers x charities; k-d tree against a linear scan; min-cost max-flow against the greedy baseline (unit-km and food left unplaced) |
| `bench_routing.py` | loading the Warsaw road network, Dijkstra over all 19,848 nodes, travel-time matrices for 3-25 points, 2-opt against brute force (time and % longer than optimal), the route planner up to 25 stops |
| `bench_forecast.py` | automatic Holt-Winters fitting (grid search) for 28, 90 and 365 days of sales |

Random offers and charities are spread over most of Warsaw (lat 52.10-52.36,
lon 20.85-21.20). Offers total about 2.6 times the charities' daily capacity,
so the matching tests are a busy day, not an easy one.

`results/baseline.csv` was measured before the M5 optimisations, on a laptop
with an Intel Core i5-1135G7 and Python 3.10.
