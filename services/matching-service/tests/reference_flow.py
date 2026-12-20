"""The min-cost max-flow solver used until M5 (one full Dijkstra per augmenting
path), kept as a reference: the faster solver must give the same flow and cost."""
import heapq
import math
from dataclasses import dataclass


@dataclass
class _Edge:
    to: int
    cap: int
    cost: float
    rev: int          # index of the reverse edge in graph[to]


class MinCostFlow:
    def __init__(self, n: int):
        self.graph: list[list[_Edge]] = [[] for _ in range(n)]

    def add_edge(self, u: int, v: int, cap: int, cost: float) -> _Edge:
        forward = _Edge(v, cap, cost, len(self.graph[v]))
        self.graph[u].append(forward)
        self.graph[v].append(_Edge(u, 0, -cost, len(self.graph[u]) - 1))
        return forward

    def solve(self, source: int, sink: int) -> tuple[int, float]:
        """Returns (total flow, total cost). Costs must be non-negative."""
        n = len(self.graph)
        potential = [0.0] * n
        flow, cost = 0, 0.0
        while True:
            dist = [math.inf] * n
            dist[source] = 0.0
            prev: list[tuple[int, int] | None] = [None] * n
            heap = [(0.0, source)]
            while heap:                                   # Dijkstra on reduced costs (all >= 0)
                d, u = heapq.heappop(heap)
                if d > dist[u]:
                    continue
                for i, e in enumerate(self.graph[u]):
                    if e.cap <= 0:
                        continue
                    nd = d + e.cost + potential[u] - potential[e.to]
                    if nd < dist[e.to] - 1e-12:
                        dist[e.to] = nd
                        prev[e.to] = (u, i)
                        heapq.heappush(heap, (nd, e.to))
            if dist[sink] == math.inf:
                return flow, cost
            for v in range(n):
                if dist[v] < math.inf:
                    potential[v] += dist[v]
            push, v = math.inf, sink                      # bottleneck capacity along the path
            while v != source:
                u, i = prev[v]
                push = min(push, self.graph[u][i].cap)
                v = u
            v = sink
            while v != source:
                u, i = prev[v]
                e = self.graph[u][i]
                e.cap -= push
                self.graph[v][e.rev].cap += push
                cost += push * e.cost
                v = u
            flow += push
