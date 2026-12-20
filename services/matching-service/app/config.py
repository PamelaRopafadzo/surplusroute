"""matching-service settings, read from environment variables (or a .env file)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "matching-service"
    service_version: str = "0.1.0"
    database_url: str = "postgresql+psycopg://surplusroute:change-me@localhost:5432/matching_db"
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    rabbitmq_url: str = "amqp://surplusroute:change-me@localhost:5672/"
    events_exchange: str = "surplus.events"
    consume_events: bool = True       # set to false to run the API without RabbitMQ
    radius_km: float = 15.0           # charities further than this from the pickup point are not considered
    max_candidates: int = 5           # K nearest compatible charities per offer (edges in the flow network)


settings = Settings()
