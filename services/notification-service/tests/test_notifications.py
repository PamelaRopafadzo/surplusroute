"""Tests for routing rules and live WebSocket delivery (M3 step 12, matching rules M4)."""
import pytest
from starlette.websockets import WebSocketDisconnect

from app.hub import hub
from app.routing import ADMIN_FEED, Subscriber, should_receive
from tests.conftest import token

STORE = Subscriber("anna", "manager", "org-bakery")
STORE_STAFF = Subscriber("tom", "staff", "org-bakery")
OTHER_STORE = Subscriber("ola", "manager", "org-cafe")
FOODBANK = Subscriber("kasia", "charity_coordinator", "org-foodbank")
SHELTER = Subscriber("piotr", "charity_coordinator", "org-shelter")
ADMIN = Subscriber("root", "admin", "org-platform")


def event(event_type, **data):
    return {"event_id": "e1", "event_type": event_type,
            "data": {"organisation_id": "org-bakery", "offer_id": "o1", **data}}


def test_surplus_alert_goes_only_to_the_store():
    for event_type in ("surplus.detected", "surplus.cleared"):
        e = event(event_type)
        assert should_receive(e, STORE) and should_receive(e, STORE_STAFF)
        assert not should_receive(e, OTHER_STORE) and not should_receive(e, FOODBANK)


def test_new_offer_goes_only_to_the_store_until_it_is_matched():
    e = event("offer.created")
    assert should_receive(e, STORE)
    assert not should_receive(e, FOODBANK) and not should_receive(e, OTHER_STORE)


def test_matched_offer_goes_to_store_and_chosen_charities_only():
    e = event("offer.matched", charity_ids=["org-foodbank"])
    assert should_receive(e, STORE) and should_receive(e, FOODBANK)
    assert not should_receive(e, SHELTER) and not should_receive(e, OTHER_STORE)


def test_offer_nobody_fits_goes_to_every_charity():
    e = event("offer.matched", charity_ids=[])
    assert should_receive(e, FOODBANK) and should_receive(e, SHELTER)


def test_claimed_or_cancelled_offer_reaches_all_charities():
    for event_type in ("offer.claimed", "offer.cancelled"):
        e = event(event_type)
        assert should_receive(e, FOODBANK) and should_receive(e, SHELTER) and should_receive(e, STORE)


def test_completed_pickup_goes_to_store_and_collecting_charity_only():
    e = event("pickup.completed", claimed_by_org="org-foodbank")
    assert should_receive(e, STORE) and should_receive(e, FOODBANK)
    assert not should_receive(e, SHELTER) and not should_receive(e, OTHER_STORE)


def test_unknown_events_are_not_forwarded():
    assert not should_receive(event("stock.updated"), STORE)


def test_websocket_rejects_invalid_token(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=not-a-real-token") as ws:
            ws.receive_json()


def test_charity_receives_new_offer_live(client):
    with client.websocket_connect(f"/ws?token={token('charity_coordinator', 'org-foodbank')}") as ws:
        assert ws.receive_json()["event_type"] == "connected"
        delivered = client.portal.call(hub.dispatch, event("offer.matched", product_name="Bread",
                                                           charity_ids=["org-foodbank"]))
        assert delivered == 1
        message = ws.receive_json()
        assert message["event_type"] == "offer.matched"
        assert message["data"]["product_name"] == "Bread"


def test_event_reaches_only_allowed_connections(client):
    with client.websocket_connect(f"/ws?token={token('manager', 'org-bakery')}") as store_ws, \
         client.websocket_connect(f"/ws?token={token('manager', 'org-cafe', 'ola')}") as other_ws:
        store_ws.receive_json()                                  # "connected" messages
        other_ws.receive_json()
        delivered = client.portal.call(hub.dispatch, event("surplus.detected", product_name="Croissant"))
        assert delivered == 1
        assert store_ws.receive_json()["event_type"] == "surplus.detected"


def test_health_reports_open_connections(client):
    with client.websocket_connect(f"/ws?token={token()}") as ws:
        ws.receive_json()
        assert client.get("/health").json()["connections"] == 1


def test_admin_receives_every_forwarded_event_but_nothing_else():
    for event_type in ADMIN_FEED:
        assert should_receive({"event_type": event_type, "data": {"organisation_id": "org-bakery"}}, ADMIN)
    assert not should_receive({"event_type": "stock.updated", "data": {}}, ADMIN)


def test_route_goes_only_to_its_charity():
    e = {"event_id": "e1", "event_type": "route.planned", "data": {"charity_id": "org-foodbank", "stops": []}}
    assert should_receive(e, FOODBANK)
    assert not should_receive(e, SHELTER) and not should_receive(e, STORE)


def test_risk_updates_go_only_to_the_stores_own_staff():
    event = {"event_type": "risk.updated", "data": {"organisation_id": "org-bakery"}}
    assert should_receive(event, Subscriber("u1", "manager", "org-bakery"))
    assert not should_receive(event, Subscriber("u2", "manager", "org-other"))
    assert not should_receive(event, Subscriber("u3", "charity_coordinator", "org-bakery"))
    assert not should_receive(event, ADMIN)                     # too frequent for the admin feed
