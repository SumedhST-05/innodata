"""Tests for Phase 9 Multi-Repository Benchmark Evaluation and Reproducibility Engine."""

import io
import json
from pathlib import Path
import subprocess
import zipfile

from fastapi.testclient import TestClient

from app.services.benchmark_engine import semantic_similarity


def _build_zip_bytes(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return buf.getvalue()


def _create_python_git_repo(
    repo_dir: Path,
    *,
    modules: list[str],
    framework: str,
) -> None:
    (repo_dir / "tests").mkdir(parents=True)
    (repo_dir / "app").mkdir(parents=True)
    (repo_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "requirements.txt").write_text(f"{framework.lower()}\npytest\n", encoding="utf-8")

    test_lines = []
    for mod in modules:
        (repo_dir / "app" / mod).mkdir(parents=True)
        (repo_dir / "app" / mod / "__init__.py").write_text("", encoding="utf-8")
        (repo_dir / "app" / mod / "service.py").write_text(
            f"def get_{mod}_status(item_id: int) -> dict[str, object]:\n"
            f"    return {{'module': '{mod}', 'id': item_id, 'active': True}}\n",
            encoding="utf-8",
        )
        test_lines.append(f"from app.{mod}.service import get_{mod}_status")

    test_lines.append("")
    for mod in modules:
        test_lines.append(f"def test_{mod}_baseline() -> None:")
        test_lines.append(f"    assert get_{mod}_status(1)['active'] is True")

    (repo_dir / "tests" / "test_baseline.py").write_text(
        "\n".join(test_lines) + "\n", encoding="utf-8"
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Baseline"], cwd=repo_dir, check=True, capture_output=True)


def test_semantic_similarity_recognizes_paraphrased_equivalent_tasks() -> None:
    """Equivalent task intent with different wording should score high semantic similarity."""
    a = (
        "Add Discount Code Support to Cart. Extend cart service to apply percentage "
        "discounts, validate active codes, and reject expired discount codes."
    )
    b = (
        "Support Promotional Percentage Discounts in Cart. Update cart service to validate "
        "discount codes, apply percentage reductions, and reject expired codes."
    )
    unrelated = "Add database connection pooling and Prometheus metrics exporter to server."

    sim_equiv = semantic_similarity(a, b)
    sim_diff = semantic_similarity(a, unrelated)
    assert sim_equiv >= 0.55
    assert sim_equiv > sim_diff * 2


def test_benchmark_engine_runs_across_three_repositories_with_ten_challenges_each(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Completion criteria: >=3 repositories, >=10 challenges per repo, real metrics & faults."""
    # Repo 1: Python + FastAPI
    repo1 = tmp_path / "shopping-app"
    _create_python_git_repo(
        repo1, modules=["products", "cart", "checkout", "users"], framework="FastAPI"
    )
    r1 = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo1)},
    )
    assert r1.status_code == 201

    # Repo 2: Python + Flask
    repo2 = tmp_path / "inventory-api"
    _create_python_git_repo(
        repo2, modules=["warehouse", "suppliers", "orders", "alerts"], framework="Flask"
    )
    r2 = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo2)},
    )
    assert r2.status_code == 201

    # Repo 3: TypeScript + React + Express
    ts_zip = _build_zip_bytes(
        {
            "package.json": json.dumps(
                {
                    "name": "orders-web",
                    "dependencies": {"react": "^18.3.1", "express": "^4.19.0"},
                    "devDependencies": {"typescript": "^5.6.0", "vitest": "^2.1.0"},
                }
            ),
            "src/components/OrderList.tsx": "export function OrderList() { return null; }\n",
            "src/hooks/useOrders.ts": "export function useOrders() { return []; }\n",
            "src/orders/service.ts": "export function calcOrder(n: number) { return n * 10; }\n",
            "src/routes/orders.ts": (
                "import express from 'express';\n"
                "const router = express.Router();\n"
                "router.get('/orders', listOrders);\n"
                "function listOrders() { return []; }\n"
            ),
            "tests/orders.test.ts": "import { it, expect } from 'vitest'; it('ok', () => expect(1).toBe(1));\n",
        }
    )
    r3 = client.post(
        "/api/repositories/import",
        files={"file": ("orders-web.zip", ts_zip, "application/zip")},
    )
    assert r3.status_code == 201

    # Run full multi-repo benchmark experiment (10 challenges per repository = 30 total)
    bench_resp = client.post(
        "/api/benchmarks/run",
        json={
            "challenges_per_repo": 10,
            "repeat_runs": 2,
            "seed": 42,
            "temperature": 0.2,
            "run_reference_and_tests": True,
        },
    )
    assert bench_resp.status_code == 201, bench_resp.text
    report = bench_resp.json()

    assert len(report["dataset_details"]) == 3
    assert len(report["per_repository_results"]) == 3
    assert sum(r["generated_challenges"] for r in report["per_repository_results"]) == 30

    metrics = report["metrics"]
    assert metrics["challenge_generation_success_rate"] == 100.0
    assert metrics["diversity_categories_count"] >= 6
    assert metrics["diversity_difficulties_count"] == 3
    assert metrics["diversity_languages_count"] == 2
    assert metrics["diversity_modules_count"] >= 10
    assert metrics["reference_implementation_success_rate"] == 100.0
    assert metrics["test_pass_rate"] == 100.0
    assert metrics["regression_failure_rate"] == 0.0
    assert metrics["reproducibility_rate"] == 100.0
    assert metrics["test_effectiveness_rate"] == 100.0

    # Verify reproducibility evidence
    repro = report["reproducibility_report"]
    assert repro["comparisons_count"] >= 6
    assert repro["equivalent_count"] == repro["comparisons_count"]

    # Verify controlled fault-injection evidence across multiple mutant strategies
    eff = report["test_effectiveness_report"]
    assert eff["total_faults_injected"] >= 6
    assert eff["faults_detected"] == eff["total_faults_injected"]
    fault_types = {c["fault_type"] for c in eff["cases"]}
    assert {"wrong_constant_return", "bypass_validation_guards", "zero_return_fault"}.issubset(
        fault_types
    )

    # Verify limitations & failed experiments are reported honestly (TS runtime skipped)
    assert len(report["limitations"]) >= 1
    assert any("test_suite" == f["stage"] for f in report["failed_experiments"])

    # Verify persisted GET endpoints
    exp_list = client.get("/api/benchmarks/experiments")
    assert exp_list.status_code == 200
    assert len(exp_list.json()) == 1
    assert client.get(f"/api/benchmarks/experiments/{report['id']}").status_code == 200
    assert client.get("/api/benchmarks/experiments/missing-id").status_code == 404
