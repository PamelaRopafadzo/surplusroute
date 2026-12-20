"""Consul registration (M6): the request body, the gateway tags, and staying quiet without Consul."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from app.discovery import Registrar, registration, traefik_tags


def test_registration_has_a_health_check_on_the_service():
    body = registration("demo-service", "demo-service", 8000, ["a"])
    assert body["ID"] == "demo-service-demo-service" and body["Port"] == 8000
    assert body["Check"]["HTTP"] == "http://demo-service:8000/health"
    assert body["Check"]["DeregisterCriticalServiceAfter"] == "1m"


def test_tags_describe_the_gateway_routes():
    tags = traefik_tags("offers", "PathPrefix(`/api/offers`)")
    assert "traefik.enable=true" in tags
    assert "traefik.http.routers.offers.rule=PathPrefix(`/api/offers`)" in tags
    assert "traefik.http.routers.offers.middlewares=strip-api@docker" in tags
    assert "traefik.http.routers.offers-health.rule=Path(`/api/health/offers`)" in tags
    assert all("strip-api" not in t for t in traefik_tags("ws", "PathPrefix(`/ws`)", strip_api=False))


def test_without_consul_nothing_happens():
    registrar = Registrar("demo-service", [], consul_url="")
    assert not registrar.enabled
    registrar.start()
    registrar.stop()                              # no error, no thread


def test_registers_and_deregisters_with_consul():
    calls = []

    class FakeConsul(BaseHTTPRequestHandler):
        def do_PUT(self):
            length = int(self.headers.get("Content-Length") or 0)
            calls.append((self.path, json.loads(self.rfile.read(length)) if length else None))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), FakeConsul)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    registrar = Registrar("demo-service", ["t"], consul_url=f"http://127.0.0.1:{server.server_port}",
                          address="demo-service", port=8000)
    assert registrar.register_once()
    registrar.stop()
    server.shutdown()
    assert calls[0][0] == "/v1/agent/service/register" and calls[0][1]["Name"] == "demo-service"
    assert calls[-1][0] == "/v1/agent/service/deregister/demo-service-demo-service"


def test_consul_down_is_not_an_error():
    assert Registrar("demo-service", [], consul_url="http://127.0.0.1:9").register_once() is False
