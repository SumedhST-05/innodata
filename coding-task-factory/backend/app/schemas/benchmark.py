"""Pydantic schemas for Phase 9 Benchmark Evaluation and Reproducibility Engine."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class BenchmarkRunRequest(BaseModel):
    """Parameters for running a multi-repository benchmark evaluation experiment."""

    repository_ids: list[str] = Field(default_factory=list)
    challenges_per_repo: int = Field(default=10, ge=1, le=20)
    repeat_runs: int = Field(default=2, ge=2, le=5)
    seed: int = Field(default=42, ge=0)
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    run_reference_and_tests: bool = True


class DatasetRepositoryEntry(BaseModel):
    """Metadata describing a repository included in the benchmark dataset."""

    repository_id: str
    repository_name: str
    language: str | None = None
    framework: str | None = None
    source_type: str
    commit_sha: str | None = None
    modules_count: int = 0


class RepositoryBenchmarkResult(BaseModel):
    """Observed benchmark metrics for a single repository."""

    repository_id: str
    repository_name: str
    language: str | None = None
    requested_challenges: int
    generated_challenges: int
    skipped_duplicates: int
    generation_success_rate: float
    duplicate_challenge_rate: float
    references_attempted: int
    references_validated: int
    reference_success_rate: float | None = None
    test_suites_verified: int
    tests_executed: int
    tests_passed: int
    test_pass_rate: float | None = None
    regression_runs: int
    regression_failures: int
    regression_failure_rate: float | None = None
    unique_categories: list[str] = Field(default_factory=list)
    unique_difficulties: list[str] = Field(default_factory=list)
    unique_modules: list[str] = Field(default_factory=list)


class ReproducibilityPairComparison(BaseModel):
    """Semantic comparison between repeated generation runs on the same repository."""

    repository_id: str
    repository_name: str
    run1_title: str
    run2_title: str
    semantic_intent_similarity: float
    acceptance_criteria_similarity: float
    module_overlap_rate: float
    reference_validity_match: bool | None = None
    test_outcome_match: bool | None = None
    equivalent: bool


class ReproducibilityReport(BaseModel):
    """Aggregate reproducibility evidence across repeated repository runs."""

    repeat_runs: int
    seed: int
    temperature: float
    provider: str
    model_version: str
    comparisons_count: int = 0
    equivalent_count: int = 0
    reproducibility_rate: float | None = None
    average_semantic_similarity: float | None = None
    average_module_overlap: float | None = None
    pairs: list[ReproducibilityPairComparison] = Field(default_factory=list)


class FaultInjectionCase(BaseModel):
    """Result of testing an intentionally faulty implementation against generated tests."""

    challenge_id: str
    challenge_title: str
    fault_type: str
    detected: bool
    exit_code: int | None = None
    output_excerpt: str = ""


class TestEffectivenessReport(BaseModel):
    """Controlled fault-injection evidence proving generated tests catch bugs."""

    total_faults_injected: int = 0
    faults_detected: int = 0
    fault_detection_rate: float | None = None
    cases: list[FaultInjectionCase] = Field(default_factory=list)


class BenchmarkCoreMetrics(BaseModel):
    """All 8 required aggregate benchmark measurements."""

    challenge_generation_success_rate: float
    reference_implementation_success_rate: float | None = None
    test_pass_rate: float | None = None
    diversity_categories_count: int
    diversity_difficulties_count: int
    diversity_languages_count: int
    diversity_modules_count: int
    duplicate_challenge_rate: float
    regression_failure_rate: float | None = None
    reproducibility_rate: float | None = None
    test_effectiveness_rate: float | None = None


class FailedExperimentEntry(BaseModel):
    """Explicit failure recorded during an experiment without masking errors."""

    repository_id: str
    stage: str
    challenge_id: str | None = None
    reason: str


class BenchmarkExperimentReport(BaseModel):
    """Complete Phase 9 benchmark evaluation and reproducibility report."""

    id: str
    status: Literal["completed", "partial", "failed"]
    methodology: dict[str, Any]
    dataset_details: list[DatasetRepositoryEntry] = Field(default_factory=list)
    metrics: BenchmarkCoreMetrics
    per_repository_results: list[RepositoryBenchmarkResult] = Field(default_factory=list)
    reproducibility_report: ReproducibilityReport
    test_effectiveness_report: TestEffectivenessReport
    failed_experiments: list[FailedExperimentEntry] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    duration_ms: int = 0
    created_at: datetime
