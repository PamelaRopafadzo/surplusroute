"""Platform admin: created from settings, never by self-registration."""
from sqlalchemy.orm import Session

from app import db as db_module
from app.seed import seed_admin

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "admin-test-password"


def _seed(email=ADMIN_EMAIL, password=ADMIN_PASSWORD):
    with Session(db_module.engine) as session:
        return seed_admin(session, email, password)


def _token(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password}).json()["access_token"]


def _register_store(client, email="anna@bakery.pl"):
    client.post("/auth/register", json={
        "email": email, "password": "password123", "full_name": "Anna", "role": "manager",
        "organisation_name": "Bakery", "organisation_type": "store"})


def test_seeded_admin_can_log_in(client):
    assert _seed() is True
    token = _token(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"] == "admin"


def test_seeding_twice_does_not_duplicate_or_reset(client):
    assert _seed() is True
    assert _seed(password="a-different-password") is False
    assert client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}).status_code == 200


def test_no_admin_without_settings(client):
    assert _seed(email=None, password=None) is False


def test_admin_lists_users_and_organisations(client):
    _seed()
    _register_store(client)
    headers = {"Authorization": f"Bearer {_token(client, ADMIN_EMAIL, ADMIN_PASSWORD)}"}
    users = client.get("/admin/users", headers=headers).json()
    assert {u["email"] for u in users} == {ADMIN_EMAIL, "anna@bakery.pl"}
    assert all("password_hash" not in u for u in users)
    orgs = {o["name"]: o for o in client.get("/admin/organisations", headers=headers).json()}
    assert orgs["Bakery"]["user_count"] == 1 and orgs["SurplusRoute platform"]["type"] == "platform"


def test_non_admin_gets_403(client):
    _register_store(client)
    headers = {"Authorization": f"Bearer {_token(client, 'anna@bakery.pl', 'password123')}"}
    assert client.get("/admin/users", headers=headers).status_code == 403
    assert client.get("/admin/organisations", headers=headers).status_code == 403


def test_admin_endpoints_need_a_token(client):
    assert client.get("/admin/users").status_code == 401
