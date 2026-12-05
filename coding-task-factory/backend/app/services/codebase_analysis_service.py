"""Service layer for running and persisting Phase 3 Codebase Analysis reports."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.codebase_analysis import CodebaseAnalysisRecord
from app.models.repository import Repository
from app.schemas.codebase_analysis import CodebaseAnalysisReport
from app.services.codebase_analyzer import CodebaseAnalysisEngine


class CodebaseAnalysisService:
    """Coordinate CodebaseAnalysisEngine execution and DB persistence."""

    def __init__(self, engine: CodebaseAnalysisEngine | None = None) -> None:
        self._engine = engine or CodebaseAnalysisEngine()

    def analyze_and_persist(
        self,
        db: Session,
        repository: Repository,
    ) -> CodebaseAnalysisReport:
        """Analyze an ingested repository read-only and save the report."""
        repo_path = Path(repository.storage_path)
        if not repo_path.exists() or not repo_path.is_dir():
            raise FileNotFoundError(
                f"Ingested repository workspace does not exist at '{repository.storage_path}'."
            )

        report = self._engine.analyze(
            repo_path,
            repository_id=repository.id,
            repository_name=repository.name,
            primary_language=repository.primary_language,
        )

        existing = db.scalar(
            select(CodebaseAnalysisRecord).where(
                CodebaseAnalysisRecord.repository_id == repository.id
            )
        )
        payload = report.model_dump(mode="json")

        if existing is None:
            record = CodebaseAnalysisRecord(
                repository_id=repository.id,
                report_json=payload,
            )
            db.add(record)
        else:
            existing.report_json = payload

        db.commit()
        return report

    def get_or_analyze(
        self,
        db: Session,
        repository: Repository,
    ) -> CodebaseAnalysisReport:
        """Return stored CodebaseAnalysisReport or compute it if not yet stored."""
        existing = db.scalar(
            select(CodebaseAnalysisRecord).where(
                CodebaseAnalysisRecord.repository_id == repository.id
            )
        )
        if existing is not None and existing.report_json:
            return CodebaseAnalysisReport.model_validate(existing.report_json)

        return self.analyze_and_persist(db, repository)
