"""Pickup route before expiry: nearest neighbour + 2-opt with time windows (M2, section 6.7).

Stop 0 is the charity (start and end). Every other stop has a deadline in
minutes from now. A 2-opt move (reversing part of the route) is accepted only
if it makes the route shorter and every stop is still reached in time.
2-opt is a heuristic and can get stuck under tight deadlines (shown in M2), so
for small routes the exact answer from brute force is also computed and the
better feasible route is used.
"""
import itertools
import math
from dataclasses import dataclass

BRUTE_FORCE_MAX_STOPS = 7          # 7! = 5,040 orders: still instant


@dataclass
class Route:
    order: list[int]               # e.g. [0, 2, 1, 0]
    minutes: float                 # total driving time
    arrivals: list[float]          # arrival time at each position of `order`
    feasible: bool                 # every deadline met
    method: str


def arrivals(order, minutes):
    t, times = 0.0, [0.0]
    for a, b in zip(order, order[1:]):
        t += minutes[a][b]
        times.append(t)
    return times


def length(order, minutes):
    return sum(minutes[a][b] for a, b in zip(order, order[1:]))


def feasible(order, minutes, deadlines):
    return all(t <= deadlines.get(stop, math.inf) + 1e-9 for stop, t in zip(order, arrivals(order, minutes)))


def nearest_neighbour(minutes, n):
    order, current, todo = [0], 0, set(range(1, n))
    while todo:
        current = min(sorted(todo), key=lambda s: minutes[current][s])
        order.append(current)
        todo.remove(current)
    return order + [0]


def two_opt(order, minutes, deadlines):
    """Reverse sections while that shortens the route and keeps every deadline. O(s^3) per pass."""
    improved = True
    while improved:
        improved = False
        for i in range(1, len(order) - 2):
            for j in range(i + 1, len(order) - 1):
                candidate = order[:i] + order[i:j + 1][::-1] + order[j + 1:]
                if length(candidate, minutes) < length(order, minutes) - 1e-9 and \
                        feasible(candidate, minutes, deadlines):
                    order, improved = candidate, True
    return order


def brute_force(minutes, deadlines, n):
    """Shortest feasible order over all permutations; None if no order meets every deadline."""
    best = None
    for perm in itertools.permutations(range(1, n)):
        order = [0, *perm, 0]
        if feasible(order, minutes, deadlines) and (best is None or length(order, minutes) < length(best, minutes)):
            best = order
    return best


def plan_route(minutes: list[list[float]], deadlines: dict[int, float]) -> Route:
    n = len(minutes)
    order = two_opt(nearest_neighbour(minutes, n), minutes, deadlines)
    method = "nearest neighbour + 2-opt"
    if n - 1 <= BRUTE_FORCE_MAX_STOPS:
        exact = brute_force(minutes, deadlines, n)
        heuristic_ok = feasible(order, minutes, deadlines)
        if exact is not None and (not heuristic_ok or length(exact, minutes) < length(order, minutes) - 1e-9):
            order, method = exact, "brute force (better than 2-opt here)"
    return Route(order, round(length(order, minutes), 2), [round(t, 2) for t in arrivals(order, minutes)],
                 feasible(order, minutes, deadlines), method)
