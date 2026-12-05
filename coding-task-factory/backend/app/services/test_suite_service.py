"""Phase 6 Test Suite Orchestrator: generation, real execution, coverage, and mutation checks."""

import ast
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.models.test_suite import TestSuiteRecord
from app.schemas.reference_solution import ReferenceSolutionReport
from app.schemas.test_suite import (
    CoverageFileMetric,
    GeneratedTestFileSpec,
    MutationVerificationResult,
    ReferenceExecutionReport,
    RequirementTestMapping,
    SuiteExecutionResult,
    TestCategory,
    TestCoverageReport,
    TestSuiteGenerateRequest,
    TestSuiteReport,
)
from app.services.challenge_generator import ChallengeGenerationService
from app.services.codebase_analysis_service import CodebaseAnalysisService
from app.services.reference_solution_service import ReferenceSolutionService
from app.services.test_generator import AutomatedTestGenerator

logger = logging.getLogger(__name__)


class _BuggyMutantTransformer(ast.NodeTransformer):
    """AST transformer that injects intentional bugs into target functions."""

    def __init__(self, target_names: set[str]) -> None:
        self._targets = target_names
        self.mutated_count = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if node.name in self._targets:
            self.mutated_count += 1
            node.body = [ast.Return(value=ast.Constant(value=-999999))]
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        if node.name in self._targets:
            self.mutated_count += 1
            node.body = [ast.Return(value=ast.Constant(value=-999999))]
        return node


