"""Charity profiles: the data the k-d tree and min-cost max-flow will use."""
from tests.conftest import make_token

FOODBANK = make_token()
SHELTER = make_token(org="org-shelter", user="user-2")
STORE = make_token(role="manager", org="org-bakery", user="user-3")
ADMIN = make_token(role="admin", org="org-platform", user="user-4")

PRAGA = {"name": "Warsaw Food Bank", "lat": 52.2510, "lon": 21.0450,
         "daily_capacity": 120, "categories": ["bakery", "produce"]}


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_charity_saves_and_reads_its_profile(client):
    saved = client.put("/charities/me", json=PRAGA, headers=FOODBANK)
    assert saved.status_code == 200
    assert saved.json()["organisation_id"] == "org-foodbank"
    assert client.get("/charities/me", headers=FOODBANK).json()["categories"] == ["bakery", "produce"]


def test_profile_can_be_updated(client):
    client.put("/charities/me", json=PRAGA, headers=FOODBANK)
    moved = {**PRAGA, "lat": 52.2000, "daily_capacity": 80, "categories": ["dairy"]}
    client.put("/charities/me", json=moved, headers=FOODBANK)
    profile = client.get("/charities/me", headers=FOODBANK).json()
    assert (profile["lat"], profile["daily_capacity"], profile["categories"]) == (52.2, 80, ["dairy"])


def test_profile_missing_gives_404(client):
    assert client.get("/charities/me", headers=FOODBANK).status_code == 404


def test_only_charities_have_profiles(client):
    assert client.put("/charities/me", json=PRAGA, headers=STORE).status_code == 403


def test_location_outside_warsaw_is_rejected(client):
    krakow = {**PRAGA, "lat": 50.0647, "lon": 19.9450}
    assert client.put("/charities/me", json=krakow, headers=FOODBANK).status_code == 422


def test_capacity_must_be_positive(client):
    assert client.put("/charities/me", json={**PRAGA, "daily_capacity": 0}, headers=FOODBANK).status_code == 422


def test_unknown_or_missing_categories_are_rejected(client):
    assert client.put("/charities/me", json={**PRAGA, "categories": ["furniture"]}, headers=FOODBANK).status_code == 422
    assert client.put("/charities/me", json={**PRAGA, "categories": []}, headers=FOODBANK).status_code == 422


def test_duplicate_categories_are_stored_once(client):
    body = {**PRAGA, "categories": ["produce", "bakery", "produce"]}
    assert client.put("/charities/me", json=body, headers=FOODBANK).json()["categories"] == ["bakery", "produce"]


def test_admin_lists_all_charities_but_others_cannot(client):
    client.put("/charities/me", json=PRAGA, headers=FOODBANK)
    client.put("/charities/me", json={**PRAGA, "name": "Night Shelter"}, headers=SHELTER)
    names = [c["name"] for c in client.get("/charities", headers=ADMIN).json()]
    assert names == ["Night Shelter", "Warsaw Food Bank"]
    assert client.get("/charities", headers=FOODBANK).status_code == 403


def test_request_without_token_is_rejected(client):
    assert client.get("/charities/me").status_code == 401


def test_saving_a_profile_announces_the_location(client, publisher):
    client.put("/charities/me", json=PRAGA, headers=FOODBANK)
    routing_key, event = publisher.sent[0]
    assert routing_key == "charity.updated"
    assert (event["data"]["organisation_id"], event["data"]["lat"]) == ("org-foodbank", 52.251)
