"""SQLAlchemy ORM model for Phase 7 validation execution reports."""

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ValidationReportRecord(Base):
    """Persisted Phase 7 validation report for a challenge or candidate submission."""

    __tablename__ = "validation_reports"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    challenge_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("challenges.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, default="reference")
    overall_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    original_repo_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reference_impl_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    syntax_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    baseline_tests_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    public_tests_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hidden_tests_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    regression_tests_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    total_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
