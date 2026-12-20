"""routing-service: travel times (Dijkstra, M2 6.6) and pickup routes (2-opt, M2 6.7).

Run locally with:  uvicorn app.main:app --reload --port 8007
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.auth import CurrentUser, current_user
from app.cache import MatrixCache
from app.config import settings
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


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_network()             # load the road network once at start-up
    yield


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
