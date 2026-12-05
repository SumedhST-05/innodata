"""SQLAlchemy ORM model for generated and validated reference solutions."""

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ReferenceSolutionRecord(Base):
    """Persisted Phase 5 reference implementation, Git patch, and test report."""

    __tablename__ = "reference_solutions"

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
    workspace_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    base_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)

    changed_files: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    added_functions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    modified_functions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    unintended_changes: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )

    patch_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    git_patch: Mapped[str] = mapped_column(Text, nullable=False, default="")
    execution_results: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    known_limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    ai_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    ai_model: Mapped[str] = mapped_column(String(128), nullable=False)
    implementation_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
