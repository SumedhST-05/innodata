"""Structured fallback parser for Go, Java, and Rust source files."""

from pathlib import Path
import re

from app.schemas.codebase_analysis import (
    ApiEndpointInfo,
    DatabaseModelInfo,
    ExtractedClass,
    ExtractedFunction,
)
from app.services.parsers.base import ParsedFileResult, ParsedImport, SourceParser


class GenericSourceParser(SourceParser):
    """Lightweight line-based parser for Go, Java, and Rust repositories."""

    def parse(self, file_path: Path, rel_path: str, content: str) -> ParsedFileResult:
        ext = file_path.suffix.lower()
        if ext == ".go":
            return self._parse_go(rel_path, content)
        if ext == ".java":
            return self._parse_java(rel_path, content)
        if ext == ".rs":
            return self._parse_rust(rel_path, content)
        return ParsedFileResult()

    def _parse_go(self, rel_path: str, content: str) -> ParsedFileResult:
        result = ParsedFileResult()
        lines = content.splitlines()
        in_import_block = False

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("import ("):
                in_import_block = True
                continue
            if in_import_block:
                if stripped == ")":
                    in_import_block = False
                elif stripped.strip('"') and not stripped.startswith("//"):
                    mod = stripped.split()[-1].strip('"')
                    result.imports.append(ParsedImport(module=mod))
                continue

            if stripped.startswith("import "):
                mod = stripped.removeprefix("import ").strip().split()[-1].strip('"')
                if mod:
                    result.imports.append(ParsedImport(module=mod))
            elif match := re.match(r"^func\s+(?:\([^)]+\)\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(", stripped):
                fn_name = match.group(1)
                result.functions.append(ExtractedFunction(name=fn_name, file=rel_path, line=idx))
                if fn_name.startswith("Test"):
                    result.test_cases.append(fn_name)
            elif match := re.match(r"^type\s+([A-Za-z_][A-Za-z0-9_]*)\s+(struct|interface)\b", stripped):
                result.classes.append(
                    ExtractedClass(
                        name=match.group(1),
                        file=rel_path,
                        line=idx,
                        bases=[match.group(2)],
                    )
                )

            if match := re.search(
                r"\b[A-Za-z_][A-Za-z0-9_]*\.(GET|POST|PUT|PATCH|DELETE)\(\s*\"([^\"]+)\"",
                stripped,
            ):
                result.endpoints.append(
                    ApiEndpointInfo(
                        method=match.group(1),
                        path=match.group(2),
                        handler="handler",
                        file=rel_path,
                        line=idx,
                        framework="Go HTTP",
                    )
                )
        return result

    def _parse_java(self, rel_path: str, content: str) -> ParsedFileResult:
        result = ParsedFileResult()
        lines = content.splitlines()
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if match := re.match(r"^import\s+(?:static\s+)?([A-Za-z0-9_.]+);", stripped):
                result.imports.append(ParsedImport(module=match.group(1)))
            elif match := re.match(
                r"^(?:public|protected|private)?\s*(?:abstract|final)?\s*(?:class|interface|record)\s+([A-Za-z_][A-Za-z0-9_]*)",
                stripped,
            ):
                cls_name = match.group(1)
                result.classes.append(ExtractedClass(name=cls_name, file=rel_path, line=idx))
                if idx > 1 and "@Entity" in lines[idx - 2]:
                    result.models.append(
                        DatabaseModelInfo(name=cls_name, file=rel_path, line=idx, orm="JPA")
                    )
            elif match := re.match(
                r"^@(Get|Post|Put|Patch|Delete)Mapping\(\s*(?:\"([^\"]*)\")?",
                stripped,
            ):
                result.endpoints.append(
                    ApiEndpointInfo(
                        method=match.group(1).upper(),
                        path=match.group(2) or "/",
                        handler="controllerMethod",
                        file=rel_path,
                        line=idx,
                        framework="Spring Boot",
                    )
                )
            elif idx > 1 and "@Test" in lines[idx - 2]:
                if m := re.search(r"void\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", stripped):
                    result.test_cases.append(m.group(1))
        return result

    def _parse_rust(self, rel_path: str, content: str) -> ParsedFileResult:
        result = ParsedFileResult()
        lines = content.splitlines()
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if match := re.match(r"^use\s+([A-Za-z0-9_:]+)", stripped):
                result.imports.append(ParsedImport(module=match.group(1)))
            elif match := re.match(r"^(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", stripped):
                fn_name = match.group(1)
                result.functions.append(
                    ExtractedFunction(
                        name=fn_name,
                        file=rel_path,
                        line=idx,
                        is_async="async fn" in stripped,
                    )
                )
                if idx > 1 and "#[test]" in lines[idx - 2]:
                    result.test_cases.append(fn_name)
            elif match := re.match(r"^(?:pub\s+)?(?:struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)", stripped):
                result.classes.append(ExtractedClass(name=match.group(1), file=rel_path, line=idx))
        return result
