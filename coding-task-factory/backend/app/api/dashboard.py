"""Dashboard metrics, benchmark analytics, safe settings, and global list endpoints."""

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import check_database_health, get_db
from app.execution.docker_runner import DockerSandboxRunner
from app.models.benchmark_experiment import BenchmarkExperimentRecord
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.models.test_suite import TestSuiteRecord
from app.models.validation_report import ValidationReportRecord
from app.schemas.benchmark import BenchmarkExperimentReport, BenchmarkRunRequest
from app.schemas.dashboard import (
    BenchmarkReport,
    CountBreakdown,
    DashboardMetrics,
    SafeRuntimeSettings,
)
from app.schemas.reference_solution import ReferenceSolutionReport
from app.schemas.test_suite import TestSuiteReport
from app.schemas.validation_report import ValidationReport
from app.services.benchmark_engine import BenchmarkEvaluationEngine
from app.services.reference_solution_service import ReferenceSolutionService
from app.services.test_suite_service import TestSuiteService
from app.services.validation_engine import ChallengeValidationEngine

router = APIRouter(tags=["dashboard"])


@router.get(
    "/dashboard/metrics",
    response_model=DashboardMetrics,
    summary="Get real platform metrics computed from persisted database records",
)
def get_dashboard_metrics(db: Session = Depends(get_db)) -> DashboardMetrics:
    """Compute real counts, validation success rate, and generation timing from DB."""
    repos = db.scalars(select(Repository)).all()
    challenges = db.scalars(select(ChallengeRecord)).all()
    refs = db.scalars(select(ReferenceSolutionRecord)).all()
    suites = db.scalars(select(TestSuiteRecord)).all()
    validations = db.scalars(select(ValidationReportRecord)).all()

    durations = [
        float(ch.generation_params["generation_duration_ms"])
        for ch in challenges
        if ch.generation_params and isinstance(ch.generation_params.get("generation_duration_ms"), (int, float))
    ]
    avg_gen_ms = round(sum(durations) / len(durations), 2) if durations else None

    # Latest validation per challenge for challenge-level validated/failed counts
    latest_by_challenge: dict[str, ValidationReportRecord] = {}
    for v in sorted(validations, key=lambda item: item.created_at):
        latest_by_challenge[v.challenge_id] = v

    validated_challenges = sum(
        1 for v in latest_by_challenge.values() if v.overall_status == "passed"
    )
    failed_validation_challenges = sum(
        1
        for v in latest_by_challenge.values()
        if v.overall_status in {"failed", "partially_passed", "invalid_challenge", "execution_error"}
    )
    rejected_only = sum(
        1
        for ch in challenges
        if ch.status == "rejected" and ch.id not in latest_by_challenge
    )

    passed_runs = sum(1 for v in validations if v.overall_status == "passed")
    success_rate = (
        round((passed_runs / len(validations)) * 100.0, 2) if validations else None
    )

    return DashboardMetrics(
        total_repositories=len(repos),
        challenges_generated=len(challenges),
        challenges_approved=sum(1 for c in challenges if c.status == "approved"),
        challenges_rejected=sum(1 for c in challenges if c.status == "rejected"),
        challenges_pending_review=sum(1 for c in challenges if c.status == "pending_review"),
        reference_solutions_validated=sum(1 for r in refs if r.status == "validated"),
        test_suites_validated=sum(1 for s in suites if s.status == "validated"),
        validation_runs_total=len(validations),
        challenges_validated=validated_challenges,
        failed_challenges=failed_validation_challenges + rejected_only,
        validation_success_rate=success_rate,
        average_generation_time_ms=avg_gen_ms,
    )


