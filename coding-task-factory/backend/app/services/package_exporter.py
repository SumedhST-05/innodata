"""Reusable coding challenge package exporter (candidate-safe and full evaluator modes)."""

import json
from pathlib import Path
import shutil
import zipfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.benchmark_experiment import BenchmarkExperimentRecord
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.models.test_suite import TestSuiteRecord
from app.models.validation_report import ValidationReportRecord
from app.services.challenge_generator import ChallengeGenerationService


class ChallengePackageExporter:
    """Assemble a reusable challenge directory and ZIP archive."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @staticmethod
    def render_task_markdown(challenge_dict: dict[str, object]) -> str:
        """Render candidate-facing TASK.md without any hidden test information."""
        lines = [
            f"# {challenge_dict['title']}",
            "",
            f"- **Challenge ID:** `{challenge_dict['id']}`",
            f"- **Difficulty:** `{challenge_dict['difficulty']}`",
            f"- **Category:** `{challenge_dict['category']}`",
            f"- **Language:** `{challenge_dict['programming_language']}`",
            f"- **Relevant Modules:** {', '.join(challenge_dict.get('relevant_modules', []))}",
            f"- **Files Likely to Modify:** {', '.join(challenge_dict.get('files_likely_to_modify', []))}",
            "",
            "## Problem Statement",
            str(challenge_dict["problem_statement"]),
            "",
            "## Business Context",
            str(challenge_dict["business_context"]),
            "",
            "## Functional Requirements",
            *[f"- {r}" for r in challenge_dict.get("functional_requirements", [])],
            "",
            "## Non-Functional Requirements",
            *[f"- {r}" for r in challenge_dict.get("non_functional_requirements", [])],
            "",
            "## Acceptance Criteria",
            *[f"- {c}" for c in challenge_dict.get("acceptance_criteria", [])],
            "",
            "## Expected Behavior",
            str(challenge_dict["expected_behavior"]),
            "",
            "## Edge Cases",
            *[f"- {e}" for e in challenge_dict.get("edge_cases", [])],
            "",
            "## Testing Requirements",
            *[f"- {t}" for t in challenge_dict.get("testing_requirements", [])],
            "",
        ]
        return "\n".join(lines)

    @staticmethod
    def _copy_clean_dir(src: Path, dst: Path) -> None:
        if not src.exists():
            return
        shutil.copytree(
            src,
            dst,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv", "venv"),
        )

    def export_package(
        self,
        db: Session,
        *,
        challenge: ChallengeRecord,
        repository: Repository,
        include_hidden: bool = False,
        output_dir: Path | None = None,
    ) -> Path:
        """Create a reusable ZIP package containing challenge artifacts."""
        challenge_detail = ChallengeGenerationService.to_detail(challenge)
        ch_dict = challenge_detail.model_dump(mode="json")
        # Strip internal prompts/hidden info from candidate challenge.json
        public_challenge_json = {
            "id": ch_dict["id"],
            "repository_id": ch_dict["repository_id"],
            "title": ch_dict["title"],
            "problem_statement": ch_dict["problem_statement"],
            "business_context": ch_dict["business_context"],
            "difficulty": ch_dict["difficulty"],
            "category": ch_dict["category"],
            "programming_language": ch_dict["programming_language"],
            "relevant_modules": ch_dict["relevant_modules"],
            "files_likely_to_modify": ch_dict["files_likely_to_modify"],
            "functional_requirements": ch_dict["functional_requirements"],
            "non_functional_requirements": ch_dict["non_functional_requirements"],
            "acceptance_criteria": ch_dict["acceptance_criteria"],
            "expected_behavior": ch_dict["expected_behavior"],
            "edge_cases": ch_dict["edge_cases"],
            "testing_requirements": ch_dict["testing_requirements"],
        }

        base_out = (
            output_dir
            or (self._settings.challenges_output_dir.resolve() / challenge.id / "packages")
        )
        base_out.mkdir(parents=True, exist_ok=True)
        mode_tag = "full" if include_hidden else "candidate"
        stage_dir = base_out / f"stage_{mode_tag}"
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)
        stage_dir.mkdir(parents=True, exist_ok=True)

        (stage_dir / "TASK.md").write_text(
            self.render_task_markdown(public_challenge_json),
            encoding="utf-8",
        )
        (stage_dir / "challenge.json").write_text(
            json.dumps(public_challenge_json, indent=2),
            encoding="utf-8",
        )

        starter_src = Path(repository.storage_path).resolve()
        if starter_src.exists():
            self._copy_clean_dir(starter_src, stage_dir / "starter")

        suite_rec = db.scalar(
            select(TestSuiteRecord).where(TestSuiteRecord.challenge_id == challenge.id)
        )
        if suite_rec is not None:
            self._copy_clean_dir(Path(suite_rec.public_tests_dir), stage_dir / "public_tests")
            self._copy_clean_dir(Path(suite_rec.regression_tests_dir), stage_dir / "regression_tests")
            if include_hidden:
                self._copy_clean_dir(Path(suite_rec.hidden_tests_dir), stage_dir / "hidden_tests")

        if include_hidden:
            ref_rec = db.scalar(
                select(ReferenceSolutionRecord).where(
                    ReferenceSolutionRecord.challenge_id == challenge.id
                )
            )
            if ref_rec is not None:
                self._copy_clean_dir(
                    Path(ref_rec.workspace_path), stage_dir / "reference_solution"
                )
                (stage_dir / "patch.diff").write_text(
                    ref_rec.git_patch or "", encoding="utf-8"
                )

            val_rec = db.scalar(
                select(ValidationReportRecord)
                .where(ValidationReportRecord.challenge_id == challenge.id)
                .order_by(ValidationReportRecord.created_at.desc())
            )
            if val_rec is not None:
                from app.services.validation_engine import ChallengeValidationEngine

                val_report = ChallengeValidationEngine.to_report(val_rec)
                (stage_dir / "validation_report.json").write_text(
                    json.dumps(val_report.model_dump(mode="json"), indent=2),
                    encoding="utf-8",
                )

            bench_rec = db.scalar(
                select(BenchmarkExperimentRecord).order_by(
                    BenchmarkExperimentRecord.created_at.desc()
                )
            )
            if bench_rec is not None:
                (stage_dir / "benchmark_metrics.json").write_text(
                    json.dumps(bench_rec.report_json.get("metrics", {}), indent=2),
                    encoding="utf-8",
                )

        zip_path = base_out / f"challenge-{challenge.id[:8]}-{mode_tag}.zip"
        try:
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for item in sorted(stage_dir.rglob("*")):
                    if item.is_file():
                        zf.write(item, arcname=item.relative_to(stage_dir).as_posix())
        finally:
            shutil.rmtree(stage_dir, ignore_errors=True)

        return zip_path
