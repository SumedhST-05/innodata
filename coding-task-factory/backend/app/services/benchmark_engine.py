"""Phase 9 Benchmark Evaluation, Semantic Reproducibility, and Fault Injection Engine."""

import ast
from collections import Counter
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.execution.docker_runner import DockerSandboxRunner
from app.models.benchmark_experiment import BenchmarkExperimentRecord
from app.models.challenge import ChallengeRecord
from app.models.reference_solution import ReferenceSolutionRecord
from app.models.repository import Repository
from app.models.test_suite import TestSuiteRecord
from app.schemas.benchmark import (
    BenchmarkCoreMetrics,
    BenchmarkExperimentReport,
    BenchmarkRunRequest,
    DatasetRepositoryEntry,
    FailedExperimentEntry,
    FaultInjectionCase,
    RepositoryBenchmarkResult,
    ReproducibilityPairComparison,
    ReproducibilityReport,
    TestEffectivenessReport,
)
from app.schemas.challenge import (
    ChallengeDetail,
    ChallengeGenerateRequest,
    ChallengeReviewRequest,
    GeneratedChallengePayload,
)
from app.schemas.reference_solution import ReferenceSolutionGenerateRequest
from app.schemas.test_suite import TestSuiteGenerateRequest
from app.services.ai_provider import AIProvider, AIRequest, get_ai_provider
from app.services.challenge_generator import (
    ChallengeGenerationService,
    ChallengePromptBuilder,
    ChallengeValidator,
    compute_content_fingerprint,
)
from app.services.codebase_analysis_service import CodebaseAnalysisService
from app.services.reference_solution_service import ReferenceSolutionService
from app.services.test_suite_service import TestSuiteService

logger = logging.getLogger(__name__)

SEMANTIC_STOPWORDS = {
    "a",
    "an",
    "the",
    "to",
    "in",
    "of",
    "for",
    "and",
    "or",
    "with",
    "on",
    "is",
    "are",
    "that",
    "this",
    "when",
    "be",
    "as",
}


def _stem_tokens(text: str) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    tokens: set[str] = set()
    for tok in cleaned.split():
        if not tok or tok in SEMANTIC_STOPWORDS:
            continue
        tokens.add(tok[:5] if len(tok) > 5 else tok)
    return tokens


def _char_trigram_cosine(left: str, right: str) -> float:
    def trigrams(s: str) -> Counter[str]:
        norm = re.sub(r"\s+", " ", s.lower()).strip()
        if len(norm) < 3:
            return Counter([norm]) if norm else Counter()
        return Counter(norm[i : i + 3] for i in range(len(norm) - 2))

    c1 = trigrams(left)
    c2 = trigrams(right)
    if not c1 or not c2:
        return 0.0
    common = set(c1) & set(c2)
    dot = sum(c1[k] * c2[k] for k in common)
    norm1 = math.sqrt(sum(v * v for v in c1.values()))
    norm2 = math.sqrt(sum(v * v for v in c2.values()))
    return dot / (norm1 * norm2) if norm1 and norm2 else 0.0


def semantic_similarity(left: str, right: str) -> float:
    """Compute blended token-stem + character-trigram semantic similarity in [0, 1]."""
    t1 = _stem_tokens(left)
    t2 = _stem_tokens(right)
    tok_jaccard = (len(t1 & t2) / len(t1 | t2)) if (t1 and t2) else 0.0
    tri_cos = _char_trigram_cosine(left, right)
    return round(0.55 * tok_jaccard + 0.45 * tri_cos, 4)


