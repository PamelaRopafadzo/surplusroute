# Road network data

`warsaw_roads.json.gz` is Warsaw's drivable road network from OpenStreetMap (© OpenStreetMap contributors, ODbL), with a travel time in seconds for every road segment.

Create or refresh it with:

```bash
pip install osmnx
python scripts/fetch_road_graph.py
```

If the file is missing, routing-service still works: it estimates travel times from straight-line distance (× 1.3 for winding roads, at 25 km/h city speed) and says so in its responses.
