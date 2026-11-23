"""Environment-only configuration. No credential auto-discovery."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout_seconds: float = Field(default=12, ge=0.1, le=30)
    provider_label: str = "Nhà cung cấp AI đã cấu hình"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    max_concurrent_work: int = Field(default=3, ge=1, le=16)
    rate_limit_per_minute: int = Field(default=30, ge=1, le=1000)
    request_timeout_seconds: float = Field(default=40, ge=1, le=120)
    demo_data_path: Path = ROOT / "data" / "demo_cases.json"

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_base_url and self.llm_model and self.llm_api_key.get_secret_value())


settings = Settings()
