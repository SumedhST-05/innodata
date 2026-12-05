"""Repository ingestion and static analysis API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.repository import Repository
from app.schemas.codebase_analysis import CodebaseAnalysisReport
from app.schemas.repository import (
    RepositoryAnalysis,
    RepositoryImportRequest,
    RepositoryImportResponse,
    RepositorySummary,
)
from app.services.codebase_analysis_service import CodebaseAnalysisService
from app.services.repository_ingestion import RepositoryIngestionService
from app.services.repository_security import IngestionError

router = APIRouter(prefix="/repositories", tags=["repositories"])


def get_ingestion_service(
    settings: Settings = Depends(get_settings),
) -> RepositoryIngestionService:
    """Construct repository ingestion service for the active configuration."""
    return RepositoryIngestionService(settings=settings)


def get_codebase_analysis_service() -> CodebaseAnalysisService:
    """Construct Phase 3 codebase analysis service."""
    return CodebaseAnalysisService()


def _get_repository_or_404(db: Session, repository_id: str) -> Repository:
    record = db.get(Repository, repository_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return record


@router.post(
    "/import",
    response_model=RepositoryImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Import and analyze a repository",
)
async def import_repository(
    request: Request,
    db: Session = Depends(get_db),
    service: RepositoryIngestionService = Depends(get_ingestion_service),
) -> RepositoryImportResponse:
    """Import a repository via GitHub URL, ZIP archive upload, or local path."""
    content_type = (request.headers.get("content-type") or "").lower()

    try:
        if "multipart/form-data" in content_type:
            form = await request.form()
            raw_file = form.get("file")
            raw_source_type = form.get("source_type")
            raw_source = form.get("source")
            raw_name = form.get("name")
            name = str(raw_name).strip() if raw_name else None

            if isinstance(raw_file, StarletteUploadFile):
                return await service.import_zip_upload(
                    db,
                    upload_file=raw_file,  # type: ignore[arg-type]
                    name=name,
                )

            source_type = str(raw_source_type).strip() if raw_source_type else ""
            source = str(raw_source).strip() if raw_source else ""
            if source_type == "github_url":
                return service.import_github_url(db, url=source, name=name)
            if source_type == "local_path":
                return service.import_local_path(db, local_path=source, name=name)

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide a ZIP 'file' or a valid 'source_type' ('github_url' | 'local_path') and 'source'.",
            )

        body = await request.json()
        payload = RepositoryImportRequest.model_validate(body)
        if payload.source_type == "github_url":
            return service.import_github_url(db, url=payload.source, name=payload.name)
        return service.import_local_path(db, local_path=payload.source, name=payload.name)

    except IngestionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=list[RepositorySummary],
    summary="List imported repositories",
)
def list_repositories(db: Session = Depends(get_db)) -> list[RepositorySummary]:
    """Return all imported repositories ordered newest first."""
    stmt = select(Repository).order_by(Repository.created_at.desc())
    records = db.scalars(stmt).all()
    return [RepositoryIngestionService.to_summary(record) for record in records]


@router.get(
    "/{repository_id}",
    response_model=RepositorySummary,
    summary="Get repository summary",
)
def get_repository(
    repository_id: str,
    db: Session = Depends(get_db),
) -> RepositorySummary:
    """Return summary metadata for a specific imported repository."""
    record = _get_repository_or_404(db, repository_id)
    return RepositoryIngestionService.to_summary(record)


@router.get(
    "/{repository_id}/analysis",
    response_model=RepositoryAnalysis,
    summary="Get full repository static analysis metadata",
)
def get_repository_analysis(
    repository_id: str,
    db: Session = Depends(get_db),
) -> RepositoryAnalysis:
    """Return full JSON analysis metadata for a specific repository."""
    record = _get_repository_or_404(db, repository_id)
    return RepositoryAnalysis.model_validate(record.metadata_json)


@router.post(
    "/{repository_id}/codebase-analysis",
    response_model=CodebaseAnalysisReport,
    summary="Run architectural and extension analysis on an imported repository",
)
def run_codebase_analysis(
    repository_id: str,
    db: Session = Depends(get_db),
    service: CodebaseAnalysisService = Depends(get_codebase_analysis_service),
) -> CodebaseAnalysisReport:
    """Analyze repository architecture, dependencies, tests, and extension opportunities."""
    record = _get_repository_or_404(db, repository_id)
    try:
        return service.analyze_and_persist(db, record)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{repository_id}/codebase-analysis",
    response_model=CodebaseAnalysisReport,
    summary="Get stored architectural and extension analysis report",
)
def get_codebase_analysis(
    repository_id: str,
    db: Session = Depends(get_db),
    service: CodebaseAnalysisService = Depends(get_codebase_analysis_service),
) -> CodebaseAnalysisReport:
    """Return stored Phase 3 codebase analysis report or compute it if not yet stored."""
    record = _get_repository_or_404(db, repository_id)
    try:
        return service.get_or_analyze(db, record)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
