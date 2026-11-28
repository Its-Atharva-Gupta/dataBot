"""Settings, read from environment variables and the project-root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    planner_provider: Literal["deepseek", "openai_compatible", "rules"] = "deepseek"
    planner_model: str = "deepseek-flash"
    planner_timeout_seconds: float = 15.0
    # DeepSeek only: how long the model thinks before answering. Measured on the samples: planning at
    # "low" takes about 5 s and gives plans the validator rarely has to fix; "off" is faster but the
    # plans need many fixes. The summary is only rewording checked figures, so it runs with thinking off
    # (about 1.5 s); thinking there made replies slow and long enough to be cut off.
    planner_thinking: Literal["off", "low", "high", "max"] = "low"

    summary_provider: Literal["deepseek", "groq", "anthropic", "template"] = "deepseek"
    summary_model: str = "deepseek-flash"
    summary_timeout_seconds: float = 12.0
    summary_thinking: Literal["off", "low", "high", "max"] = "off"

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    openai_compatible_api_key: str = ""
    openai_compatible_base_url: str = ""

    max_upload_mb: int = 10
    max_rows: int = 50_000
    dataset_ttl_minutes: int = 60
    ai_daily_cap: int = 500
    trust_proxy: bool = False

    # Built front end, served by FastAPI in production (the Docker image).
    static_dir: Path = ROOT / "frontend" / "dist"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
