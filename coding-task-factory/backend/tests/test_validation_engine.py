"""Tests for Phase 7 DockerSandboxRunner and 10-step Challenge Validation Engine."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.execution.docker_runner import DockerSandboxRunner
from app.execution.runner import ExecutionRequest
from app.models.challenge import ChallengeRecord
from app.models.repository import Repository
from app.schemas.validation_report import ChallengeValidationRequest
from app.services.validation_engine import ChallengeValidationEngine


def _create_python_git_repo(repo_dir: Path) -> None:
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
        "    assert calculate_cart_total([{'price_cents': 400, 'qty': 2}]) == 800\n",
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Baseline"], cwd=repo_dir, check=True, capture_output=True)


def _setup_full_challenge_pipeline(client: TestClient, repo_dir: Path) -> tuple[str, str]:
    imp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert imp.status_code == 201
    repo_id = imp.json()["repository"]["id"]

    gen = client.post(
        "/api/challenges/generate",
        json={
            "repository_id": repo_id,
            "count": 1,
            "difficulty": "medium",
            "category": "backend_development",
            "seed": 42,
        },
    )
    assert gen.status_code == 201
    ch_id = gen.json()["challenges"][0]["id"]

    assert (
        client.post(f"/api/challenges/{ch_id}/review", json={"decision": "approved"}).status_code
        == 200
    )
    assert client.post(f"/api/challenges/{ch_id}/reference-solution").status_code == 201
    assert client.post(f"/api/challenges/{ch_id}/test-suite").status_code == 201
    return repo_id, ch_id


class _SimulatedContainerExecutor:
    """Simulates `docker` CLI while enforcing security flags and running real pytest/py_compile."""

    def __init__(self, *, force_timeout_on: str | None = None) -> None:
        self.commands: list[list[str]] = []
        self.cleaned_containers: list[str] = []
        self._force_timeout_on = force_timeout_on

    def __call__(self, cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
        self.commands.append(cmd)
        if cmd[1:] == ["info"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="Docker Ready", stderr="")
        if len(cmd) >= 4 and cmd[1] == "rm" and cmd[2] == "-f":
            self.cleaned_containers.append(cmd[3])
            return subprocess.CompletedProcess(cmd, 0, stdout=cmd[3], stderr="")

        # Verify hardened Docker security flags on every `docker run`
        assert cmd[1] == "run"
        assert "--rm" in cmd
        assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
        assert "--read-only" in cmd
        assert "--cap-drop" in cmd and cmd[cmd.index("--cap-drop") + 1] == "ALL"
        assert "--security-opt" in cmd and "no-new-privileges:true" in cmd
        assert "--user" in cmd
        assert "--cpus" in cmd
        assert "--memory" in cmd
        assert "--pids-limit" in cmd

        # Extract inner command after image name and parse Docker flags before it
        img_idx = cmd.index("coding-task-factory-sandbox:latest")
        inner = cmd[img_idx + 1 :]

        mounts: dict[str, Path] = {}
        i = 0
        while i < img_idx:
            if cmd[i] == "-v":
                spec = cmd[i + 1]
                # Handle Windows drive letter (e.g. C:\foo:/workspace:ro)
                parts = spec.rsplit(":", 2)
                host_path = Path(parts[0])
                container_path = parts[1]
                mounts[container_path] = host_path
                i += 2
            else:
                i += 1

        # Enforce candidate vs hidden-test container separation
        if any(arg.startswith("/public_tests") for arg in inner):
            assert "/hidden_tests" not in mounts

        if self._force_timeout_on and any(self._force_timeout_on in arg for arg in inner):
            raise subprocess.TimeoutExpired(cmd, timeout)

        # Map container paths (/workspace, /public_tests, /hidden_tests, /regression_tests)
        ws_dir = mounts["/workspace"]
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp_ws = Path(tmp_str)
            shutil.copytree(ws_dir, tmp_ws / "ws")
            exec_dir = tmp_ws / "ws"

            mapped_cmd: list[str] = []
            for idx_arg, arg in enumerate(inner):
                if idx_arg == 0 and arg == "python":
                    mapped_cmd.append(sys.executable)
                elif idx_arg == 0 and arg == "pytest":
                    mapped_cmd.extend([sys.executable, "-m", "pytest"])
                elif arg.startswith("/public_tests/"):
                    mapped_cmd.append(str(mounts["/public_tests"] / arg.removeprefix("/public_tests/")))
                elif arg.startswith("/hidden_tests/"):
                    mapped_cmd.append(str(mounts["/hidden_tests"] / arg.removeprefix("/hidden_tests/")))
                elif arg.startswith("/regression_tests/"):
                    mapped_cmd.append(str(mounts["/regression_tests"] / arg.removeprefix("/regression_tests/")))
                else:
                    mapped_cmd.append(arg)

            proc = subprocess.run(
                mapped_cmd,
                cwd=exec_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, "PYTHONPATH": str(exec_dir)},
                check=False,
            )
            return subprocess.CompletedProcess(cmd, proc.returncode, stdout=proc.stdout, stderr=proc.stderr)


def test_refuses_host_execution_when_docker_unavailable(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never execute untrusted code on the host if Docker is missing."""
    monkeypatch.setattr("app.execution.docker_runner.shutil.which", lambda _: None)

    runner = DockerSandboxRunner()
    assert runner.is_available() is False
    res = runner.run(ExecutionRequest(workspace_path=tmp_path, command=["pytest"]))
    assert res.isolation_error is True
    assert res.exit_code == -1
    assert "refusing to execute" in res.stderr.lower()

    repo_dir = tmp_path / "no-docker-repo"
    _create_python_git_repo(repo_dir)
    _, ch_id = _setup_full_challenge_pipeline(client, repo_dir)

    resp = client.post(f"/api/challenges/{ch_id}/validate")
    assert resp.status_code == 201, resp.text
    report = resp.json()
    assert report["overall_status"] == "execution_error"
    assert "docker" in (report["error_message"] or "").lower()


