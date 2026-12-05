"""Pydantic schemas for dashboard metrics, benchmark analytics, and safe settings."""

from pydantic import BaseModel, Field


class DashboardMetrics(BaseModel):
    """Real aggregated platform statistics computed from persisted records."""

    total_repositories: int = 0
    challenges_generated: int = 0
    challenges_approved: int = 0
    challenges_rejected: int = 0
    challenges_pending_review: int = 0
    reference_solutions_validated: int = 0
    test_suites_validated: int = 0
    validation_runs_total: int = 0
    challenges_validated: int = 0
    failed_challenges: int = 0
    validation_success_rate: float | None = None
    average_generation_time_ms: float | None = None


class CountBreakdown(BaseModel):
    """Key-count item for diversity charts and breakdowns."""

    label: str
    count: int


class BenchmarkReport(BaseModel):
    """Real benchmark quality metrics across diversity, reliability, reproducibility, and tests."""

    total_challenges: int = 0
    unique_fingerprints_count: int = 0
    uniqueness_rate: float | None = None
    seeded_challenges_count: int = 0
    reproducibility_rate: float | None = None
    difficulty_distribution: list[CountBreakdown] = Field(default_factory=list)
    category_distribution: list[CountBreakdown] = Field(default_factory=list)
    language_distribution: list[CountBreakdown] = Field(default_factory=list)
    unique_modules_covered: int = 0
    reference_validation_rate: float | None = None
    test_suite_validation_rate: float | None = None
    validation_pass_rate: float | None = None
    average_coverage_percent: float | None = None
    mutant_detection_rate: float | None = None
    starter_failure_rate: float | None = None
    starter_regression_pass_rate: float | None = None


class SafeRuntimeSettings(BaseModel):
    """Sanitized platform configuration view (secrets are never exposed)."""

    app_name: str
    app_version: str
    app_env: str
    database_dialect: str
    database_connected: bool
    ai_provider: str
    ai_model: str
    ai_api_key_configured: bool
    ai_base_url: str
    allow_local_repo_import: bool
    max_upload_size_bytes: int
    max_extracted_size_bytes: int
    max_archive_files: int
    docker_available: bool
    docker_sandbox_image: str
    sandbox_cpu_limit: str
    sandbox_memory_limit: str
    sandbox_pids_limit: int
    sandbox_timeout_seconds: int
    sandbox_user: str
