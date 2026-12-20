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

## Results (laptop: Intel Core i5-1135G7, Python 3.10)

| File | What |
|---|---|
| `results/baseline.csv` | everything, before the M5 optimisations |
| `results/after-m5.csv` | everything, after them |
| `results/matching-old-vs-new.csv` | matching only, old and new code run back to back twice |

The laptop was in use during the runs, so timings move by up to about 30%
between runs; code that did not change (the travel-time matrix, for example)
also came out faster in the second full run. For that reason the matching
speed-up is taken from the back-to-back runs:

| Offers x charities | Old code (2 runs) | New code (2 runs) |
|---|---|---|
| 100 x 50 | 0.038-0.044 s | 0.024-0.026 s |
| 250 x 100 | 0.185-0.188 s | 0.103-0.107 s |
| 500 x 200 | 0.76-0.93 s (max 1.07 s) | 0.42-0.47 s (max 0.55 s) |
| 1000 x 400 | 3.3-3.8 s | 1.65-2.97 s |

Both versions find exactly the same plan (same unit-km and food left unplaced).
