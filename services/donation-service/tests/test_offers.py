"""Tests for donation offers and safe claiming (M2, algorithm 6.8)."""
from datetime import date, timedelta

from tests.conftest import make_token

STORE = make_token("manager", org="org-bakery", user="anna")
STAFF = make_token("staff", org="org-bakery", user="tom")
OTHER_STORE = make_token("manager", org="org-cafe", user="ola")
FOODBANK = make_token("charity_coordinator", org="org-foodbank", user="kasia")
SHELTER = make_token("charity_coordinator", org="org-shelter", user="piotr")


def offer_body(**changes):
    body = {"product_id": "bread", "product_name": "Sourdough bread", "category": "bakery",
            "quantity": 20, "expiry_date": (date.today() + timedelta(days=1)).isoformat(),
            "pickup_lat": 52.2547, "pickup_lon": 21.0362}
    return {**body, **changes}


def create_offer(client, **changes):
    return client.post("/offers", json=offer_body(**changes), headers=STORE).json()


def claim(client, offer_id, version, headers=FOODBANK):
    return client.post(f"/offers/{offer_id}/claim", json={"version": version}, headers=headers)


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_manager_creates_offer_and_event_is_published(client, publisher):
    response = client.post("/offers", json=offer_body(), headers=STORE)
    assert response.status_code == 201
    offer = response.json()
    assert offer["status"] == "AVAILABLE" and offer["version"] == 1
    assert publisher.sent[0][0] == "offer.created"
    assert publisher.sent[0][1]["data"]["offer_id"] == offer["id"]


def test_staff_cannot_create_offers(client):
    assert client.post("/offers", json=offer_body(), headers=STAFF).status_code == 403


def test_expired_food_cannot_be_offered(client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert client.post("/offers", json=offer_body(expiry_date=yesterday), headers=STORE).status_code == 422


def test_charity_sees_available_offers_but_other_store_does_not(client):
    create_offer(client)
    assert len(client.get("/offers", headers=FOODBANK).json()) == 1
    assert client.get("/offers", headers=OTHER_STORE).json() == []


def test_claim_succeeds_and_increments_version(client, publisher):
    offer = create_offer(client)
    response = claim(client, offer["id"], 1)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "CLAIMED"
    assert body["claimed_by_org"] == "org-foodbank"
    assert body["version"] == 2
    assert publisher.sent[-1][0] == "offer.claimed"


def test_two_charities_claim_same_offer_only_one_wins(client):
    """Both charities loaded the offer at version 1 and press Claim."""
    offer = create_offer(client)
    first = claim(client, offer["id"], 1, headers=FOODBANK)
    second = claim(client, offer["id"], 1, headers=SHELTER)
    assert (first.status_code, second.status_code) == (200, 409)


def test_claim_with_stale_version_is_rejected(client):
    offer = create_offer(client)
    claim(client, offer["id"], 1)
    assert claim(client, offer["id"], 1, headers=SHELTER).status_code == 409


def test_claimed_offer_is_hidden_from_other_charities(client):
    offer = create_offer(client)
    claim(client, offer["id"], 1)
    assert client.get(f"/offers/{offer['id']}", headers=SHELTER).status_code == 404
    assert client.get(f"/offers/{offer['id']}", headers=FOODBANK).status_code == 200


def test_only_charities_can_claim(client):
    offer = create_offer(client)
    assert claim(client, offer["id"], 1, headers=STORE).status_code == 403


def test_claiming_charity_completes_pickup(client, publisher):
    offer = create_offer(client)
    claim(client, offer["id"], 1)
    response = client.post(f"/offers/{offer['id']}/complete", headers=FOODBANK)
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETED"
    assert publisher.sent[-1][0] == "pickup.completed"


def test_cannot_complete_before_claim(client):
    offer = create_offer(client)
    assert client.post(f"/offers/{offer['id']}/complete", headers=STORE).status_code == 409


def test_store_can_cancel_only_available_offers(client):
    offer = create_offer(client)
    assert client.post(f"/offers/{offer['id']}/cancel", headers=STORE).json()["status"] == "CANCELLED"
    second = create_offer(client)
    claim(client, second["id"], 1)
    assert client.post(f"/offers/{second['id']}/cancel", headers=STORE).status_code == 409
