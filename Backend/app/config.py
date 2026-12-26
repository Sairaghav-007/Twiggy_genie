"""Application configuration via environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database: PostgreSQL in production/docker; local SQLite fallback if unset
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'twiggy_genie.db').as_posix()}"

    # JWT
    jwt_secret_key: str = "dev-twiggy-genie-secret-key-change-in-production-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # Confirmation & safety
    confirmation_ttl_seconds: int = 600
    high_value_threshold_inr: float = 2000.0

    # Gemini / LangGraph
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Server & MCP
    mcp_server_url: str = "http://127.0.0.1:8000/mcp"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Dataset
    dataset_dir: str = str(DEFAULT_DATASET_DIR)
    auto_seed: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_dataset_dir(self) -> Path:
        p = Path(self.dataset_dir)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
