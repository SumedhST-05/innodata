"""Application configuration and environment variable management."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Coding Task Factory"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    host: str = "0.0.0.0"
    port: int = 8000

    # Comma-separated list or JSON array of allowed origins
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]

    # SQLite by default; supports PostgreSQL URLs (e.g. postgresql+psycopg://user:pass@host:5432/db)
    database_url: str = "sqlite:///./coding_task_factory.db"
    database_echo: bool = False

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["text", "json"] = "text"

    # Provider-independent AI settings
    ai_provider: str = "unconfigured"
    ai_model: str = ""
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_timeout_seconds: int = 60

    # Storage & sandbox configuration
    challenges_output_dir: Path = Path("../generated_challenges")
    repositories_storage_dir: Path = Path("./data/repositories")
    docker_sandbox_image: str = "coding-task-factory-sandbox:latest"
    sandbox_cpu_limit: str = "1.0"
    sandbox_memory_limit: str = "512m"
    sandbox_pids_limit: int = 128
    sandbox_timeout_seconds: int = 60
    sandbox_user: str = "10001:10001"

    # Repository ingestion & security limits
    allow_local_repo_import: bool = True
    allowed_local_repo_roots: list[str] = []
    max_upload_size_bytes: int = 50 * 1024 * 1024  # 50 MB
    max_extracted_size_bytes: int = 200 * 1024 * 1024  # 200 MB
    max_archive_files: int = 5000
    git_clone_timeout_seconds: int = 60

    @field_validator("cors_origins", "allowed_local_repo_roots", mode="before")
    @classmethod
    def parse_csv_list(cls, value: object) -> object:
        """Allow comma-separated lists in environment variables."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return value
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
