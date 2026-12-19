from tests.conftest import make_token

MANAGER = make_token("manager")
STAFF = make_token("staff", user="user-2")
OTHER_SHOP = make_token("manager", org="org-other", user="user-3")
BREAD = {"name": "Sourdough bread", "category": "bakery", "unit": "loaf", "shelf_life_days": 3}


def create_bread(client):
    return client.post("/products", json=BREAD, headers=MANAGER).json()["id"]


def event(client, product_id, type_, qty, headers=MANAGER, expiry="2027-01-10"):
    body = {"product_id": product_id, "type": type_, "quantity": qty}
    if expiry:
        body["expiry_date"] = expiry
    return client.post("/stock-events", json=body, headers=headers)


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_manager_creates_product(client):
    response = client.post("/products", json=BREAD, headers=MANAGER)
    assert response.status_code == 201
    assert response.json()["name"] == "Sourdough bread"


def test_request_without_token_is_rejected(client):
    assert client.post("/products", json=BREAD).status_code == 401


def test_staff_cannot_create_products(client):
    assert client.post("/products", json=BREAD, headers=STAFF).status_code == 403


def test_products_are_separated_by_organisation(client):
    create_bread(client)
    assert len(client.get("/products", headers=MANAGER).json()) == 1
    assert client.get("/products", headers=OTHER_SHOP).json() == []


def test_staff_records_sale_stored_as_negative(client):
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 50)
    response = event(client, product_id, "SALE", 8, headers=STAFF, expiry=None)
    assert response.status_code == 201
    assert response.json()["quantity"] == -8


def test_stock_in_requires_expiry_date(client):
    product_id = create_bread(client)
    assert event(client, product_id, "STOCK_IN", 50, expiry=None).status_code == 422


def test_quantity_must_be_positive(client):
    product_id = create_bread(client)
    assert event(client, product_id, "SALE", 0).status_code == 422


def test_cannot_record_events_for_another_shops_product(client):
    product_id = create_bread(client)
    assert event(client, product_id, "SALE", 1, headers=OTHER_SHOP).status_code == 404


def test_events_are_listed_in_order(client):
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 50)
    event(client, product_id, "SALE", 8, expiry=None)
    event(client, product_id, "WASTE", 2, expiry=None)
    events = client.get(f"/products/{product_id}/events", headers=MANAGER).json()
    assert [e["quantity"] for e in events] == [50, -8, -2]