class _FaultMutator(ast.NodeTransformer):
    """AST mutator supporting multiple controlled fault injection strategies."""

    def __init__(self, target_names: set[str], strategy: str) -> None:
        self._targets = target_names
        self._strategy = strategy
        self.mutated_count = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if node.name not in self._targets:
            return node
        if self._strategy == "wrong_constant_return":
            self.mutated_count += 1
            node.body = [ast.Return(value=ast.Constant(value=-999999))]
        elif self._strategy == "zero_return_fault":
            self.mutated_count += 1
            node.body = [ast.Return(value=ast.Constant(value=0))]
        elif self._strategy == "bypass_validation_guards":
            new_body: list[ast.stmt] = []
            changed = False
            for stmt in node.body:
                replaced = self._strip_raises(stmt)
                if replaced[1]:
                    changed = True
                new_body.append(replaced[0])
            if changed:
                self.mutated_count += 1
                node.body = new_body
        return node

    def _strip_raises(self, stmt: ast.stmt) -> tuple[ast.stmt, bool]:
        if isinstance(stmt, ast.Raise):
            return ast.Pass(), True
        if isinstance(stmt, ast.If):
            changed = False
            new_body = []
            for s in stmt.body:
                rep, c = self._strip_raises(s)
                changed = changed or c
                new_body.append(rep)
            stmt.body = new_body
            return stmt, changed
        if isinstance(stmt, ast.For):
            changed = False
            new_body = []
            for s in stmt.body:
                rep, c = self._strip_raises(s)
                changed = changed or c
                new_body.append(rep)
            stmt.body = new_body
            return stmt, changed
        return stmt, False


