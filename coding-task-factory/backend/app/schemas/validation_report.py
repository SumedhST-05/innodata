"""Pydantic schemas for Phase 7 Isolated Execution and Challenge Validation Engine."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ValidationOverallStatus = Literal[
    "passed",
    "failed",
    "partially_passed",
    "invalid_challenge",
    "execution_error",
]


class StageExecutionLog(BaseModel):
    """Execution telemetry and logs for a single validation pipeline stage."""

    stage: Literal[
        "repository_integrity",
        "reference_integrity",
        "syntax_check",
        "baseline_tests",
        "public_tests",
        "hidden_tests",
        "regression_tests",
    ]
    status: Literal["passed", "failed", "skipped", "error"]
    isolated_container: bool = True
    container_name: str = ""
    command: str = ""
    exit_code: int | None = None
    passed_count: int = 0
    failed_count: int = 0
    duration_ms: int = 0
    timed_out: bool = False
    stdout: str = ""
    stderr: str = ""
    detail: str = ""


class ResourceLimitsSnapshot(BaseModel):
    """Container resource and security limits applied during validation."""

    cpu_limit: str
    memory_limit: str
    pids_limit: int
    timeout_seconds: int
    network_disabled: bool = True
    read_only_root: bool = True
    non_root_user: str
    hidden_tests_isolated: bool = True


class ChallengeValidationRequest(BaseModel):
    """Optional request body for validating either reference or candidate code."""

    target: Literal["reference", "candidate"] = "reference"
    candidate_files: dict[str, str] | None = None


class ValidationReport(BaseModel):
    """Complete Phase 7 validation report matching required statuses and metrics."""

    id: str
    challenge_id: str
    repository_id: str
    target_type: Literal["reference", "candidate"]
    original_repo_valid: bool
    reference_impl_valid: bool
    syntax_valid: bool
    baseline_tests_passed: bool
    public_tests_passed: bool
    hidden_tests_passed: bool
    regression_tests_passed: bool
    overall_status: ValidationOverallStatus
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    pass_rate: float = 0.0
    resource_limits: ResourceLimitsSnapshot
    execution_logs: list[StageExecutionLog] = Field(default_factory=list)
    error_message: str | None = None
    created_at: datetime
