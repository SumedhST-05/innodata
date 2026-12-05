"""API endpoints for generating and reviewing AI coding challenges."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.models.test_suite import TestSuiteRecord
from app.models.validation_report import ValidationReportRecord
from app.schemas.challenge import (
    ChallengeCategory,
    ChallengeDetail,
    ChallengeDifficulty,
    ChallengeGenerateRequest,
    ChallengeGenerationResponse,
    ChallengeReviewRequest,
    ChallengeReviewStatus,
)
from app.schemas.reference_solution import (
    ReferenceSolutionGenerateRequest,
    ReferenceSolutionReport,
)
from app.schemas.test_suite import TestSuiteGenerateRequest, TestSuiteReport
from app.schemas.validation_report import ChallengeValidationRequest, ValidationReport
from app.services.challenge_generator import ChallengeGenerationService
from app.services.package_exporter import ChallengePackageExporter
from app.services.reference_solution_service import ReferenceSolutionService
from app.services.test_suite_service import TestSuiteService
from app.services.validation_engine import ChallengeValidationEngine

router = APIRouter(prefix="/challenges", tags=["challenges"])


def get_challenge_service(
    settings: Settings = Depends(get_settings),
) -> ChallengeGenerationService:
    """Construct ChallengeGenerationService with active application settings."""
    return ChallengeGenerationService(settings=settings)


def get_reference_solution_service(
    settings: Settings = Depends(get_settings),
) -> ReferenceSolutionService:
    """Construct ReferenceSolutionService with active application settings."""
    return ReferenceSolutionService(settings=settings)


def get_test_suite_service(
    settings: Settings = Depends(get_settings),
) -> TestSuiteService:
    """Construct TestSuiteService with active application settings."""
    return TestSuiteService(settings=settings)


def get_validation_engine(
    settings: Settings = Depends(get_settings),
) -> ChallengeValidationEngine:
    """Construct ChallengeValidationEngine using hardened DockerSandboxRunner."""
    return ChallengeValidationEngine(settings=settings)


@router.post(
    "/generate",
    response_model=ChallengeGenerationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate grounded coding challenges for an imported repository",
)
async def generate_challenges(
    payload: ChallengeGenerateRequest,
    db: Session = Depends(get_db),
    service: ChallengeGenerationService = Depends(get_challenge_service),
) -> ChallengeGenerationResponse:
    """Generate unique, schema-validated challenges using repository & codebase analysis."""
    repo = db.get(Repository, payload.repository_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{payload.repository_id}' not found.",
        )

    try:
        return await service.generate_challenges(db, repository=repo, request=payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=list[ChallengeDetail],
    summary="List generated coding challenges",
)
def list_challenges(
    repository_id: str | None = Query(default=None),
    status_filter: ChallengeReviewStatus | None = Query(default=None, alias="status"),
    difficulty: ChallengeDifficulty | None = Query(default=None),
    category: ChallengeCategory | None = Query(default=None),
    db: Session = Depends(get_db),
    service: ChallengeGenerationService = Depends(get_challenge_service),
) -> list[ChallengeDetail]:
    """Return persisted coding challenges filtered by repository, status, difficulty, or category."""
    return service.list_challenges(
        db,
        repository_id=repository_id,
        status=status_filter,
        difficulty=difficulty,
        category=category,
    )


@router.get(
    "/{challenge_id}",
    response_model=ChallengeDetail,
    summary="Get full coding challenge details and traceability metadata",
)
def get_challenge(
    challenge_id: str,
    db: Session = Depends(get_db),
) -> ChallengeDetail:
    """Return a single challenge with prompt, model metadata, and review state."""
    record = db.get(ChallengeRecord, challenge_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )
    return ChallengeGenerationService.to_detail(record)


@router.post(
    "/{challenge_id}/review",
    response_model=ChallengeDetail,
    summary="Approve or reject a generated coding challenge",
)
def review_challenge(
    challenge_id: str,
    payload: ChallengeReviewRequest,
    db: Session = Depends(get_db),
    service: ChallengeGenerationService = Depends(get_challenge_service),
) -> ChallengeDetail:
    """Record human review decision (approved or rejected) for a generated challenge."""
    record = db.get(ChallengeRecord, challenge_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )
    return service.review_challenge(db, record=record, review=payload)


@router.post(
    "/{challenge_id}/reference-solution",
    response_model=ReferenceSolutionReport,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and validate an isolated reference solution for an approved challenge",
)
async def generate_reference_solution(
    challenge_id: str,
    payload: ReferenceSolutionGenerateRequest | None = None,
    db: Session = Depends(get_db),
    service: ReferenceSolutionService = Depends(get_reference_solution_service),
) -> ReferenceSolutionReport:
    """Create an isolated copy of the repo, apply reference edits, and run validation."""
    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    repo = db.get(Repository, challenge.repository_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{challenge.repository_id}' not found.",
        )

    try:
        return await service.generate_and_validate(
            db,
            challenge=challenge,
            repository=repo,
            request=payload or ReferenceSolutionGenerateRequest(),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{challenge_id}/reference-solution",
    response_model=ReferenceSolutionReport,
    summary="Get stored reference solution and validation report for a challenge",
)
def get_reference_solution(
    challenge_id: str,
    db: Session = Depends(get_db),
) -> ReferenceSolutionReport:
    """Return the persisted reference implementation and validation report."""
    from sqlalchemy import select

    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    record = db.scalar(
        select(ReferenceSolutionRecord).where(
            ReferenceSolutionRecord.challenge_id == challenge_id
        )
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Reference solution for challenge '{challenge_id}' has not been generated.",
        )
    return ReferenceSolutionService.to_report(record)


@router.post(
    "/{challenge_id}/test-suite",
    response_model=TestSuiteReport,
    status_code=status.HTTP_201_CREATED,
    summary="Generate public, hidden, and regression test suites and verify against reference + mutant",
)
def generate_test_suite(
    challenge_id: str,
    payload: TestSuiteGenerateRequest | None = None,
    db: Session = Depends(get_db),
    service: TestSuiteService = Depends(get_test_suite_service),
) -> TestSuiteReport:
    """Generate separated public/hidden/regression tests and verify reference pass + mutant fail."""
    from sqlalchemy import select

    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    repo = db.get(Repository, challenge.repository_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{challenge.repository_id}' not found.",
        )

    ref_record = db.scalar(
        select(ReferenceSolutionRecord).where(
            ReferenceSolutionRecord.challenge_id == challenge_id
        )
    )
    if ref_record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Generate and validate the reference solution before generating test suites.",
        )

    try:
        return service.generate_and_verify(
            db,
            challenge=challenge,
            repository=repo,
            reference_record=ref_record,
            request=payload or TestSuiteGenerateRequest(),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{challenge_id}/test-suite",
    response_model=TestSuiteReport,
    summary="Get stored test suite report (hidden test contents excluded by default)",
)
def get_test_suite(
    challenge_id: str,
    include_hidden: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> TestSuiteReport:
    """Return stored test suite report; hidden test code is stripped unless include_hidden=true."""
    from sqlalchemy import select

    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    record = db.scalar(
        select(TestSuiteRecord).where(TestSuiteRecord.challenge_id == challenge_id)
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test suite for challenge '{challenge_id}' has not been generated.",
        )
    return TestSuiteService.to_report(record, include_hidden=include_hidden)


@router.post(
    "/{challenge_id}/validate",
    response_model=ValidationReport,
    status_code=status.HTTP_201_CREATED,
    summary="Run isolated Docker validation pipeline for reference or candidate solution",
)
def validate_challenge(
    challenge_id: str,
    payload: ChallengeValidationRequest | None = None,
    db: Session = Depends(get_db),
    engine: ChallengeValidationEngine = Depends(get_validation_engine),
) -> ValidationReport:
    """Execute the 10-step Docker validation pipeline and record the final validation report."""
    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    repo = db.get(Repository, challenge.repository_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{challenge.repository_id}' not found.",
        )

    return engine.validate(
        db,
        challenge=challenge,
        repository=repo,
        request=payload or ChallengeValidationRequest(),
    )


@router.get(
    "/{challenge_id}/validation-reports",
    response_model=list[ValidationReport],
    summary="List validation reports for a challenge",
)
def list_validation_reports(
    challenge_id: str,
    db: Session = Depends(get_db),
) -> list[ValidationReport]:
    """Return recorded Phase 7 validation reports newest first."""
    from sqlalchemy import select

    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    stmt = (
        select(ValidationReportRecord)
        .where(ValidationReportRecord.challenge_id == challenge_id)
        .order_by(ValidationReportRecord.created_at.desc())
    )
    records = db.scalars(stmt).all()
    return [ChallengeValidationEngine.to_report(rec) for rec in records]


@router.get(
    "/{challenge_id}/export",
    summary="Export reusable challenge package as ZIP (candidate-safe by default)",
)
def export_challenge_package(
    challenge_id: str,
    include_hidden: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Export starter codebase, task description, and tests as a downloadable ZIP."""
    challenge = db.get(ChallengeRecord, challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Challenge '{challenge_id}' not found.",
        )

    repo = db.get(Repository, challenge.repository_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{challenge.repository_id}' not found.",
        )

    exporter = ChallengePackageExporter(settings)
    zip_path = exporter.export_package(
        db,
        challenge=challenge,
        repository=repo,
        include_hidden=include_hidden,
    )
    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        filename=zip_path.name,
    )
