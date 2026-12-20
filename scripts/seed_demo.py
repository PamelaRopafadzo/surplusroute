"""Fill a running SurplusRoute with realistic demo data.

Creates two stores and five charities across Warsaw. Each store gets fresh
products with four weeks of daily deliveries, sales and waste in a weekly
pattern (busier Friday and Saturday). Today some products get a large delivery
that expires tomorrow, so forecast-service raises surplus alerts for them.
Each charity gets a location, a daily capacity and the food it accepts, which
matching-service uses to decide who sees which offer.

Run it with the Docker stack up:
    python scripts/seed_demo.py                    # accounts, charities, sales history
    python scripts/seed_demo.py --publish-offers   # also offer every alert to charities

Uses only the Python standard library. Safe to run twice: existing accounts
are signed in, profiles are updated and existing products are skipped.
These are local demo accounts only. Set DEMO_PASSWORD to choose their password.
"""
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

API = os.environ.get("SURPLUSROUTE_API", "http://localhost:3000/api")
PASSWORD = os.environ.get("DEMO_PASSWORD", "Demo-Pass-2026")
HISTORY_DAYS = 28
WEEKDAY_FACTOR = [0.9, 0.95, 1.0, 1.0, 1.15, 1.3, 0.8]   # Monday ... Sunday

# name, category, shelf life (days), usual daily sales, today's delivery as a multiple of a normal day
STORES = [
    {"account": {"email": "anna@mkcafe.pl", "full_name": "Anna Kowalska", "role": "manager",
                 "organisation_name": "MK Café Mokotów", "organisation_type": "store"},
     "pickup": (52.2000, 21.0200), "seed": 42,
     "products": [
         ("Rye bread", "bakery", 3, 30, 3.4),            # over-delivered: alert
         ("Butter croissant", "bakery", 2, 45, 1.0),      # normal
         ("Chicken wrap", "prepared_meals", 2, 18, 3.6),  # over-delivered: alert
         ("Strawberries 250 g", "produce", 3, 22, 1.1),   # normal
         ("Spinach quiche", "prepared_meals", 2, 12, 3.0),  # over-delivered: alert
         ("Fruit salad cup", "produce", 2, 16, 0.9),      # normal
     ]},
    {"account": {"email": "tomasz@piekarniazabkowska.pl", "full_name": "Tomasz Wiśniewski", "role": "manager",
                 "organisation_name": "Piekarnia Ząbkowska", "organisation_type": "store"},
     "pickup": (52.2530, 21.0390), "seed": 7,
     "products": [
         ("Kaiser rolls", "bakery", 1, 60, 3.6),          # over-delivered: alert
         ("Poppy seed cake", "bakery", 3, 14, 1.0),       # normal
         ("Bananas 1 kg", "produce", 4, 25, 4.2),         # over-delivered: alert
         ("Kefir 1 l", "dairy", 7, 15, 1.0),              # normal
     ]},
]

# Charity coordinators and their charity profiles: location, units per day, food accepted
CHARITIES = [
    ({"email": "kasia@warsawfoodbank.pl", "full_name": "Kasia Nowak", "organisation_name": "Warsaw Food Bank"},
     {"lat": 52.2440, "lon": 21.0830, "daily_capacity": 80, "categories": ["bakery", "produce", "dairy"]}),
    ({"email": "marek@caritas-warszawa.pl", "full_name": "Marek Zieliński", "organisation_name": "Caritas Warszawa"},
     {"lat": 52.2370, "lon": 20.9600, "daily_capacity": 60, "categories": ["bakery", "prepared_meals", "dairy"]}),
    ({"email": "ewa@soupkitchenmokotow.pl", "full_name": "Ewa Lewandowska", "organisation_name": "Soup Kitchen Mokotów"},
     {"lat": 52.1930, "lon": 21.0250, "daily_capacity": 40, "categories": ["prepared_meals", "bakery", "produce"]}),
    ({"email": "piotr@shelterbemowo.pl", "full_name": "Piotr Kamiński", "organisation_name": "Night Shelter Bemowo"},
     {"lat": 52.2550, "lon": 20.9100, "daily_capacity": 50, "categories": ["produce", "bakery"]}),
    ({"email": "ola@pantrytargowek.pl", "full_name": "Ola Wójcik", "organisation_name": "Pantry Targówek"},
     {"lat": 52.2900, "lon": 21.0500, "daily_capacity": 30, "categories": ["dairy", "produce"]}),
]

def _read(body: bytes):
    try:
        return json.loads(body or b"null")
    except ValueError:                   # e.g. a plain-text error page from the gateway
        return {"detail": body.decode("utf-8", "replace")[:200]}


def call(method, path, body=None, token=None, retries=15):
    """One API request. While a service is still starting after a rebuild, the gateway answers
    502/503/504 (or 404 before the route exists), so those are retried for up to 30 seconds."""
    for attempt in range(retries + 1):
        request = urllib.request.Request(API + path, method=method,
                                         data=json.dumps(body).encode() if body is not None else None)
        request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, _read(response.read())
        except urllib.error.HTTPError as error:
            status, data = error.code, _read(error.read())
            starting = status in (502, 503, 504) or (status == 404 and "page not found" in str(data))
            if not starting or attempt == retries:
                return status, data
        except urllib.error.URLError:
            if attempt == retries:
                raise
        if attempt == 0:
            print(f"  waiting for {path.split('?')[0]} to become available...")
        time.sleep(2)

