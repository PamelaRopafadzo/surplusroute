"""Claims are limited to the charity's planned share, and a partial claim splits the offer (M5)."""
import uuid

from app.matches import handle_offer_matched
from tests.test_offers import FOODBANK, SHELTER, STORE, create_offer


def _plan(client, offer_id, shares):
    with client.session_factory() as session:
        handle_offer_matched(session, {"event_id": str(uuid.uuid4()), "event_type": "offer.matched", "data": {
            "offer_id": offer_id, "charity_ids": list(shares),
            "plan": [{"charity_id": c, "units": u, "km": 1.0} for c, u in shares.items()]}})


def _claim(client, offer, headers=FOODBANK, **body):
    return client.post(f"/offers/{offer['id']}/claim", json={"version": offer["version"], **body}, headers=headers)


def test_charity_sees_its_planned_share(client):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 12, "org-shelter": 8})
    mine = next(o for o in client.get("/offers", headers=FOODBANK).json() if o["id"] == offer["id"])
    assert mine["planned_units"] == 12
    assert client.get(f"/offers/{offer['id']}", headers=STORE).json()["planned_units"] is None


def test_claim_defaults_to_the_planned_share_and_splits_the_offer(client, publisher):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 12, "org-shelter": 8})
    response = _claim(client, offer)
    assert response.status_code == 200
    part = response.json()
    assert (part["quantity"], part["status"], part["claimed_by_org"]) == (12, "CLAIMED", "org-foodbank")
    assert part["id"] != offer["id"]
    rest = client.get(f"/offers/{offer['id']}", headers=STORE).json()
    assert (rest["quantity"], rest["status"], rest["version"]) == (8, "AVAILABLE", offer["version"] + 1)
    keys = [k for k, _ in publisher.sent[-2:]]
    assert keys == ["offer.claimed", "offer.reduced"]          # claimed part first (see _claim_part)
    assert publisher.sent[-2][1]["data"]["quantity"] == 12


def test_the_rest_can_be_claimed_by_the_other_charity(client):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 12, "org-shelter": 8})
    _claim(client, offer)
    rest = client.get(f"/offers/{offer['id']}", headers=SHELTER).json()
    _plan(client, offer["id"], {"org-shelter": 8})
    response = _claim(client, rest, headers=SHELTER)
    assert response.status_code == 200
    assert response.json()["id"] == offer["id"] and response.json()["quantity"] == 8     # whole remainder: no split


def test_claiming_more_than_the_planned_share_is_refused(client):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 12, "org-shelter": 8})
    response = _claim(client, offer, quantity=20)
    assert response.status_code == 409
    assert "12 units" in response.json()["detail"]


def test_claiming_less_than_the_share_is_allowed(client):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 12})
    assert _claim(client, offer, quantity=5).json()["quantity"] == 5


def test_claiming_more_than_offered_is_rejected(client):
    offer = create_offer(client, quantity=20)
    assert _claim(client, offer, quantity=21).status_code == 422


def test_without_a_plan_the_whole_offer_is_claimed(client):
    offer = create_offer(client, quantity=20)
    response = _claim(client, offer)
    assert response.json()["quantity"] == 20 and response.json()["id"] == offer["id"]


def test_zero_planned_units_still_lets_the_charity_take_food_nobody_else_can(client):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 0})
    assert _claim(client, offer).json()["quantity"] == 20


def test_split_uses_the_same_version_check(client):
    offer = create_offer(client, quantity=20)
    _plan(client, offer["id"], {"org-foodbank": 12, "org-shelter": 8})
    assert _claim(client, offer).status_code == 200
    stale = _claim(client, offer, headers=SHELTER)            # still holds the old version
    assert stale.status_code == 409


def test_a_stale_claim_is_a_conflict_even_when_less_is_left_than_the_share(client):
    """Integration-test race: both charities had a share of 3 when only 5 units were offered (the plan was
    still being updated). The first takes 3, leaving 2; the second still holds the old version and asks
    for its 3. That is a conflict (reload, the offer changed), not an invalid quantity."""
    offer = create_offer(client, quantity=5)
    _plan(client, offer["id"], {"org-foodbank": 3, "org-shelter": 3})
    assert _claim(client, offer).status_code == 200
    stale = _claim(client, offer, headers=SHELTER)
    assert stale.status_code == 409, stale.json()
