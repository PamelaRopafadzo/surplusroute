"""routing-service settings, read from environment variables (or a .env file)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "routing-service"
    service_version: str = "0.1.0"
    database_url: str = "postgresql+psycopg://surplusroute:change-me@localhost:5432/routing_db"
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    rabbitmq_url: str = "amqp://surplusroute:change-me@localhost:5672/"
    events_exchange: str = "surplus.events"
    redis_url: str = "redis://localhost:6379/0"
    consume_events: bool = True
    road_graph_path: Path = Path(__file__).resolve().parents[1] / "data" / "warsaw_roads.json.gz"
    cache_seconds: int = 24 * 3600            # the road network rarely changes


settings = Settings()
