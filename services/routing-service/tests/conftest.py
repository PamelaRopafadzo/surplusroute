"""Tests use a small road network built in memory, a dictionary instead of Redis and signed test tokens."""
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
from app import main
from app.graph import RoadNetwork

# A 3 x 3 grid of streets in central Warsaw, about 700 m apart; 1 minute per block,
# except the top row, which is a slow street (3 minutes per block).
LATS, LONS = [52.2300, 52.2363, 52.2426], [21.0000, 21.0103, 21.0206]
GRID_NODES = [[lat, lon] for lat in LATS for lon in LONS]


def _grid_edges():
    edges = []
    for r in range(3):
        for c in range(3):
            n = r * 3 + c
            if c < 2:
                minutes = 3 if r == 2 else 1
                edges += [[n, n + 1, minutes * 60], [n + 1, n, minutes * 60]]
            if r < 2:
                edges += [[n, n + 3, 60], [n + 3, n, 60]]
    return edges


GRID_EDGES = _grid_edges()


def make_token(role="charity_coordinator", org="org-foodbank", user="user-1"):
    payload = {"sub": user, "role": role, "org": org, "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(payload, 'test-secret', algorithm='HS256')}"}


class DictRedis:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key] = value


class DownRedis:
    def get(self, key):
        raise ConnectionError("Redis is down")

    def set(self, key, value, ex=None):
        raise ConnectionError("Redis is down")


@pytest.fixture()
def grid():
    return RoadNetwork(GRID_NODES, GRID_EDGES, "test grid")


class FakePublisher:
    def __init__(self):
        self.sent = []

    def publish(self, routing_key, payload):
        self.sent.append((routing_key, payload))


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db_module.Base.metadata.create_all(engine)
    db_module.engine = engine
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def client(grid, session_factory):
    from app.cache import MatrixCache

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    main.state.clear()
    main.state["network"] = grid
    main.state["cache"] = MatrixCache(DictRedis())
    main.app.dependency_overrides[db_module.get_db] = override_get_db
    with TestClient(main.app) as c:
        c.session_factory = session_factory
        yield c
    main.app.dependency_overrides.clear()
    main.state.clear()
