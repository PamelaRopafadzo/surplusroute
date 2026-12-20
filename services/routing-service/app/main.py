"""routing-service: travel times (Dijkstra, M2 6.6) and pickup routes (2-opt, M2 6.7).

Run locally with:  uvicorn app.main:app --reload --port 8007
"""
from contextlib import asynccontextmanager

import json

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session

from app import consumer, models
from app.auth import CurrentUser, current_user, require_roles
from app.cache import MatrixCache
from app.config import settings
from app.discovery import Registrar, traefik_tags
from app.db import Base, engine, get_db
from app.graph import load_network
from app.schemas import TravelTimeRequest, TravelTimeResponse

state: dict = {}


def get_network():
    if "network" not in state:
        state["network"] = load_network(settings.road_graph_path)
    return state["network"]


def get_cache() -> MatrixCache:
    if "cache" not in state:
        state["cache"] = MatrixCache()
    return state["cache"]


def travel_matrix(points, network, cache):
    """Minutes and road paths between points, from Redis when this set of points was asked before."""
    key = cache.key(network.mode, points)
    cached = cache.get(key)
    if cached is not None:
        return cached["minutes"], cached["paths"], True
    minutes, paths = network.matrix(points)
    cache.set(key, {"minutes": minutes, "paths": paths})
    return minutes, paths, False


# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags(
    "routing", "PathPrefix(`/api/travel-times`) || PathPrefix(`/api/routes`)"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    get_network()             # load the road network once at start-up
    stop = None
    if settings.consume_events:
        _thread, stop = consumer.start()
    registrar.start()
    yield
    registrar.stop()
    if stop:
        stop.set()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)


@app.get("/health", tags=["health"])
def health() -> dict:
    network = get_network()
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version,
            "travel_times": network.mode, "road_nodes": len(getattr(network, "nodes", []))}


@app.post("/travel-times", response_model=TravelTimeResponse, tags=["routing"])
def travel_times(body: TravelTimeRequest, _: CurrentUser = Depends(current_user),
                 network=Depends(get_network), cache: MatrixCache = Depends(get_cache)) -> TravelTimeResponse:
    """Travel minutes between every pair of points (row = from, column = to)."""
    minutes, _, cached = travel_matrix([(p.lat, p.lon) for p in body.points], network, cache)
    return TravelTimeResponse(minutes=minutes, mode=network.mode, cached=cached)


@app.get("/routes/me", tags=["routing"])
def my_route(db: Session = Depends(get_db),
             user: CurrentUser = Depends(require_roles("charity_coordinator"))) -> dict:
    """The signed-in charity's current pickup route (planned when it claims offers)."""
    stored = db.get(models.PlannedRoute, user.organisation_id)
    if stored is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No pickups to plan")
    return json.loads(stored.route_json)
