"""Tests for configuration and AI provider abstraction."""

import pytest

from app.core.config import Settings
from app.services.ai_provider import AIRequest, get_ai_provider


def test_cors_origins_parses_comma_separated_string() -> None:
    settings = Settings(cors_origins="http://localhost:5173, https://example.com")
    assert settings.cors_origins == ["http://localhost:5173", "https://example.com"]


def test_database_url_accepts_postgresql_dsn() -> None:
    pg_url = "postgresql+psycopg://postgres:postgres@localhost:5432/task_factory"
    settings = Settings(database_url=pg_url)
    assert settings.database_url == pg_url


@pytest.mark.asyncio
async def test_unconfigured_ai_provider_raises_not_implemented() -> None:
    settings = Settings()
    provider = get_ai_provider(settings)

    assert provider.provider_name == "unconfigured"
    assert provider.is_configured() is False
    with pytest.raises(NotImplementedError):
        await provider.generate(AIRequest(prompt="test"))
