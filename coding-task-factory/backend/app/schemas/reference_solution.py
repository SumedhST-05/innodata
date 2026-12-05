"""Pydantic schemas for Phase 5 Reference Solution Generator and Validation."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


ReferenceSolutionStatus = Literal["validated", "failed"]


class FileEditInstruction(BaseModel):
    """Single file creation or full-content update produced by an AI provider."""

    path: str = Field(min_length=1)
    content: str
    action: Literal["create", "modify"] = "modify"


class GeneratedImplementationPayload(BaseModel):
    """Structured JSON returned by an AI provider for implementing a challenge."""

    edits: list[FileEditInstruction] = Field(min_length=1)
    feature_test_files: list[str] = Field(default_factory=list)
    patch_summary: str = Field(min_length=5)
    known_limitations: list[str] = Field(default_factory=list)


class CommandCheckResult(BaseModel):
    """Outcome of a single syntax, lint, or test execution step."""

    name: str
    status: Literal["passed", "failed", "skipped"]
    command: str = ""
    exit_code: int | None = None
    duration_ms: int = 0
    stdout: str = ""
    stderr: str = ""
    detail: str = ""


class ExecutionResultsSummary(BaseModel):
    """Real execution results collected inside the isolated reference workspace."""

    isolation_mode: str = "isolated_workspace"
    syntax_check: CommandCheckResult
    lint_check: CommandCheckResult
    baseline_tests: CommandCheckResult
    feature_tests: CommandCheckResult


class UnintendedChangeWarning(BaseModel):
    """Detected change outside expected challenge files or test directories."""

    file: str
    reason: str


class ReferenceSolutionGenerateRequest(BaseModel):
    """Optional parameters when triggering reference solution generation."""

    provider: str | None = Field(default=None, max_length=64)
    seed: int | None = Field(default=42, ge=0)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)


class ReferenceSolutionReport(BaseModel):
    """Complete Phase 5 reference implementation and validation report."""

    id: str
    challenge_id: str
    repository_id: str
    status: ReferenceSolutionStatus
    workspace_path: str
    base_commit_sha: str | None = None
    changed_files: list[str] = Field(default_factory=list)
    added_functions: list[str] = Field(default_factory=list)
    modified_functions: list[str] = Field(default_factory=list)
    unintended_changes: list[UnintendedChangeWarning] = Field(default_factory=list)
    patch_summary: str = ""
    git_patch: str = ""
    execution_results: ExecutionResultsSummary
    known_limitations: list[str] = Field(default_factory=list)
    error_message: str | None = None
    ai_provider: str
    ai_model: str
    implementation_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