class TestSuiteService:
    """Generate, isolate, execute, and verify Public, Hidden, and Regression test suites."""

    def __init__(
        self,
        settings: Settings,
        *,
        generator: AutomatedTestGenerator | None = None,
        codebase_service: CodebaseAnalysisService | None = None,
    ) -> None:
        self._settings = settings
        self._generator = generator or AutomatedTestGenerator()
        self._codebase_service = codebase_service or CodebaseAnalysisService()

    def _challenge_root(self, challenge_id: str) -> Path:
        root = self._settings.challenges_output_dir.resolve() / challenge_id
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def _write_suite_files(target_dir: Path, files: list[GeneratedTestFileSpec]) -> None:
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        target_dir.mkdir(parents=True, exist_ok=True)
        for spec in files:
            out_path = (target_dir / spec.path).resolve()
            if not out_path.is_relative_to(target_dir.resolve()):
                raise ValueError(f"Unsafe test file path: '{spec.path}'")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(spec.content or "", encoding="utf-8")

    @staticmethod
    def _copy_clean_tree(src_dir: Path, dst_dir: Path) -> None:
        if dst_dir.exists():
            shutil.rmtree(dst_dir, ignore_errors=True)
        shutil.copytree(
            src_dir,
            dst_dir,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv", "venv"),
        )

    @staticmethod
    def _parse_pytest_counts(stdout: str, exit_code: int) -> tuple[int, int]:
        passed = 0
        failed = 0
        if m := re.search(r"(\d+)\s+passed", stdout):
            passed = int(m.group(1))
        if m := re.search(r"(\d+)\s+failed", stdout):
            failed = int(m.group(1))
        if m := re.search(r"(\d+)\s+error", stdout):
            failed += int(m.group(1))
        if exit_code != 0 and failed == 0:
            failed = 1
        return passed, failed

    def _run_pytest_suite(
        self,
        *,
        category: TestCategory,
        code_dir: Path,
        test_files: list[Path],
        extra_args: list[str] | None = None,
    ) -> SuiteExecutionResult:
        if not test_files:
            return SuiteExecutionResult(
                category=category,
                status="skipped",
                detail="No test files generated for this category.",
            )

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "--noconftest",
            *(extra_args or []),
            *[str(p) for p in test_files],
        ]
        env = {**os.environ, "PYTHONPATH": str(code_dir)}
        start = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=code_dir,
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            check=False,
        )
        duration_ms = int((time.perf_counter() - start) * 1000)
        passed, failed = self._parse_pytest_counts(proc.stdout, proc.returncode)
        return SuiteExecutionResult(
            category=category,
            status="passed" if proc.returncode == 0 else "failed",
            exit_code=proc.returncode,
            passed_count=passed,
            failed_count=failed,
            duration_ms=duration_ms,
            stdout=proc.stdout[-4000:],
            stderr=proc.stderr[-4000:],
        )

    def _measure_python_coverage(
        self,
        *,
        code_dir: Path,
        all_test_files: list[Path],
        target_files: list[str],
    ) -> TestCoverageReport:
        if not all_test_files:
            return TestCoverageReport(measured=False, detail="No test files to measure.")

        cov_json_path = code_dir / "coverage.json"
        cov_targets = sorted(
            {
                Path(f).parts[0]
                for f in target_files
                if f.endswith(".py") and Path(f).parts
            }
        ) or ["."]

        cov_args = []
        for tgt in cov_targets:
            cov_args.extend(["--cov", tgt])
        cov_args.extend(["--cov-report", f"json:{cov_json_path}"])

        res = self._run_pytest_suite(
            category="public",
            code_dir=code_dir,
            test_files=all_test_files,
            extra_args=cov_args,
        )
        if not cov_json_path.exists():
            return TestCoverageReport(
                measured=False,
                detail=f"Coverage report was not produced (pytest exit {res.exit_code}).",
            )

        raw = json.loads(cov_json_path.read_text(encoding="utf-8"))
        totals = raw.get("totals", {})
        file_metrics: list[CoverageFileMetric] = []
        for file_path, info in sorted(raw.get("files", {}).items()):
            norm_path = file_path.replace("\\", "/")
            if norm_path.startswith("tests/") or "/test_" in norm_path:
                continue
            summary = info.get("summary", {})
            file_metrics.append(
                CoverageFileMetric(
                    file=norm_path,
                    statements=int(summary.get("num_statements", 0)),
                    covered=int(summary.get("covered_lines", 0)),
                    missing=int(summary.get("missing_lines", 0)),
                    percent_covered=round(float(summary.get("percent_covered", 0.0)), 2),
                )
            )

        return TestCoverageReport(
            measured=True,
            total_statements=int(totals.get("num_statements", 0)),
            covered_statements=int(totals.get("covered_lines", 0)),
            coverage_percent=round(float(totals.get("percent_covered", 0.0)), 2),
            files=file_metrics,
            detail="Measured via pytest-cov on isolated reference implementation.",
        )

    def _mutate_python_workspace(
        self,
        *,
        mutant_dir: Path,
        reference: ReferenceSolutionReport,
    ) -> int:
        added_names = {item.split(":", 1)[-1] for item in reference.added_functions}
        modified_names = {item.split(":", 1)[-1] for item in reference.modified_functions}
        target_names = {n.split(".")[-1] for n in (added_names | modified_names) if n}
        if not target_names:
            return 0

        total_mutated = 0
        for rel in reference.changed_files:
            if not rel.endswith(".py") or Path(rel).name.startswith("test_") or rel.startswith("tests/"):
                continue
            file_path = mutant_dir / rel
            if not file_path.exists():
                continue
            source = file_path.read_text(encoding="utf-8", errors="ignore")
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue
            transformer = _BuggyMutantTransformer(target_names)
            new_tree = ast.fix_missing_locations(transformer.visit(tree))
            if transformer.mutated_count > 0:
                file_path.write_text(ast.unparse(new_tree), encoding="utf-8")
                total_mutated += transformer.mutated_count
        return total_mutated

    def generate_and_verify(
        self,
        db: Session,
        *,
        challenge: ChallengeRecord,
        repository: Repository,
        reference_record: ReferenceSolutionRecord,
        request: TestSuiteGenerateRequest,
    ) -> TestSuiteReport:
        """Generate public/hidden/regression suites and verify reference pass & mutant fail."""
        if reference_record.status != "validated":
            raise ValueError(
                "Reference solution must have status='validated' before generating evaluation test suites."
            )

        reference = ReferenceSolutionService.to_report(reference_record)
        challenge_detail = ChallengeGenerationService.to_detail(challenge)
        codebase_report = self._codebase_service.get_or_analyze(db, repository)

        starter_dir = Path(repository.storage_path).resolve()
        reference_dir = Path(reference.workspace_path).resolve()
        if not starter_dir.exists() or not reference_dir.exists():
            raise FileNotFoundError("Starter or reference workspace directory is missing.")

        bundle = self._generator.generate_bundle(
            challenge=challenge_detail,
            reference=reference,
            codebase_report=codebase_report,
            starter_dir=starter_dir,
            include_property_tests=request.include_property_tests,
        )

        challenge_root = self._challenge_root(challenge.id)
        public_dir = challenge_root / "public_tests"
        hidden_dir = challenge_root / "hidden_tests"
        regression_dir = challenge_root / "regression_tests"

        self._write_suite_files(public_dir, bundle.public_files)
        self._write_suite_files(hidden_dir, bundle.hidden_files)
        self._write_suite_files(regression_dir, bundle.regression_files)

        public_paths = [public_dir / f.path for f in bundle.public_files]
        hidden_paths = [hidden_dir / f.path for f in bundle.hidden_files]
        regression_paths = [regression_dir / f.path for f in bundle.regression_files]

        if bundle.test_framework == "pytest":
            with tempfile.TemporaryDirectory() as tmp_str:
                tmp_root = Path(tmp_str)

                # 1. Execute all 3 suites against isolated copy of Reference Solution
                ref_exec_dir = tmp_root / "ref_exec"
                self._copy_clean_tree(reference_dir, ref_exec_dir)
                pub_res = self._run_pytest_suite(
                    category="public", code_dir=ref_exec_dir, test_files=public_paths
                )
                hid_res = self._run_pytest_suite(
                    category="hidden", code_dir=ref_exec_dir, test_files=hidden_paths
                )
                reg_res = self._run_pytest_suite(
                    category="regression", code_dir=ref_exec_dir, test_files=regression_paths
                )

                # 2. Measure real statement coverage on Reference Solution
                coverage_report = self._measure_python_coverage(
                    code_dir=ref_exec_dir,
                    all_test_files=[*public_paths, *hidden_paths, *regression_paths],
                    target_files=reference.changed_files,
                )

                # 3. Verify unimplemented Starter fails new feature tests while passing regression
                starter_exec_dir = tmp_root / "starter_exec"
                self._copy_clean_tree(starter_dir, starter_exec_dir)
                starter_feature_res = self._run_pytest_suite(
                    category="public",
                    code_dir=starter_exec_dir,
                    test_files=[*public_paths, *hidden_paths],
                )
                starter_reg_res = self._run_pytest_suite(
                    category="regression",
                    code_dir=starter_exec_dir,
                    test_files=regression_paths,
                )

                # 4. Verify intentionally incorrect Mutant fails public+hidden tests
                mutant_dir = tmp_root / "mutant_exec"
                self._copy_clean_tree(reference_dir, mutant_dir)
                mutated_count = self._mutate_python_workspace(
                    mutant_dir=mutant_dir, reference=reference
                )
                if mutated_count > 0:
                    mutant_res = self._run_pytest_suite(
                        category="hidden",
                        code_dir=mutant_dir,
                        test_files=[*public_paths, *hidden_paths],
                    )
                    buggy_detected = mutant_res.status == "failed"
                    mutant_code = mutant_res.exit_code
                    mutant_excerpt = (mutant_res.stdout or mutant_res.stderr)[-1200:]
                else:
                    buggy_detected = starter_feature_res.status == "failed"
                    mutant_code = starter_feature_res.exit_code
                    mutant_excerpt = "No Python functions mutated; verified starter failure."

                mutation_verif = MutationVerificationResult(
                    starter_feature_tests_failed=(starter_feature_res.status == "failed"),
                    starter_regression_tests_passed=(starter_reg_res.status != "failed"),
                    buggy_mutant_detected=buggy_detected,
                    mutant_exit_code=mutant_code,
                    mutant_output_excerpt=mutant_excerpt,
                )
        else:
            skipped = lambda cat: SuiteExecutionResult(  # noqa: E731
                category=cat,
                status="skipped",
                detail=f"Runtime execution for '{bundle.test_framework}' requires installed JS/TS workspace dependencies.",
            )
            pub_res = skipped("public")
            hid_res = skipped("hidden")
            reg_res = skipped("regression")
            coverage_report = TestCoverageReport(
                measured=False,
                detail=f"Coverage measurement requires installed {bundle.test_framework} dependencies.",
            )
            mutation_verif = MutationVerificationResult(
                starter_feature_tests_failed=False,
                starter_regression_tests_passed=False,
                buggy_mutant_detected=False,
                mutant_output_excerpt="Runtime mutant execution skipped for non-Python workspace.",
            )

        ref_exec_report = ReferenceExecutionReport(
            public=pub_res,
            hidden=hid_res,
            regression=reg_res,
        )

        # Determine final status honestly from observed execution
        error_message: str | None = None
        if bundle.test_framework == "pytest":
            failures = [
                r.category
                for r in (pub_res, hid_res, reg_res)
                if r.status == "failed"
            ]
            if failures:
                status = "failed"
                error_message = f"Reference implementation failed suites: {', '.join(failures)}."
            elif not mutation_verif.buggy_mutant_detected:
                status = "failed"
                error_message = "Generated tests failed to detect intentionally incorrect mutant implementation."
            else:
                status = "validated"
        else:
            status = "failed"
            error_message = "Tests generated, but runtime execution could not verify them in this environment."

        # Store suite payload (always omitting raw hidden code in candidate views via to_report)
        suite_payload = {
            "public_test_files": [f.model_dump(mode="json") for f in bundle.public_files],
            "hidden_test_files": [f.model_dump(mode="json") for f in bundle.hidden_files],
            "regression_test_files": [f.model_dump(mode="json") for f in bundle.regression_files],
            "requirement_mappings": [m.model_dump(mode="json") for m in bundle.requirement_mappings],
            "scenarios_covered": bundle.scenarios_covered,
            "coverage_report": coverage_report.model_dump(mode="json"),
            "reference_execution": ref_exec_report.model_dump(mode="json"),
            "mutation_verification": mutation_verif.model_dump(mode="json"),
        }

        existing = db.scalar(
            select(TestSuiteRecord).where(TestSuiteRecord.challenge_id == challenge.id)
        )
        if existing is None:
            record = TestSuiteRecord(
                challenge_id=challenge.id,
                repository_id=repository.id,
                status=status,
                test_framework=bundle.test_framework,
                public_tests_dir=str(public_dir),
                hidden_tests_dir=str(hidden_dir),
                regression_tests_dir=str(regression_dir),
                suite_json=suite_payload,
                error_message=error_message,
            )
            db.add(record)
        else:
            existing.status = status
            existing.test_framework = bundle.test_framework
            existing.public_tests_dir = str(public_dir)
            existing.hidden_tests_dir = str(hidden_dir)
            existing.regression_tests_dir = str(regression_dir)
            existing.suite_json = suite_payload
            existing.error_message = error_message
            record = existing

        db.commit()
        db.refresh(record)

        # Write candidate-safe summary JSON (hidden test contents stripped!)
        safe_report = self.to_report(record, include_hidden=False)
        (challenge_root / "test_suite_report.json").write_text(
            json.dumps(safe_report.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        return safe_report

    @staticmethod
    def to_report(
        record: TestSuiteRecord,
        *,
        include_hidden: bool = False,
    ) -> TestSuiteReport:
        """Convert TestSuiteRecord into TestSuiteReport; strips hidden contents unless include_hidden=True."""
        data = record.suite_json or {}

        raw_hidden = data.get("hidden_test_files", [])
        hidden_specs: list[GeneratedTestFileSpec] = []
        for item in raw_hidden:
            spec = GeneratedTestFileSpec.model_validate(item)
            if not include_hidden:
                spec = spec.model_copy(
                    update={"content": None, "path": f"[hidden]/{Path(spec.path).name}"}
                )
            hidden_specs.append(spec)

        return TestSuiteReport(
            id=record.id,
            challenge_id=record.challenge_id,
            repository_id=record.repository_id,
            status=record.status,  # type: ignore[arg-type]
            test_framework=record.test_framework,
            hidden_tests_isolated=not include_hidden,
            public_tests_dir=record.public_tests_dir,
            hidden_tests_dir=record.hidden_tests_dir if include_hidden else None,
            regression_tests_dir=record.regression_tests_dir,
            public_test_files=[
                GeneratedTestFileSpec.model_validate(f)
                for f in data.get("public_test_files", [])
            ],
            hidden_test_files=hidden_specs,
            regression_test_files=[
                GeneratedTestFileSpec.model_validate(f)
                for f in data.get("regression_test_files", [])
            ],
            requirement_mappings=[
                RequirementTestMapping.model_validate(m)
                for m in data.get("requirement_mappings", [])
            ],
            scenarios_covered=data.get("scenarios_covered", []),
            coverage_report=TestCoverageReport.model_validate(
                data.get("coverage_report", {})
            ),
            reference_execution=ReferenceExecutionReport.model_validate(
                data.get("reference_execution", {})
            ),
            mutation_verification=MutationVerificationResult.model_validate(
                data.get("mutation_verification", {})
            ),
            error_message=record.error_message,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
