"""Min-cost max-flow (M2, 6.5): the worked example, capacities and a brute-force check."""
import itertools
import random

from app.flow import assign, greedy

M2_OFFERS = {"A": 3, "B": 2}
M2_CAPS = {"X": 3, "Y": 2}
M2_DIST = {("A", "X"): 2, ("A", "Y"): 3, ("B", "X"): 1, ("B", "Y"): 6}


def test_m2_worked_example_beats_greedy():
    plan, cost, unplaced = assign(M2_OFFERS, M2_CAPS, M2_DIST)
    assert plan == {("A", "X"): 1, ("A", "Y"): 2, ("B", "X"): 2}
    assert (cost, unplaced) == (10, 0)
    assert greedy(M2_OFFERS, M2_CAPS, M2_DIST)[1] == 18          # 44% more travel


def test_capacities_are_respected_and_flow_is_conserved():
    rng = random.Random(3)
    for _ in range(100):
        offers = {f"o{i}": rng.randint(1, 30) for i in range(rng.randint(1, 6))}
        caps = {f"c{j}": rng.randint(0, 40) for j in range(rng.randint(1, 6))}
        dist = {(o, c): rng.uniform(0.5, 12) for o in offers for c in caps if rng.random() < 0.7}
        plan, _, unplaced = assign(offers, caps, dist)
        for o in offers:
            assert sum(u for (oo, _), u in plan.items() if oo == o) <= offers[o]
        for c in caps:
            assert sum(u for (_, cc), u in plan.items() if cc == c) <= caps[c]
        assert all(pair in dist for pair in plan)                # only compatible, nearby pairs
        assert sum(plan.values()) + unplaced == sum(offers.values())


def _brute_force(offers, caps, dist):
    """Best (most units placed, then lowest cost) over every integer split; tiny inputs only."""
    pairs = list(dist)
    best = None
    for split in itertools.product(*(range(offers[o] + 1) for o, _ in pairs)):
        sent = dict(zip(pairs, split))
        if any(sum(u for (oo, _), u in sent.items() if oo == o) > offers[o] for o in offers):
            continue
        if any(sum(u for (_, cc), u in sent.items() if cc == c) > caps[c] for c in caps):
            continue
        key = (-sum(split), sum(u * dist[p] for p, u in sent.items()))
        best = key if best is None or key < best else best
    return -best[0], best[1]


def test_matches_brute_force_on_small_instances():
    rng = random.Random(11)
    for _ in range(40):
        offers = {f"o{i}": rng.randint(1, 3) for i in range(2)}
        caps = {f"c{j}": rng.randint(1, 4) for j in range(2)}
        dist = {(o, c): rng.randint(1, 9) for o in offers for c in caps}
        plan, cost, unplaced = assign(offers, caps, dist)
        placed, best_cost = _brute_force(offers, caps, dist)
        assert sum(plan.values()) == placed
        assert abs(cost - best_cost) < 1e-9


def test_offer_with_no_compatible_charity_stays_unplaced():
    plan, cost, unplaced = assign({"A": 5}, {"X": 10}, {})
    assert (plan, cost, unplaced) == ({}, 0, 5)


def test_full_charity_receives_nothing():
    plan, _, unplaced = assign({"A": 4}, {"X": 0, "Y": 10}, {("A", "X"): 1, ("A", "Y"): 5})
    assert plan == {("A", "Y"): 4} and unplaced == 0



def test_same_flow_and_cost_as_the_solver_used_until_m5():
    """The faster solver (flat edge lists, early-stopping Dijkstra) against the old one."""
    from app.flow import MinCostFlow
    from tests.reference_flow import MinCostFlow as ReferenceFlow

    rng = random.Random(21)
    for _ in range(150):
        n_off, n_ch = rng.randint(1, 40), rng.randint(1, 20)
        supplies = [rng.randint(1, 60) for _ in range(n_off)]
        capacities = [rng.randint(0, 80) for _ in range(n_ch)]
        edges = [(o, c, round(rng.uniform(0.1, 15), 3))
                 for o in range(n_off) for c in range(n_ch) if rng.random() < 0.25]
        answers = []
        for cls in (MinCostFlow, ReferenceFlow):
            sink = n_off + n_ch + 1
            net = cls(sink + 1)
            for o, units in enumerate(supplies):
                net.add_edge(0, 1 + o, units, 0.0)
            for c, cap in enumerate(capacities):
                net.add_edge(1 + n_off + c, sink, cap, 0.0)
            for o, c, km in edges:
                net.add_edge(1 + o, 1 + n_off + c, supplies[o], km)
            answers.append(net.solve(0, sink))
        (flow_new, cost_new), (flow_old, cost_old) = answers
        assert flow_new == flow_old
        assert abs(cost_new - cost_old) < 1e-6
