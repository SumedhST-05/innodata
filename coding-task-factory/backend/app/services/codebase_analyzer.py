"""Phase 3 Codebase Analysis Engine."""

from collections import defaultdict
from datetime import datetime, timezone
import os
from pathlib import Path, PurePosixPath
import sys

from app.schemas.codebase_analysis import (
    ApiEndpointInfo,
    CodebaseAnalysisReport,
    CompatibleInterface,
    DatabaseModelInfo,
    DiscoveredTestFile,
    ExtensionOpportunity,
    ExtractedClass,
    ExtractedFunction,
    FileModificationHint,
    IndexedFile,
    ModuleAnalysis,
    ModuleDependencyEdge,
    RiskyModification,
    TestCoverageSummary,
)
from app.services.parsers import (
    GenericSourceParser,
    JsTsSourceParser,
    ParsedFileResult,
    ParsedImport,
    PythonSourceParser,
    SourceParser,
)
from app.services.repository_analyzer import (
    LANGUAGE_EXTENSIONS,
    SKIP_DIRS,
    SOURCE_DIR_NAMES,
    TEST_DIR_NAMES,
)
from app.services.repository_security import is_secret_file

PYTHON_STDLIB = getattr(sys, "stdlib_module_names", set())

ENTRYPOINT_STEMS = {"main", "app", "server", "index", "manage", "wsgi", "asgi", "cli"}

DOMAIN_EXTENSION_TEMPLATES: dict[str, tuple[str, str, str]] = {
    "cart": (
        "Add promotional discount code and subtotal recalculation support",
        "medium",
        "Cart module manages line-item state and depends on product/pricing logic.",
    ),
    "checkout": (
        "Add idempotent payment/order validation and tax calculation step",
        "high",
        "Checkout coordinates transactional completion across cart and user state.",
    ),
    "order": (
        "Add order status transition history and cancellation rules",
        "medium",
        "Order workflows benefit from explicit state-machine validation and audit events.",
    ),
    "product": (
        "Add multi-criteria filtering, sorting, and stock availability checks",
        "low",
        "Catalog/product modules commonly need query filtering and inventory guards.",
    ),
    "user": (
        "Add role-based permission checks and profile update validation",
        "medium",
        "User modules anchor authentication and authorization boundaries.",
    ),
    "auth": (
        "Add token expiration validation and rate-limited login guards",
        "high",
        "Auth modules enforce security invariants across endpoints.",
    ),
    "search": (
        "Add pagination, relevance scoring, and query caching",
        "medium",
        "Search pipelines benefit from bounded result pages and cache invalidation.",
    ),
    "payment": (
        "Add webhook signature verification and retry-safe ledger recording",
        "high",
        "Payment modules require strict idempotency and signature validation.",
    ),
    "notification": (
        "Add template rendering and asynchronous delivery retry handling",
        "medium",
        "Notification services benefit from decoupled templates and failure handling.",
    ),
}


