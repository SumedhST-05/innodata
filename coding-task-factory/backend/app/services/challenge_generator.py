"""Phase 4 AI Coding Challenge Generator, Grounding Validator, and Duplicate Detector."""

from datetime import datetime, timezone
import hashlib
import json
import logging
import re
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.challenge import ChallengeRecord
from app.models.repository import Repository
from app.schemas.challenge import (
    ChallengeCategory,
    ChallengeDetail,
    ChallengeGenerateRequest,
    ChallengeGenerationResponse,
    ChallengeDifficulty,
    ChallengeReviewRequest,
    GeneratedChallengePayload,
)
from app.schemas.codebase_analysis import CodebaseAnalysisReport
from app.services.ai_provider import AIProvider, AIRequest, get_ai_provider
from app.services.codebase_analysis_service import CodebaseAnalysisService

logger = logging.getLogger(__name__)

ALL_DIFFICULTIES: list[ChallengeDifficulty] = ["easy", "medium", "hard"]

ALL_CATEGORIES: list[ChallengeCategory] = [
    "backend_development",
    "api_development",
    "database_development",
    "bug_fixing",
    "refactoring",
    "performance_optimization",
    "security_improvements",
    "integration_development",
    "frontend_development",
]

STOPWORDS = {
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
    "add",
    "support",
}


class ChallengeValidationError(ValueError):
    """Raised when generated challenge JSON fails schema or grounding checks."""


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text.lower())).strip()


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _normalize_text(text).split() if tok and tok not in STOPWORDS}


