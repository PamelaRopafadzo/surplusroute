# scripts
Helper scripts, for example the demo data generator.

- `seed_demo.py`: fills a running stack with demo accounts, six products and four weeks of sales so surplus alerts appear. Run `python scripts/seed_demo.py` with `docker compose up` running.
- `fetch_road_graph.py`: downloads Warsaw's road network from OpenStreetMap for routing-service (run once; needs `pip install osmnx`).
