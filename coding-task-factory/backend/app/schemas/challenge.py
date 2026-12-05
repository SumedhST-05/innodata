"""Pydantic schemas for Phase 4 AI Coding Challenge Generator and Review."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ChallengeDifficulty = Literal["easy", "medium", "hard"]

ChallengeCategory = Literal[
    "backend_development",
    "frontend_development",
    "api_development",
    "database_development",
    "bug_fixing",
    "refactoring",
    "performance_optimization",
    "security_improvements",
    "integration_development",
]

ChallengeReviewStatus = Literal["pending_review", "approved", "rejected"]


class GeneratedChallengePayload(BaseModel):
    """Structured JSON schema produced and validated for a generated challenge."""

    title: str = Field(min_length=5, max_length=200)
    problem_statement: str = Field(min_length=20)
    business_context: str = Field(min_length=15)
    difficulty: ChallengeDifficulty
    category: ChallengeCategory
    programming_language: str = Field(min_length=1, max_length=64)
    relevant_modules: list[str] = Field(min_length=1)
    files_likely_to_modify: list[str] = Field(min_length=1)
    functional_requirements: list[str] = Field(min_length=2)
    non_functional_requirements: list[str] = Field(min_length=1)
    acceptance_criteria: list[str] = Field(min_length=2)
    expected_behavior: str = Field(min_length=15)
    edge_cases: list[str] = Field(min_length=2)
    testing_requirements: list[str] = Field(min_length=2)


class ChallengeGenerateRequest(BaseModel):
    """API request payload for generating coding challenges."""

    repository_id: str
    count: int = Field(default=3, ge=1, le=20)
    difficulty: ChallengeDifficulty | None = None
    category: ChallengeCategory | None = None
    seed: int | None = Field(default=42, ge=0)
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    provider: str | None = Field(default=None, max_length=64)


class ChallengeReviewRequest(BaseModel):
    """API request payload to approve or reject a generated challenge."""

    decision: Literal["approved", "rejected"]
    review_notes: str | None = Field(default=None, max_length=2000)


class ChallengeDetail(BaseModel):
    """Persisted coding challenge including traceability and review state."""

    id: str
    repository_id: str
    title: str
    problem_statement: str
    business_context: str
    difficulty: ChallengeDifficulty
    category: ChallengeCategory
    programming_language: str
    relevant_modules: list[str]
    files_likely_to_modify: list[str]
    functional_requirements: list[str]
    non_functional_requirements: list[str]
    acceptance_criteria: list[str]
    expected_behavior: str
    edge_cases: list[str]
    testing_requirements: list[str]
    status: ChallengeReviewStatus
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    ai_provider: str
    ai_model: str
    system_prompt: str
    prompt_text: str
    generation_params: dict[str, Any] = Field(default_factory=dict)
    content_fingerprint: str
    created_at: datetime
    updated_at: datetime


class ChallengeGenerationResponse(BaseModel):
    """Response returned after generating challenges for a repository."""

    repository_id: str
    requested_count: int
    generated_count: int
    skipped_duplicates: int = 0
    challenges: list[ChallengeDetail]