class CodebaseAnalysisEngine:
    """Analyze an ingested repository read-only using language-specific parsers."""

    def __init__(self) -> None:
        self._python_parser = PythonSourceParser()
        self._jsts_parser = JsTsSourceParser()
        self._generic_parser = GenericSourceParser()

    def analyze(
        self,
        repo_path: Path,
        *,
        repository_id: str,
        repository_name: str,
        primary_language: str | None = None,
    ) -> CodebaseAnalysisReport:
        """Analyze repository source files without modifying any file on disk."""
        root = repo_path.resolve()
        indexed_files: list[IndexedFile] = []
        parsed_by_file: dict[str, ParsedFileResult] = {}
        lang_counts: dict[str, int] = defaultdict(int)

        all_functions: list[ExtractedFunction] = []
        all_classes: list[ExtractedClass] = []
        all_endpoints: list[ApiEndpointInfo] = []
        all_models: list[DatabaseModelInfo] = []
        external_deps: set[str] = set()

        # 1. Source file indexing & AST parsing
        for current_root, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            current_path = Path(current_root)

            for filename in sorted(filenames):
                file_path = current_path / filename
                if is_secret_file(file_path):
                    continue

                rel_posix = file_path.relative_to(root).as_posix()
                ext = file_path.suffix.lower()
                language = LANGUAGE_EXTENSIONS.get(ext)
                if language is None:
                    continue

                role = self._classify_file_role(rel_posix, file_path)
                module_name = self._assign_module(rel_posix, role=role)

                content = self._read_text_safe(file_path)
                line_count = content.count("\n") + (1 if content else 0)
                try:
                    size_bytes = file_path.stat().st_size
                except OSError:
                    size_bytes = len(content.encode("utf-8", errors="ignore"))

                indexed_files.append(
                    IndexedFile(
                        path=rel_posix,
                        language=language,
                        module=module_name,
                        role=role,
                        line_count=line_count,
                        size_bytes=size_bytes,
                    )
                )
                lang_counts[language] += 1

                parser = self._select_parser(ext)
                if parser is not None:
                    parsed = parser.parse(file_path, rel_posix, content)
                    parsed_by_file[rel_posix] = parsed
                    all_functions.extend(parsed.functions)
                    all_classes.extend(parsed.classes)
                    all_endpoints.extend(parsed.endpoints)
                    all_models.extend(parsed.models)

        if primary_language is None and lang_counts:
            primary_language = max(lang_counts.items(), key=lambda item: item[1])[0]

        file_to_module = {f.path: f.module for f in indexed_files}
        known_modules = {
            f.module for f in indexed_files if f.role != "test" and f.module != "tests"
        }

        # 2. Dependency resolution (internal module graph + external packages)
        edge_counts: dict[tuple[str, str], int] = defaultdict(int)
        module_external_deps: dict[str, set[str]] = defaultdict(set)
        file_target_modules: dict[str, set[str]] = defaultdict(set)

        for idx_file in indexed_files:
            parsed = parsed_by_file.get(idx_file.path)
            if parsed is None:
                continue

            for imp in parsed.imports:
                target_mod, ext_pkg = self._resolve_import(
                    imp,
                    source_file=idx_file.path,
                    source_language=idx_file.language,
                    known_modules=known_modules,
                    file_to_module=file_to_module,
                )
                if target_mod and target_mod != idx_file.module:
                    file_target_modules[idx_file.path].add(target_mod)
                    if idx_file.role != "test":
                        edge_counts[(idx_file.module, target_mod)] += 1
                elif ext_pkg:
                    external_deps.add(ext_pkg)
                    if idx_file.role != "test":
                        module_external_deps[idx_file.module].add(ext_pkg)

        # 3. Existing test discovery & static module coverage mapping
        discovered_tests: list[DiscoveredTestFile] = []
        module_test_files: dict[str, set[str]] = defaultdict(set)

        for idx_file in indexed_files:
            if idx_file.role != "test":
                continue
            parsed = parsed_by_file.get(idx_file.path, ParsedFileResult())
            targets = set(file_target_modules.get(idx_file.path, set()))

            # Fallback match by test file name against module names (e.g. test_cart.py -> cart)
            lower_stem = Path(idx_file.path).stem.lower()
            for mod in known_modules:
                mod_l = mod.lower()
                if mod_l in lower_stem and mod_l not in {"app", "src", "root"}:
                    targets.add(mod)

            for mod in targets:
                module_test_files[mod].add(idx_file.path)

            discovered_tests.append(
                DiscoveredTestFile(
                    file=idx_file.path,
                    framework=self._infer_test_framework(idx_file, parsed),
                    test_cases=parsed.test_cases,
                    target_modules=sorted(targets),
                )
            )

        # 4. Assemble per-module analysis
        dependencies_by_mod: dict[str, set[str]] = defaultdict(set)
        dependents_by_mod: dict[str, set[str]] = defaultdict(set)
        dependency_edges: list[ModuleDependencyEdge] = []

        for (src_mod, dst_mod), count in sorted(edge_counts.items()):
            dependencies_by_mod[src_mod].add(dst_mod)
            dependents_by_mod[dst_mod].add(src_mod)
            dependency_edges.append(
                ModuleDependencyEdge(
                    source_module=src_mod,
                    target_module=dst_mod,
                    import_count=count,
                )
            )

        modules_analysis: list[ModuleAnalysis] = []
        for mod_name in sorted(known_modules):
            mod_files = [
                f.path
                for f in indexed_files
                if f.module == mod_name and f.role != "test"
            ]
            mod_file_set = set(mod_files)
            mod_funcs = [fn.name for fn in all_functions if fn.file in mod_file_set]
            mod_classes = [cls.name for cls in all_classes if cls.file in mod_file_set]
            mod_endpoints = [ep for ep in all_endpoints if ep.file in mod_file_set]
            mod_models = [m for m in all_models if m.file in mod_file_set]

            modules_analysis.append(
                ModuleAnalysis(
                    name=mod_name,
                    files=mod_files,
                    functions=mod_funcs,
                    classes=mod_classes,
                    dependencies=sorted(dependencies_by_mod[mod_name]),
                    dependents=sorted(dependents_by_mod[mod_name]),
                    external_dependencies=sorted(module_external_deps[mod_name]),
                    endpoints_count=len(mod_endpoints),
                    models_count=len(mod_models),
                    test_files=sorted(module_test_files[mod_name]),
                )
            )

        # 5. Test coverage summary
        testable_modules = [
            m.name for m in modules_analysis if m.functions or m.classes or m.endpoints_count > 0
        ]
        covered_modules = sorted(m for m in testable_modules if module_test_files[m])
        uncovered_modules = sorted(m for m in testable_modules if not module_test_files[m])
        coverage_ratio = (
            round(len(covered_modules) / len(testable_modules), 2)
            if testable_modules
            else 0.0
        )
        test_coverage = TestCoverageSummary(
            total_test_files=len(discovered_tests),
            total_test_cases=sum(len(t.test_cases) for t in discovered_tests),
            covered_modules=covered_modules,
            uncovered_modules=uncovered_modules,
            module_coverage_ratio=coverage_ratio,
        )

        # 6. Extension opportunities, target files, compatibility & risks
        opportunities = self._identify_extension_opportunities(
            modules_analysis,
            all_endpoints=all_endpoints,
            all_models=all_models,
            uncovered_modules=set(uncovered_modules),
        )
        files_to_modify = self._collect_files_likely_to_modify(
            opportunities, indexed_files=indexed_files, file_to_module=file_to_module
        )
        compatible_interfaces = self._identify_compatible_interfaces(
            modules_analysis,
            all_endpoints=all_endpoints,
            all_models=all_models,
            all_functions=all_functions,
            all_classes=all_classes,
            file_to_module=file_to_module,
        )
        risky_modifications = self._identify_risky_modifications(
            modules_analysis,
            all_models=all_models,
            indexed_files=indexed_files,
            uncovered_modules=set(uncovered_modules),
        )

        return CodebaseAnalysisReport(
            repository_id=repository_id,
            repository_name=repository_name,
            primary_language=primary_language,
            analyzed_at=datetime.now(timezone.utc),
            indexed_files_count=len(indexed_files),
            indexed_files=indexed_files,
            modules=modules_analysis,
            dependency_map=dependency_edges,
            external_dependencies=sorted(external_deps),
            functions=all_functions,
            classes=all_classes,
            api_endpoints=all_endpoints,
            database_models=all_models,
            existing_tests=discovered_tests,
            test_coverage=test_coverage,
            extension_opportunities=opportunities,
            files_likely_to_modify=files_to_modify,
            compatible_interfaces=compatible_interfaces,
            risky_modifications=risky_modifications,
        )

    def _select_parser(self, ext: str) -> SourceParser | None:
        if ext in {".py", ".pyi"}:
            return self._python_parser
        if ext in {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}:
            return self._jsts_parser
        if ext in {".go", ".java", ".rs"}:
            return self._generic_parser
        return None

    def _read_text_safe(self, path: Path, max_bytes: int = 512 * 1024) -> str:
        try:
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                return f.read(max_bytes)
        except OSError:
            return ""

    def _classify_file_role(
        self, rel_posix: str, file_path: Path
    ) -> str:
        parts_lower = [p.lower() for p in PurePosixPath(rel_posix).parts]
        name_lower = file_path.name.lower()
        stem_lower = file_path.stem.lower()

        if (
            any(part in TEST_DIR_NAMES for part in parts_lower)
            or "src/test/" in rel_posix.lower()
            or name_lower.startswith("test_")
            or name_lower.endswith("_test.py")
            or name_lower.endswith("_test.go")
            or ".test." in name_lower
            or ".spec." in name_lower
        ):
            return "test"

        if stem_lower in ENTRYPOINT_STEMS and len(parts_lower) <= 2:
            return "entrypoint"

        return "source"

    def _assign_module(self, rel_posix: str, *, role: str) -> str:
        if role == "test":
            return "tests"

        parts = list(PurePosixPath(rel_posix).parts)
        if len(parts) == 1:
            stem = Path(parts[0]).stem
            return "root" if stem.lower() in ENTRYPOINT_STEMS else stem

        # Strip container roots like src/, app/, backend/, frontend/, internal/, pkg/, cmd/
        idx = 0
        while idx < len(parts) - 1 and parts[idx].lower() in SOURCE_DIR_NAMES:
            idx += 1

        if idx < len(parts) - 1:
            return parts[idx]

        # Direct file inside a single source container (e.g. app/main.py)
        return parts[idx - 1] if idx > 0 else Path(parts[-1]).stem

    def _resolve_import(
        self,
        imp: ParsedImport,
        *,
        source_file: str,
        source_language: str | None,
        known_modules: set[str],
        file_to_module: dict[str, str],
    ) -> tuple[str | None, str | None]:
        """Return (internal_target_module, external_package_name)."""
        mod = imp.module.strip()

        # Python relative import (e.g. from .models import X or from ..products.service import Y)
        if source_language == "Python" and imp.relative_level > 0:
            base_dir = PurePosixPath(source_file).parent
            for _ in range(imp.relative_level - 1):
                base_dir = base_dir.parent
            if mod:
                candidate_dir = base_dir.joinpath(*mod.split("."))
                target = self._match_path_to_module(candidate_dir.as_posix(), file_to_module)
                if target:
                    return target, None
            for part in mod.split("."):
                if part in known_modules:
                    return part, None
            return None, None

        # JS/TS relative import (e.g. ./products/service or ../cart/model)
        if mod.startswith("."):
            base_dir = PurePosixPath(source_file).parent
            joined = self._normalize_posix_join(base_dir, mod)
            target = self._match_path_to_module(joined, file_to_module)
            if target:
                return target, None
            for part in PurePosixPath(joined).parts:
                if part in known_modules:
                    return part, None
            return None, None

        # Python absolute import matching internal package or module
        if source_language == "Python":
            parts = [p for p in mod.split(".") if p]
            if not parts:
                return None, None
            for part in parts:
                if part in known_modules and part not in SOURCE_DIR_NAMES:
                    return part, None
            top_pkg = parts[0]
            if top_pkg in SOURCE_DIR_NAMES and len(parts) > 1:
                return (parts[1] if parts[1] in known_modules else None), None
            if top_pkg in PYTHON_STDLIB:
                return None, None
            return None, top_pkg

        # Go/Java/Rust/JS non-relative imports
        for mod_name in known_modules:
            if mod_name not in SOURCE_DIR_NAMES and (
                f"/{mod_name}" in mod or mod.startswith(f"{mod_name}.") or mod == mod_name
            ):
                return mod_name, None

        if mod.startswith("@"):
            pkg_parts = mod.split("/")
            pkg_name = "/".join(pkg_parts[:2]) if len(pkg_parts) >= 2 else mod
            return None, pkg_name

        top = mod.split("/")[0].split(".")[0].split(":")[0]
        return None, (top or None)

    @staticmethod
    def _normalize_posix_join(base: PurePosixPath, rel: str) -> str:
        parts = list(base.parts)
        for seg in PurePosixPath(rel).parts:
            if seg in {"", "."}:
                continue
            if seg == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(seg)
        return "/".join(parts)

    @staticmethod
    def _match_path_to_module(
        candidate_prefix: str, file_to_module: dict[str, str]
    ) -> str | None:
        norm = candidate_prefix.strip("/")
        for path, mod in file_to_module.items():
            stem_path = path.rsplit(".", 1)[0]
            if (
                path == norm
                or stem_path == norm
                or path.startswith(f"{norm}/")
                or stem_path == f"{norm}/index"
                or stem_path == f"{norm}/__init__"
            ):
                return mod
        return None

    @staticmethod
    def _infer_test_framework(
        idx_file: IndexedFile, parsed: ParsedFileResult
    ) -> str | None:
        if idx_file.language == "Python":
            for imp in parsed.imports:
                if "pytest" in imp.module:
                    return "pytest"
                if "unittest" in imp.module:
                    return "unittest"
            return "pytest"
        if idx_file.language in {"JavaScript", "TypeScript"}:
            for imp in parsed.imports:
                if "vitest" in imp.module:
                    return "vitest"
            return "jest/vitest"
        if idx_file.language == "Go":
            return "go test"
        if idx_file.language == "Java":
            return "junit"
        if idx_file.language == "Rust":
            return "cargo test"
        return None

    def _identify_extension_opportunities(
        self,
        modules: list[ModuleAnalysis],
        *,
        all_endpoints: list[ApiEndpointInfo],
        all_models: list[DatabaseModelInfo],
        uncovered_modules: set[str],
    ) -> list[ExtensionOpportunity]:
        opportunities: list[ExtensionOpportunity] = []
        endpoints_by_file: dict[str, list[ApiEndpointInfo]] = defaultdict(list)
        models_by_file: dict[str, list[DatabaseModelInfo]] = defaultdict(list)

        for ep in all_endpoints:
            endpoints_by_file[ep.file].append(ep)
        for m in all_models:
            models_by_file[m.file].append(m)

        for mod in modules:
            if not mod.files:
                continue

            mod_lower = mod.name.lower()
            matched_domain = next(
                (key for key in DOMAIN_EXTENSION_TEMPLATES if key in mod_lower),
                None,
            )

            mod_endpoints = [ep for f in mod.files for ep in endpoints_by_file.get(f, [])]
            mod_models = [m for f in mod.files for m in models_by_file.get(f, [])]
            target_files = mod.files[:3]

            if matched_domain is not None:
                suggestion, complexity, rationale = DOMAIN_EXTENSION_TEMPLATES[matched_domain]
                if mod.functions:
                    rationale += f" Existing functions include {', '.join(mod.functions[:3])}."
                opportunities.append(
                    ExtensionOpportunity(
                        module=mod.name,
                        suggestion=suggestion,
                        rationale=rationale,
                        complexity=complexity,  # type: ignore[arg-type]
                        target_files=target_files,
                        required_tests=[
                            f"Public unit/integration tests for {mod.name} extension behavior",
                            f"Hidden edge-case and regression tests preserving existing {mod.name} contracts",
                        ],
                    )
                )
            elif mod_endpoints:
                first_ep = mod_endpoints[0]
                opportunities.append(
                    ExtensionOpportunity(
                        module=mod.name,
                        suggestion=(
                            f"Extend {first_ep.method} {first_ep.path} in {mod.name} with "
                            "query filtering, pagination, and structured validation"
                        ),
                        rationale=(
                            f"Module exposes {len(mod_endpoints)} HTTP endpoint(s) "
                            f"(e.g. {first_ep.handler}) suitable for backwards-compatible parameter extensions."
                        ),
                        complexity="medium",
                        target_files=[first_ep.file],
                        required_tests=[
                            f"API tests verifying {first_ep.method} {first_ep.path} with new and legacy inputs",
                        ],
                    )
                )
            elif mod_models:
                first_model = mod_models[0]
                opportunities.append(
                    ExtensionOpportunity(
                        module=mod.name,
                        suggestion=(
                            f"Add audit metadata/query helpers around model {first_model.name}"
                        ),
                        rationale=(
                            f"Module defines ORM model {first_model.name} ({first_model.orm}) "
                            "and can support new domain queries without breaking existing columns."
                        ),
                        complexity="medium",
                        target_files=[first_model.file],
                        required_tests=[
                            f"Persistence tests for {first_model.name} schema compatibility and queries",
                        ],
                    )
                )
            elif mod.name in uncovered_modules and (mod.functions or mod.classes):
                symbol = (mod.functions or mod.classes)[0]
                opportunities.append(
                    ExtensionOpportunity(
                        module=mod.name,
                        suggestion=f"Add validation rules and error handling around '{symbol}'",
                        rationale=(
                            f"Module '{mod.name}' contains core logic ({len(mod.functions)} function(s), "
                            f"{len(mod.classes)} class(es)) currently lacking direct automated test coverage."
                        ),
                        complexity="low",
                        target_files=target_files,
                        required_tests=[
                            f"Unit and regression tests covering {mod.name}.{symbol}",
                        ],
                    )
                )

        return opportunities[:10]

    def _collect_files_likely_to_modify(
        self,
        opportunities: list[ExtensionOpportunity],
        *,
        indexed_files: list[IndexedFile],
        file_to_module: dict[str, str],
    ) -> list[FileModificationHint]:
        hints: list[FileModificationHint] = []
        seen: set[str] = set()

        for opp in opportunities:
            for file_path in opp.target_files:
                if file_path not in seen:
                    seen.add(file_path)
                    hints.append(
                        FileModificationHint(
                            file=file_path,
                            module=opp.module,
                            reason=f"Target for proposed extension: {opp.suggestion}",
                        )
                    )

        for idx_file in indexed_files:
            if idx_file.role == "entrypoint" and idx_file.path not in seen:
                seen.add(idx_file.path)
                hints.append(
                    FileModificationHint(
                        file=idx_file.path,
                        module=file_to_module.get(idx_file.path, "root"),
                        reason="Application entrypoint/router wiring may require registering new features.",
                    )
                )

        return hints[:15]

    def _identify_compatible_interfaces(
        self,
        modules: list[ModuleAnalysis],
        *,
        all_endpoints: list[ApiEndpointInfo],
        all_models: list[DatabaseModelInfo],
        all_functions: list[ExtractedFunction],
        all_classes: list[ExtractedClass],
        file_to_module: dict[str, str],
    ) -> list[CompatibleInterface]:
        interfaces: list[CompatibleInterface] = []
        shared_modules = {m.name for m in modules if m.dependents}

        for ep in all_endpoints[:15]:
            interfaces.append(
                CompatibleInterface(
                    kind="api_endpoint",
                    identifier=f"{ep.method} {ep.path} -> {ep.handler}",
                    file=ep.file,
                    reason="Public HTTP endpoint contract expected by clients and regression tests.",
                )
            )

        for model in all_models[:10]:
            interfaces.append(
                CompatibleInterface(
                    kind="database_model",
                    identifier=f"{model.name} ({model.orm or 'ORM'})",
                    file=model.file,
                    reason="Database schema/model relied upon by queries and migrations.",
                )
            )

        for cls in all_classes:
            mod = file_to_module.get(cls.file, "")
            if mod in shared_modules and not cls.name.startswith("_"):
                interfaces.append(
                    CompatibleInterface(
                        kind="class",
                        identifier=cls.name,
                        file=cls.file,
                        reason=f"Imported by dependent module(s) via '{mod}'.",
                    )
                )

        for fn in all_functions:
            mod = file_to_module.get(fn.file, "")
            if mod in shared_modules and not fn.name.startswith("_"):
                interfaces.append(
                    CompatibleInterface(
                        kind="function",
                        identifier=fn.name,
                        file=fn.file,
                        reason=f"Public function in shared module '{mod}'.",
                    )
                )

        return interfaces[:25]

    def _identify_risky_modifications(
        self,
        modules: list[ModuleAnalysis],
        *,
        all_models: list[DatabaseModelInfo],
        indexed_files: list[IndexedFile],
        uncovered_modules: set[str],
    ) -> list[RiskyModification]:
        risks: list[RiskyModification] = []

        for mod in modules:
            if len(mod.dependents) >= 2:
                risks.append(
                    RiskyModification(
                        target=f"module:{mod.name}",
                        severity="high",
                        reason=(
                            f"High fan-in module imported by {', '.join(mod.dependents)}; "
                            "signature changes can cascade across modules."
                        ),
                    )
                )
            elif mod.name in uncovered_modules and (mod.endpoints_count > 0 or mod.dependents):
                risks.append(
                    RiskyModification(
                        target=f"module:{mod.name}",
                        severity="medium",
                        reason=(
                            "Module exposes endpoints or shared dependencies without direct automated tests."
                        ),
                    )
                )

        for model in all_models[:5]:
            risks.append(
                RiskyModification(
                    target=f"model:{model.name} ({model.file})",
                    severity="high",
                    reason="Modifying existing database columns or constraints can break persistence compatibility.",
                )
            )

        for idx_file in indexed_files:
            if idx_file.role == "entrypoint":
                risks.append(
                    RiskyModification(
                        target=idx_file.path,
                        severity="medium",
                        reason="Core application entrypoint; misconfiguration can break startup across all routes.",
                    )
                )

        return risks[:15]
