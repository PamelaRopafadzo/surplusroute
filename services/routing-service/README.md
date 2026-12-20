# routing-service

Travel times through Warsaw's road network and pickup routes for charities (M2, sections 6.6 and 6.7).

## Travel times (Dijkstra, M2 6.6)

- The road network comes from OpenStreetMap (`data/warsaw_roads.json.gz`, created with `scripts/fetch_road_graph.py`).
- Each location is snapped to the nearest road node with a k-d tree, then Dijkstra with a binary heap runs once per location. Each run stops as soon as all requested locations are reached.
- Matrices are cached in Redis for 24 hours. If Redis is down the matrix is simply computed again.
- Without the road network file the service falls back to straight-line distance × 1.3 at 25 km/h and reports `"mode": "straight-line estimate"`.

| Method | Path | What |
|---|---|---|
| POST | `/travel-times` | Minutes between every pair of up to 25 points |
| GET | `/routes/me` | The signed-in charity's current pickup route |
| GET | `/health` | Also says whether road-network or straight-line times are in use |

Run the tests: `pip install -r requirements-dev.txt` then `python -m pytest`. Dijkstra is checked against the M2 worked example and against NetworkX on random graphs.

## Pickup routes (2-opt with time windows, M2 6.7)

routing-service listens to `charity.updated` (where each charity is), `offer.claimed` (a new stop), and `pickup.completed` / `offer.cancelled` (stop done). After each change it plans the charity's route:

1. Travel-time matrix between the charity and its stores (Dijkstra, cached).
2. Deadline for each stop: the end of the food's expiry day, Warsaw time.
3. Nearest neighbour, then 2-opt moves that shorten the route and keep every deadline.
4. For up to 7 stops brute force is also run; it wins when 2-opt gets stuck under a tight deadline (the limitation shown in M2).

The route, with arrival times and the road path, is published as `route.planned` and shown on the charity's map. Tests reproduce both M2 cases: 11.73 km → 11.23 km with loose deadlines, and 2-opt stuck at 11.73 km with a tight deadline where brute force finds 11.23 km.


## Service discovery (M6)

On start-up the service registers itself in Consul (`app/discovery.py`): its address, a health check on `/health` every 5 seconds and its gateway routes as tags. Traefik routes to it only while that check passes, and it removes itself from Consul when it stops. Without `CONSUL_URL` (tests, running on its own) registration is skipped.

## Events that cannot be processed (M5)

If processing an event fails, it is retried once; if it fails again it is moved to the `surplus.dead-letters` queue with the error, instead of being dropped. `python scripts/dead_letters.py` lists them; `--replay` sends them back after a fix.
