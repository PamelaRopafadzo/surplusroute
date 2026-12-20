# Algorithms and complexity

Eight algorithms do the work in SurplusRoute. For each: what it is for, how it
works, its cost, why it is correct, how it is tested, and what it measured on a
laptop (Intel Core i5-1135G7, Python 3.10; `benchmarks/results/after-m5.csv`).

Notation: *n* days of sales, *p* products, *c* charities, *o* open offers,
*V*/*E* road nodes/segments, *s* stops on a route.

| # | Algorithm | Service | Cost |
|---|---|---|---|
| 1 | Holt-Winters forecast with grid search | forecast | O(g · n), g = 324 |
| 2 | Top-k risk ranking with a heap | forecast | O(p log k) |
| 3 | k-d tree (k nearest within a radius) | matching, routing | build O(c log² c); query about O(log c + k) |
| 4 | Min-cost max-flow (successive shortest paths) | matching | O(A · E log V), A = augmentations |
| 5 | Dijkstra with a binary heap | routing | O((V + E) log V) per source |
| 6 | Nearest neighbour + 2-opt with deadlines | routing | O(s²) + O(s³) per 2-opt pass |
| 7 | Optimistic locking | donation | O(1) per claim |
| 8 | Event log with snapshots | inventory | O(min(m, 100)) per stock reading |

---

## 1. Holt-Winters forecast with grid search
`services/forecast-service/app/forecasting.py`

Triple exponential smoothing with a weekly season (m = 7): a level, a trend and
seven seasonal factors, each updated once per day with weights α, β, γ. With at
least three weeks of history, the last week is held out and every combination of
α ∈ {0.1…0.9}, β ∈ {0.05, 0.1, 0.2, 0.3}, γ ∈ {0.1…0.9} (g = 9 · 4 · 9 = 324) is
fitted on the rest and scored by mean absolute error. Holt-Winters is used only
if it beats the seasonal-naive baseline ("same day last week"); with less than
two weeks a moving average is used.

- **Cost:** one fit reads each day once, O(n). The grid search is O(g · n).
- **Why it is correct:** the held-out week is never seen by the fit, so the
  chosen weights are judged on unseen data; the baseline check guarantees the
  forecast is never worse (on that week) than the simplest sensible method.
- **Tests:** the M2 worked example; constant sales give a constant forecast; a weekly pattern is followed better than by an average; forecasts are never negative; grid search beats seasonal-naive on seasonal data; short histories fall back.
- **Measured:** 3 ms for 28 days, 8 ms for 90 days, 32 ms for 365 days; beat the baseline in all three benchmark cases.

## 2. Top-k risk ranking with a heap
`services/forecast-service/app/risk.py`

Risk score = expected surplus ÷ stock, where expected surplus = stock − demand
forecast until expiry. The dashboard shows the k riskiest products: a min-heap
holds the best k seen so far; each new product replaces the smallest if it is larger.

- **Cost:** O(p log k) time, O(k) memory, against O(p log p) for sorting everything.
- **Why it is correct:** after each step the heap holds the k largest scores seen
  so far (the smallest of them is at the top and is replaced only by a larger one).
- **Tests:** against `sorted()` on random scores, ties broken by product id.

## 3. k-d tree
`services/matching-service/app/kdtree.py` (also used by routing to snap a point to the nearest road node)

Points are projected to kilometres on a flat grid around Warsaw (equirectangular,
111.32 km per degree of latitude). The tree splits at the median, alternating x and y.
Since M5, matching keeps **one tree per food type** and asks for the
**5 nearest charities within 15 km** in one search: a branch is skipped when the
splitting line is further away than the 5th-nearest found so far, or than the radius.

- **Cost:** build O(c log² c) (a sort at each level); a nearest search visits
  about O(log c + k) nodes on evenly spread data, O(√c + k) in the worst case for 2-D.
- **Why it is correct:** a skipped branch lies entirely on the other side of a line
  that is further than the current k-th distance, so it cannot hold a closer point.
- **Tests:** the M2 worked example; 200 random cases against a linear scan, with and without a radius.
- **Measured:** 500 searches over 10,000 points: 14 ms, 176× faster than a linear scan (12× at 1,000 points).

## 4. Min-cost max-flow
`services/matching-service/app/flow.py`

Network: source → each offer (capacity = units offered) → each of its 5 nearest
compatible charities (cost = distance in km) → sink (capacity = the charity's free
capacity today). Successive shortest paths: repeatedly find the cheapest path from
source to sink with Dijkstra on reduced costs c(u,v) + p(u) − p(v), push the
bottleneck capacity along it, and update the potentials p. The result places as
much food as possible at the lowest total unit-kilometres.

Since M5 each Dijkstra **stops as soon as it settles the sink**. Nodes it has not
settled get the sink's distance added to their potential instead of their own.

- **Cost:** O(A · E log V) with A augmenting paths (in practice about 0.7 per
  offer) and E ≤ 5·o + o + c edges, because each offer has at most 5 candidate charities.
- **Why it is correct:** Dijkstra needs non-negative reduced costs. For a settled
  node d(u) ≤ d(t); unsettled nodes get exactly d(t). For any residual edge (u, v)
  either both endpoints got their true distance (the usual argument: d(v) ≤ d(u) + c'),
  or v is unsettled, so d(v) was at least d(t) and adding d(t) can only lower the
  reduced cost to ≥ 0, or u is unsettled and v settled, where d(v) ≤ d(t) and the
  reduced cost grows. Edges on the augmenting path have reduced cost 0, so their
  reverse edges also stay ≥ 0. Each augmentation is a shortest path, so the final
  flow is a minimum-cost maximum flow.
- **Tests:** the M2 worked example (10 unit-km against 18 for greedy); brute force
  on small cases; the M5 solver against the M4 solver on 150 random networks (same flow and cost).
- **Measured:** the whole matching step for 500 offers × 200 charities: 0.42–0.47 s
  (M4: 0.76–0.93 s); 49% fewer unit-kilometres than greedy, with slightly more food placed.

## 5. Dijkstra with a binary heap
`services/routing-service/app/dijkstra.py`

Shortest travel times on the Warsaw road network (travel time = length ÷ speed
limit). A route with s stops needs an s × s travel-time matrix: one Dijkstra per
stop, which **stops as soon as all the other stops are settled**.

- **Cost:** O((V + E) log V) per source, O(s · (V + E) log V) for a matrix.
  Matrices are cached in Redis for 24 hours.
- **Why it is correct:** travel times are never negative, so the closest unsettled
  node cannot be reached more cheaply later; stopping early leaves the settled
  targets' distances final.
- **Tests:** against NetworkX on random graphs; early stop gives the same distances.
- **Measured:** all 19,848 nodes from one point: 22 ms; matrices for 3 / 10 / 25 points: 0.05 / 0.22 / 0.57 s.

## 6. Nearest neighbour + 2-opt with deadlines
`services/routing-service/app/tsp.py`

The pickup order: start from the nearest-neighbour tour, then keep reversing a
section of the route while that makes it shorter **and** every pickup still
arrives before its food expires (23:59 Warsaw time on the expiry day). For up to
7 stops the planner also tries every order (brute force) and keeps the better result.

- **Cost:** nearest neighbour O(s²); each 2-opt pass tries O(s²) reversals and checks
  each in O(s), so O(s³) per pass; brute force (s − 1)!.
- **Why it is correct:** every accepted change keeps all deadlines and strictly
  shortens the route, so 2-opt ends at a feasible local optimum; for ≤ 7 stops
  the brute force makes the result exact.
- **Tests:** both M2 examples, including the one where 2-opt gets stuck under a tight deadline.
- **Measured:** 2-opt is on average 0–2.6% longer than the optimum (worst 7.3%) for 4–8 stops;
  25 stops in 5 ms; brute force for 7 stops 31 ms.

## 7. Optimistic locking
`services/donation-service/app/main.py`

Each offer has a version number. A claim is one atomic
`UPDATE offers SET status = 'CLAIMED', version = version + 1 WHERE id = ? AND version = ? AND status = 'AVAILABLE'`.
If two charities claim at the same moment, the database lets exactly one update
change the row; the other changes 0 rows and gets 409 Conflict. Since M5 a partial
claim (the charity's planned share) reduces the offer with the same version check
and creates a new offer for the claimed part.

- **Cost:** O(1) per claim; no lock is held while people decide.
- **Tests:** two claims with the same version: exactly one succeeds (unit and integration tests).

## 8. Event log with snapshots
`services/inventory-service/app/stock.py`

Stock is never overwritten: every delivery, sale, waste or donation is an event.
The current stock is the last snapshot plus the events after it; a new snapshot
is saved every 100 events.

- **Cost:** reading the stock replays at most 100 events, O(min(m, 100)) for m events.
- **Why it is correct:** a snapshot stores the stock and the id of the last event it
  includes, so adding the later events gives exactly the same result as replaying all of them.
- **Tests:** the M2 worked example; replaying from a snapshot gives the same stock as replaying every event; the stock stays correct across a new snapshot.
