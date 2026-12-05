"""Static repository analyzer supporting Python, JS, TS, Java, Go, and Rust."""

from collections import defaultdict
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib

from app.schemas.repository import (
    FolderNode,
    GitMetadata,
    LanguageStat,
    RepositoryAnalysis,
)
from app.services.repository_security import (
    is_secret_file,
    redact_secrets,
    sanitize_remote_url,
)

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
    ".tox",
    ".eggs",
    ".next",
    ".nuxt",
    "coverage",
}

LANGUAGE_EXTENSIONS: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".rs": "Rust",
}

DEPENDENCY_FILE_MANAGERS: dict[str, str] = {
    "requirements.txt": "pip",
    "pyproject.toml": "pyproject",
    "setup.py": "setuptools",
    "setup.cfg": "setuptools",
    "pipfile": "pipenv",
    "poetry.lock": "poetry",
    "uv.lock": "uv",
    "environment.yml": "conda",
    "package.json": "npm",
    "package-lock.json": "npm",
    "yarn.lock": "yarn",
    "pnpm-lock.yaml": "pnpm",
    "bun.lock": "bun",
    "bun.lockb": "bun",
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
    "go.mod": "go modules",
    "go.sum": "go modules",
    "cargo.toml": "cargo",
    "cargo.lock": "cargo",
}

SOURCE_DIR_NAMES = {
    "src",
    "app",
    "backend",
    "frontend",
    "lib",
    "pkg",
    "cmd",
    "internal",
    "crates",
    "server",
    "client",
}

TEST_DIR_NAMES = {"tests", "test", "__tests__", "spec", "specs"}

NON_MODULE_DIRS = SKIP_DIRS | TEST_DIR_NAMES | {"docs", "scripts", "docker", ".github"}

PRIMARY_FRAMEWORK_PRIORITY = [
    "FastAPI",
    "Django",
    "Flask",
    "Next.js",
    "NestJS",
    "React",
    "Vue",
    "Angular",
    "Svelte",
    "Express",
    "Fastify",
    "Spring Boot",
    "Quarkus",
    "Micronaut",
    "Gin",
    "Echo",
    "Fiber",
    "Chi",
    "Axum",
    "Actix-web",
    "Rocket",
    "Starlette",
    "Vite",
    "SQLAlchemy",
    "Tokio",
]