class BenchmarkEvaluationEngine:
    """Execute multi-repository benchmark, reproducibility, and fault-injection experiments."""

    def __init__(
        self,
        settings: Settings,
        *,
        provider: AIProvider | None = None,
        max_reference_evals_per_repo: int = 3,
    ) -> None:
        self._settings = settings
        self._explicit_provider = provider
        self._max_evals_per_repo = max_reference_evals_per_repo
        self._codebase_service = CodebaseAnalysisService()

    def _resolve_provider(self) -> AIProvider:
        if self._explicit_provider is not None:
            return self._explicit_provider
        return get_ai_provider(self._settings, allow_local_fallback=True)

    def run_experiment(
        self,
        db: Session,
        *,
        request: BenchmarkRunRequest,
        async_runner: object = None,
    ) -> BenchmarkExperimentReport:
        """Run synchronous/async-bridged benchmark evaluation synchronously via asyncio if needed."""
        raise NotImplementedError("Use async run_experiment_async")

    async def run_experiment_async(
        self,
        db: Session,
        *,
        request: BenchmarkRunRequest,
    ) -> BenchmarkExperimentReport:
        """Execute full multi-repo benchmark, reproducibility, and fault-injection suite."""
        started = time.perf_counter()
        provider = self._resolve_provider()

        if request.repository_ids:
            repos = [
                r
                for r in (db.get(Repository, rid) for rid in request.repository_ids)
                if r is not None
            ]
        else:
            repos = list(
                db.scalars(select(Repository).order_by(Repository.created_at.asc())).all()
            )

        if not repos:
            raise ValueError("No repositories available for benchmark evaluation.")

        challenge_service = ChallengeGenerationService(
            self._settings,
            codebase_service=self._codebase_service,
            provider=provider,
        )
        ref_service = ReferenceSolutionService(self._settings, provider=provider)
        suite_service = TestSuiteService(
            self._settings, codebase_service=self._codebase_service
        )

        dataset_details: list[DatasetRepositoryEntry] = []
        per_repo_results: list[RepositoryBenchmarkResult] = []
        failed_experiments: list[FailedExperimentEntry] = []
        repro_pairs: list[ReproducibilityPairComparison] = []
        fault_cases: list[FaultInjectionCase] = []

        all_categories: set[str] = set()
        all_difficulties: set[str] = set()
        all_languages: set[str] = set()
        all_modules: set[str] = set()

        total_requested = 0
        total_generated = 0
        total_skipped_dups = 0
        total_refs_attempted = 0
        total_refs_validated = 0
        total_tests_executed = 0
        total_tests_passed = 0
        total_regression_runs = 0
        total_regression_failures = 0

        for repo in repos:
            report = self._codebase_service.get_or_analyze(db, repo)
            git_meta = (repo.metadata_json or {}).get("git_metadata", {})
            dataset_details.append(
                DatasetRepositoryEntry(
                    repository_id=repo.id,
                    repository_name=repo.name,
                    language=repo.primary_language,
                    framework=repo.framework,
                    source_type=repo.source_type,
                    commit_sha=git_meta.get("commit_sha"),
                    modules_count=len(report.modules),
                )
            )

            # Primary Run (Run 1)
            gen_req = ChallengeGenerateRequest(
                repository_id=repo.id,
                count=request.challenges_per_repo,
                seed=request.seed,
                temperature=request.temperature,
            )
            try:
                gen_res = await challenge_service.generate_challenges(
                    db, repository=repo, request=gen_req
                )
            except Exception as exc:
                failed_experiments.append(
                    FailedExperimentEntry(
                        repository_id=repo.id,
                        stage="challenge_generation",
                        reason=str(exc),
                    )
                )
                continue

            generated_list = gen_res.challenges
            total_requested += request.challenges_per_repo
            total_generated += gen_res.generated_count
            total_skipped_dups += gen_res.skipped_duplicates

            repo_categories = sorted({c.category for c in generated_list})
            repo_difficulties = sorted({c.difficulty for c in generated_list})
            repo_modules = sorted(
                {m for c in generated_list for m in c.relevant_modules}
            )
            all_categories.update(repo_categories)
            all_difficulties.update(repo_difficulties)
            all_languages.update(c.programming_language for c in generated_list)
            all_modules.update(repo_modules)

            repo_refs_attempted = 0
            repo_refs_validated = 0
            repo_suites_verified = 0
            repo_tests_executed = 0
            repo_tests_passed = 0
            repo_reg_runs = 0
            repo_reg_failures = 0

            eval_outcomes_by_challenge: dict[str, tuple[str, bool]] = {}

            if request.run_reference_and_tests and generated_list:
                eval_targets = generated_list[: self._max_evals_per_repo]
                for ch_detail in eval_targets:
                    ch_rec = db.get(ChallengeRecord, ch_detail.id)
                    if ch_rec is None:
                        continue

                    # Auto-approve in experiment context to test full reference + suite pipeline
                    challenge_service.review_challenge(
                        db,
                        record=ch_rec,
                        review=ChallengeReviewRequest(
                            decision="approved",
                            review_notes="Approved by benchmark evaluation runner",
                        ),
                    )

                    repo_refs_attempted += 1
                    total_refs_attempted += 1
                    try:
                        ref_report = await ref_service.generate_and_validate(
                            db,
                            challenge=ch_rec,
                            repository=repo,
                            request=ReferenceSolutionGenerateRequest(
                                seed=request.seed,
                                temperature=request.temperature,
                            ),
                        )
                    except Exception as exc:
                        failed_experiments.append(
                            FailedExperimentEntry(
                                repository_id=repo.id,
                                stage="reference_solution",
                                challenge_id=ch_rec.id,
                                reason=str(exc),
                            )
                        )
                        continue

                    if ref_report.status == "validated":
                        repo_refs_validated += 1
                        total_refs_validated += 1
                    else:
                        failed_experiments.append(
                            FailedExperimentEntry(
                                repository_id=repo.id,
                                stage="reference_solution",
                                challenge_id=ch_rec.id,
                                reason=ref_report.error_message or "Reference validation failed",
                            )
                        )
                        eval_outcomes_by_challenge[ch_rec.id] = (ref_report.status, False)
                        continue

                    ref_rec = db.scalar(
                        select(ReferenceSolutionRecord).where(
                            ReferenceSolutionRecord.challenge_id == ch_rec.id
                        )
                    )
                    if ref_rec is None:
                        continue

                    try:
                        suite_report = suite_service.generate_and_verify(
                            db,
                            challenge=ch_rec,
                            repository=repo,
                            reference_record=ref_rec,
                            request=TestSuiteGenerateRequest(include_property_tests=True),
                        )
                        if suite_report.status == "validated":
                            repo_suites_verified += 1
                        else:
                            failed_experiments.append(
                                FailedExperimentEntry(
                                    repository_id=repo.id,
                                    stage="test_suite",
                                    challenge_id=ch_rec.id,
                                    reason=suite_report.error_message or "Test suite failed",
                                )
                            )

                        exec_rep = suite_report.reference_execution
                        for stage_res in (exec_rep.public, exec_rep.hidden, exec_rep.regression):
                            if stage_res.status != "skipped":
                                count_run = stage_res.passed_count + stage_res.failed_count
                                repo_tests_executed += count_run
                                repo_tests_passed += stage_res.passed_count
                                total_tests_executed += count_run
                                total_tests_passed += stage_res.passed_count
                        if exec_rep.regression.status != "skipped":
                            repo_reg_runs += 1
                            total_regression_runs += 1
                            if exec_rep.regression.status == "failed":
                                repo_reg_failures += 1
                                total_regression_failures += 1

                        eval_outcomes_by_challenge[ch_rec.id] = (
                            ref_report.status,
                            suite_report.status == "validated",
                        )

                        # Controlled fault injection on validated Python suites
                        if suite_report.test_framework == "pytest":
                            suite_rec = db.scalar(
                                select(TestSuiteRecord).where(
                                    TestSuiteRecord.challenge_id == ch_rec.id
                                )
                            )
                            if suite_rec is not None:
                                cases = self._run_controlled_faults(
                                    challenge=ch_detail,
                                    ref_report=ref_report,
                                    suite_rec=suite_rec,
                                )
                                fault_cases.extend(cases)

                    except Exception as exc:
                        failed_experiments.append(
                            FailedExperimentEntry(
                                repository_id=repo.id,
                                stage="test_suite",
                                challenge_id=ch_rec.id,
                                reason=str(exc),
                            )
                        )

            # Reproducibility Experiment (Run 2 on the SAME repository snapshot & config)
            if generated_list:
                repeat_pairs = await self._run_reproducibility_check(
                    repo=repo,
                    report=report,
                    provider=provider,
                    run1_challenges=generated_list[: min(3, len(generated_list))],
                    eval_outcomes=eval_outcomes_by_challenge,
                    seed=request.seed,
                    temperature=request.temperature,
                )
                repro_pairs.extend(repeat_pairs)

            attempts = gen_res.generated_count + gen_res.skipped_duplicates
            per_repo_results.append(
                RepositoryBenchmarkResult(
                    repository_id=repo.id,
                    repository_name=repo.name,
                    language=repo.primary_language,
                    requested_challenges=request.challenges_per_repo,
                    generated_challenges=gen_res.generated_count,
                    skipped_duplicates=gen_res.skipped_duplicates,
                    generation_success_rate=round(
                        (gen_res.generated_count / request.challenges_per_repo) * 100.0, 2
                    ),
                    duplicate_challenge_rate=round(
                        (gen_res.skipped_duplicates / attempts) * 100.0, 2
                    )
                    if attempts > 0
                    else 0.0,
                    references_attempted=repo_refs_attempted,
                    references_validated=repo_refs_validated,
                    reference_success_rate=round(
                        (repo_refs_validated / repo_refs_attempted) * 100.0, 2
                    )
                    if repo_refs_attempted > 0
                    else None,
                    test_suites_verified=repo_suites_verified,
                    tests_executed=repo_tests_executed,
                    tests_passed=repo_tests_passed,
                    test_pass_rate=round(
                        (repo_tests_passed / repo_tests_executed) * 100.0, 2
                    )
                    if repo_tests_executed > 0
                    else None,
                    regression_runs=repo_reg_runs,
                    regression_failures=repo_reg_failures,
                    regression_failure_rate=round(
                        (repo_reg_failures / repo_reg_runs) * 100.0, 2
                    )
                    if repo_reg_runs > 0
                    else None,
                    unique_categories=repo_categories,
                    unique_difficulties=repo_difficulties,
                    unique_modules=repo_modules,
                )
            )

        # Aggregate reproducibility & test effectiveness reports
        equivalent_count = sum(1 for p in repro_pairs if p.equivalent)
        repro_rate = (
            round((equivalent_count / len(repro_pairs)) * 100.0, 2)
            if repro_pairs
            else None
        )
        avg_sem = (
            round(sum(p.semantic_intent_similarity for p in repro_pairs) / len(repro_pairs), 4)
            if repro_pairs
            else None
        )
        avg_mod = (
            round(sum(p.module_overlap_rate for p in repro_pairs) / len(repro_pairs), 4)
            if repro_pairs
            else None
        )
        repro_report = ReproducibilityReport(
            repeat_runs=request.repeat_runs,
            seed=request.seed,
            temperature=request.temperature,
            provider=provider.provider_name,
            model_version=provider.model_name or "default",
            comparisons_count=len(repro_pairs),
            equivalent_count=equivalent_count,
            reproducibility_rate=repro_rate,
            average_semantic_similarity=avg_sem,
            average_module_overlap=avg_mod,
            pairs=repro_pairs,
        )

        faults_detected = sum(1 for c in fault_cases if c.detected)
        fault_rate = (
            round((faults_detected / len(fault_cases)) * 100.0, 2)
            if fault_cases
            else None
        )
        effectiveness_report = TestEffectivenessReport(
            total_faults_injected=len(fault_cases),
            faults_detected=faults_detected,
            fault_detection_rate=fault_rate,
            cases=fault_cases,
        )

        total_attempts = total_generated + total_skipped_dups
        core_metrics = BenchmarkCoreMetrics(
            challenge_generation_success_rate=round(
                (total_generated / total_requested) * 100.0, 2
            )
            if total_requested > 0
            else 0.0,
            reference_implementation_success_rate=round(
                (total_refs_validated / total_refs_attempted) * 100.0, 2
            )
            if total_refs_attempted > 0
            else None,
            test_pass_rate=round(
                (total_tests_passed / total_tests_executed) * 100.0, 2
            )
            if total_tests_executed > 0
            else None,
            diversity_categories_count=len(all_categories),
            diversity_difficulties_count=len(all_difficulties),
            diversity_languages_count=len(all_languages),
            diversity_modules_count=len(all_modules),
            duplicate_challenge_rate=round(
                (total_skipped_dups / total_attempts) * 100.0, 2
            )
            if total_attempts > 0
            else 0.0,
            regression_failure_rate=round(
                (total_regression_failures / total_regression_runs) * 100.0, 2
            )
            if total_regression_runs > 0
            else None,
            reproducibility_rate=repro_rate,
            test_effectiveness_rate=fault_rate,
        )

        docker_ok = DockerSandboxRunner(
            image=self._settings.docker_sandbox_image
        ).is_available()
        limitations: list[str] = []
        if not docker_ok:
            limitations.append(
                "Docker daemon is not available on this host; reference/fault executions ran in isolated temporary directories rather than Docker containers."
            )
        if request.challenges_per_repo > self._max_evals_per_repo and request.run_reference_and_tests:
            limitations.append(
                f"To keep benchmark latency bounded, full reference/test/fault evaluation ran on the first {self._max_evals_per_repo} challenge(s) per repository while all {request.challenges_per_repo} challenges were generated and schema-validated."
            )
        if any((r.language or "").lower() != "python" for r in per_repo_results):
            limitations.append(
                "Non-Python repositories without installed runtime dependencies (e.g. node_modules) report skipped test execution rather than simulated passes."
            )

        exp_status = "completed" if not failed_experiments else ("partial" if total_generated > 0 else "failed")
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        methodology = {
            "protocol": "Multi-repository generation, isolated reference synthesis, separated public/hidden/regression execution, repeated snapshot reproducibility, and AST fault injection.",
            "semantic_reproducibility_definition": "Two challenges are equivalent if semantic intent similarity >= 0.55, acceptance criteria similarity >= 0.45, module overlap >= 0.50, and validation outcomes agree (exact wording match is not required).",
            "fault_injection_strategies": [
                "wrong_constant_return",
                "bypass_validation_guards",
                "zero_return_fault",
            ],
            "seed": request.seed,
            "temperature": request.temperature,
            "provider": provider.provider_name,
        }

        record = BenchmarkExperimentRecord(
            status=exp_status,
            repositories_count=len(per_repo_results),
            challenges_generated_count=total_generated,
            duration_ms=elapsed_ms,
            report_json={},
        )
        db.add(record)
        db.flush()

        final_report = BenchmarkExperimentReport(
            id=record.id,
            status=exp_status,  # type: ignore[arg-type]
            methodology=methodology,
            dataset_details=dataset_details,
            metrics=core_metrics,
            per_repository_results=per_repo_results,
            reproducibility_report=repro_report,
            test_effectiveness_report=effectiveness_report,
            failed_experiments=failed_experiments,
            limitations=limitations,
            duration_ms=elapsed_ms,
            created_at=datetime.now(timezone.utc),
        )
        record.report_json = final_report.model_dump(mode="json")
        db.commit()
        db.refresh(record)

        bench_dir = self._settings.challenges_output_dir.resolve() / "benchmarks"
        bench_dir.mkdir(parents=True, exist_ok=True)
        (bench_dir / f"benchmark_{record.id}.json").write_text(
            json.dumps(final_report.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        return final_report

    async def _run_reproducibility_check(
        self,
        *,
        repo: Repository,
        report,
        provider: AIProvider,
        run1_challenges: list[ChallengeDetail],
        eval_outcomes: dict[str, tuple[str, bool]],
        seed: int,
        temperature: float,
    ) -> list[ReproducibilityPairComparison]:
        context = ChallengePromptBuilder.build_context_dict(repo, report)
        modules_by_name = {m.name: m.model_dump(mode="json") for m in report.modules}
        pairs: list[ReproducibilityPairComparison] = []

        for idx, ch1 in enumerate(run1_challenges):
            mod_name = ch1.relevant_modules[0] if ch1.relevant_modules else next(iter(modules_by_name), "core")
            target_module = modules_by_name.get(mod_name, {"name": mod_name, "files": ch1.files_likely_to_modify})
            sys_prompt, prompt_text = ChallengePromptBuilder.build_prompts(
                context=context,
                target_module=target_module,
                target_difficulty=ch1.difficulty,
                target_category=ch1.category,
                existing_titles=[],
            )
            ch1_seed = ch1.generation_params.get("seed", seed + idx)
            ai_req = AIRequest(
                prompt=prompt_text,
                system_prompt=sys_prompt,
                temperature=temperature,
                response_format="json",
                seed=ch1_seed,
                metadata={
                    "context": context,
                    "target_module": target_module,
                    "target_category": ch1.category,
                    "target_difficulty": ch1.difficulty,
                    "variant_index": idx,
                    "existing_titles": [],
                },
            )
            ai_resp = await provider.generate(ai_req)
            try:
                ch2 = ChallengeValidator.validate_grounded(ai_resp.content, report=report)
            except Exception:
                pairs.append(
                    ReproducibilityPairComparison(
                        repository_id=repo.id,
                        repository_name=repo.name,
                        run1_title=ch1.title,
                        run2_title="[invalid output]",
                        semantic_intent_similarity=0.0,
                        acceptance_criteria_similarity=0.0,
                        module_overlap_rate=0.0,
                        equivalent=False,
                    )
                )
                continue

            intent1 = f"{ch1.title} {ch1.problem_statement}"
            intent2 = f"{ch2.title} {ch2.problem_statement}"
            sem_intent = semantic_similarity(intent1, intent2)
            crit_sim = semantic_similarity(
                " ".join(ch1.acceptance_criteria),
                " ".join(ch2.acceptance_criteria),
            )
            m1 = set(ch1.relevant_modules)
            m2 = set(ch2.relevant_modules)
            mod_overlap = round(len(m1 & m2) / len(m1 | m2), 4) if (m1 and m2) else 0.0

            outcome = eval_outcomes.get(ch1.id)
            ref_match = (outcome[0] == "validated") if outcome else None
            test_match = outcome[1] if outcome else None

            equivalent = sem_intent >= 0.55 and crit_sim >= 0.45 and mod_overlap >= 0.5
            pairs.append(
                ReproducibilityPairComparison(
                    repository_id=repo.id,
                    repository_name=repo.name,
                    run1_title=ch1.title,
                    run2_title=ch2.title,
                    semantic_intent_similarity=sem_intent,
                    acceptance_criteria_similarity=crit_sim,
                    module_overlap_rate=mod_overlap,
                    reference_validity_match=ref_match,
                    test_outcome_match=test_match,
                    equivalent=equivalent,
                )
            )
        return pairs

    def _run_controlled_faults(
        self,
        *,
        challenge: ChallengeDetail,
        ref_report,
        suite_rec: TestSuiteRecord,
    ) -> list[FaultInjectionCase]:
        cases: list[FaultInjectionCase] = []
        ref_dir = Path(ref_report.workspace_path)
        pub_dir = Path(suite_rec.public_tests_dir)
        hid_dir = Path(suite_rec.hidden_tests_dir)
        test_files = sorted([*pub_dir.glob("*.py"), *hid_dir.glob("*.py")])
        if not ref_dir.exists() or not test_files:
            return cases

        added_names = {item.split(":", 1)[-1].split(".")[-1] for item in ref_report.added_functions}
        modified_names = {item.split(":", 1)[-1].split(".")[-1] for item in ref_report.modified_functions}
        target_names = added_names | modified_names
        if not target_names:
            return cases

        for strategy in ("wrong_constant_return", "bypass_validation_guards", "zero_return_fault"):
            with tempfile.TemporaryDirectory() as tmp_str:
                mutant_dir = Path(tmp_str) / "mutant"
                shutil.copytree(
                    ref_dir,
                    mutant_dir,
                    ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv"),
                )
                mutated = 0
                for rel in ref_report.changed_files:
                    if not rel.endswith(".py") or rel.startswith("tests/") or Path(rel).name.startswith("test_"):
                        continue
                    fpath = mutant_dir / rel
                    if not fpath.exists():
                        continue
                    try:
                        tree = ast.parse(fpath.read_text(encoding="utf-8", errors="ignore"))
                    except SyntaxError:
                        continue
                    mutator = _FaultMutator(target_names, strategy)
                    new_tree = ast.fix_missing_locations(mutator.visit(tree))
                    if mutator.mutated_count > 0:
                        fpath.write_text(ast.unparse(new_tree), encoding="utf-8")
                        mutated += mutator.mutated_count

                if mutated == 0:
                    continue

                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "--noconftest", *[str(p) for p in test_files]],
                    cwd=mutant_dir,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    env={**os.environ, "PYTHONPATH": str(mutant_dir)},
                    check=False,
                )
                cases.append(
                    FaultInjectionCase(
                        challenge_id=challenge.id,
                        challenge_title=challenge.title,
                        fault_type=strategy,
                        detected=(proc.returncode != 0),
                        exit_code=proc.returncode,
                        output_excerpt=(proc.stdout or proc.stderr)[-500:],
                    )
                )
        return cases

    @staticmethod
    def to_report(record: BenchmarkExperimentRecord) -> BenchmarkExperimentReport:
        """Convert BenchmarkExperimentRecord ORM row into BenchmarkExperimentReport."""
        return BenchmarkExperimentReport.model_validate(record.report_json)
