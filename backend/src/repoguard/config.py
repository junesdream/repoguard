"""Application settings, read from environment variables or the .env file in the repo root."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Keys are optional so that tests and CI run without any secrets."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # SecretStr keeps the values out of logs and tracebacks.
    github_token: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    openrouter_model: str = "openai/gpt-6-luna"
    data_dir: Path = REPO_ROOT / "data"
    api_token: SecretStr | None = None  # without it, the API refuses every request
    allowed_repo: str = "junesdream/repoguard-demo"  # the only repo the API reviews


@lru_cache
def get_settings() -> Settings:
    return Settings()
