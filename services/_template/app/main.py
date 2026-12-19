"""Entry point of a SurplusRoute microservice.

Copy the _template folder to create a new service, then add routes.
Run locally with:  uvicorn app.main:app --reload --port 8000
"""
from fastapi import FastAPI

from app.config import settings

app = FastAPI(
    title=settings.service_name,
    version=settings.service_version,
    docs_url="/docs",
)


@app.get("/health", tags=["health"])
def health() -> dict:
    """Used by Docker, the API gateway and Consul to check the service is alive."""
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version}
