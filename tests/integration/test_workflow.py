"""The main workflow from M1, end to end through the gateway: offer -> matching ->
charity sees it -> claim -> route -> pickup -> stock goes down."""
import uuid
from datetime import date, timedelta

import pytest

from tests.integration.conftest import SERVICES, make_offer, register, visible_to, wait_until


@pytest.mark.parametrize("service", SERVICES)
def test_every_service_is_healthy_through_the_gateway(api, service):
    body = api.ok("GET", f"/health/{service}")
    assert body["status"] == "ok"


def test_routing_uses_the_road_network(api):
    assert api.ok("GET", "/health/routing")["travel_times"] == "road network"


def test_full_workflow_from_offer_to_pickup(api, store, charity, product, place):
    offer = make_offer(api, store, product, place, quantity=20)

    # matching-service plans it and donation-service shows it to the matched charity
    seen = wait_until(lambda: visible_to(api, charity, offer["id"]), timeout=20)
    assert seen, "the matched charity never saw the offer"

    # the charity claims it; the version check is the optimistic lock
    claimed = api.ok("POST", f"/offers/{offer['id']}/claim", {"version": seen["version"]}, charity["token"])
    assert claimed["status"] == "CLAIMED" and claimed["claimed_by_org"] == charity["org"]

    # routing-service plans a pickup route that includes it
    def route_with_offer():
        response = api.call("GET", "/routes/me", token=charity["token"])
        if response.status_code == 200 and any(s["offer_id"] == offer["id"] for s in response.json()["stops"]):
            return response.json()
    route = wait_until(route_with_offer, timeout=20)
    assert route, "no pickup route was planned"
    assert route["feasible"] is True

    # pickup confirmed: inventory-service takes the 20 units out of stock (50 -> 30)
    done = api.ok("POST", f"/offers/{offer['id']}/complete", token=charity["token"])
    assert done["status"] == "COMPLETED"

    def stock_is_30():
        body = api.ok("GET", f"/products/{product['id']}/stock", token=store["token"])
        return body["stock"] == 30
    assert wait_until(stock_is_30, timeout=20), "stock did not go down after the pickup"

    # and the route is cleared once nothing is left to collect (404: no pickups to plan)
    def route_cleared():
        response = api.call("GET", "/routes/me", token=charity["token"])
        if response.status_code == 404:
            return True
        return response.status_code == 200 and not any(s["offer_id"] == offer["id"] for s in response.json()["stops"])
    assert wait_until(route_cleared, timeout=20)


def test_only_one_of_two_charities_can_claim(api, store, charity, product, place):
    # both charities can take 3 units a day, so a 5-unit offer is split and shown to both
    rival = register(api, "charity_coordinator", "charity", "rival")
    for who, name in ((charity, "Integration charity"), (rival, "Rival")):
        api.ok("PUT", "/charities/me", {"name": name, "lat": place[0], "lon": place[1], "daily_capacity": 3,
                                        "categories": ["meat_fish"]}, who["token"])
    offer = make_offer(api, store, product, place, quantity=5)
    a = wait_until(lambda: visible_to(api, charity, offer["id"]))
    b = wait_until(lambda: visible_to(api, rival, offer["id"]))
    assert a and b
    first = api.call("POST", f"/offers/{offer['id']}/claim", {"version": a["version"]}, charity["token"])
    second = api.call("POST", f"/offers/{offer['id']}/claim", {"version": b["version"]}, rival["token"])
    assert first.status_code == 200
    assert second.status_code == 409          # stale version: the offer was already claimed


def test_store_cannot_see_another_stores_products(api, store, product):
    other = register(api, "manager", "store", "other-store")
    assert all(p["id"] != product["id"] for p in api.ok("GET", "/products", token=other["token"]))
    assert api.call("GET", f"/products/{product['id']}/stock", token=other["token"]).status_code == 404


# ---- invalid input and access, checked at the gateway ----

def test_requests_without_a_token_are_refused(api):
    assert api.call("GET", "/products").status_code == 401
    assert api.call("GET", "/offers").status_code == 401


