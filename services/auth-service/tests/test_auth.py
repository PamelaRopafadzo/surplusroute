MANAGER = {
    "email": "anna@bakery.pl",
    "password": "s3cret-pass",
    "full_name": "Anna Nowak",
    "role": "manager",
    "organisation_name": "Praga Bakery",
    "organisation_type": "store",
}


def register(client, **changes):
    return client.post("/auth/register", json={**MANAGER, **changes})


def login(client, email=MANAGER["email"], password=MANAGER["password"]):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_register_returns_user_without_password(client):
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "anna@bakery.pl"
    assert body["role"] == "manager"
    assert "password" not in body and "password_hash" not in body


def test_duplicate_email_is_rejected(client):
    register(client)
    assert register(client, email="ANNA@bakery.pl").status_code == 409


def test_short_password_is_rejected(client):
    assert register(client, password="short").status_code == 422


def test_admin_cannot_self_register(client):
    assert register(client, role="admin").status_code == 422


def test_charity_coordinator_must_belong_to_charity(client):
    assert register(client, email="c@x.pl", role="charity_coordinator").status_code == 422


def test_login_returns_token(client):
    register(client)
    response = login(client)
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"].count(".") == 2  # header.payload.signature


def test_wrong_password_gives_401(client):
    register(client)
    assert login(client, password="wrong-password").status_code == 401


def test_unknown_email_gives_same_401(client):
    assert login(client, email="nobody@x.pl").json()["detail"] == "Invalid email or password"


def test_me_with_valid_token(client):
    register(client)
    token = login(client).json()["access_token"]
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["full_name"] == "Anna Nowak"


def test_me_without_token_gives_401(client):
    assert client.get("/auth/me").status_code == 401


def test_me_with_tampered_token_gives_401(client):
    register(client)
    token = login(client).json()["access_token"]
    tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401
