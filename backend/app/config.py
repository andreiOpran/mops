from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://stb:stb@localhost:5432/stb"

    # Accounts. The default secret is for local development only: set
    # JWT_SECRET to a long random value anywhere else.
    jwt_secret: str = "dev-only-secret-change-me-in-production-0123456789"
    access_token_minutes: int = 15
    session_days: int = 7
    # The refresh cookie travels over HTTPS only; off for local http.
    cookie_secure: bool = False

    # API requests per IP address and minute (the web app uses the same API).
    rate_limit_per_minute: int = 120


settings = Settings()
