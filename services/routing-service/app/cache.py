"""Travel-time matrices cached in Redis (M2, 6.6). If Redis is unavailable the service
still works: it just computes the matrix again."""
import hashlib
import json
import logging

import redis

from app.config import settings

log = logging.getLogger(__name__)


class MatrixCache:
    def __init__(self, client=None):
        self.client = client if client is not None else redis.Redis.from_url(
            settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)

    @staticmethod
    def key(mode: str, points: list[tuple[float, float]]) -> str:
        rounded = [(round(lat, 5), round(lon, 5)) for lat, lon in points]     # about 1 m
        return "matrix:" + hashlib.sha256(json.dumps([mode, rounded]).encode()).hexdigest()

    def get(self, key: str):
        try:
            raw = self.client.get(key)
            return json.loads(raw) if raw else None
        except Exception as exc:
            log.warning("Redis unavailable, not using cache: %s", exc)
            return None

    def set(self, key: str, value) -> None:
        try:
            self.client.set(key, json.dumps(value), ex=settings.cache_seconds)
        except Exception as exc:
            log.warning("Redis unavailable, result not cached: %s", exc)
