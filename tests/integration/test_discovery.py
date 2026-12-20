"""Service discovery (M6): every service registers itself in Consul with a passing health
check, and the gateway routes come from those registrations.

Talks to Consul directly (port 8500, published by docker compose); CONSUL_URL changes it.
"""
import os

import httpx
import pytest

from tests.integration.conftest import SERVICES, wait_until

CONSUL = os.environ.get("CONSUL_URL", "http://localhost:8500").rstrip("/")


@pytest.fixture(scope="module")
def consul():
    try:
        httpx.get(f"{CONSUL}/v1/status/leader", timeout=3)
    except httpx.TransportError:
        pytest.skip(f"Consul is not reachable at {CONSUL}")
    return httpx.Client(base_url=CONSUL, timeout=5)


def _passing(consul, service):
    return consul.get(f"/v1/health/service/{service}-service", params={"passing": "true"}).json()


@pytest.mark.parametrize("service", SERVICES)
def test_service_is_registered_and_healthy(consul, service):
    instances = wait_until(lambda: _passing(consul, service), timeout=30)
    assert instances, f"{service}-service has no healthy instance in Consul"
    registered = instances[0]["Service"]
    assert registered["Port"] == 8000
    assert "traefik.enable=true" in registered["Tags"]


def test_gateway_routes_come_from_consul(consul):
    tags = _passing(consul, "donation")[0]["Service"]["Tags"]
    assert "traefik.http.routers.donation.rule=PathPrefix(`/api/offers`)" in tags