class RepositoryAnalyzer:
    """Analyze a repository directory statically without executing repository scripts."""

    def analyze(
        self,
        repo_path: Path,
        *,
        repository_name: str,
        git_source_path: Path | None = None,
    ) -> RepositoryAnalysis:
        """Inspect source files, dependencies, frameworks, tests, structure, and Git info."""
        language_counts: dict[str, int] = defaultdict(int)
        language_bytes: dict[str, int] = defaultdict(int)
        dependency_files: list[str] = []
        package_managers: set[str] = set()
        frameworks: set[str] = set()
        test_frameworks: set[str] = set()
        source_dirs: set[str] = set()
        test_dirs: set[str] = set()
        ignored_secret_count = 0
        total_files = 0
        readme_file: str | None = None
        readme_summary: str | None = None

        go_test_files = False
        rust_test_files = False
        python_test_files: list[Path] = []

        root = repo_path.resolve()

        for current_root, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            current_path = Path(current_root)
            rel_dir = current_path.relative_to(root)
            rel_dir_posix = "." if str(rel_dir) == "." else rel_dir.as_posix()

            lower_parts = {p.lower() for p in rel_dir.parts}
            is_in_test_dir = bool(lower_parts & TEST_DIR_NAMES) or "src/test" in rel_dir_posix.lower()
            if is_in_test_dir and rel_dir_posix != ".":
                # Record top-most test directory
                for idx, part in enumerate(rel_dir.parts):
                    if part.lower() in TEST_DIR_NAMES:
                        test_dirs.add(Path(*rel_dir.parts[: idx + 1]).as_posix())
                        break
                if "src/test" in rel_dir_posix.lower():
                    test_dirs.add("src/test")

            for filename in sorted(filenames):
                file_path = current_path / filename
                rel_file = file_path.relative_to(root).as_posix()

                if is_secret_file(file_path):
                    ignored_secret_count += 1
                    continue

                total_files += 1
                lower_name = filename.lower()

                # README at repository root
                if rel_dir_posix == "." and lower_name in {
                    "readme.md",
                    "readme.rst",
                    "readme.txt",
                    "readme",
                } and readme_file is None:
                    readme_file = rel_file
                    readme_summary = self._read_readme(file_path)

                # Dependency / config files
                manager = self._match_dependency_file(lower_name)
                if manager is not None:
                    dependency_files.append(rel_file)
                    if manager != "pyproject":
                        package_managers.add(manager)
                    self._inspect_dependency_file(
                        file_path,
                        lower_name,
                        package_managers=package_managers,
                        frameworks=frameworks,
                        test_frameworks=test_frameworks,
                    )

                if lower_name in {"pytest.ini", "conftest.py"}:
                    test_frameworks.add("pytest")
                elif lower_name.startswith("vitest.config."):
                    test_frameworks.add("vitest")
                elif lower_name.startswith("jest.config."):
                    test_frameworks.add("jest")

                # Source languages
                ext = file_path.suffix.lower()
                lang = LANGUAGE_EXTENSIONS.get(ext)
                if lang:
                    try:
                        size = file_path.stat().st_size
                    except OSError:
                        size = 0
                    language_counts[lang] += 1
                    language_bytes[lang] += size

                    if not is_in_test_dir and rel_dir.parts:
                        first_part = rel_dir.parts[0]
                        if first_part.lower() in SOURCE_DIR_NAMES:
                            source_dirs.add(first_part)
                        elif first_part.lower() not in NON_MODULE_DIRS:
                            source_dirs.add(first_part)

                    if lang == "Go" and lower_name.endswith("_test.go"):
                        go_test_files = True
                    elif lang == "Rust" and (is_in_test_dir or self._rust_file_has_tests(file_path)):
                        rust_test_files = True
                    elif lang == "Python" and (
                        is_in_test_dir
                        or lower_name.startswith("test_")
                        or lower_name.endswith("_test.py")
                    ):
                        python_test_files.append(file_path)

        if go_test_files:
            test_frameworks.add("go test")
        if rust_test_files:
            test_frameworks.add("cargo test")
        if python_test_files and "pytest" not in test_frameworks:
            self._detect_python_test_framework(python_test_files, test_frameworks)

        # Fallback lightweight source import inspection when no frameworks found via dependency files
        if not frameworks and language_counts:
            self._infer_frameworks_from_source(root, frameworks)

        languages_list = [
            LanguageStat(
                language=lang,
                file_count=count,
                bytes=language_bytes[lang],
            )
            for lang, count in sorted(
                language_counts.items(),
                key=lambda item: (-item[1], -language_bytes[item[0]], item[0]),
            )
        ]

        primary_language = languages_list[0].language if languages_list else None
        sorted_frameworks = self._sort_frameworks(frameworks)
        primary_framework = sorted_frameworks[0] if sorted_frameworks else None
        sorted_test_frameworks = sorted(test_frameworks)
        primary_test_framework = sorted_test_frameworks[0] if sorted_test_frameworks else None

        sorted_source_dirs = sorted(source_dirs)
        modules = self._extract_modules(root, sorted_source_dirs)
        folder_structure = self._build_folder_tree(root, root, depth=0, max_depth=3)
        git_metadata = self._collect_git_metadata(git_source_path or root)

        return RepositoryAnalysis(
            repository_name=repository_name,
            language=primary_language,
            framework=primary_framework,
            test_framework=primary_test_framework,
            modules=modules,
            languages=languages_list,
            frameworks=sorted_frameworks,
            package_managers=sorted(package_managers),
            dependency_files=sorted(dependency_files),
            test_frameworks=sorted_test_frameworks,
            source_directories=sorted_source_dirs,
            test_directories=sorted(test_dirs),
            folder_structure=folder_structure,
            readme_file=readme_file,
            readme_summary=readme_summary,
            git_metadata=git_metadata,
            file_count=total_files,
            ignored_secret_files_count=ignored_secret_count,
        )

    def _match_dependency_file(self, lower_name: str) -> str | None:
        if lower_name in DEPENDENCY_FILE_MANAGERS:
            return DEPENDENCY_FILE_MANAGERS[lower_name]
        if lower_name.startswith("requirements") and lower_name.endswith(".txt"):
            return "pip"
        return None

    def _read_text_safe(self, path: Path, max_bytes: int = 256 * 1024) -> str:
        try:
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                return f.read(max_bytes)
        except OSError:
            return ""

    def _read_readme(self, path: Path) -> str:
        content = self._read_text_safe(path, max_bytes=8192).strip()
        return redact_secrets(content)

    def _inspect_dependency_file(
        self,
        file_path: Path,
        lower_name: str,
        *,
        package_managers: set[str],
        frameworks: set[str],
        test_frameworks: set[str],
    ) -> None:
        text = self._read_text_safe(file_path)
        if not text:
            return
        lower_text = text.lower()

        if lower_name == "pyproject.toml":
            try:
                parsed = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                parsed = {}
            tool = parsed.get("tool", {}) if isinstance(parsed, dict) else {}
            if "poetry" in tool:
                package_managers.add("poetry")
            elif "uv" in tool:
                package_managers.add("uv")
            else:
                package_managers.add("pip/setuptools")
            if "pytest" in tool:
                test_frameworks.add("pytest")
            self._match_python_deps(lower_text, frameworks, test_frameworks)

        elif lower_name.startswith("requirements") or lower_name in {"setup.py", "setup.cfg", "pipfile"}:
            self._match_python_deps(lower_text, frameworks, test_frameworks)

        elif lower_name == "package.json":
            try:
                pkg = json.loads(text)
            except json.JSONDecodeError:
                pkg = {}
            deps: dict[str, object] = {}
            if isinstance(pkg, dict):
                for section in ("dependencies", "devDependencies", "peerDependencies"):
                    section_val = pkg.get(section)
                    if isinstance(section_val, dict):
                        deps.update(section_val)
            dep_names = {k.lower() for k in deps}
            scripts_text = json.dumps(pkg.get("scripts", {})).lower() if isinstance(pkg, dict) else ""

            js_framework_map = {
                "next": "Next.js",
                "@nestjs/core": "NestJS",
                "react": "React",
                "vue": "Vue",
                "@angular/core": "Angular",
                "svelte": "Svelte",
                "express": "Express",
                "fastify": "Fastify",
                "vite": "Vite",
            }
            for dep, fw in js_framework_map.items():
                if dep in dep_names:
                    frameworks.add(fw)

            for tf in ("vitest", "jest", "mocha", "playwright", "cypress"):
                if tf in dep_names or tf in scripts_text:
                    test_frameworks.add(tf)

        elif lower_name in {"pom.xml", "build.gradle", "build.gradle.kts"}:
            if "spring-boot" in lower_text:
                frameworks.add("Spring Boot")
            if "quarkus" in lower_text:
                frameworks.add("Quarkus")
            if "micronaut" in lower_text:
                frameworks.add("Micronaut")
            if "junit" in lower_text:
                test_frameworks.add("junit")
            if "testng" in lower_text:
                test_frameworks.add("testng")

        elif lower_name == "go.mod":
            go_map = {
                "github.com/gin-gonic/gin": "Gin",
                "github.com/labstack/echo": "Echo",
                "github.com/gofiber/fiber": "Fiber",
                "github.com/go-chi/chi": "Chi",
                "github.com/gorilla/mux": "Gorilla Mux",
            }
            for mod_path, fw in go_map.items():
                if mod_path in lower_text:
                    frameworks.add(fw)

        elif lower_name == "cargo.toml":
            rust_map = {
                "axum": "Axum",
                "actix-web": "Actix-web",
                "rocket": "Rocket",
                "tokio": "Tokio",
                "warp": "Warp",
            }
            for crate, fw in rust_map.items():
                if re.search(rf"\b{re.escape(crate)}\b", lower_text):
                    frameworks.add(fw)

    def _match_python_deps(
        self,
        lower_text: str,
        frameworks: set[str],
        test_frameworks: set[str],
    ) -> None:
        py_map = {
            "fastapi": "FastAPI",
            "django": "Django",
            "flask": "Flask",
            "starlette": "Starlette",
            "tornado": "Tornado",
            "sqlalchemy": "SQLAlchemy",
            "celery": "Celery",
            "typer": "Typer",
            "click": "Click",
        }
        for pkg, fw in py_map.items():
            if re.search(rf"\b{re.escape(pkg)}\b", lower_text):
                frameworks.add(fw)
        if re.search(r"\bpytest\b", lower_text):
            test_frameworks.add("pytest")

    def _rust_file_has_tests(self, file_path: Path) -> bool:
        text = self._read_text_safe(file_path, max_bytes=32 * 1024)
        return "#[test]" in text or "#[cfg(test)]" in text

    def _detect_python_test_framework(
        self, test_files: list[Path], test_frameworks: set[str]
    ) -> None:
        for path in test_files[:20]:
            text = self._read_text_safe(path, max_bytes=16 * 1024)
            if "import pytest" in text or "from pytest" in text:
                test_frameworks.add("pytest")
            if "import unittest" in text or "from unittest" in text:
                test_frameworks.add("unittest")

    def _infer_frameworks_from_source(self, root: Path, frameworks: set[str]) -> None:
        checked = 0
        for current_root, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for filename in sorted(filenames):
                if not filename.endswith(".py"):
                    continue
                checked += 1
                text = self._read_text_safe(Path(current_root) / filename, max_bytes=16 * 1024)
                if "from fastapi" in text or "import fastapi" in text:
                    frameworks.add("FastAPI")
                elif "from flask" in text or "import flask" in text:
                    frameworks.add("Flask")
                elif "from django" in text or "import django" in text:
                    frameworks.add("Django")
                if checked >= 25:
                    return

    def _sort_frameworks(self, frameworks: set[str]) -> list[str]:
        priority_index = {name: idx for idx, name in enumerate(PRIMARY_FRAMEWORK_PRIORITY)}
        return sorted(frameworks, key=lambda name: (priority_index.get(name, 999), name))

    def _extract_modules(self, root: Path, source_directories: list[str]) -> list[str]:
        """Extract domain/module names from primary source directories."""
        modules: list[str] = []
        seen: set[str] = set()

        candidate_bases: list[Path] = []
        for src_dir in source_directories:
            src_path = root / src_dir
            if src_path.is_dir():
                # If src_dir is a container like "src" or "app" or "backend", check one level deeper if needed
                sub_dirs = [
                    d
                    for d in sorted(src_path.iterdir())
                    if d.is_dir() and d.name not in NON_MODULE_DIRS and not d.name.startswith(".")
                ]
                if sub_dirs:
                    # Handle Python `backend/app/<modules>` or `src/<pkg>/<modules>` cleanly
                    if len(sub_dirs) == 1 and sub_dirs[0].name in {"app", "src"}:
                        deeper = [
                            d
                            for d in sorted(sub_dirs[0].iterdir())
                            if d.is_dir()
                            and d.name not in NON_MODULE_DIRS
                            and not d.name.startswith(".")
                        ]
                        candidate_bases.extend(deeper or sub_dirs)
                    else:
                        candidate_bases.extend(sub_dirs)
                else:
                    candidate_bases.append(src_path)

        for entry in candidate_bases:
            if entry.name not in seen:
                seen.add(entry.name)
                modules.append(entry.name)

        if not modules:
            for item in sorted(root.iterdir()):
                if (
                    item.is_file()
                    and item.suffix.lower() in LANGUAGE_EXTENSIONS
                    and item.stem not in {"__init__", "setup", "conftest"}
                ):
                    if item.stem not in seen:
                        seen.add(item.stem)
                        modules.append(item.stem)

        return modules[:25]

    def _build_folder_tree(
        self,
        root: Path,
        current: Path,
        *,
        depth: int,
        max_depth: int,
    ) -> list[FolderNode]:
        if depth >= max_depth:
            return []

        nodes: list[FolderNode] = []
        try:
            entries = sorted(
                current.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return []

        for entry in entries:
            if entry.name in SKIP_DIRS or is_secret_file(entry):
                continue
            rel = entry.relative_to(root).as_posix()
            if entry.is_dir():
                children = self._build_folder_tree(
                    root, entry, depth=depth + 1, max_depth=max_depth
                )
                nodes.append(
                    FolderNode(name=entry.name, path=rel, kind="directory", children=children)
                )
            else:
                nodes.append(FolderNode(name=entry.name, path=rel, kind="file"))
            if len(nodes) >= 40:
                break
        return nodes

    def _collect_git_metadata(self, repo_path: Path) -> GitMetadata:
        git_dir = repo_path / ".git"
        if not git_dir.exists():
            return GitMetadata(is_git_repo=False)

        def run_git(*args: str) -> str | None:
            try:
                result = subprocess.run(
                    ["git", "-C", str(repo_path), "-c", "core.hooksPath=/dev/null", *args],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                return None
            if result.returncode != 0:
                return None
            return result.stdout.strip() or None

        commit_sha = run_git("rev-parse", "HEAD")
        short_sha = run_git("rev-parse", "--short", "HEAD")
        branch = run_git("rev-parse", "--abbrev-ref", "HEAD")
        commit_timestamp = run_git("log", "-1", "--format=%cI")
        raw_message = run_git("log", "-1", "--format=%s")
        raw_remote = run_git("remote", "get-url", "origin")

        return GitMetadata(
            is_git_repo=True,
            branch=branch,
            commit_sha=commit_sha,
            short_sha=short_sha,
            commit_timestamp=commit_timestamp,
            commit_message=redact_secrets(raw_message) if raw_message else None,
            remote_url=sanitize_remote_url(raw_remote),
        )
