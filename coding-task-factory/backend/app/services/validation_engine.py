"""Phase 7 Challenge Validation Engine running isolated 10-step Docker verification."""

import json
import logging
import os
from pathlib import Path
import re
import shutil
import tempfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.execution.docker_runner import DockerSandboxRunner
from app.execution.runner import ExecutionRequest, ExecutionResult, SandboxRunner, VolumeMount
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.models.test_suite import TestSuiteRecord
from app.models.validation_report import ValidationReportRecord
from app.schemas.validation_report import (
    ChallengeValidationRequest,
    ResourceLimitsSnapshot,
    StageExecutionLog,
    ValidationOverallStatus,
    ValidationReport,
)

logger = logging.getLogger(__name__)


class ChallengeValidationEngine:
    """Validate challenge integrity and execute candidate/reference code inside Docker."""

    def __init__(
        self,
        settings: Settings,
        *,
        sandbox_runner: SandboxRunner | None = None,
    ) -> None:
        self._settings = settings
        self._runner = sandbox_runner or DockerSandboxRunner(
            image=settings.docker_sandbox_image,
            container_user=settings.sandbox_user,
        )

    def _resource_snapshot(self) -> ResourceLimitsSnapshot:
        return ResourceLimitsSnapshot(
            cpu_limit=self._settings.sandbox_cpu_limit,
            memory_limit=self._settings.sandbox_memory_limit,
            pids_limit=self._settings.sandbox_pids_limit,
            timeout_seconds=self._settings.sandbox_timeout_seconds,
            network_disabled=True,
            read_only_root=True,
            non_root_user=self._settings.sandbox_user,
            hidden_tests_isolated=True,
        )

    @staticmethod
    def _parse_pytest_counts(stdout: str, exit_code: int) -> tuple[int, int]:
        passed = 0
        failed = 0
        if m := re.search(r"(\d+)\s+passed", stdout):
            passed = int(m.group(1))
        if m := re.search(r"(\d+)\s+failed", stdout):
            failed = int(m.group(1))
        if m := re.search(r"(\d+)\s+error", stdout):
            failed += int(m.group(1))
        if exit_code != 0 and failed == 0:
            failed = 1
        return passed, failed

    @staticmethod
    def _safe_copy_tree(src_dir: Path, dst_dir: Path) -> None:
        if dst_dir.exists():
            shutil.rmtree(dst_dir, ignore_errors=True)
        shutil.copytree(
            src_dir,
            dst_dir,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv", "venv"),
        )

    @staticmethod
    def _apply_candidate_files(
        workspace_dir: Path, candidate_files: dict[str, str]
    ) -> None:
        ws_root = workspace_dir.resolve()
        for rel_path, content in candidate_files.items():
            cleaned = rel_path.replace("\\", "/").strip()
            if not cleaned or cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
                raise ValueError(f"Unsafe candidate file path: '{rel_path}'")
            if ".." in Path(cleaned).parts:
                raise ValueError(f"Path traversal in candidate file path: '{rel_path}'")
            target = (ws_root / cleaned).resolve()
            if not target.is_relative_to(ws_root):
                raise ValueError(f"Candidate file escapes workspace: '{rel_path}'")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def _run_container_stage(
        self,
        *,
        stage: str,
        workspace_dir: Path,
        command: list[str],
        extra_mounts: list[VolumeMount] | None = None,
    ) -> tuple[ExecutionResult, StageExecutionLog]:
        req = ExecutionRequest(
            workspace_path=workspace_dir,
            command=command,
            timeout_seconds=self._settings.sandbox_timeout_seconds,
            environment={"PYTHONPATH": "/workspace", "PYTHONDONTWRITEBYTECODE": "1"},
            extra_mounts=extra_mounts or [],
            cpu_limit=self._settings.sandbox_cpu_limit,
            memory_limit=self._settings.sandbox_memory_limit,
            pids_limit=self._settings.sandbox_pids_limit,
            network_disabled=True,
            read_only_root=True,
        )
        res = self._runner.run(req)
        if res.isolation_error or res.timed_out:
            stage_status = "error"
            passed, failed = 0, 0
        elif stage == "syntax_check":
            stage_status = "passed" if res.exit_code == 0 else "failed"
            passed, failed = 0, 0
        else:
            passed, failed = self._parse_pytest_counts(res.stdout, res.exit_code)
            stage_status = "passed" if res.exit_code == 0 else "failed"

        log = StageExecutionLog(
            stage=stage,  # type: ignore[arg-type]
            status=stage_status,  # type: ignore[arg-type]
            isolated_container=True,
            container_name=res.container_name,
            command=" ".join(command),
            exit_code=res.exit_code,
            passed_count=passed,
            failed_count=failed,
            duration_ms=res.duration_ms,
            timed_out=res.timed_out,
            stdout=res.stdout[-3000:],
            stderr=res.stderr[-3000:],
        )
        return res, log

    def validate(
        self,
        db: Session,
        *,
        challenge: ChallengeRecord,
        repository: Repository,
        request: ChallengeValidationRequest,
    ) -> ValidationReport:
        """Execute the 10-step validation pipeline and persist ValidationReportRecord."""
        logs: list[StageExecutionLog] = []
        limits = self._resource_snapshot()

        # Step 1: Verify original repository integrity
        starter_dir = Path(repository.storage_path).resolve()
        repo_files = (
            [p for p in starter_dir.rglob("*") if p.is_file() and ".git" not in p.parts]
            if starter_dir.exists() and starter_dir.is_dir()
            else []
        )
        original_repo_valid = bool(starter_dir.exists() and starter_dir.is_dir() and repo_files)
        logs.append(
            StageExecutionLog(
                stage="repository_integrity",
                status="passed" if original_repo_valid else "failed",
                isolated_container=False,
                detail=(
                    f"Verified {len(repo_files)} source file(s) in original repository."
                    if original_repo_valid
                    else "Original imported repository directory is missing or empty."
                ),
            )
        )

        # Step 2: Verify reference implementation & test suite integrity
        ref_record = db.scalar(
            select(ReferenceSolutionRecord).where(
                ReferenceSolutionRecord.challenge_id == challenge.id
            )
        )
        suite_record = db.scalar(
            select(TestSuiteRecord).where(TestSuiteRecord.challenge_id == challenge.id)
        )

        ref_dir = (
            Path(ref_record.workspace_path).resolve()
            if ref_record is not None
            else Path("")
        )
        pub_dir = (
            Path(suite_record.public_tests_dir).resolve()
            if suite_record is not None
            else Path("")
        )
        hid_dir = (
            Path(suite_record.hidden_tests_dir).resolve()
            if suite_record is not None
            else Path("")
        )
        reg_dir = (
            Path(suite_record.regression_tests_dir).resolve()
            if suite_record is not None
            else Path("")
        )

        ref_valid = bool(
            challenge.status == "approved"
            and ref_record is not None
            and ref_record.status == "validated"
            and ref_dir.exists()
            and bool(ref_record.git_patch.strip())
            and suite_record is not None
            and pub_dir.exists()
            and hid_dir.exists()
            and reg_dir.exists()
        )
        logs.append(
            StageExecutionLog(
                stage="reference_integrity",
                status="passed" if ref_valid else "failed",
                isolated_container=False,
                detail=(
                    "Approved challenge, validated reference patch, and separated test suites verified."
                    if ref_valid
                    else "Challenge must be approved with a validated reference solution and generated test suites."
                ),
            )
        )

        if not original_repo_valid or not ref_valid:
            return self._save_report(
                db,
                challenge=challenge,
                repository=repository,
                target_type=request.target,
                original_repo_valid=original_repo_valid,
                reference_impl_valid=ref_valid,
                syntax_valid=False,
                baseline_passed=False,
                public_passed=False,
                hidden_passed=False,
                regression_passed=False,
                overall_status="invalid_challenge",
                limits=limits,
                logs=logs,
                error_message="Challenge failed repository, reference, or test suite integrity checks.",
            )

        # Refuse host execution when Docker runtime is unavailable
        if not self._runner.is_available():
            err_msg = (
                "Docker container runtime is unavailable on this host. "
                "Untrusted execution cannot run directly on the host."
            )
            logs.append(
                StageExecutionLog(
                    stage="syntax_check",
                    status="error",
                    isolated_container=True,
                    stderr=err_msg,
                    detail=err_msg,
                )
            )
            return self._save_report(
                db,
                challenge=challenge,
                repository=repository,
                target_type=request.target,
                original_repo_valid=True,
                reference_impl_valid=True,
                syntax_valid=False,
                baseline_passed=False,
                public_passed=False,
                hidden_passed=False,
                regression_passed=False,
                overall_status="execution_error",
                limits=limits,
                logs=logs,
                error_message=err_msg,
            )

        with tempfile.TemporaryDirectory() as tmp_str:
            tmp_root = Path(tmp_str)
            exec_ws = tmp_root / "candidate_workspace"

            if request.target == "candidate":
                self._safe_copy_tree(starter_dir, exec_ws)
                if request.candidate_files:
                    try:
                        self._apply_candidate_files(exec_ws, request.candidate_files)
                    except ValueError as exc:
                        return self._save_report(
                            db,
                            challenge=challenge,
                            repository=repository,
                            target_type=request.target,
                            original_repo_valid=True,
                            reference_impl_valid=True,
                            syntax_valid=False,
                            baseline_passed=False,
                            public_passed=False,
                            hidden_passed=False,
                            regression_passed=False,
                            overall_status="invalid_challenge",
                            limits=limits,
                            logs=logs,
                            error_message=str(exc),
                        )
            else:
                self._safe_copy_tree(ref_dir, exec_ws)

            # Step 3: Syntax check in container
            py_files = sorted(
                p.relative_to(exec_ws).as_posix()
                for p in exec_ws.rglob("*.py")
                if ".venv" not in p.parts
            )
            syntax_cmd = ["python", "-m", "py_compile", *py_files] if py_files else ["python", "--version"]
            syn_res, syn_log = self._run_container_stage(
                stage="syntax_check",
                workspace_dir=exec_ws,
                command=syntax_cmd,
            )
            logs.append(syn_log)
            if syn_res.isolation_error or syn_res.timed_out:
                return self._save_report(
                    db,
                    challenge=challenge,
                    repository=repository,
                    target_type=request.target,
                    original_repo_valid=True,
                    reference_impl_valid=True,
                    syntax_valid=False,
                    baseline_passed=False,
                    public_passed=False,
                    hidden_passed=False,
                    regression_passed=False,
                    overall_status="execution_error",
                    limits=limits,
                    logs=logs,
                    error_message=syn_res.stderr or "Container execution error during syntax check.",
                )
            syntax_valid = syn_res.exit_code == 0

            # Step 4: Baseline tests in candidate container (no hidden tests mounted!)
            baseline_tests = sorted(
                p.relative_to(exec_ws).as_posix()
                for p in exec_ws.rglob("*.py")
                if (
                    p.name.startswith("test_")
                    or p.name.endswith("_test.py")
                    or "tests" in p.relative_to(exec_ws).parts
                )
                and not p.name.endswith("_feature.py")
            )
            if baseline_tests:
                base_res, base_log = self._run_container_stage(
                    stage="baseline_tests",
                    workspace_dir=exec_ws,
                    command=["pytest", "-v", "--noconftest", *baseline_tests],
                )
                logs.append(base_log)
                if base_res.isolation_error or base_res.timed_out:
                    return self._execution_error_report(
                        db, challenge, repository, request, syntax_valid, limits, logs, base_res
                    )
                baseline_passed = base_res.exit_code == 0
            else:
                baseline_passed = True
                logs.append(
                    StageExecutionLog(
                        stage="baseline_tests",
                        status="skipped",
                        isolated_container=True,
                        detail="No baseline test files present in starter repository.",
                    )
                )

            # Step 5: Public tests in candidate container (mounts ONLY public_tests, NEVER hidden_tests)
            pub_files = sorted(f"/public_tests/{p.name}" for p in pub_dir.glob("*.py"))
            pub_res, pub_log = self._run_container_stage(
                stage="public_tests",
                workspace_dir=exec_ws,
                command=["pytest", "-v", "--noconftest", *pub_files],
                extra_mounts=[VolumeMount(host_path=pub_dir, container_path="/public_tests", read_only=True)],
            )
            logs.append(pub_log)
            if pub_res.isolation_error or pub_res.timed_out:
                return self._execution_error_report(
                    db, challenge, repository, request, syntax_valid, limits, logs, pub_res,
                    baseline_passed=baseline_passed,
                )
            public_passed = pub_res.exit_code == 0

            # Step 6: Hidden tests in SEPARATE hidden-test evaluator container
            hid_files = sorted(f"/hidden_tests/{p.name}" for p in hid_dir.glob("*.py"))
            hid_res, hid_log = self._run_container_stage(
                stage="hidden_tests",
                workspace_dir=exec_ws,
                command=["pytest", "-v", "--noconftest", *hid_files],
                extra_mounts=[VolumeMount(host_path=hid_dir, container_path="/hidden_tests", read_only=True)],
            )
            logs.append(hid_log)
            if hid_res.isolation_error or hid_res.timed_out:
                return self._execution_error_report(
                    db, challenge, repository, request, syntax_valid, limits, logs, hid_res,
                    baseline_passed=baseline_passed, public_passed=public_passed,
                )
            hidden_passed = hid_res.exit_code == 0

            # Step 7: Regression tests in separate evaluator container
            reg_files = sorted(f"/regression_tests/{p.name}" for p in reg_dir.glob("*.py"))
            reg_res, reg_log = self._run_container_stage(
                stage="regression_tests",
                workspace_dir=exec_ws,
                command=["pytest", "-v", "--noconftest", *reg_files],
                extra_mounts=[VolumeMount(host_path=reg_dir, container_path="/regression_tests", read_only=True)],
            )
            logs.append(reg_log)
            if reg_res.isolation_error or reg_res.timed_out:
                return self._execution_error_report(
                    db, challenge, repository, request, syntax_valid, limits, logs, reg_res,
                    baseline_passed=baseline_passed, public_passed=public_passed, hidden_passed=hidden_passed,
                )
            regression_passed = reg_res.exit_code == 0

        # Step 9 & 10: Status classification & persistence
        if (
            syntax_valid
            and baseline_passed
            and public_passed
            and hidden_passed
            and regression_passed
        ):
            overall_status: ValidationOverallStatus = "passed"
        elif syntax_valid and (public_passed or hidden_passed):
            overall_status = "partially_passed"
        else:
            overall_status = "failed"

        return self._save_report(
            db,
            challenge=challenge,
            repository=repository,
            target_type=request.target,
            original_repo_valid=True,
            reference_impl_valid=True,
            syntax_valid=syntax_valid,
            baseline_passed=baseline_passed,
            public_passed=public_passed,
            hidden_passed=hidden_passed,
            regression_passed=regression_passed,
            overall_status=overall_status,
            limits=limits,
            logs=logs,
            error_message=None if overall_status == "passed" else "One or more validation checks failed.",
        )

    def _execution_error_report(
        self,
        db: Session,
        challenge: ChallengeRecord,
        repository: Repository,
        request: ChallengeValidationRequest,
        syntax_valid: bool,
        limits: ResourceLimitsSnapshot,
        logs: list[StageExecutionLog],
        err_res: ExecutionResult,
        *,
        baseline_passed: bool = False,
        public_passed: bool = False,
        hidden_passed: bool = False,
    ) -> ValidationReport:
        return self._save_report(
            db,
            challenge=challenge,
            repository=repository,
            target_type=request.target,
            original_repo_valid=True,
            reference_impl_valid=True,
            syntax_valid=syntax_valid,
            baseline_passed=baseline_passed,
            public_passed=public_passed,
            hidden_passed=hidden_passed,
            regression_passed=False,
            overall_status="execution_error",
            limits=limits,
            logs=logs,
            error_message=err_res.stderr or "Container execution timed out or failed.",
        )

    def _save_report(
        self,
        db: Session,
        *,
        challenge: ChallengeRecord,
        repository: Repository,
        target_type: str,
        original_repo_valid: bool,
        reference_impl_valid: bool,
        syntax_valid: bool,
        baseline_passed: bool,
        public_passed: bool,
        hidden_passed: bool,
        regression_passed: bool,
        overall_status: ValidationOverallStatus,
        limits: ResourceLimitsSnapshot,
        logs: list[StageExecutionLog],
        error_message: str | None,
    ) -> ValidationReport:
        passed_tests = sum(log.passed_count for log in logs)
        failed_tests = sum(log.failed_count for log in logs)
        total_tests = passed_tests + failed_tests
        pass_rate = round((passed_tests / total_tests) * 100.0, 2) if total_tests > 0 else 0.0

        report_payload = {
            "resource_limits": limits.model_dump(mode="json"),
            "execution_logs": [log.model_dump(mode="json") for log in logs],
        }

        record = ValidationReportRecord(
            challenge_id=challenge.id,
            repository_id=repository.id,
            target_type=target_type,
            overall_status=overall_status,
            original_repo_valid=original_repo_valid,
            reference_impl_valid=reference_impl_valid,
            syntax_valid=syntax_valid,
            baseline_tests_passed=baseline_passed,
            public_tests_passed=public_passed,
            hidden_tests_passed=hidden_passed,
            regression_tests_passed=regression_passed,
            total_tests=total_tests,
            passed_tests=passed_tests,
            failed_tests=failed_tests,
            pass_rate=pass_rate,
            report_json=report_payload,
            error_message=error_message,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        report = self.to_report(record)
        out_dir = self._settings.challenges_output_dir.resolve() / challenge.id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "validation_report.json").write_text(
            json.dumps(report.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        return report

    @staticmethod
    def to_report(record: ValidationReportRecord) -> ValidationReport:
        """Convert ValidationReportRecord ORM row into ValidationReport schema."""
        payload = record.report_json or {}
        return ValidationReport(
            id=record.id,
            challenge_id=record.challenge_id,
            repository_id=record.repository_id,
            target_type=record.target_type,  # type: ignore[arg-type]
            original_repo_valid=record.original_repo_valid,
            reference_impl_valid=record.reference_impl_valid,
            syntax_valid=record.syntax_valid,
            baseline_tests_passed=record.baseline_tests_passed,
            public_tests_passed=record.public_tests_passed,
            hidden_tests_passed=record.hidden_tests_passed,
            regression_tests_passed=record.regression_tests_passed,
            overall_status=record.overall_status,  # type: ignore[arg-type]
            total_tests=record.total_tests,
            passed_tests=record.passed_tests,
            failed_tests=record.failed_tests,
            pass_rate=record.pass_rate,
            resource_limits=ResourceLimitsSnapshot.model_validate(
                payload.get("resource_limits", {})
            ),
            execution_logs=[
                StageExecutionLog.model_validate(item)
                for item in payload.get("execution_logs", [])
            ],
            error_message=record.error_message,
            created_at=record.created_at,
        )