def sign_in(account):
    status, _ = call("POST", "/auth/register", {**account, "password": PASSWORD})
    if status not in (201, 409):
        sys.exit(f"Could not register {account['email']}: HTTP {status}")
    status, body = call("POST", "/auth/login", {"email": account["email"], "password": PASSWORD})
    if status != 200:
        sys.exit(f"Could not sign in {account['email']} (HTTP {status}). "
                 "If the account already exists with another password, set DEMO_PASSWORD.")
    return body["access_token"]


def stock_event(token, product_id, type_, quantity, when=None, expiry=None):
    if quantity <= 0:
        return
    body = {"product_id": product_id, "type": type_, "quantity": quantity}
    if expiry:
        body["expiry_date"] = expiry.isoformat()
    if when:
        body["occurred_at"] = when.isoformat()
    status, response = call("POST", "/stock-events", body, token)
    if status != 201:
        sys.exit(f"{type_} failed with HTTP {status}: {response}")


def seed_product(token, name, category, shelf, usual, today_multiple, rng):
    status, product = call("POST", "/products", {"name": name, "category": category,
                                                 "unit": "item", "shelf_life_days": shelf}, token)
    if status != 201:
        sys.exit(f"Could not create {name}: HTTP {status}: {product}")
    today = date.today()
    for days_ago in range(HISTORY_DAYS, 0, -1):
        day = today - timedelta(days=days_ago)
        demand = max(1, round(usual * WEEKDAY_FACTOR[day.weekday()] * rng.uniform(0.85, 1.15)))
        delivered = round(demand * rng.uniform(1.05, 1.2))
        def at(hour, day=day):
            return datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc)
        stock_event(token, product["id"], "STOCK_IN", delivered, at(6), day + timedelta(days=shelf))
        stock_event(token, product["id"], "SALE", demand, at(15))
        stock_event(token, product["id"], "WASTE", delivered - demand, at(20))   # end of day: shelf cleared
    normal = round(usual * WEEKDAY_FACTOR[today.weekday()])
    stock_event(token, product["id"], "STOCK_IN", round(normal * today_multiple),
                expiry=today + timedelta(days=1))
    print(f"  {name}: {HISTORY_DAYS} days of history, today's delivery {round(normal * today_multiple)}")


def wait_for_alerts(token, expected):
    alerts = []
    for _ in range(30):
        time.sleep(2)
        _, alerts = call("GET", "/alerts?top=10", token=token)
        if len(alerts) >= expected:
            break
    return alerts


def main():
    publish_offers = "--publish-offers" in sys.argv
    status, _ = call("GET", "/offers")
    if status not in (200, 401):
        sys.exit(f"SurplusRoute is not reachable at {API} (HTTP {status}). Is `docker compose up` running?")

    print("Charities: accounts and profiles...")
    for person, profile in CHARITIES:
        account = {**person, "role": "charity_coordinator", "organisation_type": "charity"}
        token = sign_in(account)
        status, body = call("PUT", "/charities/me", {"name": person["organisation_name"], **profile}, token)
        if status != 200:
            sys.exit(f"Could not save the profile of {person['organisation_name']}: HTTP {status}: {body}")
        print(f"  {person['organisation_name']}: {profile['daily_capacity']} units/day, {', '.join(profile['categories'])}")

    for store in STORES:
        name = store["account"]["organisation_name"]
        token = sign_in(store["account"])
        rng = random.Random(store["seed"])     # same demo data every time
        _, existing = call("GET", "/products", token=token)
        existing_names = {p["name"] for p in existing}
        print(f"{name}: products and {HISTORY_DAYS} days of sales...")
        for product in store["products"]:
            if product[0] in existing_names:
                print(f"  {product[0]}: already exists, skipped")
                continue
            seed_product(token, *product, rng)
        expected = sum(1 for p in store["products"] if p[4] >= 2)
        alerts = wait_for_alerts(token, expected)
        print("  surplus alerts:")
        for a in alerts:
            print(f"    {a['name']:<22} stock {a['stock']:>4}  expected demand {a['expected_demand']:>6}"
                  f"  risk {round(a['score'] * 100)}%  ({a['forecast_method']})")
        if not alerts:
            print("    none yet - forecast-service may still be catching up")
        if publish_offers:
            products = {p["id"]: p for p in call("GET", "/products", token=token)[1]}
            _, offers = call("GET", "/offers", token=token)
            offered = {o["product_id"] for o in offers if o["status"] in ("AVAILABLE", "CLAIMED")}
            for a in alerts:
                if a["product_id"] in offered:
                    continue
                status, offer = call("POST", "/offers", {
                    "product_id": a["product_id"], "product_name": a["name"],
                    "category": products[a["product_id"]]["category"],
                    "quantity": max(1, round(a["expected_surplus"])),
                    "expiry_date": (date.today() + timedelta(days=1)).isoformat(),
                    "pickup_lat": store["pickup"][0], "pickup_lon": store["pickup"][1]}, token)
                print(f"    offered {offer['quantity']} x {a['name']}" if status == 201 else
                      f"    could not offer {a['name']}: HTTP {status}")

    print(f"\nDone. Open http://localhost:3000 and sign in, for example as anna@mkcafe.pl "
          f"or kasia@warsawfoodbank.pl (password: {PASSWORD}).")

if __name__ == "__main__":
    main()
