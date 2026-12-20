"""Routing benchmarks on the real Warsaw road network: loading, Dijkstra,
travel-time matrices, and the route planner (2-opt) against brute force.

Run from services/routing-service (run.py does this)."""
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "benchmark")
os.environ.setdefault("CONSUME_EVENTS", "false")
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import tsp
from app.dijkstra import dijkstra
from app.graph import RoadNetwork
from common import random_point, report, timed

QUICK = "--quick" in sys.argv
DATA = Path("data/warsaw_roads.json.gz")


def bench_network():
    median, worst, net = timed(lambda: RoadNetwork.load(DATA), 3)
    report("road network load", f"{len(net.nodes)} nodes", median, worst, 3)
    r = random.Random(3)
    sources = [net.snap(*random_point(r)) for _ in range(10)]
    median, worst, _ = timed(lambda: [dijkstra(net.adjacency, s) for s in sources], 3)
    report("dijkstra full graph x10", f"{len(net.nodes)} nodes", median / 10, worst / 10, 3)
    for n in ([3, 6, 10, 25] if not QUICK else [6]):
        points = [random_point(r) for _ in range(n)]
        median, worst, _ = timed(lambda: net.matrix(points), 3)
        report("travel-time matrix", f"{n} points", median, worst, 3)
    return net


def random_matrix(net, n, seed):
    r = random.Random(seed)
    minutes, _ = net.matrix([random_point(r) for _ in range(n)])
    return minutes


def bench_tsp(net):
    """Gap of nearest neighbour + 2-opt against the exact optimum, and timing as stops grow."""
    for stops in [4, 5, 6, 7, 8]:
        gaps, worst_gap = [], 0.0
        for seed in range(10):
            minutes = random_matrix(net, stops + 1, seed)
            n = len(minutes)
            heuristic = tsp.two_opt(tsp.nearest_neighbour(minutes, n), minutes, {})
            exact = tsp.brute_force(minutes, {}, n)
            gap = 100 * (tsp.length(heuristic, minutes) / tsp.length(exact, minutes) - 1)
            gaps.append(gap)
            worst_gap = max(worst_gap, gap)
        minutes = random_matrix(net, stops + 1, 99)
        t_h, w_h, _ = timed(lambda: tsp.two_opt(tsp.nearest_neighbour(minutes, len(minutes)), minutes, {}), 5)
        t_b, _, _ = timed(lambda: tsp.brute_force(minutes, {}, len(minutes)), 1)
        report("2-opt vs brute force", f"{stops} stops", t_h, w_h, 5, brute_force_s=round(t_b, 4),
               mean_gap_pct=round(sum(gaps) / len(gaps), 2), worst_gap_pct=round(worst_gap, 2))
    for stops in ([10, 15, 20, 25] if not QUICK else [15]):
        minutes = random_matrix(net, stops + 1, 7)
        median, worst, _ = timed(lambda: tsp.plan_route(minutes, {}), 5)
        report("plan_route", f"{stops} stops", median, worst, 5)


if __name__ == "__main__":
    bench_tsp(bench_network())
