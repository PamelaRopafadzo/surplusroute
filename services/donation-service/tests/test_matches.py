"""Visibility after matching (M4): charities see only offers matched to them, with safe fallbacks."""
import uuid

from app.matches import handle_offer_matched
from tests.test_offers import FOODBANK, SHELTER, STORE, claim, create_offer


def _matched(client, offer_id, charity_ids):
    with client.session_factory() as session:
        return handle_offer_matched(session, {"event_id": str(uuid.uuid4()), "event_type": "offer.matched",
                                              "data": {"offer_id": offer_id, "charity_ids": charity_ids}})


def _ids(client, headers):
    return [o["id"] for o in client.get("/offers", headers=headers).json()]


def test_before_matching_every_charity_sees_the_offer(client):
    offer = create_offer(client)
    assert offer["id"] in _ids(client, FOODBANK) and offer["id"] in _ids(client, SHELTER)


def test_after_matching_only_matched_charities_see_it(client):
    offer = create_offer(client)
    _matched(client, offer["id"], ["org-foodbank"])
    assert offer["id"] in _ids(client, FOODBANK)
    assert offer["id"] not in _ids(client, SHELTER)
    assert client.get(f"/offers/{offer['id']}", headers=SHELTER).status_code == 404


def test_unmatched_charity_cannot_claim(client):
    offer = create_offer(client)
    _matched(client, offer["id"], ["org-foodbank"])
    response = claim(client, offer["id"], offer["version"], headers=SHELTER)
    assert response.status_code == 403
    assert claim(client, offer["id"], offer["version"]).status_code == 200


def test_empty_match_means_visible_to_everyone(client):
    offer = create_offer(client)
    _matched(client, offer["id"], [])
    assert offer["id"] in _ids(client, SHELTER)


def test_rematch_replaces_the_previous_charities(client):
    offer = create_offer(client)
    _matched(client, offer["id"], ["org-foodbank"])
    _matched(client, offer["id"], ["org-shelter"])
    assert offer["id"] in _ids(client, SHELTER) and offer["id"] not in _ids(client, FOODBANK)


def test_duplicate_match_event_is_ignored(client):
    offer = create_offer(client)
    event = {"event_id": "same", "event_type": "offer.matched",
             "data": {"offer_id": offer["id"], "charity_ids": ["org-foodbank"]}}
    with client.session_factory() as session:
        handle_offer_matched(session, event)
        assert handle_offer_matched(session, event) == "duplicate"


def test_store_still_sees_its_own_offer(client):
    offer = create_offer(client)
    _matched(client, offer["id"], ["org-foodbank"])
    assert offer["id"] in _ids(client, STORE)


def test_cancel_publishes_offer_cancelled(client, publisher):
    offer = create_offer(client)
    assert client.post(f"/offers/{offer['id']}/cancel", headers=STORE).status_code == 200
    assert publisher.sent[-1][0] == "offer.cancelled"
