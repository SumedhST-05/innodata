"""Tests for Phase 6 Automated Test Generation Engine, isolation, coverage, and mutation checks."""

from pathlib import Path
import subprocess

from fastapi.testclient import TestClient


def _create_multi_module_python_repo(repo_dir: Path) -> None:
    (repo_dir / "app" / "cart").mkdir(parents=True)
    (repo_dir / "app" / "products").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)

    (repo_dir / "requirements.txt").write_text("pytest\n", encoding="utf-8")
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
        "from app.cart.service import calculate_cart_total\n"
        "from app.products.service import get_product_price\n\n"
        "def test_baseline_cart() -> None:\n"
        "    assert calculate_cart_total([{'price_cents': 300, 'qty': 2}]) == 600\n\n"
        "def test_baseline_product() -> None:\n"
        "    assert get_product_price(1) == 500\n",
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Baseline"], cwd=repo_dir, check=True, capture_output=True)


def test_generate_and_verify_public_hidden_regression_test_suites(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Verify public/hidden/regression generation, Hypothesis tests, coverage, and mutant catching."""
    repo_dir = tmp_path / "shop-suite-repo"
    _create_multi_module_python_repo(repo_dir)

    imp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert imp.status_code == 201, imp.text
    repo_id = imp.json()["repository"]["id"]

    # Generate 2 distinct challenges (cart discount + products extension)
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
    assert gen.status_code == 201, gen.text
    challenges = gen.json()["challenges"]
    assert len(challenges) == 2

    for ch in challenges:
        ch_id = ch["id"]

        # Cannot generate test suite before reference solution
        premature = client.post(f"/api/challenges/{ch_id}/test-suite")
        assert premature.status_code == 400

        # Approve & generate reference solution
        assert (
            client.post(
                f"/api/challenges/{ch_id}/review",
                json={"decision": "approved"},
            ).status_code
            == 200
        )
        ref = client.post(f"/api/challenges/{ch_id}/reference-solution")
        assert ref.status_code == 201, ref.text
        assert ref.json()["status"] == "validated"

        # Generate & verify test suite
        suite_resp = client.post(
            f"/api/challenges/{ch_id}/test-suite",
            json={"include_property_tests": True},
        )
        assert suite_resp.status_code == 201, suite_resp.text
        suite = suite_resp.json()

        assert suite["status"] == "validated"
        assert suite["test_framework"] == "pytest"

        # Hidden test isolation in default candidate-safe response
        assert suite["hidden_tests_isolated"] is True
        assert suite["hidden_tests_dir"] is None
        assert len(suite["hidden_test_files"]) == 1
        assert suite["hidden_test_files"][0]["content"] is None
        assert suite["hidden_test_files"][0]["path"].startswith("[hidden]/")

        # Separate public & regression directories exist
        pub_dir = Path(suite["public_tests_dir"])
        reg_dir = Path(suite["regression_tests_dir"])
        assert pub_dir.exists()
        assert reg_dir.exists()
        assert pub_dir != reg_dir

        # All 3 suites passed on reference solution
        ref_exec = suite["reference_execution"]
        assert ref_exec["public"]["status"] == "passed"
        assert ref_exec["public"]["passed_count"] >= 2
        assert ref_exec["hidden"]["status"] == "passed"
        assert ref_exec["hidden"]["passed_count"] >= 4
        assert ref_exec["regression"]["status"] == "passed"
        assert ref_exec["regression"]["passed_count"] >= 2

        # Real coverage measured via pytest-cov
        cov = suite["coverage_report"]
        assert cov["measured"] is True
        assert cov["total_statements"] > 0
        assert cov["coverage_percent"] > 0

        # Mutation & starter verification
        mut = suite["mutation_verification"]
        assert mut["starter_feature_tests_failed"] is True
        assert mut["starter_regression_tests_passed"] is True
        assert mut["buggy_mutant_detected"] is True
        assert mut["mutant_exit_code"] != 0

        # Requirement-to-test mapping covers every functional requirement
        assert len(suite["requirement_mappings"]) == len(ch["functional_requirements"])
        assert "property_based" in suite["scenarios_covered"]

        # Evaluator view (?include_hidden=true) includes Hypothesis property tests in hidden suite
        eval_resp = client.get(
            f"/api/challenges/{ch_id}/test-suite",
            params={"include_hidden": "true"},
        )
        assert eval_resp.status_code == 200
        eval_suite = eval_resp.json()
        assert eval_suite["hidden_tests_isolated"] is False
        assert eval_suite["hidden_tests_dir"] is not None
        assert Path(eval_suite["hidden_tests_dir"]).exists()
        assert "hypothesis" in (eval_suite["hidden_test_files"][0]["content"] or "")

    assert client.get("/api/challenges/missing-id/test-suite").status_code == 404
    assert client.post("/api/challenges/missing-id/test-suite").status_code == 404
