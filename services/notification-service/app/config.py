"""notification-service settings, read from environment variables (or a .env file)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "notification-service"
    service_version: str = "0.1.0"
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    rabbitmq_url: str = "amqp://surplusroute:change-me@localhost:5672/"
    events_exchange: str = "surplus.events"
    consume_events: bool = True


settings = Settings()
