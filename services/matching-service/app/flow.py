"""Sharing surplus among charities with min-cost max-flow (M2, section 6.5).

Network: source -> each offer (capacity = units offered), offer -> each
compatible nearby charity (cost = distance in km), charity -> sink
(capacity = free capacity). Successive shortest paths with Dijkstra and node
potentials sends flow along the cheapest residual path until no more fits,
so as much food as possible is placed at the lowest total unit-kilometres.
"""
import heapq
import math


class MinCostFlow:
    """Successive shortest paths with Dijkstra on reduced costs.

    Since M5: edges are kept in flat lists (index e, reverse edge e ^ 1)
    instead of small objects, and each Dijkstra stops as soon as the sink is
    settled. Nodes not settled by then get the sink's distance added to their
    potential, which keeps every reduced cost non-negative, so the next
    Dijkstra is still correct. Same answers as before, much less work per path.
    """

    def __init__(self, n: int):
        self.n = n
        self.adj: list[list[int]] = [[] for _ in range(n)]
        self.to: list[int] = []
        self.cap: list[int] = []
        self.cost: list[float] = []

    def add_edge(self, u: int, v: int, cap: int, cost: float) -> int:
        """Adds u -> v and its reverse; returns the forward edge's index."""
        e = len(self.to)
        self.to += [v, u]
        self.cap += [cap, 0]
        self.cost += [cost, -cost]
        self.adj[u].append(e)
        self.adj[v].append(e + 1)
        return e

    def solve(self, source: int, sink: int) -> tuple[int, float]:
        """Returns (total flow, total cost). Costs must be non-negative."""
        n, adj, to, cap, cost = self.n, self.adj, self.to, self.cap, self.cost
        potential = [0.0] * n
        flow, total = 0, 0.0
        while True:
            dist = [math.inf] * n
            dist[source] = 0.0
            done = [False] * n
            parent = [-1] * n                               # edge used to reach each node
            heap = [(0.0, source)]
            while heap:                                     # Dijkstra on reduced costs (all >= 0)
                d, u = heapq.heappop(heap)
                if done[u]:
                    continue
                done[u] = True
                if u == sink:
                    break                                   # early stop
                pu = potential[u]
                for e in adj[u]:
                    if cap[e] > 0:
                        v = to[e]
                        nd = d + cost[e] + pu - potential[v]
                        if nd < dist[v] - 1e-12:
                            dist[v] = nd
                            parent[v] = e
                            heapq.heappush(heap, (nd, v))
            if not done[sink]:
                return flow, total
            ds = dist[sink]
            for v in range(n):
                potential[v] += dist[v] if done[v] else ds
            path: list[int] = []
            v = sink
            while v != source:                              # walk back along the shortest path
                e = parent[v]
                path.append(e)
                v = to[e ^ 1]
            push = min(cap[e] for e in path)                # bottleneck capacity along the path
            for e in path:
                cap[e] -= push
                cap[e ^ 1] += push
                total += push * cost[e]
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
        sent = offers[pair[0]] - net.cap[edge]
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