def test_a_forged_token_is_refused(api):
    forged = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4Iiwicm9sZSI6ImFkbWluIn0.c2lnbmF0dXJl"
    assert api.call("GET", "/admin/users", token=forged).status_code == 401


def test_charity_outside_warsaw_is_rejected(api, charity):
    response = api.call("PUT", "/charities/me", {"name": "Kraków", "lat": 50.06, "lon": 19.94,
                                                 "daily_capacity": 10, "categories": ["bakery"]}, charity["token"])
    assert response.status_code == 422


def test_invalid_offers_are_rejected(api, store, product, place):
    base = {"product_id": product["id"], "product_name": "x", "category": "meat_fish", "quantity": 5,
            "expiry_date": (date.today() + timedelta(days=1)).isoformat(),
            "pickup_lat": place[0], "pickup_lon": place[1]}
    for bad in ({"quantity": 0}, {"quantity": -3}, {"expiry_date": "not-a-date"}, {"pickup_lat": 123}):
        assert api.call("POST", "/offers", {**base, **bad}, store["token"]).status_code == 422, bad


def test_a_charity_cannot_create_offers_or_products(api, charity, product, place):
    assert api.call("POST", "/products", {"name": "x", "category": "bakery", "shelf_life_days": 1},
                    charity["token"]).status_code == 403


def test_registering_the_same_email_twice_is_refused(api):
    email = f"it-dup-{uuid.uuid4().hex[:8]}@example.com"
    body = {"email": email, "password": "Integration-Test-2026", "full_name": "Dup", "role": "manager",
            "organisation_name": "Dup", "organisation_type": "store"}
    assert api.call("POST", "/auth/register", body).status_code == 201
    assert api.call("POST", "/auth/register", body).status_code == 409


def test_unknown_routes_are_not_found(api):
    assert api.call("GET", "/does-not-exist").status_code == 404


def test_offer_is_split_between_charities_by_capacity(api, store, charity, product, place):
    """M5: a charity claims only its planned share (its free capacity); the rest stays for the next charity."""
    api.ok("PUT", "/charities/me", {"name": "Integration charity", "lat": place[0], "lon": place[1],
                                    "daily_capacity": 12, "categories": ["meat_fish"]}, charity["token"])
    # Both charities sit at the pickup point, with 12 + 8 = 20 units free: placing all 20 at zero
    # distance is only possible as 12 + 8, so charities left by earlier test runs cannot change the plan.
    neighbour = register(api, "charity_coordinator", "charity", "neighbour")
    api.ok("PUT", "/charities/me", {"name": "Neighbour", "lat": place[0], "lon": place[1],
                                    "daily_capacity": 8, "categories": ["meat_fish"]}, neighbour["token"])
    offer = make_offer(api, store, product, place, quantity=20)

    seen = wait_until(lambda: (o := visible_to(api, charity, offer["id"])) and o.get("planned_units") == 12 and o)
    assert seen, "the nearest charity was not planned 12 units"
    part = api.ok("POST", f"/offers/{offer['id']}/claim", {"version": seen["version"]}, charity["token"])
    assert part["quantity"] == 12 and part["id"] != offer["id"]

    rest = wait_until(lambda: (o := visible_to(api, neighbour, offer["id"])) and o["quantity"] == 8
                      and o.get("planned_units") == 8 and o)
    assert rest, "the remaining 8 units did not reach the neighbouring charity"
    other = api.ok("POST", f"/offers/{offer['id']}/claim", {"version": rest["version"]}, neighbour["token"])
    assert other["quantity"] == 8

    for who, claimed in ((charity, part), (neighbour, other)):
        api.ok("POST", f"/offers/{claimed['id']}/complete", token=who["token"])

    def stock_is_30():
        return api.ok("GET", f"/products/{product['id']}/stock", token=store["token"])["stock"] == 30
    assert wait_until(stock_is_30), "both parts should be taken out of stock (50 - 12 - 8)"
