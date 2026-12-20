"""Keeps track of open WebSocket connections and pushes events to the right ones.

Each delivery is O(c) for c open connections: every connection is checked
against the routing rules once.
"""
import asyncio
import logging

from fastapi import WebSocket

from app.routing import Subscriber, should_receive

log = logging.getLogger(__name__)


class Hub:
    def __init__(self) -> None:
        self.connections: dict[WebSocket, Subscriber] = {}
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, websocket: WebSocket, user: Subscriber) -> None:
        await websocket.accept()
        self.connections[websocket] = user

    def disconnect(self, websocket: WebSocket) -> None:
        self.connections.pop(websocket, None)

    async def dispatch(self, event: dict) -> int:
        """Send the event to every connection allowed to see it. Returns how many received it."""
        delivered = 0
        for websocket, user in list(self.connections.items()):
            if not should_receive(event, user):
                continue
            try:
                await websocket.send_json(event)
                delivered += 1
            except Exception:              # client went away without closing cleanly
                self.disconnect(websocket)
        return delivered

    def dispatch_from_thread(self, event: dict) -> None:
        """Called by the RabbitMQ consumer thread; hands the event to the web server's event loop."""
        if self.loop is None:
            log.warning("No event loop yet; dropping %s", event.get("event_type"))
            return
        asyncio.run_coroutine_threadsafe(self.dispatch(event), self.loop)


hub = Hub()
