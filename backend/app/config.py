"""Runtime configuration loaded from environment variables / .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Application settings.

    Values are loaded from environment variables or a .env file at the repo root.
    """

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5", alias="OPENAI_MODEL")
    openai_base_url: str = Field(default="", alias="OPENAI_BASE_URL")
    max_tool_iterations: int = Field(default=12, alias="MAX_TOOL_ITERATIONS")

    # Google OAuth (for Gmail + Calendar). credentials.json is the OAuth client
    # config downloaded from Google Cloud Console. token.json is written after
    # the first successful auth flow.
    google_credentials_path: Path = Field(
        default=REPO_ROOT / "credentials.json", alias="GOOGLE_CREDENTIALS_PATH"
    )
    google_token_path: Path = Field(
        default=DATA_DIR / "token.json", alias="GOOGLE_TOKEN_PATH"
    )

    db_path: Path = Field(default=DATA_DIR / "agent.db", alias="AGENT_DB_PATH")

    host: str = Field(default="127.0.0.1", alias="AGENT_HOST")
    port: int = Field(default=8765, alias="AGENT_PORT")

    # Safety: commands run by `run_shell` must be explicitly allowed unless the
    # user toggles this on. Keep it False in production.
    allow_arbitrary_shell: bool = Field(default=False, alias="ALLOW_ARBITRARY_SHELL")


settings = Settings()
