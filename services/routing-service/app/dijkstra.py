"""Shortest travel times with Dijkstra's algorithm and a binary heap (M2, section 6.6).

O((V + E) log V) per source. Correct because travel times are never negative:
the node with the smallest tentative time taken from the heap cannot be improved later.
"""
import heapq
import math


def dijkstra(adjacency: list[list[tuple[int, float]]], source: int,
             targets: set[int] | None = None) -> tuple[list[float], list[int]]:
    """Times from `source` to every node and the previous node on each shortest path.

    If `targets` is given, stops as soon as all of them are settled (same answers, less work).
    """
    dist = [math.inf] * len(adjacency)
    prev = [-1] * len(adjacency)
    dist[source] = 0.0
    remaining = set(targets) if targets else None
    heap = [(0.0, source)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue                      # an outdated heap entry
        if remaining is not None:
            remaining.discard(u)
            if not remaining:
                break
        for v, w in adjacency[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, v))
    return dist, prev


def path(prev: list[int], source: int, target: int) -> list[int]:
    """Nodes on the shortest path from source to target (empty if unreachable)."""
    if source == target:
        return [source]
    if prev[target] == -1:
        return []
    nodes = [target]
    while nodes[-1] != source:
        nodes.append(prev[nodes[-1]])
    return nodes[::-1]
