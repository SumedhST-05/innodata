"""Tests for Phase 5 Reference Solution Generator, Git patching, and real validation."""

import hashlib
import json
from pathlib import Path
import subprocess

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.challenge import ChallengeRecord
from app.models.repository import Repository
from app.schemas.reference_solution import ReferenceSolutionGenerateRequest
from app.services.ai_provider import AIProvider, AIRequest, AIResponse
from app.services.reference_solution_service import ReferenceSolutionService


def _snapshot_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git" not in p.parts
    }


def _create_python_git_repo(repo_dir: Path) -> str:
    (repo_dir / "app" / "cart").mkdir(parents=True)
    (repo_dir / "app" / "users").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)

    (repo_dir / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (repo_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "cart" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "users" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "cart" / "service.py").write_text(
        "def calculate_cart_total(items: list[dict[str, int]]) -> int:\n"
        "    return sum(item['price_cents'] * item.get('qty', 1) for item in items)\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "users" / "models.py").write_text(
        "class User:\n"
        "    def __init__(self, user_id: int) -> None:\n"
        "        self.user_id = user_id\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_cart_baseline.py").write_text(
        "from app.cart.service import calculate_cart_total\n\n"
        "def test_baseline_cart_total() -> None:\n"
        "    assert calculate_cart_total([{'price_cents': 500, 'qty': 2}]) == 1000\n",
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Baseline"], cwd=repo_dir, check=True, capture_output=True)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return sha


def _setup_approved_challenge(
    client: TestClient, repo_dir: Path
) -> tuple[str, str]:
    import_resp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert import_resp.status_code == 201, import_resp.text
    repo_id = import_resp.json()["repository"]["id"]

    gen_resp = client.post(
        "/api/challenges/generate",
        json={
            "repository_id": repo_id,
            "count": 1,
            "difficulty": "medium",
            "category": "backend_development",
            "seed": 42,
        },
    )
    assert gen_resp.status_code == 201, gen_resp.text
    challenge_id = gen_resp.json()["challenges"][0]["id"]

    # Must fail before approval
    unapproved_resp = client.post(f"/api/challenges/{challenge_id}/reference-solution")
    assert unapproved_resp.status_code == 400

    review_resp = client.post(
        f"/api/challenges/{challenge_id}/review",
        json={"decision": "approved", "review_notes": "Approved for reference implementation"},
    )
    assert review_resp.status_code == 200
    return repo_id, challenge_id


def test_generate_and_validate_reference_solution_end_to_end(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Generate, patch, and validate a real Python reference solution in isolation."""
    repo_dir = tmp_path / "shop-repo"
    recorded_sha = _create_python_git_repo(repo_dir)
    before_hashes = _snapshot_hashes(repo_dir)

    _, challenge_id = _setup_approved_challenge(client, repo_dir)

    ref_resp = client.post(
        f"/api/challenges/{challenge_id}/reference-solution",
        json={"seed": 42, "temperature": 0.1},
    )
    assert ref_resp.status_code == 201, ref_resp.text
    report = ref_resp.json()

    assert report["status"] == "validated"
    assert report["base_commit_sha"] == recorded_sha
    assert "diff --git" in report["git_patch"]
    assert "app/cart/service.py" in report["changed_files"]
    assert len(report["added_functions"]) >= 1
    assert report["unintended_changes"] == []

    exec_res = report["execution_results"]
    assert exec_res["syntax_check"]["status"] == "passed"
    assert exec_res["baseline_tests"]["status"] == "passed"
    assert exec_res["feature_tests"]["status"] == "passed"

    # Workspace exists separately from original imported repo
    workspace = Path(report["workspace_path"])
    assert workspace.exists()
    assert workspace != repo_dir
    assert (workspace.parent / "patch.diff").exists()
    assert (workspace.parent / "reference_report.json").exists()

    # Persisted GET returns identical report
    get_resp = client.get(f"/api/challenges/{challenge_id}/reference-solution")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == report["id"]

    # Original repo was never modified
    assert _snapshot_hashes(repo_dir) == before_hashes


class _StaticMockProvider(AIProvider):
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    @property
    def provider_name(self) -> str:
        return "mock-llm"

    @property
    def model_name(self) -> str:
        return "mock-v1"

    def is_configured(self) -> bool:
        return True

    async def generate(self, request: AIRequest) -> AIResponse:
        return AIResponse(
            content=json.dumps(self._payload),
            provider=self.provider_name,
            model=self.model_name,
        )


@pytest.mark.asyncio
async def test_records_failures_and_unintended_changes_honestly(
    client: TestClient,
    test_db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    """Syntax errors, broken baseline tests, and path traversal must mark status='failed'."""
    repo_dir = tmp_path / "shop-fail-repo"
    _create_python_git_repo(repo_dir)
    repo_id, challenge_id = _setup_approved_challenge(client, repo_dir)

    repo = test_db_session.get(Repository, repo_id)
    challenge = test_db_session.get(ChallengeRecord, challenge_id)
    assert repo is not None and challenge is not None

    # 1. Broken baseline test + unintended modification
    broken_service = ReferenceSolutionService(
        test_settings,
        provider=_StaticMockProvider(
            {
                "edits": [
                    {
                        "path": "app/cart/service.py",
                        "action": "modify",
                        "content": "def calculate_cart_total(items):\n    return -999\n",
                    },
                    {
                        "path": "app/users/models.py",
                        "action": "modify",
                        "content": "class User:\n    pass\n",
                    },
                ],
                "feature_test_files": [],
                "patch_summary": "Broken implementation",
                "known_limitations": [],
            }
        ),
    )
    fail_report = await broken_service.generate_and_validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ReferenceSolutionGenerateRequest(),
    )
    assert fail_report.status == "failed"
    assert fail_report.execution_results.baseline_tests.status == "failed"
    assert any(w.file == "app/users/models.py" for w in fail_report.unintended_changes)

    # 2. Syntax error fails syntax_check
    syntax_service = ReferenceSolutionService(
        test_settings,
        provider=_StaticMockProvider(
            {
                "edits": [
                    {
                        "path": "app/cart/service.py",
                        "action": "modify",
                        "content": "def broken(:\n    pass\n",
                    }
                ],
                "feature_test_files": [],
                "patch_summary": "Syntax error",
                "known_limitations": [],
            }
        ),
    )
    syntax_report = await syntax_service.generate_and_validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ReferenceSolutionGenerateRequest(),
    )
    assert syntax_report.status == "failed"
    assert syntax_report.execution_results.syntax_check.status == "failed"

    # 3. Path traversal edit rejected safely
    traversal_service = ReferenceSolutionService(
        test_settings,
        provider=_StaticMockProvider(
            {
                "edits": [
                    {
                        "path": "../../outside.py",
                        "action": "create",
                        "content": "print('escape')",
                    }
                ],
                "feature_test_files": [],
                "patch_summary": "Traversal attempt",
                "known_limitations": [],
            }
        ),
    )
    traversal_report = await traversal_service.generate_and_validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ReferenceSolutionGenerateRequest(),
    )
    assert traversal_report.status == "failed"
    assert "traversal" in (traversal_report.error_message or "").lower()
