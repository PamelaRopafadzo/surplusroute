"""Tests use a fresh in-memory SQLite database and locally signed test tokens."""
import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["CONSUME_EVENTS"] = "false"

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import db as db_module
from app.events import get_publisher
from app.main import app


def make_token(role="manager", org="org-bakery", user="user-1"):
    payload = {"sub": user, "role": role, "org": org,
               "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(payload, 'test-secret', algorithm='HS256')}"}


class FakePublisher:
    """Records events instead of sending them to RabbitMQ."""

    def __init__(self):
        self.sent = []

    def publish(self, routing_key, payload):
        self.sent.append((routing_key, payload))


@pytest.fixture()
def publisher():
    return FakePublisher()


@pytest.fixture()
def client(publisher):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db_module.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[db_module.get_db] = override_get_db
    app.dependency_overrides[get_publisher] = lambda: publisher
    with TestClient(app) as c:
        c.session_factory = TestingSession
        yield c
    app.dependency_overrides.clear()
