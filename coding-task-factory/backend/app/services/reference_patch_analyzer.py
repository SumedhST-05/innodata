"""Git patch extraction, AST function diffing, and unintended change detection."""

import ast
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess

from app.schemas.reference_solution import UnintendedChangeWarning
from app.services.parsers.jsts_parser import JsTsSourceParser
from app.services.repository_analyzer import SKIP_DIRS, TEST_DIR_NAMES


def _run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), "-c", "core.hooksPath=/dev/null", *args],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        check=False,
    )


def prepare_isolated_git_workspace(
    source_repo_dir: Path,
    dest_dir: Path,
    *,
    recorded_commit_sha: str | None = None,
) -> str | None:
    """Create a clean isolated copy of source_repo_dir with a fresh Git baseline commit."""
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)

    base_sha = recorded_commit_sha
    if base_sha is None and (source_repo_dir / ".git").exists():
        rev = _run_git(source_repo_dir, "rev-parse", "HEAD")
        if rev.returncode == 0 and rev.stdout.strip():
            base_sha = rev.stdout.strip()

    for current_root, dirnames, filenames in os.walk(source_repo_dir, followlinks=False):
        dirnames[:] = [
            d for d in dirnames if d != ".git" and d not in {".venv", "venv", "__pycache__", ".pytest_cache"}
        ]
        current = Path(current_root)
        rel_dir = current.relative_to(source_repo_dir)
        target_dir = dest_dir / rel_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        for filename in filenames:
            src_file = current / filename
            if src_file.is_symlink():
                continue
            shutil.copy2(src_file, target_dir / filename)

    _run_git(dest_dir, "init")
    _run_git(dest_dir, "config", "user.email", "task-factory@local.invalid")
    _run_git(dest_dir, "config", "user.name", "Coding Task Factory")
    _run_git(dest_dir, "add", "-A")
    commit_res = _run_git(dest_dir, "commit", "--allow-empty", "-m", "Baseline starter")
    if commit_res.returncode != 0:
        raise RuntimeError(f"Failed to initialize baseline git commit: {commit_res.stderr}")

    if base_sha is None:
        rev = _run_git(dest_dir, "rev-parse", "HEAD")
        if rev.returncode == 0:
            base_sha = rev.stdout.strip() or None

    return base_sha


def extract_git_patch_and_changes(workspace_dir: Path) -> tuple[str, list[str]]:
    """Return (unified_git_patch, changed_relative_file_paths) against baseline HEAD."""
    _run_git(workspace_dir, "add", "-N", ".")
    status_res = _run_git(workspace_dir, "status", "--porcelain")
    changed_files: list[str] = []
    for line in status_res.stdout.splitlines():
        if len(line) >= 4:
            path_part = line[3:].strip()
            if " -> " in path_part:
                path_part = path_part.split(" -> ", 1)[1].strip()
            path_part = path_part.strip('"').replace("\\", "/")
            if path_part and not path_part.startswith(".git"):
                changed_files.append(path_part)

    diff_res = _run_git(workspace_dir, "diff", "HEAD")
    return diff_res.stdout, sorted(set(changed_files))


def _extract_python_function_asts(content: str) -> dict[str, str]:
    """Map function/method qualified names to AST dump strings."""
    mapping: dict[str, str] = {}
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return mapping

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mapping[node.name] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    mapping[f"{node.name}.{item.name}"] = ast.dump(
                        item, include_attributes=False
                    )
    return mapping


def _extract_jsts_functions(path: Path, rel_path: str, content: str) -> set[str]:
    parser = JsTsSourceParser()
    parsed = parser.parse(path, rel_path, content)
    names = {fn.name for fn in parsed.functions}
    for cls in parsed.classes:
        for method in cls.methods:
            names.add(f"{cls.name}.{method}")
    return names


def compare_functions(
    before_contents: dict[str, str],
    workspace_dir: Path,
    changed_files: list[str],
) -> tuple[list[str], list[str]]:
    """Compute (added_functions, modified_functions) across changed files."""
    added: list[str] = []
    modified: list[str] = []

    for rel_path in changed_files:
        file_path = workspace_dir / rel_path
        if not file_path.exists() or not file_path.is_file():
            continue
        ext = file_path.suffix.lower()
        after_text = file_path.read_text(encoding="utf-8", errors="ignore")
        before_text = before_contents.get(rel_path)

        if ext in {".py", ".pyi"}:
            after_map = _extract_python_function_asts(after_text)
            before_map = (
                _extract_python_function_asts(before_text)
                if before_text is not None
                else {}
            )
            for name, dump_str in after_map.items():
                if name not in before_map:
                    added.append(f"{rel_path}:{name}")
                elif before_map[name] != dump_str:
                    modified.append(f"{rel_path}:{name}")
        elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            after_set = _extract_jsts_functions(file_path, rel_path, after_text)
            before_set = (
                _extract_jsts_functions(file_path, rel_path, before_text)
                if before_text is not None
                else set()
            )
            for name in sorted(after_set - before_set):
                added.append(f"{rel_path}:{name}")
            if before_text is not None and before_text != after_text:
                for name in sorted(after_set & before_set):
                    modified.append(f"{rel_path}:{name}")

    return sorted(added), sorted(modified)


def _is_test_file_path(rel_path: str) -> bool:
    posix = PurePosixPath(rel_path)
    parts_lower = [p.lower() for p in posix.parts]
    name_lower = posix.name.lower()
    return (
        any(p in TEST_DIR_NAMES for p in parts_lower)
        or name_lower.startswith("test_")
        or name_lower.endswith("_test.py")
        or name_lower.endswith("_test.go")
        or ".test." in name_lower
        or ".spec." in name_lower
    )


def detect_unintended_changes(
    changed_files: list[str],
    *,
    expected_files: list[str],
    feature_test_files: list[str],
) -> list[UnintendedChangeWarning]:
    """Flag changes outside expected challenge target files and test files."""
    allowed = {p.replace("\\", "/") for p in expected_files} | {
        p.replace("\\", "/") for p in feature_test_files
    }
    warnings: list[UnintendedChangeWarning] = []
    for path in changed_files:
        norm = path.replace("\\", "/")
        if norm in allowed or _is_test_file_path(norm):
            continue
        if norm.split("/")[0] in SKIP_DIRS:
            continue
        warnings.append(
            UnintendedChangeWarning(
                file=norm,
                reason="Modified file is outside challenge files_likely_to_modify and test directories.",
            )
        )
    return warnings
