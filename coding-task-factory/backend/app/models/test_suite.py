"""SQLAlchemy ORM model for generated public, hidden, and regression test suites."""

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TestSuiteRecord(Base):
    """Persisted Phase 6 generated test suite, coverage, and mutation checks."""

    __tablename__ = "test_suites"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    challenge_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("challenges.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    test_framework: Mapped[str] = mapped_column(String(64), nullable=False)

    public_tests_dir: Mapped[str] = mapped_column(String(1024), nullable=False)
    hidden_tests_dir: Mapped[str] = mapped_column(String(1024), nullable=False)
    regression_tests_dir: Mapped[str] = mapped_column(String(1024), nullable=False)

    suite_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
