"""Shared Pytest fixtures for backend tests."""

from collections.abc import Generator
import os
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.database.session import create_db_engine, get_db
from app.main import create_app
from app.models.base import Base


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Provide isolated test settings using a temporary repository storage path."""
    return Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        repositories_storage_dir=tmp_path / "repositories",
        challenges_output_dir=tmp_path / "generated_challenges",
        allow_local_repo_import=True,
    )


@pytest.fixture()
def test_db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide an isolated SQLite database session per test."""
    db_file = tmp_path / "test_factory.db"
    engine = create_db_engine(database_url=f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(
    test_db_session: Session,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to isolated DB and settings."""
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield test_db_session

    def override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
