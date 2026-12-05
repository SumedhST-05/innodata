"""Pydantic schemas for Phase 3 Codebase Analysis Engine reports."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class IndexedFile(BaseModel):
    """Indexed file metadata inside an analyzed repository."""

    path: str
    language: str | None = None
    module: str
    role: Literal["source", "test", "config", "entrypoint"] = "source"
    line_count: int = 0
    size_bytes: int = 0


class ExtractedClass(BaseModel):
    """Class, interface, or struct extracted from source AST."""

    name: str
    file: str
    line: int
    bases: list[str] = Field(default_factory=list)
    methods: list[str] = Field(default_factory=list)


class ExtractedFunction(BaseModel):
    """Top-level or exported function extracted from source AST."""

    name: str
    file: str
    line: int
    is_async: bool = False
    decorators: list[str] = Field(default_factory=list)


class ApiEndpointInfo(BaseModel):
    """Detected HTTP API route/endpoint."""

    method: str
    path: str
    handler: str
    file: str
    line: int
    framework: str | None = None


class DatabaseModelInfo(BaseModel):
    """Detected database or ORM model definition."""

    name: str
    file: str
    line: int
    orm: str | None = None
    bases: list[str] = Field(default_factory=list)
    fields: list[str] = Field(default_factory=list)


class DiscoveredTestFile(BaseModel):
    """Discovered automated test file and its test cases."""

    file: str
    framework: str | None = None
    test_cases: list[str] = Field(default_factory=list)
    target_modules: list[str] = Field(default_factory=list)


class ModuleAnalysis(BaseModel):
    """Architectural summary of a logical module in the codebase."""

    name: str
    files: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    classes: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    dependents: list[str] = Field(default_factory=list)
    external_dependencies: list[str] = Field(default_factory=list)
    endpoints_count: int = 0
    models_count: int = 0
    test_files: list[str] = Field(default_factory=list)


class ModuleDependencyEdge(BaseModel):
    """Directed internal dependency between two modules."""

    source_module: str
    target_module: str
    import_count: int = 1


class ExtensionOpportunity(BaseModel):
    """Concrete feature-extension opportunity grounded in repository structure."""

    module: str
    suggestion: str
    rationale: str
    complexity: Literal["low", "medium", "high"]
    target_files: list[str] = Field(default_factory=list)
    required_tests: list[str] = Field(default_factory=list)


class FileModificationHint(BaseModel):
    """File likely to require edits for feature extensions."""

    file: str
    module: str
    reason: str


class CompatibleInterface(BaseModel):
    """Existing public interface that extensions must keep backwards-compatible."""

    kind: Literal["api_endpoint", "class", "function", "database_model"]
    identifier: str
    file: str
    reason: str


class RiskyModification(BaseModel):
    """Area where changes carry elevated regression or architectural risk."""

    target: str
    severity: Literal["low", "medium", "high"]
    reason: str


class TestCoverageSummary(BaseModel):
    """Static module-level test coverage discovery summary."""

    total_test_files: int = 0
    total_test_cases: int = 0
    covered_modules: list[str] = Field(default_factory=list)
    uncovered_modules: list[str] = Field(default_factory=list)
    module_coverage_ratio: float = 0.0


class CodebaseAnalysisReport(BaseModel):
    """Complete structured Phase 3 codebase analysis report."""

    repository_id: str
    repository_name: str
    primary_language: str | None = None
    analyzed_at: datetime
    indexed_files_count: int = 0
    indexed_files: list[IndexedFile] = Field(default_factory=list)
    modules: list[ModuleAnalysis] = Field(default_factory=list)
    dependency_map: list[ModuleDependencyEdge] = Field(default_factory=list)
    external_dependencies: list[str] = Field(default_factory=list)
    functions: list[ExtractedFunction] = Field(default_factory=list)
    classes: list[ExtractedClass] = Field(default_factory=list)
    api_endpoints: list[ApiEndpointInfo] = Field(default_factory=list)
    database_models: list[DatabaseModelInfo] = Field(default_factory=list)
    existing_tests: list[DiscoveredTestFile] = Field(default_factory=list)
    test_coverage: TestCoverageSummary = Field(default_factory=TestCoverageSummary)
    extension_opportunities: list[ExtensionOpportunity] = Field(default_factory=list)
    files_likely_to_modify: list[FileModificationHint] = Field(default_factory=list)
    compatible_interfaces: list[CompatibleInterface] = Field(default_factory=list)
    risky_modifications: list[RiskyModification] = Field(default_factory=list)
