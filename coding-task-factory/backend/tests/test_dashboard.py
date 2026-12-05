"""Tests for Phase 8 Dashboard metrics, benchmark analytics, safe settings, and list APIs."""

import json
from pathlib import Path
import subprocess

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings


def _create_repo(repo_dir: Path) -> None:
    (repo_dir / "app" / "cart").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)
    (repo_dir / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (repo_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "cart" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "app" / "cart" / "service.py").write_text(
        "def calculate_cart_total(items: list[dict[str, int]]) -> int:\n"
        "    return sum(item['price_cents'] * item.get('qty', 1) for item in items)\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_baseline.py").write_text(
        "from app.cart.service import calculate_cart_total\n\n"
        "def test_baseline_cart() -> None:\n"
        "    assert calculate_cart_total([{'price_cents': 200, 'qty': 3}]) == 600\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Baseline"], cwd=repo_dir, check=True, capture_output=True)


def test_dashboard_metrics_benchmarks_and_list_endpoints_reflect_real_data(
    client: TestClient,
    tmp_path: Path,
) -> None:
    # Empty state returns zero counts and null rates (never fake percentages)
    empty_metrics = client.get("/api/dashboard/metrics").json()
    assert empty_metrics["total_repositories"] == 0
    assert empty_metrics["challenges_generated"] == 0
    assert empty_metrics["validation_success_rate"] is None
    assert empty_metrics["average_generation_time_ms"] is None

    repo_dir = tmp_path / "dash-repo"
    _create_repo(repo_dir)
    imp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert imp.status_code == 201
    repo_id = imp.json()["repository"]["id"]

    gen = client.post(
        "/api/challenges/generate",
        json={"repository_id": repo_id, "count": 2, "seed": 42},
    )
    assert gen.status_code == 201
    ch_id = gen.json()["challenges"][0]["id"]

    assert (
        client.post(f"/api/challenges/{ch_id}/review", json={"decision": "approved"}).status_code
        == 200
    )
    assert client.post(f"/api/challenges/{ch_id}/reference-solution").status_code == 201
    assert client.post(f"/api/challenges/{ch_id}/test-suite").status_code == 201

    metrics = client.get("/api/dashboard/metrics").json()
    assert metrics["total_repositories"] == 1
    assert metrics["challenges_generated"] == 2
    assert metrics["challenges_approved"] == 1
    assert metrics["reference_solutions_validated"] == 1
    assert metrics["test_suites_validated"] == 1
    assert metrics["average_generation_time_ms"] is not None
    assert metrics["average_generation_time_ms"] >= 1.0

    bench = client.get("/api/analytics/benchmarks").json()
    assert bench["total_challenges"] == 2
    assert bench["uniqueness_rate"] == 100.0
    assert bench["reproducibility_rate"] == 100.0
    assert bench["reference_validation_rate"] == 100.0
    assert bench["test_suite_validation_rate"] == 100.0
    assert bench["mutant_detection_rate"] == 100.0
    assert bench["average_coverage_percent"] > 0

    assert len(client.get("/api/reference-solutions").json()) == 1
    suites = client.get("/api/test-suites").json()
    assert len(suites) == 1
    assert suites[0]["hidden_tests_isolated"] is True
    assert isinstance(client.get("/api/validation-reports").json(), list)


def test_runtime_settings_never_exposes_api_key(
    client: TestClient,
    tmp_path: Path,
) -> None:
    secret_settings = Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        repositories_storage_dir=tmp_path / "r",
        challenges_output_dir=tmp_path / "c",
        ai_provider="openai",
        ai_model="gpt-4o-mini",
        ai_api_key="sk-secret-key-must-not-leak",
    )
    client.app.dependency_overrides[get_settings] = lambda: secret_settings  # type: ignore[union-attr]

    resp = client.get("/api/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_api_key_configured"] is True
    assert "sk-secret-key-must-not-leak" not in json.dumps(body)
