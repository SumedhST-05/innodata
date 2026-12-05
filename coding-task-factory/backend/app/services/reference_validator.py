"""Real syntax, lint, baseline test, and feature test runner for isolated workspaces."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import tree_sitter
import tree_sitter_javascript
import tree_sitter_typescript

from app.schemas.reference_solution import CommandCheckResult, ExecutionResultsSummary

JS_LANGUAGE = tree_sitter.Language(tree_sitter_javascript.language())
TS_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_typescript())
TSX_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_tsx())


class ReferenceExecutionValidator:
    """Run real syntax, lint, and test checks inside an isolated workspace."""

    def __init__(self, timeout_seconds: int = 60) -> None:
        self._timeout = timeout_seconds

    def validate(
        self,
        workspace_dir: Path,
        *,
        primary_language: str | None,
        changed_files: list[str],
        feature_test_files: list[str],
    ) -> ExecutionResultsSummary:
        lang = (primary_language or "").lower()
        isolation_mode = "docker" if False else "isolated_workspace"

        syntax_check = self._run_syntax_check(workspace_dir, changed_files)
        lint_check = self._run_lint_check(workspace_dir, changed_files)
        baseline_tests, feature_tests = self._run_tests(
            workspace_dir,
            lang=lang,
            feature_test_files=feature_test_files,
        )

        return ExecutionResultsSummary(
            isolation_mode=isolation_mode,
            syntax_check=syntax_check,
            lint_check=lint_check,
            baseline_tests=baseline_tests,
            feature_tests=feature_tests,
        )

    def _run_subprocess(
        self,
        name: str,
        cmd: list[str],
        *,
        cwd: Path,
        extra_env: dict[str, str] | None = None,
    ) -> CommandCheckResult:
        env = {**os.environ, **(extra_env or {})}
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                env=env,
                check=False,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return CommandCheckResult(
                name=name,
                status="passed" if proc.returncode == 0 else "failed",
                command=" ".join(cmd),
                exit_code=proc.returncode,
                duration_ms=elapsed_ms,
                stdout=proc.stdout[-4000:],
                stderr=proc.stderr[-4000:],
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return CommandCheckResult(
                name=name,
                status="failed",
                command=" ".join(cmd),
                exit_code=124,
                duration_ms=elapsed_ms,
                stderr=f"Command timed out after {self._timeout}s.",
            )
        except OSError as exc:
            return CommandCheckResult(
                name=name,
                status="failed",
                command=" ".join(cmd),
                exit_code=1,
                stderr=str(exc),
            )

    def _run_syntax_check(
        self, workspace_dir: Path, changed_files: list[str]
    ) -> CommandCheckResult:
        py_files = [
            f for f in changed_files if f.endswith(".py") and (workspace_dir / f).exists()
        ]
        jsts_files = [
            f
            for f in changed_files
            if Path(f).suffix.lower() in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
            and (workspace_dir / f).exists()
        ]

        if py_files:
            res = self._run_subprocess(
                "syntax_check",
                [sys.executable, "-m", "py_compile", *py_files],
                cwd=workspace_dir,
            )
            if res.status == "failed" or not jsts_files:
                return res

        if jsts_files:
            parsers = {
                ".js": tree_sitter.Parser(JS_LANGUAGE),
                ".jsx": tree_sitter.Parser(JS_LANGUAGE),
                ".mjs": tree_sitter.Parser(JS_LANGUAGE),
                ".cjs": tree_sitter.Parser(JS_LANGUAGE),
                ".ts": tree_sitter.Parser(TS_LANGUAGE),
                ".tsx": tree_sitter.Parser(TSX_LANGUAGE),
            }
            errors: list[str] = []
            for rel in jsts_files:
                file_path = workspace_dir / rel
                parser = parsers.get(file_path.suffix.lower())
                if parser is not None:
                    tree = parser.parse(file_path.read_bytes())
                    if tree.root_node.has_error:
                        errors.append(f"Syntax error in {rel}")
            if errors:
                return CommandCheckResult(
                    name="syntax_check",
                    status="failed",
                    command="tree-sitter syntax parse",
                    exit_code=1,
                    stderr="\n".join(errors),
                )
            return CommandCheckResult(
                name="syntax_check",
                status="passed",
                command="tree-sitter syntax parse",
                exit_code=0,
                detail=f"Parsed {len(jsts_files)} JS/TS file(s) with zero syntax errors.",
            )

        return CommandCheckResult(
            name="syntax_check",
            status="skipped",
            detail="No supported changed source files to syntax-check.",
        )

    def _run_lint_check(
        self, workspace_dir: Path, changed_files: list[str]
    ) -> CommandCheckResult:
        py_files = [
            f for f in changed_files if f.endswith(".py") and (workspace_dir / f).exists()
        ]
        if py_files:
            ruff_bin = shutil.which("ruff")
            if ruff_bin:
                return self._run_subprocess(
                    "lint_check",
                    [ruff_bin, "check", *py_files],
                    cwd=workspace_dir,
                )
            flake8_bin = shutil.which("flake8")
            if flake8_bin:
                return self._run_subprocess(
                    "lint_check",
                    [flake8_bin, *py_files],
                    cwd=workspace_dir,
                )
            return CommandCheckResult(
                name="lint_check",
                status="skipped",
                detail="No Python linter (ruff/flake8) installed in environment.",
            )

        return CommandCheckResult(
            name="lint_check",
            status="skipped",
            detail="No applicable linter available for changed files.",
        )

    def _run_tests(
        self,
        workspace_dir: Path,
        *,
        lang: str,
        feature_test_files: list[str],
    ) -> tuple[CommandCheckResult, CommandCheckResult]:
        norm_feature = {f.replace("\\", "/") for f in feature_test_files}
        existing_feature = [
            f for f in sorted(norm_feature) if (workspace_dir / f).exists()
        ]

        # Python pytest execution
        all_py_tests = sorted(
            p.relative_to(workspace_dir).as_posix()
            for p in workspace_dir.rglob("*.py")
            if (
                p.name.startswith("test_")
                or p.name.endswith("_test.py")
                or "tests" in p.relative_to(workspace_dir).parts
            )
            and ".venv" not in p.parts
        )
        baseline_py_tests = [p for p in all_py_tests if p not in norm_feature]

        if lang == "python" or all_py_tests:
            py_env = {"PYTHONPATH": str(workspace_dir)}
            if baseline_py_tests:
                baseline_res = self._run_subprocess(
                    "baseline_tests",
                    [sys.executable, "-m", "pytest", "-v", *baseline_py_tests],
                    cwd=workspace_dir,
                    extra_env=py_env,
                )
            else:
                baseline_res = CommandCheckResult(
                    name="baseline_tests",
                    status="skipped",
                    detail="No baseline Python test files found in repository.",
                )

            if existing_feature:
                feature_res = self._run_subprocess(
                    "feature_tests",
                    [sys.executable, "-m", "pytest", "-v", *existing_feature],
                    cwd=workspace_dir,
                    extra_env=py_env,
                )
            else:
                feature_res = CommandCheckResult(
                    name="feature_tests",
                    status="skipped",
                    detail="No new feature test files were generated.",
                )
            return baseline_res, feature_res

        # Go tests
        if lang == "go" or (workspace_dir / "go.mod").exists():
            go_bin = shutil.which("go")
            if not go_bin:
                msg = "Go toolchain not installed in environment."
                return (
                    CommandCheckResult(name="baseline_tests", status="skipped", detail=msg),
                    CommandCheckResult(name="feature_tests", status="skipped", detail=msg),
                )
            baseline_res = self._run_subprocess(
                "baseline_tests",
                [go_bin, "test", "./..."],
                cwd=workspace_dir,
            )
            feature_res = CommandCheckResult(
                name="feature_tests",
                status="skipped",
                detail="Included in go test ./...",
            )
            return baseline_res, feature_res

        # JS / TS tests
        if (workspace_dir / "package.json").exists():
            if (workspace_dir / "node_modules").exists():
                npm_bin = shutil.which("npm")
                if npm_bin:
                    baseline_res = self._run_subprocess(
                        "baseline_tests",
                        [npm_bin, "test"],
                        cwd=workspace_dir,
                    )
                    feature_res = CommandCheckResult(
                        name="feature_tests",
                        status="skipped",
                        detail="Executed via package.json test suite.",
                    )
                    return baseline_res, feature_res
            return (
                CommandCheckResult(
                    name="baseline_tests",
                    status="skipped",
                    detail="node_modules not installed in isolated JS/TS snapshot.",
                ),
                CommandCheckResult(
                    name="feature_tests",
                    status="skipped",
                    detail="node_modules not installed in isolated JS/TS snapshot.",
                ),
            )

        return (
            CommandCheckResult(
                name="baseline_tests",
                status="skipped",
                detail="No recognized test suite found.",
            ),
            CommandCheckResult(
                name="feature_tests",
                status="skipped",
                detail="No feature tests executed.",
            ),
        )
