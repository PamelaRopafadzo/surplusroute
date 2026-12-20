"""Failure tests: stop one part of the running system and check that the rest
keeps working and nothing is lost once it comes back.

They stop and start real containers, so they only run when asked:

    SURPLUSROUTE_FAILURE_TESTS=1 python -m pytest tests/integration/test_failures.py -v

By default they use `docker compose stop/start <service>` (run from the
repository folder). SURPLUSROUTE_STOP_CMD and SURPLUSROUTE_START_CMD can
replace those commands; {name} is replaced by the short name (rabbitmq,
redis, matching, ...) and {compose} by the docker compose service name.
"""
import os
import shlex
import subprocess
import time

import pytest

from tests.integration.conftest import make_offer, register, visible_to, wait_until

pytestmark = pytest.mark.skipif(os.environ.get("SURPLUSROUTE_FAILURE_TESTS") != "1",
                                reason="set SURPLUSROUTE_FAILURE_TESTS=1 to stop and start services")

STOP = os.environ.get("SURPLUSROUTE_STOP_CMD", "docker compose stop {compose}")
START = os.environ.get("SURPLUSROUTE_START_CMD", "docker compose start {compose}")
INFRA = {"rabbitmq", "redis"}


def _run(template: str, name: str) -> None:
    compose = name if name in INFRA else f"{name}-service"
    command = template.format(name=name, compose=compose)
    subprocess.run(shlex.split(command), check=True, capture_output=True, timeout=120)


CONSUL = os.environ.get("CONSUL_URL", "http://localhost:8500").rstrip("/")


class Outage:
    """`with Outage(api, "matching"):` stops the service and always starts it again."""

    def __init__(self, api, name):
        self.api, self.name = api, name

    def __enter__(self):
        _run(STOP, self.name)
        if self.name not in INFRA:
            assert wait_until(lambda: self.api.call("GET", f"/health/{self.name}", wait=False).status_code >= 500,
                              timeout=20), f"{self.name} did not stop"
        return self

    def __exit__(self, *exc):
        _run(START, self.name)
        if self.name not in INFRA:
            assert wait_until(lambda: self.api.call("GET", f"/health/{self.name}", wait=False).status_code == 200,
                              timeout=60), f"{self.name} did not come back"
        else:
            time.sleep(3)                       # give the services' reconnect loops a moment


def outbox(api, service):
    return api.ok("GET", f"/health/{service}").get("outbox_waiting", 0)


def test_rabbitmq_down_offer_is_kept_in_the_outbox_and_sent_later(api, store, charity, product, place):
    with Outage(api, "rabbitmq"):
        offer = make_offer(api, store, product, place, quantity=7)       # the store's action still succeeds
        assert wait_until(lambda: outbox(api, "donation") >= 1, timeout=10), "event was not kept in the outbox"
    # back up: the relay sends it, matching plans it, the charity sees it
    assert wait_until(lambda: outbox(api, "donation") == 0, timeout=60), "outbox was not emptied"
    assert wait_until(lambda: visible_to(api, charity, offer["id"]), timeout=60), "offer never reached the charity"


def test_rabbitmq_down_stock_events_are_kept_in_the_outbox(api, store, product):
    with Outage(api, "rabbitmq"):
        api.ok("POST", "/stock-events", {"product_id": product["id"], "type": "SALE", "quantity": 1},
               store["token"], expect=(201,))
        assert wait_until(lambda: outbox(api, "inventory") >= 1, timeout=10)
    assert wait_until(lambda: outbox(api, "inventory") == 0, timeout=60)


def test_matching_down_new_offers_are_shown_to_every_charity(api, store, charity, product, place):
    # a bakery charity does not take fish, so once matched it must stop seeing the offer
    outsider = register(api, "charity_coordinator", "charity", "outsider")
    api.ok("PUT", "/charities/me", {"name": "Outsider", "lat": 52.23, "lon": 21.01, "daily_capacity": 50,
                                    "categories": ["bakery"]}, outsider["token"])
    with Outage(api, "matching"):
        offer = make_offer(api, store, product, place, quantity=6)
        # not matched yet, so donation-service shows it to everyone rather than hiding food
        assert wait_until(lambda: visible_to(api, outsider, offer["id"]), timeout=10)
        assert visible_to(api, charity, offer["id"])
    # matching catches up from its queue once it is back
    assert wait_until(lambda: not visible_to(api, outsider, offer["id"]), timeout=60), "offer was never matched"
    assert visible_to(api, charity, offer["id"])


def test_inventory_down_pickup_is_applied_when_it_comes_back(api, store, charity, product, place):
    offer = make_offer(api, store, product, place, quantity=10)
    seen = wait_until(lambda: visible_to(api, charity, offer["id"]))
    api.ok("POST", f"/offers/{offer['id']}/claim", {"version": seen["version"]}, charity["token"])
    with Outage(api, "inventory"):
        api.ok("POST", f"/offers/{offer['id']}/complete", token=charity["token"])
        assert api.call("GET", "/products", token=store["token"], wait=False).status_code >= 500
    # the pickup.completed event waited in RabbitMQ's durable queue
    def stock_is_40():
        return api.ok("GET", f"/products/{product['id']}/stock", token=store["token"])["stock"] == 40
    assert wait_until(stock_is_40, timeout=60), "the pickup was lost while inventory-service was down"


def test_forecast_down_the_rest_keeps_working(api, store, charity, product, place):
    with Outage(api, "forecast"):
        assert api.call("GET", "/alerts", token=store["token"], wait=False).status_code >= 500
        assert api.ok("GET", "/products", token=store["token"])
        offer = make_offer(api, store, product, place, quantity=3)
        assert wait_until(lambda: visible_to(api, charity, offer["id"]))
    assert api.call("GET", "/alerts", token=store["token"]).status_code == 200


def test_redis_down_travel_times_are_still_calculated(api, charity):
    points = [{"lat": 52.2297, "lon": 21.0122}, {"lat": 52.2000, "lon": 21.0200}, {"lat": 52.2530, "lon": 21.0390}]
    with Outage(api, "redis"):
        body = api.ok("POST", "/travel-times", {"points": points}, charity["token"])
        assert len(body["minutes"]) == 3 and body["minutes"][0][1] > 0


def test_a_stopped_service_leaves_consul_and_comes_back(api):
    """Discovery (M6): Consul drops a stopped service, so the gateway stops routing to it."""
    import httpx

    def healthy():
        try:
            return httpx.get(f"{CONSUL}/v1/health/service/forecast-service", params={"passing": "true"},
                             timeout=3).json()
        except httpx.TransportError:
            pytest.skip(f"Consul is not reachable at {CONSUL}")
    assert wait_until(healthy, timeout=30)
    with Outage(api, "forecast"):
        assert wait_until(lambda: not healthy(), timeout=30), "Consul still lists the stopped service"
    assert wait_until(healthy, timeout=60), "the service did not register again"
