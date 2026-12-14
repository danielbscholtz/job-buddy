from pydantic import SecretStr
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
    # Gmail alerts: the OAuth client downloaded from Google Cloud (never committed)
    # and the senders searched for each site.
    gmail_client_secrets: str = "credentials.json"
    # First check for replies: how many days back to read.
    gmail_updates_first_days: int = 30
    gmail_linkedin_senders: list[str] = [
        "jobalerts-noreply@linkedin.com",
        "jobs-noreply@linkedin.com",
    ]
    gmail_glassdoor_senders: list[str] = ["noreply@glassdoor.com"]
    gmail_indeed_senders: list[str] = ["donotreply@jobalert.indeed.com", "alert@indeed.com"]
    # Automatic collection from every active source; 0 turns it off.
    sync_interval_hours: float = 4
    cors_origins: list[str] = ["http://127.0.0.1:5173"]
    # Optional Claude analysis of jobs that pass the rules (paid API, off by default).
    ai_triage_enabled: bool = False
    ai_model: str = "claude-haiku-5-5"
    ai_effort: str = "low"
    ai_max_jobs_per_run: int = 300
    ai_workers: int = 4
    # Empty: the SDK looks for `ant auth login` or ANTHROPIC_API_KEY in the environment.
    anthropic_api_key: SecretStr | None = None


settings = Settings()
