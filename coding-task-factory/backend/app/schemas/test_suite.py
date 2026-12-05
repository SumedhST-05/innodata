"""Pydantic schemas for Phase 6 Automated Test Generation Engine."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


TestCategory = Literal["public", "hidden", "regression"]
TestSuiteStatus = Literal["validated", "failed"]


class GeneratedTestFileSpec(BaseModel):
    """Metadata and optional content of a generated test file."""

    category: TestCategory
    path: str
    framework: str
    test_names: list[str] = Field(default_factory=list)
    content: str | None = None


class RequirementTestMapping(BaseModel):
    """Maps a challenge functional requirement to concrete generated tests."""

    requirement_index: int
    requirement: str
    test_category: TestCategory
    test_file: str
    test_names: list[str] = Field(default_factory=list)


class CoverageFileMetric(BaseModel):
    """Per-file statement coverage measured via coverage.py."""

    file: str
    statements: int
    covered: int
    missing: int
    percent_covered: float


class TestCoverageReport(BaseModel):
    """Real line/statement coverage report measured on the reference solution."""

    measured: bool = False
    total_statements: int = 0
    covered_statements: int = 0
    coverage_percent: float = 0.0
    files: list[CoverageFileMetric] = Field(default_factory=list)
    detail: str = ""


class SuiteExecutionResult(BaseModel):
    """Execution result for one test category (public, hidden, or regression)."""

    category: TestCategory
    status: Literal["passed", "failed", "skipped"]
    exit_code: int | None = None
    passed_count: int = 0
    failed_count: int = 0
    duration_ms: int = 0
    stdout: str = ""
    stderr: str = ""
    detail: str = ""


class ReferenceExecutionReport(BaseModel):
    """Execution outcomes of public, hidden, and regression suites on reference solution."""

    public: SuiteExecutionResult
    hidden: SuiteExecutionResult
    regression: SuiteExecutionResult


class MutationVerificationResult(BaseModel):
    """Proof that generated tests reject starter and intentionally incorrect code."""

    starter_feature_tests_failed: bool = False
    starter_regression_tests_passed: bool = False
    buggy_mutant_detected: bool = False
    mutant_exit_code: int | None = None
    mutant_output_excerpt: str = ""


class TestSuiteGenerateRequest(BaseModel):
    """Optional parameters for generating challenge test suites."""

    include_property_tests: bool = True


class TestSuiteReport(BaseModel):
    """Complete Phase 6 automated test generation and verification report."""

    id: str
    challenge_id: str
    repository_id: str
    status: TestSuiteStatus
    test_framework: str
    hidden_tests_isolated: bool = True
    public_tests_dir: str
    hidden_tests_dir: str | None = None
    regression_tests_dir: str
    public_test_files: list[GeneratedTestFileSpec] = Field(default_factory=list)
    hidden_test_files: list[GeneratedTestFileSpec] = Field(default_factory=list)
    regression_test_files: list[GeneratedTestFileSpec] = Field(default_factory=list)
    requirement_mappings: list[RequirementTestMapping] = Field(default_factory=list)
    scenarios_covered: list[str] = Field(default_factory=list)
    coverage_report: TestCoverageReport
    reference_execution: ReferenceExecutionReport
    mutation_verification: MutationVerificationResult
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
