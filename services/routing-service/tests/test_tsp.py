"""Pickup routes (M2, 6.7): the M2 worked example with and without a tight deadline, and brute-force checks."""
import itertools
import math
import random

from app.tsp import brute_force, length, nearest_neighbour, plan_route, two_opt

# M2 worked example: depot and five stores in km; 0.5 km per minute
PTS = {"Depot": (0, 0), "S1": (2, 0), "S2": (2, 3), "S3": (0, 3), "S4": (1, 1.2), "S5": (3, 1.5)}
NAMES = list(PTS)
MINUTES = [[math.dist(PTS[a], PTS[b]) / 0.5 for b in NAMES] for a in NAMES]


def km(order):
    return round(length(order, MINUTES) * 0.5, 2)


def test_m2_loose_deadlines_two_opt_reaches_the_optimum():
    nn = nearest_neighbour(MINUTES, 6)
    assert km(nn) == 11.73
    improved = two_opt(nn, MINUTES, {})
    assert km(improved) == 11.23 == km(brute_force(MINUTES, {}, 6))


def test_m2_tight_deadline_two_opt_gets_stuck_but_the_plan_uses_brute_force():
    deadlines = {s: 60 for s in range(1, 6)} | {1: 8}          # S1 within 8 minutes
    stuck = two_opt(nearest_neighbour(MINUTES, 6), MINUTES, deadlines)
    assert km(stuck) == 11.73                                     # the limitation shown in M2
    route = plan_route(MINUTES, deadlines)
    assert km(route.order) == 11.23 and route.feasible and route.order[1] == 1
    assert route.method.startswith("brute force")


def test_every_route_starts_and_ends_at_the_charity_and_visits_each_stop_once():
    rng = random.Random(4)
    for _ in range(30):
        n = rng.randint(2, 9)
        pts = [(rng.uniform(0, 10), rng.uniform(0, 10)) for _ in range(n)]
        minutes = [[math.dist(a, b) * 2 for b in pts] for a in pts]
        route = plan_route(minutes, {})
        assert route.order[0] == route.order[-1] == 0
        assert sorted(route.order[1:-1]) == list(range(1, n))


def test_small_routes_are_optimal():
    rng = random.Random(8)
    for _ in range(20):
        n = rng.randint(2, 7)
        pts = [(rng.uniform(0, 10), rng.uniform(0, 10)) for _ in range(n)]
        minutes = [[math.dist(a, b) * 2 for b in pts] for a in pts]
        best = min(([0, *p, 0] for p in itertools.permutations(range(1, n))), key=lambda o: length(o, minutes))
        assert math.isclose(plan_route(minutes, {}).minutes, round(length(best, minutes), 2), abs_tol=0.01)


def test_impossible_deadline_is_reported_not_hidden():
    route = plan_route(MINUTES, {1: 1})                           # S1 is 4 minutes away
    assert route.feasible is False


def test_arrival_times_add_up():
    route = plan_route(MINUTES, {})
    assert route.arrivals[0] == 0 and math.isclose(route.arrivals[-1], route.minutes, abs_tol=0.01)
