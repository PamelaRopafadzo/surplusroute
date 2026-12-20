"""Matching offers to charities: k-d tree candidates + min-cost max-flow, driven by offer events."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base
from app.pipeline import handle_event
from tests.conftest import FakePublisher, make_token

TODAY = date(2026, 12, 20)
CENTRE = (52.2297, 21.0122)      # store pickup point, central Warsaw

# Real Warsaw districts. From the centre: Praga ~3.3 km, Wola ~3.7 km, Bemowo ~7.6 km, Wawer far east ~13 km
PRAGA = dict(organisation_id="praga", name="Food Bank Praga", lat=52.2510, lon=21.0450,
             daily_capacity=50, categories="bakery,produce")
WOLA = dict(organisation_id="wola", name="Caritas Wola", lat=52.2370, lon=20.9600,
            daily_capacity=30, categories="bakery,dairy,prepared_meals")
BEMOWO = dict(organisation_id="bemowo", name="Shelter Bemowo", lat=52.2550, lon=20.9100,
              daily_capacity=100, categories="produce")
FAR = dict(organisation_id="far", name="Pantry Otwock", lat=52.1050, lon=21.2620,
           daily_capacity=500, categories="bakery,dairy,produce,prepared_meals,meat_fish,other")


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()


def _charities(db, *profiles):
    for p in profiles:
        db.add(models.Charity(**p))
    db.commit()


def _offer_event(event_type="offer.created", offer_id=None, category="bakery", quantity=20,
                 where=CENTRE, expiry=TODAY + timedelta(days=1), claimed_by=None):
    return {"event_id": str(uuid.uuid4()), "event_type": event_type, "data": {
        "offer_id": offer_id or str(uuid.uuid4()), "organisation_id": "store", "product_id": "p1",
        "product_name": "Rye bread", "category": category, "quantity": quantity,
        "expiry_date": expiry.isoformat(), "pickup_lat": where[0] if where else None,
        "pickup_lon": where[1] if where else None, "version": 1, "claimed_by_org": claimed_by}}


def _matched(publisher, offer_id):
    """charity_ids of the last offer.matched published for this offer, or None."""
    found = [p["data"]["charity_ids"] for k, p in publisher.sent if k == "offer.matched"
             and p["data"]["offer_id"] == offer_id]
    return found[-1] if found else None


def test_offer_goes_to_nearest_compatible_charity(db):
    _charities(db, PRAGA, WOLA, BEMOWO)
    pub, event = FakePublisher(), _offer_event(quantity=20)
    handle_event(db, event, pub, TODAY)
    assert _matched(pub, event["data"]["offer_id"]) == ["praga"]
    plan = pub.sent[-1][1]["data"]["plan"]
    assert plan[0]["units"] == 20 and 3.0 < plan[0]["km"] < 3.5


def test_offer_larger_than_one_charity_is_split(db):
    _charities(db, PRAGA, WOLA)
    pub, event = FakePublisher(), _offer_event(quantity=70)
    handle_event(db, event, pub, TODAY)
    assert _matched(pub, event["data"]["offer_id"]) == ["praga", "wola"]
    units = {e["charity_id"]: e["units"] for e in pub.sent[-1][1]["data"]["plan"]}
    assert units == {"praga": 50, "wola": 20}


def test_only_charities_accepting_the_category_are_matched(db):
    _charities(db, PRAGA, WOLA, BEMOWO)
    pub, event = FakePublisher(), _offer_event(category="dairy")
    handle_event(db, event, pub, TODAY)
    assert _matched(pub, event["data"]["offer_id"]) == ["wola"]


def test_far_charities_are_not_planned_but_used_as_a_last_resort(db):
    _charities(db, FAR, BEMOWO)
    pub, event = FakePublisher(), _offer_event()                  # bakery: only FAR accepts it, 30 km away
    handle_event(db, event, pub, TODAY)
    assert _matched(pub, event["data"]["offer_id"]) == ["far"]
    assert pub.sent[-1][1]["data"]["plan"][0]["units"] == 0      # shown, not planned


def test_offer_nobody_accepts_is_shown_to_everyone(db):
    _charities(db, BEMOWO)                                        # produce only
    pub, event = FakePublisher(), _offer_event(category="meat_fish")
    handle_event(db, event, pub, TODAY)
    assert _matched(pub, event["data"]["offer_id"]) == []


def test_when_capacity_runs_out_the_offer_still_goes_to_charities_that_accept_it(db):
    """Found with the demo data: big bakery offers used up the capacity of the only two charities
    taking prepared meals, and a quiche offer was then shown to charities that cannot use it."""
    soup = dict(WOLA, organisation_id="soup", lat=52.2290, lon=21.0130, daily_capacity=10,
                categories="prepared_meals,bakery")
    _charities(db, soup, PRAGA)
    pub = FakePublisher()
    bread = _offer_event(quantity=10)                             # fills the soup kitchen's capacity
    handle_event(db, bread, pub, TODAY)
    handle_event(db, _offer_event("offer.claimed", offer_id=bread["data"]["offer_id"], quantity=10,
                                  claimed_by="soup"), pub, TODAY)
    quiche = _offer_event(category="prepared_meals", quantity=16)
    handle_event(db, quiche, pub, TODAY)
    assert _matched(pub, quiche["data"]["offer_id"]) == ["soup"]  # not Praga, which does not take meals


def test_offer_without_pickup_location_is_not_matched(db):
    _charities(db, PRAGA)
    pub = FakePublisher()
    handle_event(db, _offer_event(where=None), pub, TODAY)
    assert pub.sent == []


def test_claim_uses_up_capacity_for_later_offers(db):
    _charities(db, PRAGA, WOLA)
    pub, first = FakePublisher(), _offer_event(quantity=40)
    handle_event(db, first, pub, TODAY)
    handle_event(db, _offer_event("offer.claimed", offer_id=first["data"]["offer_id"], quantity=40,
                                  claimed_by="praga"), pub, TODAY)
    second = _offer_event(quantity=30)
    handle_event(db, second, pub, TODAY)
    units = {e["charity_id"]: e["units"] for e in pub.sent[-1][1]["data"]["plan"]}
    assert units == {"praga": 10, "wola": 20}                   # Praga has only 10 of its 50 left today
    assert db.get(models.OpenOffer, first["data"]["offer_id"]) is None


def test_new_offer_can_move_an_earlier_offer_to_another_charity(db):
    """The whole plan is re-solved, as in the M2 example where greedy would block a later offer."""
    near_both = dict(PRAGA, organisation_id="x", lat=52.2400, lon=21.0122, daily_capacity=20)
    farther = dict(WOLA, organisation_id="y", lat=52.2297, lon=20.9700, daily_capacity=20, categories="bakery")
    _charities(db, near_both, farther)
    pub = FakePublisher()
    a = _offer_event(quantity=20, where=(52.2297, 20.9950))          # between x and y
    handle_event(db, a, pub, TODAY)
    assert _matched(pub, a["data"]["offer_id"]) == ["x"]
    b = _offer_event(quantity=20, where=(52.2500, 21.0122))          # close to x, far from y
    handle_event(db, b, pub, TODAY)
    assert _matched(pub, b["data"]["offer_id"]) == ["x"]
    assert _matched(pub, a["data"]["offer_id"]) == ["y"]             # a was re-published with y


def test_duplicate_event_is_ignored(db):
    _charities(db, PRAGA)
    pub, event = FakePublisher(), _offer_event()
    handle_event(db, event, pub, TODAY)
    assert handle_event(db, event, pub, TODAY) == "duplicate"
    assert len(pub.sent) == 1


def test_expired_offers_are_not_matched(db):
    _charities(db, PRAGA)
    pub = FakePublisher()
    handle_event(db, _offer_event(expiry=TODAY - timedelta(days=1)), pub, TODAY)
    assert pub.sent == []


def test_cancelled_offer_is_removed(db):
    _charities(db, PRAGA)
    pub, event = FakePublisher(), _offer_event()
    handle_event(db, event, pub, TODAY)
    handle_event(db, _offer_event("offer.cancelled", offer_id=event["data"]["offer_id"]), pub, TODAY)
    assert db.get(models.OpenOffer, event["data"]["offer_id"]) is None


def test_other_events_are_ignored(db):
    assert handle_event(db, {"event_id": "e1", "event_type": "stock.updated", "data": {}}, FakePublisher()) == "ignored"


def test_saving_a_profile_rematches_open_offers(client, publisher):
    with client.session_factory() as session:
        handle_event(session, _offer_event(offer_id="o1", where=(52.2500, 21.0400),
                                          expiry=date.today() + timedelta(days=1)), publisher)
    assert _matched(publisher, "o1") == []                              # no charities yet
    body = {"name": "Food Bank Praga", "lat": 52.2510, "lon": 21.0450, "daily_capacity": 50,
            "categories": ["bakery"]}
    client.put("/charities/me", json=body, headers=make_token(org="praga"))
    assert _matched(publisher, "o1") == ["praga"]


def test_candidates_per_food_type_match_a_brute_force_search(db):
    """The per-food-type k-d trees (M5) pick exactly the charities a full scan would."""
    import math
    import random

    from app import matching
    from app.config import settings
    from app.kdtree import project

    r = random.Random(5)
    cats = ["bakery", "produce", "dairy", "prepared_meals"]
    for i in range(60):
        db.add(models.Charity(organisation_id=f"c{i}", name=f"c{i}", lat=r.uniform(52.10, 52.36),
                              lon=r.uniform(20.85, 21.20), daily_capacity=r.randint(1, 30),
                              categories=",".join(r.sample(cats, r.randint(1, 2)))))
    for i in range(80):
        db.add(models.OpenOffer(offer_id=f"o{i}", organisation_id="s", product_id="p", product_name="x",
                                category=r.choice(cats), quantity=r.randint(5, 60),
                                expiry_date=date.today() + timedelta(days=1),
                                pickup_lat=r.uniform(52.10, 52.36), pickup_lon=r.uniform(20.85, 21.20)))
    db.commit()
    charities = {c.organisation_id: c for c in db.query(models.Charity)}
    result = matching.plan(db, date.today())
    for offer in db.query(models.OpenOffer):
        here = project(offer.pickup_lat, offer.pickup_lon)
        scan = sorted((math.dist(here, project(c.lat, c.lon)), cid) for cid, c in charities.items()
                      if offer.category in c.categories.split(","))
        within = [cid for km, cid in scan if km <= settings.radius_km][:settings.max_candidates]
        expected = set(within or [cid for _, cid in scan[:settings.max_candidates]])
        shown = {e["charity_id"] for e in result[offer.offer_id]}
        assert shown <= expected                                   # only these candidates are ever used
        if not any(e["units"] for e in result[offer.offer_id]):
            assert shown == expected                               # fallback shows all of them


def test_reduced_offer_is_replanned_and_republished(db):
    """Praga claims its 50 units of a 70-unit offer (M5 split): the remaining 20 go to Wola."""
    _charities(db, PRAGA, WOLA)
    pub, event = FakePublisher(), _offer_event(quantity=70)
    handle_event(db, event, pub, TODAY)
    offer_id = event["data"]["offer_id"]
    claimed_part = _offer_event("offer.claimed", quantity=50)
    claimed_part["data"]["claimed_by_org"] = "praga"
    reduced = _offer_event("offer.reduced", offer_id=offer_id, quantity=20)
    reduced["data"]["version"] = 2
    handle_event(db, reduced, pub, TODAY)
    handle_event(db, claimed_part, pub, TODAY)
    plan = [p for key, p in pub.sent if key == "offer.matched" and p["data"]["offer_id"] == offer_id][-1]["data"]
    assert plan["quantity"] == 20 and plan["version"] == 2
    assert {e["charity_id"]: e["units"] for e in plan["plan"]}.get("wola") == 20