def compute_content_fingerprint(
    payload: GeneratedChallengePayload,
) -> str:
    """Compute a deterministic fingerprint for duplicate detection."""
    canonical = "|".join(
        [
            _normalize_text(payload.title),
            payload.category,
            ",".join(sorted(m.lower() for m in payload.relevant_modules)),
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def jaccard_similarity(left: str, right: str) -> float:
    """Compute token Jaccard similarity between two text strings."""
    a = _tokenize(left)
    b = _tokenize(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class DuplicateChallengeDetector:
    """Detect exact and near-duplicate challenges within a repository."""

    def __init__(self, similarity_threshold: float = 0.78) -> None:
        self._similarity_threshold = similarity_threshold

    def is_duplicate(
        self,
        candidate: GeneratedChallengePayload,
        fingerprint: str,
        existing_records: list[ChallengeRecord],
    ) -> bool:
        norm_title = _normalize_text(candidate.title)
        candidate_text = f"{candidate.title} {candidate.problem_statement}"

        for existing in existing_records:
            if existing.content_fingerprint == fingerprint:
                return True
            if _normalize_text(existing.title) == norm_title:
                return True
            existing_json = existing.challenge_json or {}
            existing_modules = set(existing_json.get("relevant_modules", []))
            candidate_modules = set(candidate.relevant_modules)
            existing_text = f"{existing.title} {existing_json.get('problem_statement', '')}"
            if (
                existing.category == candidate.category
                and bool(existing_modules & candidate_modules)
                and jaccard_similarity(candidate_text, existing_text) >= self._similarity_threshold
            ):
                return True
        return False


class ChallengeValidator:
    """Validate AI output against schema and repository grounding rules."""

    @staticmethod
    def extract_json_object(raw_content: str) -> dict[str, Any]:
        cleaned = raw_content.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ChallengeValidationError(f"AI output is not valid JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ChallengeValidationError("AI output JSON must be an object.")
        return parsed

    @staticmethod
    def validate_grounded(
        raw_content: str,
        *,
        report: CodebaseAnalysisReport,
    ) -> GeneratedChallengePayload:
        data = ChallengeValidator.extract_json_object(raw_content)
        try:
            payload = GeneratedChallengePayload.model_validate(data)
        except Exception as exc:
            raise ChallengeValidationError(f"Challenge schema validation failed: {exc}") from exc

        known_modules = {m.name for m in report.modules}
        known_files = {f.path for f in report.indexed_files}

        if known_modules:
            valid_modules = [m for m in payload.relevant_modules if m in known_modules]
            if not valid_modules:
                raise ChallengeValidationError(
                    "Challenge relevant_modules do not match any actual repository module."
                )
            payload = payload.model_copy(update={"relevant_modules": valid_modules})

        if known_files:
            valid_files = [f for f in payload.files_likely_to_modify if f in known_files]
            if not valid_files:
                raise ChallengeValidationError(
                    "Challenge files_likely_to_modify do not match any indexed repository file."
                )
            payload = payload.model_copy(update={"files_likely_to_modify": valid_files})

        return payload


class ChallengePromptBuilder:
    """Construct repository-grounded prompts and metadata context for AI providers."""

    @staticmethod
    def build_context_dict(
        repo: Repository,
        report: CodebaseAnalysisReport,
    ) -> dict[str, Any]:
        meta = repo.metadata_json or {}
        return {
            "repository_name": repo.name,
            "primary_language": repo.primary_language or report.primary_language or "Python",
            "framework": repo.framework or meta.get("framework"),
            "test_framework": repo.test_framework or meta.get("test_framework"),
            "package_managers": meta.get("package_managers", []),
            "external_dependencies": report.external_dependencies[:20],
            "all_files": [f.path for f in report.indexed_files if f.role != "test"][:50],
            "modules": [m.model_dump(mode="json") for m in report.modules],
            "api_endpoints": [ep.model_dump(mode="json") for ep in report.api_endpoints[:20]],
            "database_models": [m.model_dump(mode="json") for m in report.database_models[:15]],
            "existing_tests": [t.model_dump(mode="json") for t in report.existing_tests[:15]],
            "compatible_interfaces": [
                c.model_dump(mode="json") for c in report.compatible_interfaces[:15]
            ],
        }

    @staticmethod
    def build_prompts(
        *,
        context: dict[str, Any],
        target_module: dict[str, Any],
        target_difficulty: ChallengeDifficulty,
        target_category: ChallengeCategory,
        existing_titles: list[str],
    ) -> tuple[str, str]:
        system_prompt = (
            "You are a senior software engineering task author creating realistic, implementable "
            "coding challenges grounded strictly in an existing repository. "
            "Do NOT invent files, modules, or API endpoints that are not listed in the codebase context. "
            "Return valid JSON only matching the requested schema."
        )

        schema_hint = {
            "title": "string",
            "problem_statement": "string",
            "business_context": "string",
            "difficulty": target_difficulty,
            "category": target_category,
            "programming_language": context["primary_language"],
            "relevant_modules": [target_module.get("name", "core")],
            "files_likely_to_modify": target_module.get("files", [])[:3],
            "functional_requirements": ["string", "string"],
            "non_functional_requirements": ["string"],
            "acceptance_criteria": ["string", "string"],
            "expected_behavior": "string",
            "edge_cases": ["string", "string"],
            "testing_requirements": ["string", "string"],
        }

        prompt_text = (
            f"Repository: {context['repository_name']} "
            f"(Language: {context['primary_language']}, Framework: {context.get('framework') or 'None'}, "
            f"Test Framework: {context.get('test_framework') or 'None'})\n"
            f"Target Module: {json.dumps(target_module)}\n"
            f"Target Difficulty: {target_difficulty}\n"
            f"Target Category: {target_category}\n"
            f"Existing API Endpoints: {json.dumps(context['api_endpoints'])}\n"
            f"Existing Database Models: {json.dumps(context['database_models'])}\n"
            f"External Dependencies: {json.dumps(context['external_dependencies'])}\n"
            f"Existing Tests: {json.dumps(context['existing_tests'])}\n"
            f"Do NOT duplicate these existing challenge titles: {json.dumps(existing_titles)}\n"
            f"Return JSON matching this structure:\n{json.dumps(schema_hint, indent=2)}"
        )

        return system_prompt, prompt_text


class ChallengeGenerationService:
    """Orchestrate challenge generation, validation, persistence, and review."""

    def __init__(
        self,
        settings: Settings,
        *,
        codebase_service: CodebaseAnalysisService | None = None,
        provider: AIProvider | None = None,
    ) -> None:
        self._settings = settings
        self._codebase_service = codebase_service or CodebaseAnalysisService()
        self._explicit_provider = provider
        self._detector = DuplicateChallengeDetector()

    def _resolve_provider(self, provider_override: str | None) -> AIProvider:
        if self._explicit_provider is not None:
            return self._explicit_provider
        return get_ai_provider(
            self._settings,
            provider_override=provider_override,
            allow_local_fallback=True,
        )

    def _eligible_categories(
        self,
        repo: Repository,
        report: CodebaseAnalysisReport,
        requested: ChallengeCategory | None,
    ) -> list[ChallengeCategory]:
        if requested is not None:
            return [requested]

        lang = (repo.primary_language or report.primary_language or "").lower()
        fw = (repo.framework or "").lower()
        has_frontend = lang in {"javascript", "typescript"} or any(
            x in fw for x in ("react", "vue", "angular", "svelte", "next")
        )
        categories: list[ChallengeCategory] = [
            "backend_development",
            "api_development",
            "database_development",
            "bug_fixing",
            "refactoring",
            "performance_optimization",
            "security_improvements",
            "integration_development",
        ]
        if has_frontend:
            categories.insert(1, "frontend_development")
        return categories

    async def generate_challenges(
        self,
        db: Session,
        *,
        repository: Repository,
        request: ChallengeGenerateRequest,
    ) -> ChallengeGenerationResponse:
        """Generate, validate, deduplicate, and persist challenges for a repository."""
        report = self._codebase_service.get_or_analyze(db, repository)
        provider = self._resolve_provider(request.provider)
        context = ChallengePromptBuilder.build_context_dict(repository, report)

        modules_pool = [m.model_dump(mode="json") for m in report.modules if m.files]
        # Prefer domain modules with actual code symbols over container markers like app/__init__.py
        modules_pool.sort(
            key=lambda m: (
                0 if (m.get("functions") or m.get("classes") or m.get("endpoints_count")) else 1,
                0 if any(not f.endswith("__init__.py") for f in m.get("files", [])) else 1,
                m.get("name", ""),
            )
        )
        if not modules_pool:
            raise ValueError(
                "Repository has no indexed source modules available for challenge generation."
            )

        existing_records = list(
            db.scalars(
                select(ChallengeRecord).where(
                    ChallengeRecord.repository_id == repository.id
                )
            ).all()
        )
        existing_titles = [rec.title for rec in existing_records]

        categories = self._eligible_categories(repository, report, request.category)
        difficulties = (
            [request.difficulty] if request.difficulty is not None else ALL_DIFFICULTIES
        )

        created_details: list[ChallengeDetail] = []
        skipped_duplicates = 0
        max_attempts = request.count * 3
        attempt = 0

        while len(created_details) < request.count and attempt < max_attempts:
            idx = attempt
            attempt += 1

            target_module = modules_pool[idx % len(modules_pool)]
            cat_offset = idx // len(modules_pool)
            target_category = categories[(idx + cat_offset) % len(categories)]
            target_difficulty = difficulties[idx % len(difficulties)]

            system_prompt, prompt_text = ChallengePromptBuilder.build_prompts(
                context=context,
                target_module=target_module,
                target_difficulty=target_difficulty,
                target_category=target_category,
                existing_titles=existing_titles,
            )

            ai_request = AIRequest(
                prompt=prompt_text,
                system_prompt=system_prompt,
                temperature=request.temperature,
                response_format="json",
                seed=(request.seed + idx) if request.seed is not None else None,
                metadata={
                    "context": context,
                    "target_module": target_module,
                    "target_category": target_category,
                    "target_difficulty": target_difficulty,
                    "variant_index": idx,
                    "existing_titles": existing_titles,
                },
            )

            gen_start = time.perf_counter()
            ai_response = await provider.generate(ai_request)
            generation_duration_ms = max(1, int((time.perf_counter() - gen_start) * 1000))
            try:
                payload = ChallengeValidator.validate_grounded(
                    ai_response.content,
                    report=report,
                )
            except ChallengeValidationError as exc:
                logger.warning("Discarding invalid generated challenge attempt %d: %s", idx, exc)
                continue

            fingerprint = compute_content_fingerprint(payload)
            if self._detector.is_duplicate(payload, fingerprint, existing_records):
                skipped_duplicates += 1
                logger.info("Skipped duplicate generated challenge: %s", payload.title)
                continue

            gen_params = {
                "temperature": request.temperature,
                "seed": ai_request.seed,
                "usage": ai_response.usage,
                "generation_duration_ms": generation_duration_ms,
            }

            record = ChallengeRecord(
                repository_id=repository.id,
                title=payload.title,
                difficulty=payload.difficulty,
                category=payload.category,
                programming_language=payload.programming_language,
                status="pending_review",
                content_fingerprint=fingerprint,
                challenge_json=payload.model_dump(mode="json"),
                ai_provider=ai_response.provider,
                ai_model=ai_response.model,
                system_prompt=system_prompt,
                prompt_text=prompt_text,
                generation_params=gen_params,
            )
            db.add(record)
            db.commit()
            db.refresh(record)

            existing_records.append(record)
            existing_titles.append(record.title)
            created_details.append(self.to_detail(record))

        return ChallengeGenerationResponse(
            repository_id=repository.id,
            requested_count=request.count,
            generated_count=len(created_details),
            skipped_duplicates=skipped_duplicates,
            challenges=created_details,
        )

    @staticmethod
    def to_detail(record: ChallengeRecord) -> ChallengeDetail:
        """Convert a ChallengeRecord ORM row to ChallengeDetail schema."""
        data = record.challenge_json or {}
        return ChallengeDetail(
            id=record.id,
            repository_id=record.repository_id,
            title=record.title,
            problem_statement=data.get("problem_statement", ""),
            business_context=data.get("business_context", ""),
            difficulty=record.difficulty,  # type: ignore[arg-type]
            category=record.category,  # type: ignore[arg-type]
            programming_language=record.programming_language,
            relevant_modules=data.get("relevant_modules", []),
            files_likely_to_modify=data.get("files_likely_to_modify", []),
            functional_requirements=data.get("functional_requirements", []),
            non_functional_requirements=data.get("non_functional_requirements", []),
            acceptance_criteria=data.get("acceptance_criteria", []),
            expected_behavior=data.get("expected_behavior", ""),
            edge_cases=data.get("edge_cases", []),
            testing_requirements=data.get("testing_requirements", []),
            status=record.status,  # type: ignore[arg-type]
            review_notes=record.review_notes,
            reviewed_at=record.reviewed_at,
            ai_provider=record.ai_provider,
            ai_model=record.ai_model,
            system_prompt=record.system_prompt,
            prompt_text=record.prompt_text,
            generation_params=record.generation_params or {},
            content_fingerprint=record.content_fingerprint,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    def list_challenges(
        self,
        db: Session,
        *,
        repository_id: str | None = None,
        status: str | None = None,
        difficulty: str | None = None,
        category: str | None = None,
    ) -> list[ChallengeDetail]:
        """List persisted challenges with optional filters."""
        stmt = select(ChallengeRecord)
        if repository_id:
            stmt = stmt.where(ChallengeRecord.repository_id == repository_id)
        if status:
            stmt = stmt.where(ChallengeRecord.status == status)
        if difficulty:
            stmt = stmt.where(ChallengeRecord.difficulty == difficulty)
        if category:
            stmt = stmt.where(ChallengeRecord.category == category)
        stmt = stmt.order_by(ChallengeRecord.created_at.desc())
        records = db.scalars(stmt).all()
        return [self.to_detail(rec) for rec in records]

    def review_challenge(
        self,
        db: Session,
        *,
        record: ChallengeRecord,
        review: ChallengeReviewRequest,
    ) -> ChallengeDetail:
        """Approve or reject a generated challenge and save review notes."""
        record.status = review.decision
        record.review_notes = review.review_notes
        record.reviewed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(record)
        return self.to_detail(record)
