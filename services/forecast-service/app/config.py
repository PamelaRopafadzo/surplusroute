"""forecast-service settings, read from environment variables (or a .env file)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "forecast-service"
    service_version: str = "0.1.0"
    alert_threshold: float = 0.3      # risk score from which a product is flagged as surplus
    database_url: str = "postgresql+psycopg://surplusroute:change-me@localhost:5432/forecast_db"
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    rabbitmq_url: str = "amqp://surplusroute:change-me@localhost:5672/"
    events_exchange: str = "surplus.events"
    consume_events: bool = True       # set to false to run the API without RabbitMQ
    history_days: int = 56            # sales history used for forecasting (8 weeks)


settings = Settings()
