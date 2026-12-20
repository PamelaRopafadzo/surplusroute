"""Matching benchmarks: the whole plan() step on growing inputs, the k-d tree
against a linear scan, and min-cost max-flow against the greedy baseline.

Run from services/matching-service (run.py does this)."""
import math
import os
import random
import sys
from datetime import date, timedelta

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "benchmark")
os.environ.setdefault("CONSUME_EVENTS", "false")
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import db as db_module, matching, models
from app.flow import assign, greedy
from app.kdtree import KDTree, project
from common import CATEGORIES, random_point, report, timed

QUICK = "--quick" in sys.argv
SIZES = [(100, 50), (250, 100), (500, 200), (1000, 400)] if not QUICK else [(100, 50), (500, 200)]


def make_world(n_offers: int, n_charities: int, seed: int = 1):
    r = random.Random(seed)
    charities = []
    for i in range(n_charities):
        lat, lon = random_point(r)
        charities.append(models.Charity(organisation_id=f"c{i}", name=f"Charity {i}", lat=lat, lon=lon,
                                        daily_capacity=r.randint(20, 100),
                                        categories=",".join(r.sample(CATEGORIES, r.randint(1, 3)))))
    offers = []
    for i in range(n_offers):
        lat, lon = random_point(r)
        offers.append(models.OpenOffer(offer_id=f"o{i}", organisation_id="store", product_id=f"p{i}",
                                       product_name="Item", category=r.choice(CATEGORIES), quantity=r.randint(5, 120),
                                       expiry_date=date.today() + timedelta(days=1), pickup_lat=lat, pickup_lon=lon))
    return offers, charities


def session_with(offers, charities):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db_module.Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all(charities + offers)
    session.commit()
    return session


def bench_plan():
    for n_offers, n_charities in SIZES:
        session = session_with(*make_world(n_offers, n_charities))
        runs = 3 if n_offers >= 1000 else 5
        median, worst, result = timed(lambda: matching.plan(session, date.today()), runs)
        matched = sum(1 for entries in result.values() if any(e["units"] for e in entries))
        report("matching.plan", f"{n_offers}x{n_charities}", median, worst, runs,
               offers_with_planned_units=matched)


def bench_kdtree():
    r = random.Random(2)
    for n in [200, 1000, 10000]:
        points = [(str(i), project(*random_point(r))) for i in range(n)]
        queries = [project(*random_point(r)) for _ in range(500)]
        tree = KDTree(points)
        t_tree, w_tree, _ = timed(lambda: [tree.nearest(q, 5) for q in queries], 3)
        t_scan, w_scan, _ = timed(lambda: [sorted((math.dist(p, q), k) for k, p in points)[:5] for q in queries], 3)
        report("kdtree.nearest5 x500", str(n), t_tree, w_tree, 3, linear_scan_s=round(t_scan, 4),
               speedup=round(t_scan / t_tree, 1))


def bench_flow_quality():
    """Same inputs to min-cost max-flow and to greedy: unit-km and food left unplaced."""
    for n_offers, n_charities in SIZES:
        offers, charities = make_world(n_offers, n_charities)
        tree = KDTree([(c.organisation_id, project(c.lat, c.lon)) for c in charities])
        cats = {c.organisation_id: set(c.categories.split(",")) for c in charities}
        distances = {}
        for o in offers:
            near = [(km, cid) for km, cid in tree.within(project(o.pickup_lat, o.pickup_lon), 15.0)
                    if o.category in cats[cid]][:5]
            distances.update({(o.offer_id, cid): round(km, 3) for km, cid in near})
        units = {o.offer_id: o.quantity for o in offers}
        caps = {c.organisation_id: c.daily_capacity for c in charities}
        median, worst, (plan, cost, unplaced) = timed(lambda: assign(units, caps, distances), 3)
        _, g_cost, g_unplaced = greedy(units, caps, distances)
        report("flow.assign", f"{n_offers}x{n_charities}", median, worst, 3, edges=len(distances),
               unit_km=round(cost), unplaced=unplaced, greedy_unit_km=round(g_cost), greedy_unplaced=g_unplaced)


if __name__ == "__main__":
    bench_plan()
    bench_kdtree()
    bench_flow_quality()
