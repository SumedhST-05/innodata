"""Tests for repository ingestion engine, static analyzer, and security checks."""

import io
import json
from pathlib import Path
import subprocess
import zipfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.services.repository_analyzer import RepositoryAnalyzer
from app.services.repository_security import (
    InvalidSourceError,
    validate_github_url,
)


def _build_zip_bytes(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return buffer.getvalue()


def test_import_python_fastapi_zip_sample_repository(client: TestClient) -> None:
    """Sample Repo 1: Python + FastAPI + pytest imported via ZIP upload."""
    archive_bytes = _build_zip_bytes(
        {
            "shopping-app-main/README.md": "# Shopping App\nAPI key example: sk-1234567890abcdef123456\n",
            "shopping-app-main/requirements.txt": "fastapi==0.115.0\nuvicorn\npytest==8.3.0\n",
            "shopping-app-main/app/__init__.py": "",
            "shopping-app-main/app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
            "shopping-app-main/app/products/routes.py": "def list_products(): return []\n",
            "shopping-app-main/app/cart/routes.py": "def get_cart(): return {}\n",
            "shopping-app-main/app/checkout/service.py": "def checkout(): return True\n",
            "shopping-app-main/app/users/models.py": "class User: pass\n",
            "shopping-app-main/tests/test_cart.py": "import pytest\ndef test_ok(): assert True\n",
            "shopping-app-main/.env": "DB_PASSWORD=super_secret_value\n",
        }
    )

    response = client.post(
        "/api/repositories/import",
        files={"file": ("shopping-app.zip", archive_bytes, "application/zip")},
    )
    assert response.status_code == 201, response.text
    payload = response.json()

    repo = payload["repository"]
    analysis = payload["analysis"]

    assert repo["name"] == "shopping-app"
    assert repo["source_type"] == "zip_upload"
    assert analysis["repository_name"] == "shopping-app"
    assert analysis["language"] == "Python"
    assert analysis["framework"] == "FastAPI"
    assert analysis["test_framework"] == "pytest"
    assert analysis["modules"] == ["cart", "checkout", "products", "users"]
    assert "pip" in analysis["package_managers"]
    assert "requirements.txt" in analysis["dependency_files"]
    assert "app" in analysis["source_directories"]
    assert "tests" in analysis["test_directories"]
    assert analysis["ignored_secret_files_count"] == 1
    assert "super_secret_value" not in json.dumps(payload)
    assert "[REDACTED_SECRET]" in analysis["readme_summary"]

    # Verify list, detail, and analysis endpoints
    list_resp = client.get("/api/repositories")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["id"] == repo["id"]

    detail_resp = client.get(f"/api/repositories/{repo['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["primary_language"] == "Python"

    analysis_resp = client.get(f"/api/repositories/{repo['id']}/analysis")
    assert analysis_resp.status_code == 200
    assert analysis_resp.json()["modules"] == ["cart", "checkout", "products", "users"]


def test_import_typescript_react_local_git_repository(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Sample Repo 2: TypeScript + React + Vitest local Git repository."""
    repo_dir = tmp_path / "task-dashboard"
    (repo_dir / "src" / "components").mkdir(parents=True)
    (repo_dir / "src" / "hooks").mkdir(parents=True)
    (repo_dir / "README.md").write_text("# Task Dashboard\nFrontend app.\n", encoding="utf-8")
    (repo_dir / "package.json").write_text(
        json.dumps(
            {
                "name": "task-dashboard",
                "dependencies": {"react": "^18.3.1"},
                "devDependencies": {"typescript": "^5.6.0", "vitest": "^2.1.0"},
                "scripts": {"test": "vitest run"},
            }
        ),
        encoding="utf-8",
    )
    (repo_dir / "package-lock.json").write_text("{}", encoding="utf-8")
    (repo_dir / "src" / "App.tsx").write_text("export function App() { return null; }\n", encoding="utf-8")
    (repo_dir / "src" / "components" / "Card.tsx").write_text("export const Card = () => null;\n", encoding="utf-8")
    (repo_dir / "src" / "hooks" / "useData.ts").write_text("export const useData = () => null;\n", encoding="utf-8")
    (repo_dir / ".env").write_text("VITE_SECRET_KEY=do_not_expose_me\n", encoding="utf-8")

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "README.md", "package.json", "src"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial dashboard commit"], cwd=repo_dir, check=True, capture_output=True)

    response = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    analysis = payload["analysis"]

    assert analysis["repository_name"] == "task-dashboard"
    assert analysis["language"] == "TypeScript"
    assert analysis["framework"] == "React"
    assert analysis["test_framework"] == "vitest"
    assert set(analysis["modules"]) == {"components", "hooks"}
    assert "npm" in analysis["package_managers"]
    assert analysis["git_metadata"]["is_git_repo"] is True
    assert analysis["git_metadata"]["branch"] == "main"
    assert analysis["git_metadata"]["commit_sha"] is not None
    assert analysis["git_metadata"]["commit_message"] == "Initial dashboard commit"
    assert "do_not_expose_me" not in json.dumps(payload)


def test_import_go_gin_zip_sample_repository(client: TestClient) -> None:
    """Sample Repo 3: Go + Gin + go test imported via ZIP upload."""
    archive_bytes = _build_zip_bytes(
        {
            "go.mod": "module example.com/orders\n\ngo 1.22\n\nrequire github.com/gin-gonic/gin v1.10.0\n",
            "cmd/server/main.go": "package main\nfunc main() {}\n",
            "internal/orders/handler.go": "package orders\n",
            "internal/payments/service.go": "package payments\n",
            "internal/orders/handler_test.go": "package orders\nimport \"testing\"\nfunc TestOrder(t *testing.T) {}\n",
        }
    )

    response = client.post(
        "/api/repositories/import",
        data={"name": "orders-service"},
        files={"file": ("orders-service.zip", archive_bytes, "application/zip")},
    )
    assert response.status_code == 201, response.text
    analysis = response.json()["analysis"]

    assert analysis["repository_name"] == "orders-service"
    assert analysis["language"] == "Go"
    assert analysis["framework"] == "Gin"
    assert analysis["test_framework"] == "go test"
    assert "go modules" in analysis["package_managers"]
    assert "go.mod" in analysis["dependency_files"]
    assert "orders" in analysis["modules"]
    assert "payments" in analysis["modules"]


def test_analyzer_supports_java_and_rust_repositories(tmp_path: Path) -> None:
    """Verify static detection for Java (Spring Boot/Maven/JUnit) and Rust (Axum/Cargo)."""
    analyzer = RepositoryAnalyzer()

    java_dir = tmp_path / "java-service"
    (java_dir / "src" / "main" / "java").mkdir(parents=True)
    (java_dir / "src" / "test" / "java").mkdir(parents=True)
    (java_dir / "pom.xml").write_text(
        "<project><dependencies><dependency>spring-boot-starter-web</dependency>"
        "<dependency>junit-jupiter</dependency></dependencies></project>",
        encoding="utf-8",
    )
    (java_dir / "src" / "main" / "java" / "App.java").write_text("class App {}", encoding="utf-8")

    java_analysis = analyzer.analyze(java_dir, repository_name="java-service")
    assert java_analysis.language == "Java"
    assert java_analysis.framework == "Spring Boot"
    assert java_analysis.test_framework == "junit"
    assert "maven" in java_analysis.package_managers

    rust_dir = tmp_path / "rust-api"
    (rust_dir / "src").mkdir(parents=True)
    (rust_dir / "Cargo.toml").write_text(
        '[package]\nname = "rust-api"\n[dependencies]\naxum = "0.7"\ntokio = "1"\n',
        encoding="utf-8",
    )
    (rust_dir / "src" / "main.rs").write_text(
        "fn main() {}\n#[cfg(test)]\nmod tests { #[test] fn it_works() {} }\n",
        encoding="utf-8",
    )

    rust_analysis = analyzer.analyze(rust_dir, repository_name="rust-api")
    assert rust_analysis.language == "Rust"
    assert rust_analysis.framework == "Axum"
    assert rust_analysis.test_framework == "cargo test"
    assert "cargo" in rust_analysis.package_managers


def test_import_github_url_with_mocked_git_clone(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify GitHub URL import invokes safe git clone flags without credential prompts."""
    recorded_cmds: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs):
        recorded_cmds.append(cmd)
        if cmd[0] == "git" and "clone" in cmd:
            target = Path(cmd[-1])
            (target / "src").mkdir(parents=True, exist_ok=True)
            (target / "src" / "index.js").write_text("console.log('hi');\n", encoding="utf-8")
            (target / "package.json").write_text(
                json.dumps({"dependencies": {"express": "^4.19.0"}, "devDependencies": {"jest": "^29.0.0"}}),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    monkeypatch.setattr("app.services.repository_ingestion.subprocess.run", fake_run)

    response = client.post(
        "/api/repositories/import",
        json={"source_type": "github_url", "source": "https://github.com/octocat/hello-world"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["repository"]["name"] == "hello-world"
    assert payload["analysis"]["language"] == "JavaScript"
    assert payload["analysis"]["framework"] == "Express"
    assert payload["analysis"]["test_framework"] == "jest"
    assert any("core.hooksPath=/dev/null" in cmd for cmd in recorded_cmds)
    assert any("--depth" in cmd for cmd in recorded_cmds)


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://github.com/owner/repo",
        "file:///etc/passwd",
        "https://user:token@github.com/owner/repo",
        "https://gitlab.com/owner/repo",
        "--upload-pack=touch /tmp/pwn",
        "https://github.com/owner/repo?foo=bar",
    ],
)
def test_rejects_unsafe_or_non_github_urls(client: TestClient, bad_url: str) -> None:
    with pytest.raises(InvalidSourceError):
        validate_github_url(bad_url)

    resp = client.post(
        "/api/repositories/import",
        json={"source_type": "github_url", "source": bad_url},
    )
    assert resp.status_code == 400


def test_rejects_zip_path_traversal_and_symlinks(client: TestClient) -> None:
    traversal_zip = _build_zip_bytes({"../../evil.py": "print('pwn')"})
    resp = client.post(
        "/api/repositories/import",
        files={"file": ("evil.zip", traversal_zip, "application/zip")},
    )
    assert resp.status_code == 400
    assert "traversal" in resp.json()["detail"].lower()

    # Symlink entry inside ZIP
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.txt")
        info.create_system = 3  # Unix
        info.external_attr = (0o120777) << 16
        zf.writestr(info, "/etc/passwd")
    symlink_resp = client.post(
        "/api/repositories/import",
        files={"file": ("symlink.zip", buf.getvalue(), "application/zip")},
    )
    assert symlink_resp.status_code == 400
    assert "symbolic" in symlink_resp.json()["detail"].lower()


def test_rejects_malformed_and_oversized_archives(
    client: TestClient,
    test_db_session: Session,
    tmp_path: Path,
) -> None:
    # Corrupted ZIP
    bad_resp = client.post(
        "/api/repositories/import",
        files={"file": ("corrupt.zip", b"not-a-zip", "application/zip")},
    )
    assert bad_resp.status_code == 400

    # Malformed repo with no recognized source or manifest files
    empty_code_zip = _build_zip_bytes({"notes.txt": "just some plain text"})
    no_code_resp = client.post(
        "/api/repositories/import",
        files={"file": ("notes.zip", empty_code_zip, "application/zip")},
    )
    assert no_code_resp.status_code == 400

    # Oversized upload limit enforcement
    small_limit_settings = Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        repositories_storage_dir=tmp_path / "repos_small",
        max_upload_size_bytes=128,
    )
    app = client.app
    app.dependency_overrides[get_settings] = lambda: small_limit_settings  # type: ignore[union-attr]
    big_zip = _build_zip_bytes({"main.py": "x = '" + ("a" * 1000) + "'"})
    large_resp = client.post(
        "/api/repositories/import",
        files={"file": ("big.zip", big_zip, "application/zip")},
    )
    assert large_resp.status_code == 413


def test_local_path_authorization_and_404_endpoints(
    client: TestClient,
    tmp_path: Path,
) -> None:
    # Missing local directory
    missing_resp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(tmp_path / "does-not-exist")},
    )
    assert missing_resp.status_code == 400

    # Disabled local path import
    disabled_settings = Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        repositories_storage_dir=tmp_path / "repos_disabled",
        allow_local_repo_import=False,
    )
    client.app.dependency_overrides[get_settings] = lambda: disabled_settings  # type: ignore[union-attr]
    forbidden_resp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(tmp_path)},
    )
    assert forbidden_resp.status_code == 403

    # Unknown repository ID returns 404
    assert client.get("/api/repositories/missing-id").status_code == 404
    assert client.get("/api/repositories/missing-id/analysis").status_code == 404
