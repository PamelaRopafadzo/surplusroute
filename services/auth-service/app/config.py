"""auth-service settings, read from environment variables (or a .env file)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "auth-service"
    service_version: str = "0.1.0"
    database_url: str = "postgresql+psycopg://surplusroute:change-me@localhost:5432/auth_db"
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    # Platform admin, created on start-up if both are set (in .env, never in git).
    # Admins cannot self-register.
    admin_email: str | None = None
    admin_password: str | None = None


settings = Settings()
