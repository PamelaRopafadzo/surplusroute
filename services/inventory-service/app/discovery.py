"""Service discovery with Consul (M6).

On start-up the service registers itself in Consul's catalog: its name, its
address on the Docker network, a health check (Consul calls /health every 5
seconds) and its gateway routes as tags. Traefik reads the catalog and routes
only to instances whose health check passes, so a stopped or broken service
disappears from the gateway by itself and a second instance would be picked
up without changing any configuration.

Registration repeats every 10 seconds, so a restarted Consul (it keeps no
state in development mode) is filled again within seconds. On shutdown the
service removes itself. Without CONSUL_URL (tests, running on its own) this
module does nothing.
"""
import json
import logging
import os
import threading
import urllib.error
import urllib.request

log = logging.getLogger(__name__)
REFRESH_SECONDS = 10


def traefik_tags(router: str, rule: str, strip_api: bool = True) -> list[str]:
    """Gateway routes as Consul tags: the service's own paths, plus /api/health/<router> -> /health."""
    tags = ["traefik.enable=true",
            f"traefik.http.routers.{router}.rule={rule}",
            f"traefik.http.routers.{router}-health.rule=Path(`/api/health/{router}`)",
            f"traefik.http.routers.{router}-health.middlewares={router}-health",
            f"traefik.http.middlewares.{router}-health.replacepath.path=/health"]
    if strip_api:      # /api/offers -> /offers; the middleware is defined once, on the frontend container
        tags.append(f"traefik.http.routers.{router}.middlewares=strip-api@docker")
    return tags


def registration(name: str, address: str, port: int, tags: list[str]) -> dict:
    """The body of Consul's PUT /v1/agent/service/register."""
    return {"ID": f"{name}-{address}", "Name": name, "Address": address, "Port": port, "Tags": tags,
            "Check": {"HTTP": f"http://{address}:{port}/health", "Interval": "5s", "Timeout": "2s",
                      "DeregisterCriticalServiceAfter": "1m"}}


class Registrar:
    def __init__(self, name: str, tags: list[str], consul_url: str | None = None,
                 address: str | None = None, port: int | None = None):
        self.consul_url = (consul_url if consul_url is not None else os.environ.get("CONSUL_URL", "")).rstrip("/")
        self.body = registration(name, address or os.environ.get("SERVICE_ADDRESS", name),
                                 port or int(os.environ.get("SERVICE_PORT", "8000")), tags)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.consul_url)

    def _put(self, path: str, body: dict | None = None) -> None:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.consul_url + path, data=data, method="PUT",
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=3):
            pass

    def register_once(self) -> bool:
        try:
            self._put("/v1/agent/service/register", self.body)
            return True
        except (urllib.error.URLError, OSError) as exc:
            log.warning("Consul not reachable (%s); retrying in %s s", exc, REFRESH_SECONDS)
            return False

    def _run(self) -> None:
        registered = False
        while not self._stop.is_set():
            ok = self.register_once()
            if ok and not registered:
                log.info("Registered %s in Consul", self.body["ID"])
            registered = ok
            self._stop.wait(REFRESH_SECONDS)

    def start(self) -> None:
        if not self.enabled:
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="consul-registrar")
        self._thread.start()

    def stop(self) -> None:
        if not self.enabled:
            return
        self._stop.set()
        try:
            self._put(f"/v1/agent/service/deregister/{self.body['ID']}")
        except (urllib.error.URLError, OSError):
            pass
