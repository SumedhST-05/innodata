"""Phase 10 End-to-End Integration, Database Integrity, and Package Export Tests."""

import io
import json
from pathlib import Path
import subprocess
import zipfile

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.execution.docker_runner import DockerSandboxRunner
from app.models.challenge import ChallengeRecord
from app.models.repository import Repository
from app.schemas.validation_report import ChallengeValidationRequest
from app.services.validation_engine import ChallengeValidationEngine
from tests.test_validation_engine import _SimulatedContainerExecutor


def _create_sample_repo(repo_dir: Path) -> None:
    (repo_dir / "app" / "cart").mkdir(parents=True)
    (repo_dir / "app" / "products").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)
    (repo_dir / "README.md").write_text("# Shopping Cart App\n", encoding="utf-8")
    (repo_dir / "requirements.txt").write_text("fastapi\npytest\n", encoding="utf-8")
    (repo_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "cart" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "products" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "cart" / "service.py").write_text(
        "def calculate_cart_total(items: list[dict[str, int]]) -> int:\n"
        "    return sum(item['price_cents'] * item.get('qty', 1) for item in items)\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "products" / "service.py").write_text(
        "def get_product_price(product_id: int) -> int:\n"
        "    return 500 if product_id > 0 else 0\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_baseline.py").write_text(
        "from app.cart.service import calculate_cart_total\n\n"
        "def test_baseline_cart() -> None:\n"
        "    assert calculate_cart_total([{'price_cents': 250, 'qty': 4}]) == 1000\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Baseline"], cwd=repo_dir, check=True, capture_output=True)


def test_complete_ten_step_workflow_and_package_export(
    client: TestClient,
    test_db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    """Verify all 10 integration steps, DB FK cascade integrity, and package export."""
    # Verify SQLite foreign key enforcement is enabled on session
    fk_state = test_db_session.execute(text("PRAGMA foreign_keys")).scalar()
    assert fk_state == 1

    # Step 1: Import repository
    repo_dir = tmp_path / "e2e-shop"
    _create_sample_repo(repo_dir)
    imp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert imp.status_code == 201
    repo_id = imp.json()["repository"]["id"]

    # Step 2: Analyze codebase
    codebase = client.post(f"/api/repositories/{repo_id}/codebase-analysis")
    assert codebase.status_code == 200
    assert codebase.json()["primary_language"] == "Python"

    # Step 3: Generate challenges
    gen = client.post(
        "/api/challenges/generate",
        json={
            "repository_id": repo_id,
            "count": 2,
            "difficulty": "medium",
            "category": "backend_development",
            "seed": 42,
        },
    )
    assert gen.status_code == 201
    ch_id = gen.json()["challenges"][0]["id"]

    # Step 4: Review and approve challenge
    rev = client.post(
        f"/api/challenges/{ch_id}/review",
        json={"decision": "approved", "review_notes": "Ready for E2E"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "approved"

    # Step 5: Generate reference solution
    ref = client.post(f"/api/challenges/{ch_id}/reference-solution")
    assert ref.status_code == 201
    assert ref.json()["status"] == "validated"

    # Step 6: Generate public, hidden, and regression tests
    suite = client.post(f"/api/challenges/{ch_id}/test-suite")
    assert suite.status_code == 201
    assert suite.json()["status"] == "validated"
    assert suite.json()["hidden_tests_isolated"] is True

    # Step 7: Validate reference implementation in simulated hardened Docker
    repo = test_db_session.get(Repository, repo_id)
    challenge = test_db_session.get(ChallengeRecord, ch_id)
    assert repo is not None and challenge is not None

    sim_runner = DockerSandboxRunner(
        executor=_SimulatedContainerExecutor(),
        docker_binary="docker",
    )
    val_engine = ChallengeValidationEngine(test_settings, sandbox_runner=sim_runner)
    val_passed = val_engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(target="reference"),
    )
    assert val_passed.overall_status == "passed"
    assert val_passed.pass_rate == 100.0

    # Step 8: Execute intentionally incorrect candidate implementation
    val_failed = val_engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(
            target="candidate",
            candidate_files={
                "app/cart/service.py": "def calculate_cart_total(items):\n    return 0\n"
            },
        ),
    )
    assert val_failed.overall_status == "failed"

    # Step 9: Generate benchmark report
    bench = client.post(
        "/api/benchmarks/run",
        json={"repository_ids": [repo_id], "challenges_per_repo": 2, "seed": 99},
    )
    assert bench.status_code == 201
    assert bench.json()["metrics"]["challenge_generation_success_rate"] == 100.0

    # Step 10: Verify Dashboard metrics, Analytics, Settings, and Reusable Package Export
    metrics = client.get("/api/dashboard/metrics").json()
    assert metrics["total_repositories"] == 1
    assert metrics["challenges_validated"] == 0
    assert metrics["validation_runs_total"] == 2
    assert metrics["validation_success_rate"] == 50.0  # 1 passed + 1 failed

    # Candidate export must NEVER include hidden_tests or reference_solution
    cand_zip_resp = client.get(f"/api/challenges/{ch_id}/export")
    assert cand_zip_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(cand_zip_resp.content)) as zf:
        names = set(zf.namelist())
        assert "TASK.md" in names
        assert "challenge.json" in names
        assert any(n.startswith("starter/") for n in names)
        assert any(n.startswith("public_tests/") for n in names)
        assert any(n.startswith("regression_tests/") for n in names)
        assert not any(n.startswith("hidden_tests/") for n in names)
        assert not any(n.startswith("reference_solution/") for n in names)
        assert "patch.diff" not in names

    # Full evaluator export includes all artifacts
    full_zip_resp = client.get(
        f"/api/challenges/{ch_id}/export",
        params={"include_hidden": "true"},
    )
    assert full_zip_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(full_zip_resp.content)) as zf:
        full_names = set(zf.namelist())
        assert any(n.startswith("hidden_tests/") for n in full_names)
        assert any(n.startswith("reference_solution/") for n in full_names)
        assert "patch.diff" in full_names
        assert "validation_report.json" in full_names
        assert "benchmark_metrics.json" in full_names

    # Verify DB cascade integrity: deleting repository cascades to challenges
    test_db_session.delete(repo)
    test_db_session.commit()
    assert test_db_session.get(ChallengeRecord, ch_id) is None
