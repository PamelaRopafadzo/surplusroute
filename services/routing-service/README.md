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
| GET | `/health` | Also says whether road-network or straight-line times are in use |

Run the tests: `pip install -r requirements-dev.txt` then `python -m pytest`. Dijkstra is checked against the M2 worked example and against NetworkX on random graphs.
