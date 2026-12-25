"""Settings, read from environment variables or the .env file at the repo root."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from pydantic import field_validator
from typing import Annotated

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    tavily_api_key: str = ""

    # Models, chosen 2026-12-25 after probing what the key can use (python -m ascend.llm.check_models).
    orchestrator_model: str = "gpt-6.1-terra"  # many short steps; cheap cached history
    writer_model: str = "gpt-6.2-sol"  # resume tailoring and claim checks: quality matters most
    utility_model: str = "gpt-6-luna"  # extraction, summaries, email sorting
    # Three model families, so graders do not share one model's blind spots.
    grader_models: Annotated[list[str], NoDecode] = ["gpt-6.1-terra", "gpt-5.4-mini", "gpt-4.1-mini"]

    # Agent limits
    max_steps: int = 30
    max_resume_versions: int = 4
    max_cost_usd: float = 0.50
    max_run_seconds: int = 480
    ceiling_margin: float = 0.5  # accept a resume whose median grade >= profile rating - this

    # Email refresh
    email_apply_confidence: float = 0.7  # below this a status change is only suggested
    max_emails_per_refresh: int = 40

    # API
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Paths
    data_dir: Path = ROOT / "data"
    storage_dir: Path = ROOT / "storage"
    database_url: str = ""

    @field_validator("grader_models", "cors_origins", mode="before")
    @classmethod
    def _split(cls, value):
        if isinstance(value, str):
            return [m.strip() for m in value.split(",") if m.strip()]
        return value

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.storage_dir / 'ascend.db').as_posix()}"

    @property
    def private_dir(self) -> Path:
        return self.data_dir / "private"

    @property
    def gmail_client_file(self) -> Path:
        """The OAuth desktop client downloaded from Google Cloud."""
        return self.private_dir / "gmail_client.json"

    @property
    def gmail_token_file(self) -> Path:
        return self.storage_dir / "gmail_token.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
