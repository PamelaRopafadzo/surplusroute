"""Nearby charities with a 2-dimensional k-d tree (M2, section 6.4).

Latitude and longitude are projected onto a flat grid in kilometres around
Warsaw (equirectangular projection, accurate enough at city scale). The tree
answers "K nearest" and "all within r km" queries in O(log c) on average.
"""
import heapq
import math
from dataclasses import dataclass

WARSAW_CENTRE = (52.2297, 21.0122)
KM_PER_DEG_LAT = 111.32


def project(lat: float, lon: float, origin: tuple[float, float] = WARSAW_CENTRE) -> tuple[float, float]:
    """(lat, lon) -> (x, y) in km on a flat grid centred on Warsaw."""
    x = (lon - origin[1]) * KM_PER_DEG_LAT * math.cos(math.radians(origin[0]))
    y = (lat - origin[0]) * KM_PER_DEG_LAT
    return x, y


@dataclass
class _Node:
    point: tuple[float, float]
    key: str
    axis: int
    left: "_Node | None" = None
    right: "_Node | None" = None


class KDTree:
    def __init__(self, items: list[tuple[str, tuple[float, float]]]):
        """items: (key, (x, y)) pairs. Build O(c log c) by splitting at the median."""
        self.size = len(items)
        self.root = self._build(list(items), depth=0)

    def _build(self, items, depth):
        if not items:
            return None
        axis = depth % 2
        items.sort(key=lambda item: item[1][axis])
        mid = len(items) // 2
        key, point = items[mid]
        return _Node(point, key, axis, self._build(items[:mid], depth + 1), self._build(items[mid + 1:], depth + 1))

    def nearest(self, target: tuple[float, float], k: int,
                radius: float = math.inf) -> list[tuple[float, str]]:
        """The k closest items as (distance km, key), closest first.

        With `radius`, only items within that distance count, and branches
        further away than the radius are never visited.
        """
        best: list[tuple[float, str]] = []          # max-heap of the k best, stored as (-distance, key)

        def bound() -> float:                         # how far away a point may still be useful
            return -best[0][0] if len(best) == k else radius

        def visit(node):
            if node is None:
                return
            d = math.dist(node.point, target)
            if d <= radius:
                if len(best) < k:
                    heapq.heappush(best, (-d, node.key))
                elif d < -best[0][0]:
                    heapq.heapreplace(best, (-d, node.key))
            diff = target[node.axis] - node.point[node.axis]
            near, far = (node.left, node.right) if diff < 0 else (node.right, node.left)
            visit(near)
            if abs(diff) <= bound():                   # the other side may still hold a closer point
                visit(far)

        if k > 0:
            visit(self.root)
        return sorted((-negd, key) for negd, key in best)

    def within(self, target: tuple[float, float], radius: float) -> list[tuple[float, str]]:
        """Every item within `radius` km as (distance km, key), closest first."""
        found = []

        def visit(node):
            if node is None:
                return
            d = math.dist(node.point, target)
            if d <= radius:
                found.append((d, node.key))
            diff = target[node.axis] - node.point[node.axis]
            if diff - radius <= 0:
                visit(node.left)
            if diff + radius >= 0:
                visit(node.right)

        visit(self.root)
        return sorted(found)
