"""Sharing surplus among charities with min-cost max-flow (M2, section 6.5).

Network: source -> each offer (capacity = units offered), offer -> each
compatible nearby charity (cost = distance in km), charity -> sink
(capacity = free capacity). Successive shortest paths with Dijkstra and node
potentials sends flow along the cheapest residual path until no more fits,
so as much food as possible is placed at the lowest total unit-kilometres.
"""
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


def assign(offers: dict[str, int], capacities: dict[str, int],
           distances: dict[tuple[str, str], float]) -> tuple[dict[tuple[str, str], int], float, int]:
    """Optimal split of offers among charities.

    offers: offer id -> units; capacities: charity id -> free units;
    distances: (offer, charity) -> km, only for compatible nearby pairs.
    Returns (plan {(offer, charity): units}, total unit-km, units left unplaced).
    """
    offer_ids, charity_ids = list(offers), list(capacities)
    index = {o: 1 + i for i, o in enumerate(offer_ids)}
    index.update({c: 1 + len(offer_ids) + i for i, c in enumerate(charity_ids)})
    source, sink = 0, 1 + len(offer_ids) + len(charity_ids)
    net = MinCostFlow(sink + 1)
    for o in offer_ids:
        net.add_edge(source, index[o], offers[o], 0.0)
    for c in charity_ids:
        net.add_edge(index[c], sink, capacities[c], 0.0)
    pair_edges = {(o, c): net.add_edge(index[o], index[c], offers[o], km)
                  for (o, c), km in distances.items() if o in index and c in index}
    flow, cost = net.solve(source, sink)
    plan = {}
    for pair, edge in pair_edges.items():
        sent = offers[pair[0]] - edge.cap
        if sent > 0:
            plan[pair] = sent
    return plan, round(cost, 6), sum(offers.values()) - flow


def greedy(offers, capacities, distances):
    """Nearest-charity-first baseline from M2, used for comparison in tests."""
    left, plan, cost, unplaced = dict(capacities), {}, 0.0, 0
    for o, units in offers.items():
        for c in sorted((c for (oo, c) in distances if oo == o), key=lambda c: distances[(o, c)]):
            take = min(units, left[c])
            if take:
                plan[(o, c)] = take
                cost += take * distances[(o, c)]
                left[c] -= take
                units -= take
        unplaced += units
    return plan, cost, unplaced
