"""notification-service: live updates for dashboards and the charity map over WebSockets.

Run locally with:  uvicorn app.main:app --reload --port 8005
Connect from the browser:  new WebSocket("ws://localhost:8005/ws?token=<JWT>")
"""
import asyncio
from contextlib import asynccontextmanager

import jwt
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect, status

from app import consumer
from app.config import settings
from app.discovery import Registrar, traefik_tags
from app.hub import hub
from app.routing import Subscriber


# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags("notification", "PathPrefix(`/ws`)", strip_api=False))


@asynccontextmanager
async def lifespan(_: FastAPI):
    hub.loop = asyncio.get_running_loop()
    stop = consumer.start() if settings.consume_events else None
    registrar.start()
    yield
    registrar.stop()
    if stop:
        stop.set()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version,
            "connections": len(hub.connections)}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(...)) -> None:
    """Browsers cannot send an Authorization header on a WebSocket, so the JWT comes as ?token=."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.InvalidTokenError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    user = Subscriber(user_id=payload["sub"], role=payload["role"], organisation_id=payload["org"])
    await hub.connect(websocket, user)
    await websocket.send_json({"event_type": "connected", "data": {"role": user.role}})
    try:
        while True:
            await websocket.receive_text()   # keeps the connection open; clients may send pings
    except WebSocketDisconnect:
        hub.disconnect(websocket)
