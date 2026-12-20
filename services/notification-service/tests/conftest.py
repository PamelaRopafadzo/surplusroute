import os

os.environ["JWT_SECRET"] = "test-secret"
os.environ["CONSUME_EVENTS"] = "false"

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.hub import hub
from app.main import app


def token(role="manager", org="org-bakery", user="user-1"):
    payload = {"sub": user, "role": role, "org": org,
               "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    return jwt.encode(payload, "test-secret", algorithm="HS256")


@pytest.fixture()
def client():
    hub.connections.clear()
    with TestClient(app) as c:
        yield c