@router.get(
    "/analytics/benchmarks",
    response_model=BenchmarkReport,
    summary="Compute real challenge diversity, reliability, reproducibility, and test effectiveness",
)
def get_benchmark_report(db: Session = Depends(get_db)) -> BenchmarkReport:
    """Aggregate real benchmark quality indicators across generated challenges and runs."""
    challenges = db.scalars(select(ChallengeRecord)).all()
    refs = db.scalars(select(ReferenceSolutionRecord)).all()
    suites = db.scalars(select(TestSuiteRecord)).all()
    validations = db.scalars(select(ValidationReportRecord)).all()

    total_ch = len(challenges)
    unique_fps = {c.content_fingerprint for c in challenges if c.content_fingerprint}
    seeded = sum(
        1
        for c in challenges
        if c.generation_params and c.generation_params.get("seed") is not None
    )

    diff_counts = Counter(c.difficulty for c in challenges)
    cat_counts = Counter(c.category for c in challenges)
    lang_counts = Counter(c.programming_language for c in challenges)
    modules_set = {
        mod
        for c in challenges
        for mod in (c.challenge_json or {}).get("relevant_modules", [])
    }

    cov_values = []
    mutants_caught = 0
    starter_failed = 0
    starter_reg_passed = 0
    for s in suites:
        sj = s.suite_json or {}
        cov = sj.get("coverage_report", {})
        if cov.get("measured") and isinstance(cov.get("coverage_percent"), (int, float)):
            cov_values.append(float(cov["coverage_percent"]))
        mut = sj.get("mutation_verification", {})
        if mut.get("buggy_mutant_detected"):
            mutants_caught += 1
        if mut.get("starter_feature_tests_failed"):
            starter_failed += 1
        if mut.get("starter_regression_tests_passed"):
            starter_reg_passed += 1

    ref_rate = (
        round((sum(1 for r in refs if r.status == "validated") / len(refs)) * 100.0, 2)
        if refs
        else None
    )
    suite_rate = (
        round((sum(1 for s in suites if s.status == "validated") / len(suites)) * 100.0, 2)
        if suites
        else None
    )
    val_rate = (
        round((sum(1 for v in validations if v.overall_status == "passed") / len(validations)) * 100.0, 2)
        if validations
        else None
    )

    return BenchmarkReport(
        total_challenges=total_ch,
        unique_fingerprints_count=len(unique_fps),
        uniqueness_rate=round((len(unique_fps) / total_ch) * 100.0, 2) if total_ch else None,
        seeded_challenges_count=seeded,
        reproducibility_rate=round((seeded / total_ch) * 100.0, 2) if total_ch else None,
        difficulty_distribution=[
            CountBreakdown(label=k, count=v) for k, v in sorted(diff_counts.items())
        ],
        category_distribution=[
            CountBreakdown(label=k, count=v) for k, v in sorted(cat_counts.items())
        ],
        language_distribution=[
            CountBreakdown(label=k, count=v) for k, v in sorted(lang_counts.items())
        ],
        unique_modules_covered=len(modules_set),
        reference_validation_rate=ref_rate,
        test_suite_validation_rate=suite_rate,
        validation_pass_rate=val_rate,
        average_coverage_percent=(
            round(sum(cov_values) / len(cov_values), 2) if cov_values else None
        ),
        mutant_detection_rate=(
            round((mutants_caught / len(suites)) * 100.0, 2) if suites else None
        ),
        starter_failure_rate=(
            round((starter_failed / len(suites)) * 100.0, 2) if suites else None
        ),
        starter_regression_pass_rate=(
            round((starter_reg_passed / len(suites)) * 100.0, 2) if suites else None
        ),
    )


