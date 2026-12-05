"""Base data structures and interface for language-specific source parsers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from app.schemas.codebase_analysis import (
    ApiEndpointInfo,
    DatabaseModelInfo,
    ExtractedClass,
    ExtractedFunction,
)


@dataclass(frozen=True)
class ParsedImport:
    """Import statement extracted from source AST."""

    module: str
    relative_level: int = 0
    imported_names: list[str] = field(default_factory=list)


@dataclass
class ParsedFileResult:
    """Structured facts extracted from a single source or test file."""

    imports: list[ParsedImport] = field(default_factory=list)
    functions: list[ExtractedFunction] = field(default_factory=list)
    classes: list[ExtractedClass] = field(default_factory=list)
    endpoints: list[ApiEndpointInfo] = field(default_factory=list)
    models: list[DatabaseModelInfo] = field(default_factory=list)
    test_cases: list[str] = field(default_factory=list)


class SourceParser(ABC):
    """Abstract source file parser."""

    @abstractmethod
    def parse(self, file_path: Path, rel_path: str, content: str) -> ParsedFileResult:
        """Parse source text and return extracted structural elements."""
