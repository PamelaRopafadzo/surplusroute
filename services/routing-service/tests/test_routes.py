"""Pickup routes driven by events: claims add stops, pickups remove them, deadlines come from expiry dates."""
import uuid
from datetime import date, datetime, timedelta

from app.cache import MatrixCache
from app.pipeline import WARSAW, handle_event, minutes_until_end_of
from tests.conftest import GRID_NODES, DictRedis, FakePublisher, make_token

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=WARSAW)
TODAY = NOW.date()


def _event(kind, **data):
    return {"event_id": str(uuid.uuid4()), "event_type": kind, "data": data}


def _home(charity="org-foodbank", node=0):
    lat, lon = GRID_NODES[node]
    return _event("charity.updated", organisation_id=charity, name="Food Bank", lat=lat, lon=lon)


def _claim(offer_id, node, charity="org-foodbank", expiry=TODAY + timedelta(days=1), product="Rye bread"):
    lat, lon = GRID_NODES[node]
    return _event("offer.claimed", offer_id=offer_id, claimed_by_org=charity, product_name=product,
                  quantity=10, pickup_lat=lat, pickup_lon=lon, expiry_date=expiry.isoformat())


def _run(session, grid, publisher, *events):
    cache = MatrixCache(DictRedis())
    return [handle_event(session, e, grid, cache, publisher, NOW) for e in events]


def _last_route(publisher):
    return [p["data"] for k, p in publisher.sent if k == "route.planned"][-1]


def test_claim_plans_a_route_from_the_charity_and_back(grid, session_factory):
    pub = FakePublisher()
    with session_factory() as s:
        _run(s, grid, pub, _home(), _claim("o1", node=8))
    route = _last_route(pub)
    assert [stop["offer_id"] for stop in route["stops"]] == ["o1"]
    assert route["total_minutes"] == 8 and route["feasible"]            # 4 minutes there, 4 back
    assert route["path"][0] == route["path"][-1] == GRID_NODES[0]
    assert route["travel_times"] == "road network"


def test_several_claims_are_visited_in_a_short_order(grid, session_factory):
    pub = FakePublisher()
    with session_factory() as s:
        _run(s, grid, pub, _home(), _claim("far", node=8), _claim("near", node=1), _claim("mid", node=4))
    route = _last_route(pub)
    assert len(route["stops"]) == 3 and route["total_minutes"] == 8   # a loop round the grid, no backtracking


def test_food_expiring_today_is_collected_first(grid, session_factory):
    pub = FakePublisher()
    with session_factory() as s:
        _run(s, grid, pub, _home(),
             _claim("tomorrow", node=1, expiry=TODAY + timedelta(days=1)),
             _claim("tonight", node=8, expiry=TODAY))
    route = _last_route(pub)
    assert all(not stop["late"] for stop in route["stops"]) and route["feasible"]
    tonight = next(s for s in route["stops"] if s["offer_id"] == "tonight")
    assert tonight["deadline_minute"] == 359.0                        # 18:00 until 23:59


def test_completed_pickup_is_removed_from_the_route(grid, session_factory):
    pub = FakePublisher()
    with session_factory() as s:
        _run(s, grid, pub, _home(), _claim("o1", node=8), _claim("o2", node=2),
             _event("pickup.completed", offer_id="o1"))
    assert [stop["offer_id"] for stop in _last_route(pub)["stops"]] == ["o2"]


def test_last_pickup_clears_the_route(grid, session_factory):
    pub = FakePublisher()
    with session_factory() as s:
        _run(s, grid, pub, _home(), _claim("o1", node=8), _event("pickup.completed", offer_id="o1"))
    assert _last_route(pub)["stops"] == []


def test_no_route_until_the_charity_location_is_known(grid, session_factory):
    pub = FakePublisher()
    with session_factory() as s:
        _run(s, grid, pub, _claim("o1", node=8))
        assert _last_route(pub)["stops"] == []
        _run(s, grid, pub, _home())
    assert len(_last_route(pub)["stops"]) == 1


def test_duplicate_and_unrelated_events_are_ignored(grid, session_factory):
    pub, claim = FakePublisher(), _claim("o1", node=8)
    with session_factory() as s:
        results = _run(s, grid, pub, _home(), claim, claim, _event("stock.updated"))
    assert results[2:] == ["duplicate", "ignored"]


def test_charity_reads_its_route(client, grid):
    pub = FakePublisher()
    with client.session_factory() as s:
        _run(s, grid, pub, _home(), _claim("o1", node=8))
    route = client.get("/routes/me", headers=make_token()).json()
    assert route["stops"][0]["offer_id"] == "o1"
    assert client.get("/routes/me", headers=make_token(org="org-other")).status_code == 404
    assert client.get("/routes/me", headers=make_token(role="manager")).status_code == 403


def test_deadline_is_end_of_expiry_day_in_warsaw():
    assert minutes_until_end_of(date(2026, 12, 20), NOW) == 359
