"""Dijkstra (M2, 6.6): the M2 worked example and comparison with NetworkX."""
import math
import random

import networkx as nx

from app.dijkstra import dijkstra, path


def _adjacency(n, edges):
    adjacency = [[] for _ in range(n)]
    for u, v, w in edges:
        adjacency[u].append((v, w))
    return adjacency


def test_m2_worked_example():
    names = ["Store", "A", "B", "C", "Charity"]
    i = {name: k for k, name in enumerate(names)}
    roads = [("Store", "A", 4), ("Store", "B", 1), ("B", "A", 2), ("B", "C", 5), ("A", "C", 1), ("C", "Charity", 3)]
    dist, prev = dijkstra(_adjacency(5, [(i[u], i[v], w) for u, v, w in roads]), i["Store"])
    assert dist[i["Charity"]] == 7
    assert [names[n] for n in path(prev, i["Store"], i["Charity"])] == ["Store", "B", "A", "C", "Charity"]


def test_matches_networkx_on_random_graphs():
    rng = random.Random(5)
    for _ in range(50):
        n = rng.randint(2, 40)
        edges = [(rng.randrange(n), rng.randrange(n), rng.uniform(0.1, 10)) for _ in range(rng.randint(n, 4 * n))]
        reference = nx.DiGraph()
        reference.add_nodes_from(range(n))
        for u, v, w in edges:
            if u != v and (not reference.has_edge(u, v) or reference[u][v]["weight"] > w):
                reference.add_edge(u, v, weight=w)
        source = rng.randrange(n)
        expected = nx.single_source_dijkstra_path_length(reference, source)
        dist, prev = dijkstra(_adjacency(n, [e for e in edges if e[0] != e[1]]), source)
        for node in range(n):
            if node in expected:
                assert math.isclose(dist[node], expected[node])
                route = path(prev, source, node)
                assert route[0] == source and route[-1] == node
            else:
                assert dist[node] == math.inf and path(prev, source, node) == []


def test_stopping_early_at_targets_gives_the_same_times():
    rng = random.Random(9)
    n = 60
    edges = [(rng.randrange(n), rng.randrange(n), rng.uniform(1, 5)) for _ in range(300)]
    adjacency = _adjacency(n, edges)
    full, _ = dijkstra(adjacency, 0)
    targets = {5, 17, 42}
    early, _ = dijkstra(adjacency, 0, targets)
    assert all(early[t] == full[t] for t in targets)
