"""Explicit server environment only; never discover runtime credentials."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    database_url: str = "postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough"
    app_secret: SecretStr = SecretStr("")
    session_ttl_hours: int = Field(default=24, ge=1, le=168)
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout_seconds: float = Field(default=30, gt=0, le=90)
    llm_output_mode: str = Field(default="json_schema", pattern=r"^(json_schema|json_object)$")
    embedding_base_url: str = ""
    embedding_api_key: SecretStr = SecretStr("")
    embedding_model: str = ""
    embedding_timeout_seconds: float = Field(default=10, gt=0, le=30)
    cors_origins: list[str] = ["http://127.0.0.1:3100", "http://localhost:3100"]
    fixtures_path: Path = ROOT / "fixtures" / "scenarios.json"
    worker_poll_seconds: float = 1
    worker_concurrency: int = Field(default=4, ge=1, le=8)
    job_max_attempts: int = 3
    rate_limit_per_minute: int = 60
    demo_sessions_per_minute: int = Field(default=10, ge=1, le=100)
    embed_workers: bool = False

    @property
    def llm_configured(self):
        return bool(self.llm_base_url and self.llm_model and self.llm_api_key.get_secret_value())

    @property
    def embedding_configured(self) -> bool:
        base = self.embedding_base_url or self.llm_base_url
        key = self.embedding_api_key.get_secret_value() or self.llm_api_key.get_secret_value()
        return bool(base and self.embedding_model and key)


settings = Settings()
