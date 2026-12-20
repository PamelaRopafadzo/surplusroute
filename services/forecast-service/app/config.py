"""Service settings, read from environment variables (or a .env file).

Every SurplusRoute service uses the same pattern: settings live outside
the code, so the same image can run locally, in Docker and in the cloud.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "forecast-service"
    service_version: str = "0.1.0"
    alert_threshold: float = 0.3      # risk score from which a product is flagged as surplus
    database_url: str = "postgresql://surplusroute:change-me@localhost:5432/postgres"
    rabbitmq_url: str = "amqp://surplusroute:change-me@localhost:5672/"
    redis_url: str = "redis://localhost:6379/0"


settings = Settings()
