from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Job Buddy"
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = "sqlite:///./job_buddy.db"
    # Path to the triage rules; empty uses config/triage.yaml, else the example file.
    triage_config: str | None = None
    # Pause between requests to the same source, to respect its rate limits.
    sync_request_delay: float = 2.0
    cors_origins: list[str] = ["http://127.0.0.1:5173"]


settings = Settings()
