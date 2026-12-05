"""Phase 5 Reference Solution Generation and Validation Service."""

import json
import logging
from pathlib import Path
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.schemas.reference_solution import (
    CommandCheckResult,
    ExecutionResultsSummary,
    GeneratedImplementationPayload,
    ReferenceSolutionGenerateRequest,
    ReferenceSolutionReport,
    UnintendedChangeWarning,
)
from app.services.ai_provider import AIProvider, AIRequest, get_ai_provider
from app.services.challenge_generator import ChallengeGenerationService, ChallengeValidator
from app.services.reference_patch_analyzer import (
    compare_functions,
    detect_unintended_changes,
    extract_git_patch_and_changes,
    prepare_isolated_git_workspace,
)
from app.services.reference_validator import ReferenceExecutionValidator

logger = logging.getLogger(__name__)


class ReferenceSolutionService:
    """Generate, patch, and validate reference solutions in isolated directories."""

    def __init__(
        self,
        settings: Settings,
        *,
        provider: AIProvider | None = None,
        validator: ReferenceExecutionValidator | None = None,
    ) -> None:
        self._settings = settings
        self._explicit_provider = provider
        self._validator = validator or ReferenceExecutionValidator()

    def _resolve_provider(self, provider_override: str | None) -> AIProvider:
        if self._explicit_provider is not None:
            return self._explicit_provider
        return get_ai_provider(
            self._settings,
            provider_override=provider_override,
            allow_local_fallback=True,
        )

    def _challenge_root(self, challenge_id: str) -> Path:
        root = self._settings.challenges_output_dir.resolve() / challenge_id
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def _safe_target_path(workspace_dir: Path, rel_path: str) -> Path:
        cleaned = rel_path.replace("\\", "/").strip()
        if not cleaned or cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
            raise ValueError(f"Unsafe edit path rejected: '{rel_path}'")
        parts = Path(cleaned).parts
        if ".." in parts:
            raise ValueError(f"Path traversal in edit path rejected: '{rel_path}'")
        resolved = (workspace_dir / cleaned).resolve()
        if not resolved.is_relative_to(workspace_dir.resolve()):
            raise ValueError(f"Edit path escapes isolated workspace: '{rel_path}'")
        return resolved

    async def generate_and_validate(
        self,
        db: Session,
        *,
        challenge: ChallengeRecord,
        repository: Repository,
        request: ReferenceSolutionGenerateRequest,
    ) -> ReferenceSolutionReport:
        """Generate an isolated reference implementation for an approved challenge and validate it."""
        if challenge.status != "approved":
            raise ValueError(
                f"Challenge '{challenge.id}' must be approved before generating a reference solution "
                f"(current status: '{challenge.status}')."
            )

        source_repo_dir = Path(repository.storage_path).resolve()
        if not source_repo_dir.exists() or not source_repo_dir.is_dir():
            raise FileNotFoundError(
                f"Imported repository workspace missing at '{repository.storage_path}'."
            )

        challenge_dir = self._challenge_root(challenge.id)
        workspace_dir = challenge_dir / "reference_solution"
        recorded_sha = (repository.metadata_json or {}).get("git_metadata", {}).get("commit_sha")

        base_commit_sha = prepare_isolated_git_workspace(
            source_repo_dir,
            workspace_dir,
            recorded_commit_sha=recorded_sha,
        )

        challenge_detail = ChallengeGenerationService.to_detail(challenge)
        target_files = challenge_detail.files_likely_to_modify or []
        target_files_content: dict[str, str] = {}
        before_contents: dict[str, str] = {}

        for rel in target_files:
            candidate = workspace_dir / rel
            if candidate.exists() and candidate.is_file():
                text = candidate.read_text(encoding="utf-8", errors="ignore")
                target_files_content[rel] = text
                before_contents[rel] = text

        # Also snapshot any existing file we might inspect later
        for p in workspace_dir.rglob("*"):
            if p.is_file() and ".git" not in p.parts:
                rel_p = p.relative_to(workspace_dir).as_posix()
                if rel_p not in before_contents:
                    before_contents[rel_p] = p.read_text(encoding="utf-8", errors="ignore")

        provider = self._resolve_provider(request.provider)
        system_prompt, prompt_text = self._build_reference_prompt(
            challenge_detail=challenge_detail.model_dump(mode="json"),
            target_files_content=target_files_content,
            repository_name=repository.name,
            primary_language=repository.primary_language,
        )

        ai_request = AIRequest(
            prompt=prompt_text,
            system_prompt=system_prompt,
            temperature=request.temperature,
            max_tokens=4096,
            response_format="json",
            seed=request.seed,
            metadata={
                "task": "reference_solution",
                "challenge": challenge_detail.model_dump(mode="json"),
                "target_files_content": target_files_content,
            },
        )

        error_message: str | None = None
        git_patch = ""
        changed_files: list[str] = []
        added_functions: list[str] = []
        modified_functions: list[str] = []
        unintended_changes: list[UnintendedChangeWarning] = []
        patch_summary = ""
        known_limitations: list[str] = []
        feature_test_files: list[str] = []
        ai_provider_name = provider.provider_name
        ai_model_name = provider.model_name
        usage: dict[str, int] = {}

        try:
            ai_response = await provider.generate(ai_request)
            ai_provider_name = ai_response.provider
            ai_model_name = ai_response.model
            usage = ai_response.usage

            raw_obj = ChallengeValidator.extract_json_object(ai_response.content)
            impl = GeneratedImplementationPayload.model_validate(raw_obj)
            patch_summary = impl.patch_summary
            known_limitations = list(impl.known_limitations)
            feature_test_files = list(impl.feature_test_files)

            for edit in impl.edits:
                dest_file = self._safe_target_path(workspace_dir, edit.path)
                dest_file.parent.mkdir(parents=True, exist_ok=True)
                dest_file.write_text(edit.content, encoding="utf-8")

            git_patch, changed_files = extract_git_patch_and_changes(workspace_dir)
            added_functions, modified_functions = compare_functions(
                before_contents, workspace_dir, changed_files
            )
            unintended_changes = detect_unintended_changes(
                changed_files,
                expected_files=target_files,
                feature_test_files=feature_test_files,
            )
            if unintended_changes:
                known_limitations.append(
                    f"Detected {len(unintended_changes)} modification(s) outside expected challenge target files."
                )

            execution_results = self._validator.validate(
                workspace_dir,
                primary_language=repository.primary_language,
                changed_files=changed_files,
                feature_test_files=feature_test_files,
            )

            failed_steps = [
                step.name
                for step in (
                    execution_results.syntax_check,
                    execution_results.baseline_tests,
                    execution_results.feature_tests,
                )
                if step.status == "failed"
            ]
            if not changed_files:
                status = "failed"
                error_message = "Implementation produced no file changes."
            elif failed_steps:
                status = "failed"
                error_message = f"Validation failed at step(s): {', '.join(failed_steps)}."
            else:
                status = "validated"

        except Exception as exc:
            logger.warning("Reference solution generation failed for %s: %s", challenge.id, exc)
            status = "failed"
            error_message = str(exc)
            execution_results = ExecutionResultsSummary(
                isolation_mode="isolated_workspace",
                syntax_check=CommandCheckResult(
                    name="syntax_check", status="failed", stderr=str(exc)
                ),
                lint_check=CommandCheckResult(
                    name="lint_check", status="skipped", detail="Aborted after generation error."
                ),
                baseline_tests=CommandCheckResult(
                    name="baseline_tests", status="skipped", detail="Aborted after generation error."
                ),
                feature_tests=CommandCheckResult(
                    name="feature_tests", status="skipped", detail="Aborted after generation error."
                ),
            )

        # Save patch and report artifacts on disk
        (challenge_dir / "patch.diff").write_text(git_patch, encoding="utf-8")

        impl_metadata = {
            "seed": request.seed,
            "temperature": request.temperature,
            "usage": usage,
            "feature_test_files": feature_test_files,
        }

        existing = db.scalar(
            select(ReferenceSolutionRecord).where(
                ReferenceSolutionRecord.challenge_id == challenge.id
            )
        )
        exec_json = execution_results.model_dump(mode="json")
        unintended_json = [w.model_dump(mode="json") for w in unintended_changes]

        if existing is None:
            record = ReferenceSolutionRecord(
                challenge_id=challenge.id,
                repository_id=repository.id,
                status=status,
                workspace_path=str(workspace_dir),
                base_commit_sha=base_commit_sha,
                changed_files=changed_files,
                added_functions=added_functions,
                modified_functions=modified_functions,
                unintended_changes=unintended_json,
                patch_summary=patch_summary,
                git_patch=git_patch,
                execution_results=exec_json,
                known_limitations=known_limitations,
                error_message=error_message,
                ai_provider=ai_provider_name,
                ai_model=ai_model_name,
                implementation_metadata=impl_metadata,
            )
            db.add(record)
        else:
            existing.status = status
            existing.workspace_path = str(workspace_dir)
            existing.base_commit_sha = base_commit_sha
            existing.changed_files = changed_files
            existing.added_functions = added_functions
            existing.modified_functions = modified_functions
            existing.unintended_changes = unintended_json
            existing.patch_summary = patch_summary
            existing.git_patch = git_patch
            existing.execution_results = exec_json
            existing.known_limitations = known_limitations
            existing.error_message = error_message
            existing.ai_provider = ai_provider_name
            existing.ai_model = ai_model_name
            existing.implementation_metadata = impl_metadata
            record = existing

        db.commit()
        db.refresh(record)

        report = self.to_report(record)
        (challenge_dir / "reference_report.json").write_text(
            json.dumps(report.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        return report

    @staticmethod
    def _build_reference_prompt(
        *,
        challenge_detail: dict[str, Any],
        target_files_content: dict[str, str],
        repository_name: str,
        primary_language: str | None,
    ) -> tuple[str, str]:
        system_prompt = (
            "You are a senior software engineer implementing an approved coding challenge in an "
            "existing repository. Preserve existing interfaces and architecture, minimize unrelated "
            "changes, and return valid JSON matching {edits, feature_test_files, patch_summary, known_limitations}."
        )
        prompt_text = (
            f"Repository: {repository_name} ({primary_language or 'Unknown'})\n"
            f"Challenge Title: {challenge_detail['title']}\n"
            f"Problem Statement: {challenge_detail['problem_statement']}\n"
            f"Functional Requirements: {json.dumps(challenge_detail['functional_requirements'])}\n"
            f"Acceptance Criteria: {json.dumps(challenge_detail['acceptance_criteria'])}\n"
            f"Edge Cases: {json.dumps(challenge_detail['edge_cases'])}\n"
            f"Target Files Content:\n{json.dumps(target_files_content, indent=2)}"
        )
        return system_prompt, prompt_text

    @staticmethod
    def to_report(record: ReferenceSolutionRecord) -> ReferenceSolutionReport:
        """Convert a ReferenceSolutionRecord ORM row into ReferenceSolutionReport."""
        return ReferenceSolutionReport(
            id=record.id,
            challenge_id=record.challenge_id,
            repository_id=record.repository_id,
            status=record.status,  # type: ignore[arg-type]
            workspace_path=record.workspace_path,
            base_commit_sha=record.base_commit_sha,
            changed_files=record.changed_files or [],
            added_functions=record.added_functions or [],
            modified_functions=record.modified_functions or [],
            unintended_changes=[
                UnintendedChangeWarning.model_validate(item)
                for item in (record.unintended_changes or [])
            ],
            patch_summary=record.patch_summary,
            git_patch=record.git_patch,
            execution_results=ExecutionResultsSummary.model_validate(
                record.execution_results
            ),
            known_limitations=record.known_limitations or [],
            error_message=record.error_message,
            ai_provider=record.ai_provider,
            ai_model=record.ai_model,
            implementation_metadata=record.implementation_metadata or {},
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
