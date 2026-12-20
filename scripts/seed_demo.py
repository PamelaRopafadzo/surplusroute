"""Fill a running SurplusRoute with realistic demo data.

Creates demo accounts (store manager, store staff, two charities), six fresh
products for "MK Café Mokotów" and four weeks of daily deliveries, sales and
waste with a weekly pattern (busier Friday and Saturday). Today some products
get a large delivery that expires tomorrow, so forecast-service raises
surplus alerts for them on the store dashboard.

Run it with the Docker stack up:
    python scripts/seed_demo.py

Uses only the Python standard library. Safe to run twice: existing accounts
are signed in and products that already exist are skipped.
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

STORE = "MK Café Mokotów"
ACCOUNTS = [
    {"email": "anna@mkcafe.pl", "full_name": "Anna Kowalska", "role": "manager",
     "organisation_name": STORE, "organisation_type": "store"},
    {"email": "kasia@warsawfoodbank.pl", "full_name": "Kasia Nowak", "role": "charity_coordinator",
     "organisation_name": "Warsaw Food Bank", "organisation_type": "charity"},
    {"email": "marek@caritas-warszawa.pl", "full_name": "Marek Zieliński", "role": "charity_coordinator",
     "organisation_name": "Caritas Warszawa", "organisation_type": "charity"},
]

# name, category, shelf life (days), usual daily sales, today's delivery as a multiple of a normal day
PRODUCTS = [
    ("Rye bread", "bakery", 3, 30, 3.4),            # over-delivered: alert
    ("Butter croissant", "bakery", 2, 45, 1.0),      # normal
    ("Chicken wrap", "prepared_meals", 2, 18, 3.6),  # over-delivered: alert
    ("Strawberries 250 g", "produce", 3, 22, 1.1),   # normal
    ("Spinach quiche", "prepared_meals", 2, 12, 3.0),  # over-delivered: alert
    ("Fruit salad cup", "produce", 2, 16, 0.9),      # normal
]


def call(method, path, body=None, token=None):
    request = urllib.request.Request(API + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null")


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
        at = lambda hour: datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc)
        stock_event(token, product["id"], "STOCK_IN", delivered, at(6), day + timedelta(days=shelf))
        stock_event(token, product["id"], "SALE", demand, at(15))
        stock_event(token, product["id"], "WASTE", delivered - demand, at(20))   # end of day: shelf cleared
    normal = round(usual * WEEKDAY_FACTOR[today.weekday()])
    stock_event(token, product["id"], "STOCK_IN", round(normal * today_multiple),
                expiry=today + timedelta(days=1))
    print(f"  {name}: {HISTORY_DAYS} days of history, today's delivery {round(normal * today_multiple)}")


def main():
    rng = random.Random(42)   # same demo data every time
    status, _ = call("GET", "/offers")
    if status not in (200, 401):
        sys.exit(f"SurplusRoute is not reachable at {API} (HTTP {status}). Is `docker compose up` running?")
    print("Signing in demo accounts...")
    tokens = {a["email"]: sign_in(a) for a in ACCOUNTS}
    manager = tokens["anna@mkcafe.pl"]

    _, existing = call("GET", "/products", token=manager)
    existing_names = {p["name"] for p in existing}
    print(f"Creating products and {HISTORY_DAYS} days of sales for {STORE}...")
    for name, category, shelf, usual, multiple in PRODUCTS:
        if name in existing_names:
            print(f"  {name}: already exists, skipped")
            continue
        seed_product(manager, name, category, shelf, usual, multiple, rng)

    print("Waiting for forecast-service to process the events...")
    alerts = []
    for _ in range(30):
        time.sleep(2)
        _, alerts = call("GET", "/alerts?top=10", token=manager)
        if len(alerts) >= 3:
            break
    print(f"\nSurplus alerts for {STORE}:")
    for a in alerts:
        print(f"  {a['name']:<22} stock {a['stock']:>4}  expected demand {a['expected_demand']:>6}"
              f"  risk {round(a['score'] * 100)}%  ({a['forecast_method']})")
    if not alerts:
        print("  none yet - forecast-service may still be catching up; refresh the dashboard in a minute")
    print(f"\nDone. Sign in at http://localhost:3000 as anna@mkcafe.pl (password: {PASSWORD}).")


if __name__ == "__main__":
    main()
