"""The Warsaw road network, or a straight-line estimate when the network file is missing."""
import gzip
import json
import logging
import math
from pathlib import Path

from app.dijkstra import dijkstra, path
from app.kdtree import KDTree, project

log = logging.getLogger(__name__)
CITY_SPEED_KMH = 25.0
DETOUR = 1.3          # roads are about 30% longer than the straight line in a city


class RoadNetwork:
    mode = "road network"

    def __init__(self, nodes: list[list[float]], edges: list[list[float]], source: str = ""):
        self.nodes = [(lat, lon) for lat, lon in nodes]
        self.adjacency: list[list[tuple[int, float]]] = [[] for _ in self.nodes]
        for u, v, seconds in edges:
            self.adjacency[int(u)].append((int(v), seconds / 60.0))      # minutes
        self.tree = KDTree([(i, project(lat, lon)) for i, (lat, lon) in enumerate(self.nodes)])
        self.source = source

    @classmethod
    def load(cls, file: Path) -> "RoadNetwork":
        with gzip.open(file, "rt", encoding="utf-8") as f:
            data = json.load(f)
        return cls(data["nodes"], data["edges"], data.get("source", ""))

    def snap(self, lat: float, lon: float) -> int:
        """Nearest road node to a location (k-d tree, M2 6.4)."""
        return int(self.tree.nearest(project(lat, lon), 1)[0][1])

    def matrix(self, points: list[tuple[float, float]]) -> tuple[list[list[float]], list[list[list[list[float]]]]]:
        """Travel minutes between every pair of points, and the road path for each pair.

        Dijkstra runs once per point (M2: s runs for a route with s stops).
        """
        snapped = [self.snap(lat, lon) for lat, lon in points]
        targets = set(snapped)
        minutes, paths = [], []
        for i, source in enumerate(snapped):
            dist, prev = dijkstra(self.adjacency, source, targets)
            minutes.append([round(dist[t], 2) for t in snapped])
            paths.append([[list(self.nodes[n]) for n in path(prev, source, t)] for t in snapped])
        return minutes, paths


class StraightLine:
    """Fallback without the road network file: straight-line distance x 1.3 at 25 km/h."""
    mode = "straight-line estimate"
    source = "no road network file; estimate from straight-line distance"

    def matrix(self, points):
        projected = [project(lat, lon) for lat, lon in points]
        minutes = [[round(math.dist(a, b) * DETOUR / CITY_SPEED_KMH * 60, 2) for b in projected] for a in projected]
        paths = [[[list(points[i]), list(points[j])] for j in range(len(points))] for i in range(len(points))]
        return minutes, paths


def load_network(file: Path):
    if file.exists():
        network = RoadNetwork.load(file)
        log.info("Road network loaded: %d nodes", len(network.nodes))
        return network
    log.warning("No road network at %s; using straight-line estimates", file)
    return StraightLine()