@router.get(
    "/settings",
    response_model=SafeRuntimeSettings,
    summary="Get sanitized runtime configuration and sandbox status",
)
def get_runtime_settings(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SafeRuntimeSettings:
    """Return non-secret settings and live infrastructure readiness."""
    db_ok, dialect = check_database_health(db)
    docker_ok = DockerSandboxRunner(
        image=settings.docker_sandbox_image,
        container_user=settings.sandbox_user,
    ).is_available()

    return SafeRuntimeSettings(
        app_name=settings.app_name,
        app_version=settings.app_version,
        app_env=settings.app_env,
        database_dialect=dialect,
        database_connected=db_ok,
        ai_provider=settings.ai_provider,
        ai_model=settings.ai_model or "codebase-context-v1",
        ai_api_key_configured=bool(settings.ai_api_key),
        ai_base_url=settings.ai_base_url,
        allow_local_repo_import=settings.allow_local_repo_import,
        max_upload_size_bytes=settings.max_upload_size_bytes,
        max_extracted_size_bytes=settings.max_extracted_size_bytes,
        max_archive_files=settings.max_archive_files,
        docker_available=docker_ok,
        docker_sandbox_image=settings.docker_sandbox_image,
        sandbox_cpu_limit=settings.sandbox_cpu_limit,
        sandbox_memory_limit=settings.sandbox_memory_limit,
        sandbox_pids_limit=settings.sandbox_pids_limit,
        sandbox_timeout_seconds=settings.sandbox_timeout_seconds,
        sandbox_user=settings.sandbox_user,
    )


@router.get(
    "/reference-solutions",
    response_model=list[ReferenceSolutionReport],
    summary="List all generated reference solutions",
)
def list_reference_solutions(
    challenge_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[ReferenceSolutionReport]:
    stmt = select(ReferenceSolutionRecord)
    if challenge_id:
        stmt = stmt.where(ReferenceSolutionRecord.challenge_id == challenge_id)
    if status_filter:
        stmt = stmt.where(ReferenceSolutionRecord.status == status_filter)
    stmt = stmt.order_by(ReferenceSolutionRecord.updated_at.desc())
    return [ReferenceSolutionService.to_report(r) for r in db.scalars(stmt).all()]


@router.get(
    "/test-suites",
    response_model=list[TestSuiteReport],
    summary="List all generated test suites (hidden contents excluded)",
)
def list_test_suites(
    challenge_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[TestSuiteReport]:
    stmt = select(TestSuiteRecord)
    if challenge_id:
        stmt = stmt.where(TestSuiteRecord.challenge_id == challenge_id)
    if status_filter:
        stmt = stmt.where(TestSuiteRecord.status == status_filter)
    stmt = stmt.order_by(TestSuiteRecord.updated_at.desc())
    return [TestSuiteService.to_report(s, include_hidden=False) for s in db.scalars(stmt).all()]


@router.get(
    "/validation-reports",
    response_model=list[ValidationReport],
    summary="List all challenge validation reports",
)
def list_all_validation_reports(
    challenge_id: str | None = Query(default=None),
    overall_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ValidationReport]:
    stmt = select(ValidationReportRecord)
    if challenge_id:
        stmt = stmt.where(ValidationReportRecord.challenge_id == challenge_id)
    if overall_status:
        stmt = stmt.where(ValidationReportRecord.overall_status == overall_status)
    stmt = stmt.order_by(ValidationReportRecord.created_at.desc())
    return [ChallengeValidationEngine.to_report(v) for v in db.scalars(stmt).all()]


@router.post(
    "/benchmarks/run",
    response_model=BenchmarkExperimentReport,
    status_code=status.HTTP_201_CREATED,
    summary="Run multi-repository benchmark, reproducibility, and fault-injection experiment",
)
async def run_benchmark_experiment(
    payload: BenchmarkRunRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkExperimentReport:
    """Execute a live benchmark evaluation across imported repositories."""
    engine = BenchmarkEvaluationEngine(settings)
    try:
        return await engine.run_experiment_async(
            db,
            request=payload or BenchmarkRunRequest(),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/benchmarks/experiments",
    response_model=list[BenchmarkExperimentReport],
    summary="List persisted benchmark experiments",
)
def list_benchmark_experiments(
    db: Session = Depends(get_db),
) -> list[BenchmarkExperimentReport]:
    stmt = select(BenchmarkExperimentRecord).order_by(
        BenchmarkExperimentRecord.created_at.desc()
    )
    return [BenchmarkEvaluationEngine.to_report(r) for r in db.scalars(stmt).all()]


@router.get(
    "/benchmarks/experiments/{experiment_id}",
    response_model=BenchmarkExperimentReport,
    summary="Get detailed benchmark experiment report",
)
def get_benchmark_experiment(
    experiment_id: str,
    db: Session = Depends(get_db),
) -> BenchmarkExperimentReport:
    record = db.get(BenchmarkExperimentRecord, experiment_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Benchmark experiment '{experiment_id}' not found.",
        )
    return BenchmarkEvaluationEngine.to_report(record)
