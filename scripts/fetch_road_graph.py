"""Download Warsaw's drivable road network from OpenStreetMap for routing-service.

Run once (needs internet; takes a few minutes):
    pip install osmnx
    python scripts/fetch_road_graph.py

Writes services/routing-service/data/warsaw_roads.json.gz:
    {"source": ..., "nodes": [[lat, lon], ...], "edges": [[from, to, seconds], ...]}
Node numbers are positions in the "nodes" list. Travel times come from OSMnx,
which uses each road's speed limit (or a typical speed for its road type).
Only the largest strongly connected part of the network is kept, so every
node can reach every other node.
"""
import gzip
import json
import sys
from datetime import date
from pathlib import Path

try:
    import networkx as nx
    import osmnx as ox
except ImportError:
    sys.exit("This script needs OSMnx: run  pip install osmnx  and try again.")

PLACE = "Warszawa, Polska"
OUT = Path(__file__).resolve().parents[1] / "services" / "routing-service" / "data" / "warsaw_roads.json.gz"


def add_travel_times(graph):
    """OSMnx 2.x keeps these in ox.routing; 1.x had them at the top level."""
    module = ox.routing if hasattr(getattr(ox, "routing", None), "add_edge_speeds") else ox
    graph = module.add_edge_speeds(graph)
    return module.add_edge_travel_times(graph)


def main():
    print(f"Downloading the drivable road network of {PLACE} from OpenStreetMap...")
    graph = add_travel_times(ox.graph_from_place(PLACE, network_type="drive"))
    print(f"  {graph.number_of_nodes():,} nodes, {graph.number_of_edges():,} road segments")

    largest = max(nx.strongly_connected_components(graph), key=len)
    graph = graph.subgraph(largest).copy()
    print(f"  kept the largest strongly connected part: {graph.number_of_nodes():,} nodes")

    index, nodes = {}, []
    for osm_id, attrs in graph.nodes(data=True):
        index[osm_id] = len(nodes)
        nodes.append([round(attrs["y"], 6), round(attrs["x"], 6)])
    fastest = {}
    for u, v, attrs in graph.edges(data=True):          # parallel roads: keep the fastest
        seconds = float(attrs["travel_time"])
        key = (index[u], index[v])
        if key not in fastest or seconds < fastest[key]:
            fastest[key] = seconds
    edges = [[u, v, round(s, 1)] for (u, v), s in fastest.items()]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {"source": f"OpenStreetMap contributors via OSMnx, {PLACE}, downloaded {date.today().isoformat()}",
               "nodes": nodes, "edges": edges}
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))
    print(f"Saved {len(nodes):,} nodes and {len(edges):,} edges to {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