def test_validation_pipeline_passed_partial_failed_invalid_and_timeout(
    client: TestClient,
    test_db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    """Verify all 5 validation statuses with real test execution inside simulated Docker."""
    repo_dir = tmp_path / "val-repo"
    _create_python_git_repo(repo_dir)
    repo_id, ch_id = _setup_full_challenge_pipeline(client, repo_dir)

    repo = test_db_session.get(Repository, repo_id)
    challenge = test_db_session.get(ChallengeRecord, ch_id)
    assert repo is not None and challenge is not None

    executor = _SimulatedContainerExecutor()
    runner = DockerSandboxRunner(executor=executor, docker_binary="docker")
    engine = ChallengeValidationEngine(test_settings, sandbox_runner=runner)

    # 1. Validated reference solution -> overall_status == "passed", 100% pass rate
    passed_report = engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(target="reference"),
    )
    assert passed_report.overall_status == "passed"
    assert passed_report.syntax_valid is True
    assert passed_report.baseline_tests_passed is True
    assert passed_report.public_tests_passed is True
    assert passed_report.hidden_tests_passed is True
    assert passed_report.regression_tests_passed is True
    assert passed_report.pass_rate == 100.0
    assert passed_report.total_tests >= 8
    assert len(executor.cleaned_containers) >= 5
    assert (test_settings.challenges_output_dir / ch_id / "validation_report.json").exists()

    # 2. Intentionally incorrect candidate -> overall_status == "failed"
    wrong_candidate = {
        "app/cart/service.py": (
            "from dataclasses import dataclass\n"
            "from datetime import datetime\n"
            "def calculate_cart_total(items):\n"
            "    return sum(item['price_cents'] * item.get('qty', 1) for item in items)\n"
            "@dataclass(frozen=True)\n"
            "class DiscountRule:\n"
            "    code: str\n"
            "    percent: float\n"
            "    expires_at: datetime | None = None\n"
            "    active: bool = True\n"
            "def validate_discount_rule(rule, *, now=None):\n"
            "    return rule\n"
            "def apply_discount_to_total(subtotal_cents, rule=None, *, now=None):\n"
            "    return -12345\n"
        )
    }
    failed_report = engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(target="candidate", candidate_files=wrong_candidate),
    )
    assert failed_report.overall_status == "failed"
    assert failed_report.baseline_tests_passed is True
    assert failed_report.public_tests_passed is False
    assert failed_report.hidden_tests_passed is False

    # 3. Partially passing candidate (passes public tests, fails hidden boundary/negative tests!)
    partial_candidate = {
        "app/cart/service.py": (
            "from dataclasses import dataclass\n"
            "from datetime import datetime, timezone\n"
            "def calculate_cart_total(items):\n"
            "    return sum(item['price_cents'] * item.get('qty', 1) for item in items)\n"
            "@dataclass(frozen=True)\n"
            "class DiscountRule:\n"
            "    code: str\n"
            "    percent: float\n"
            "    expires_at: datetime | None = None\n"
            "    active: bool = True\n"
            "def validate_discount_rule(rule, *, now=None):\n"
            "    now_ts = now or datetime.now(timezone.utc)\n"
            "    if rule.expires_at is not None and now_ts > rule.expires_at:\n"
            "        raise ValueError('expired')\n"
            "    if rule.percent < 0:\n"
            "        raise ValueError('negative')\n"
            "    return rule\n"
            "def apply_discount_to_total(subtotal_cents, rule=None, *, now=None):\n"
            "    if rule is None:\n"
            "        return subtotal_cents\n"
            "    validate_discount_rule(rule, now=now)\n"
            "    return round(subtotal_cents * (1 - rule.percent / 100.0))\n"
        )
    }
    partial_report = engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(target="candidate", candidate_files=partial_candidate),
    )
    assert partial_report.overall_status == "partially_passed"
    assert partial_report.public_tests_passed is True
    assert partial_report.hidden_tests_passed is False
    assert 0.0 < partial_report.pass_rate < 100.0

    # 4. Timeout inside container -> overall_status == "execution_error" + cleanup
    timeout_exec = _SimulatedContainerExecutor(force_timeout_on="/hidden_tests")
    timeout_engine = ChallengeValidationEngine(
        test_settings,
        sandbox_runner=DockerSandboxRunner(executor=timeout_exec, docker_binary="docker"),
    )
    timeout_report = timeout_engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(target="reference"),
    )
    assert timeout_report.overall_status == "execution_error"
    assert any(log.timed_out for log in timeout_report.execution_logs)
    assert len(timeout_exec.cleaned_containers) >= 1

    # 5. Invalid challenge (unapproved) -> overall_status == "invalid_challenge"
    challenge.status = "rejected"
    test_db_session.commit()
    invalid_report = engine.validate(
        test_db_session,
        challenge=challenge,
        repository=repo,
        request=ChallengeValidationRequest(target="reference"),
    )
    assert invalid_report.overall_status == "invalid_challenge"

    # Verify list endpoint returns all recorded validation reports
    reports_resp = client.get(f"/api/challenges/{ch_id}/validation-reports")
    assert reports_resp.status_code == 200
    assert len(reports_resp.json()) == 5
    assert client.post("/api/challenges/missing/validate").status_code == 404
    assert client.get("/api/challenges/missing/validation-reports").status_code == 404
