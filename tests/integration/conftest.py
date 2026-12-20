"""Integration tests: they talk to a running SurplusRoute through the gateway,
exactly like the browser does. Start the system first (docker compose up -d).

    pip install -r tests/integration/requirements.txt
    python -m pytest tests/integration -v

SURPLUSROUTE_API changes the address (default http://localhost:3000/api).
Every run creates its own store and charity, so runs do not disturb each other
or the demo data. They sit at a random point on the north-western edge of
Warsaw and use the meat_fish category, which no demo charity accepts.
"""
import os
import random
import time
import uuid
from datetime import date, timedelta

import httpx
import pytest

API = os.environ.get("SURPLUSROUTE_API", "http://localhost:3000/api").rstrip("/")
WS = API.replace("http", "ws", 1).rsplit("/api", 1)[0] + "/ws"
PASSWORD = "Integration-Test-2026"
SERVICES = ["auth", "inventory", "forecast", "donation", "notification", "matching", "routing"]


class Api:
    """Small HTTP client. While a service is restarting the gateway answers 502-504,
    so `wait=True` retries those for up to 30 seconds."""

    def __init__(self):
        self.http = httpx.Client(base_url=API, timeout=30)

    def call(self, method, path, body=None, token=None, wait=True):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        for attempt in range(16):
            try:
                response = self.http.request(method, path, json=body, headers=headers)
                if not (wait and response.status_code in (502, 503, 504)):
                    return response
            except httpx.TransportError:
                if not wait:
                    raise
            time.sleep(2)
        return response

    def ok(self, method, path, body=None, token=None, expect=(200, 201)):
        response = self.call(method, path, body, token)
        assert response.status_code in expect, f"{method} {path}: {response.status_code} {response.text}"
        return response.json()


def wait_until(check, timeout=20.0, interval=0.25):
    """Polls `check()` until it returns something truthy; returns that value, or None on timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(interval)
    return None


@pytest.fixture(scope="session")
def api():
    client = Api()
    try:
        client.http.get("/health/auth", timeout=5)
    except httpx.TransportError:
        pytest.skip(f"SurplusRoute is not running at {API} (start it with docker compose up -d)")
    return client


def register(api, role, org_type, label):
    email = f"it-{label}-{uuid.uuid4().hex[:10]}@example.com"
    api.ok("POST", "/auth/register", {"email": email, "password": PASSWORD, "full_name": f"Integration {label}",
                                      "role": role, "organisation_name": f"Integration {label}",
                                      "organisation_type": org_type}, expect=(201,))
    login = api.ok("POST", "/auth/login", {"email": email, "password": PASSWORD})
    me = api.ok("GET", "/auth/me", token=login["access_token"])
    return {"token": login["access_token"], "org": me["organisation_id"], "email": email}


@pytest.fixture()
def place():
    """A random point on the north-western edge of Warsaw, away from the demo charities."""
    r = random.Random()
    return round(r.uniform(52.45, 52.50), 5), round(r.uniform(20.65, 20.75), 5)


@pytest.fixture()
def store(api):
    return register(api, "manager", "store", "store")


@pytest.fixture()
def charity(api, place):
    who = register(api, "charity_coordinator", "charity", "charity")
    api.ok("PUT", "/charities/me", {"name": "Integration charity", "lat": place[0], "lon": place[1],
                                    "daily_capacity": 10000, "categories": ["meat_fish"]}, who["token"])
    return who


@pytest.fixture()
def product(api, store):
    """A product with 50 units in stock that expire tomorrow."""
    item = api.ok("POST", "/products", {"name": "Integration salmon", "category": "meat_fish",
                                        "shelf_life_days": 2}, store["token"], expect=(201,))
    api.ok("POST", "/stock-events", {"product_id": item["id"], "type": "STOCK_IN", "quantity": 50,
                                     "expiry_date": (date.today() + timedelta(days=1)).isoformat()},
           store["token"], expect=(201,))
    return item


def make_offer(api, store, product, place, quantity=20):
    return api.ok("POST", "/offers", {"product_id": product["id"], "product_name": product["name"],
                                      "category": "meat_fish", "quantity": quantity,
                                      "expiry_date": (date.today() + timedelta(days=1)).isoformat(),
                                      "pickup_lat": place[0], "pickup_lon": place[1]},
                  store["token"], expect=(201,))


def visible_to(api, who, offer_id):
    response = api.call("GET", "/offers", token=who["token"])
    if response.status_code != 200:
        return None
    return next((o for o in response.json() if o["id"] == offer_id), None)
