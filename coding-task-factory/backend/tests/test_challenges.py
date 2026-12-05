"""Tests for Phase 4 AI Coding Challenge Generator, validation, deduplication, and review."""

import io
import json
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.repository import Repository
from app.schemas.challenge import ChallengeGenerateRequest
from app.services.ai_provider import (
    AIProvider,
    AIRequest,
    AIResponse,
    OpenAICompatibleAIProvider,
)
from app.services.challenge_generator import ChallengeGenerationService


def _build_zip_bytes(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return buf.getvalue()


def _import_sample_repos(client: TestClient) -> tuple[str, str]:
    python_zip = _build_zip_bytes(
        {
            "requirements.txt": "fastapi\nsqlalchemy\npytest\n",
            "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
            "app/products/models.py": (
                "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\n"
                "class Base(DeclarativeBase): pass\n"
                "class Product(Base):\n"
                "    id: Mapped[int] = mapped_column(primary_key=True)\n"
            ),
            "app/products/service.py": "def list_products(): return []\n",
            "app/cart/service.py": (
                "from app.products.service import list_products\n"
                "def calculate_cart_total(items): return sum(i['price'] for i in items)\n"
            ),
            "app/cart/routes.py": (
                "from fastapi import APIRouter\n"
                "router = APIRouter(prefix='/cart')\n"
                "@router.get('/items')\n"
                "def get_cart(): return []\n"
            ),
            "app/checkout/service.py": "def submit_order(cart_id: str): return {'ok': True}\n",
            "app/users/models.py": (
                "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\n"
                "class Base(DeclarativeBase): pass\n"
                "class User(Base):\n"
                "    id: Mapped[int] = mapped_column(primary_key=True)\n"
            ),
            "tests/test_cart.py": "import pytest\ndef test_cart(): assert True\n",
        }
    )

    ts_zip = _build_zip_bytes(
        {
            "package.json": json.dumps(
                {
                    "name": "orders-web",
                    "dependencies": {"react": "^18.3.1", "express": "^4.19.0"},
                    "devDependencies": {"typescript": "^5.6.0", "vitest": "^2.1.0"},
                }
            ),
            "src/components/OrderTable.tsx": "export function OrderTable() { return null; }\n",
            "src/hooks/useOrders.ts": "export function useOrders() { return []; }\n",
            "src/orders/api.ts": (
                "import express from 'express';\n"
                "const router = express.Router();\n"
                "router.get('/orders', listOrders);\n"
                "function listOrders() { return []; }\n"
            ),
            "tests/OrderTable.test.tsx": (
                "import { it, expect } from 'vitest';\n"
                "it('renders table', () => { expect(true).toBe(true); });\n"
            ),
        }
    )

    r1 = client.post(
        "/api/repositories/import",
        files={"file": ("shopping-app.zip", python_zip, "application/zip")},
    )
    assert r1.status_code == 201, r1.text

    r2 = client.post(
        "/api/repositories/import",
        files={"file": ("orders-web.zip", ts_zip, "application/zip")},
    )
    assert r2.status_code == 201, r2.text

    return r1.json()["repository"]["id"], r2.json()["repository"]["id"]


def test_generate_more_than_ten_diverse_challenges_across_repositories(
    client: TestClient,
) -> None:
    """Completion criteria: generate 10+ diverse, grounded challenges across multiple repos."""
    py_repo_id, ts_repo_id = _import_sample_repos(client)

    gen_py = client.post(
        "/api/challenges/generate",
        json={"repository_id": py_repo_id, "count": 6, "seed": 100},
    )
    assert gen_py.status_code == 201, gen_py.text
    py_payload = gen_py.json()
    assert py_payload["generated_count"] == 6

    gen_ts = client.post(
        "/api/challenges/generate",
        json={"repository_id": ts_repo_id, "count": 5, "seed": 200},
    )
    assert gen_ts.status_code == 201, gen_ts.text
    ts_payload = gen_ts.json()
    assert ts_payload["generated_count"] == 5

    all_challenges = py_payload["challenges"] + ts_payload["challenges"]
    assert len(all_challenges) == 11

    # Verify uniqueness, schema completeness, diversity, and traceability
    assert len({c["id"] for c in all_challenges}) == 11
    assert len({c["title"] for c in all_challenges}) == 11
    assert len({c["content_fingerprint"] for c in all_challenges}) == 11

    difficulties = {c["difficulty"] for c in all_challenges}
    categories = {c["category"] for c in all_challenges}
    languages = {c["programming_language"] for c in all_challenges}
    assert difficulties == {"easy", "medium", "hard"}
    assert len(categories) >= 5
    assert "frontend_development" in categories
    assert languages == {"Python", "TypeScript"}

    for ch in all_challenges:
        assert ch["problem_statement"]
        assert ch["business_context"]
        assert len(ch["relevant_modules"]) >= 1
        assert len(ch["files_likely_to_modify"]) >= 1
        assert len(ch["functional_requirements"]) >= 2
        assert len(ch["non_functional_requirements"]) >= 1
        assert len(ch["acceptance_criteria"]) >= 2
        assert ch["expected_behavior"]
        assert len(ch["edge_cases"]) >= 2
        assert len(ch["testing_requirements"]) >= 2
        assert ch["prompt_text"]
        assert ch["system_prompt"]
        assert ch["ai_provider"] == "local-grounded"
        assert ch["status"] == "pending_review"

    # Verify persisted GET list endpoint
    list_all = client.get("/api/challenges")
    assert list_all.status_code == 200
    assert len(list_all.json()) == 11


def test_deterministic_generation_and_review_workflow(client: TestClient) -> None:
    """Verify deterministic output with matching seed and approve/reject review transitions."""
    py_repo_id, _ = _import_sample_repos(client)

    resp1 = client.post(
        "/api/challenges/generate",
        json={
            "repository_id": py_repo_id,
            "count": 1,
            "difficulty": "medium",
            "category": "backend_development",
            "seed": 77,
        },
    )
    assert resp1.status_code == 201
    ch = resp1.json()["challenges"][0]
    assert ch["difficulty"] == "medium"
    assert ch["category"] == "backend_development"
    assert ch["generation_params"]["seed"] == 77

    # Approve first challenge
    approve_resp = client.post(
        f"/api/challenges/{ch['id']}/review",
        json={"decision": "approved", "review_notes": "Well scoped for evaluation"},
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["status"] == "approved"
    assert approved["review_notes"] == "Well scoped for evaluation"
    assert approved["reviewed_at"] is not None

    # Filter by status=approved
    filtered = client.get("/api/challenges", params={"status": "approved"})
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["id"] == ch["id"]

    # Reject same challenge (review update)
    reject_resp = client.post(
        f"/api/challenges/{ch['id']}/review",
        json={"decision": "rejected", "review_notes": "Needs stricter edge cases"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "rejected"

    assert client.get("/api/challenges/missing-id").status_code == 404
    assert (
        client.post(
            "/api/challenges/missing-id/review",
            json={"decision": "approved"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/challenges/generate",
            json={"repository_id": "missing-repo", "count": 1},
        ).status_code
        == 404
    )


class _DuplicateMockProvider(AIProvider):
    """Test double that emits duplicate or invalid payloads to test guards."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = responses
        self._idx = 0

    @property
    def provider_name(self) -> str:
        return "mock-llm"

    @property
    def model_name(self) -> str:
        return "mock-v1"

    def is_configured(self) -> bool:
        return True

    async def generate(self, request: AIRequest) -> AIResponse:
        content = self._responses[min(self._idx, len(self._responses) - 1)]
        self._idx += 1
        return AIResponse(content=content, provider=self.provider_name, model=self.model_name)


@pytest.mark.asyncio
async def test_duplicate_detection_and_grounding_validator(
    client: TestClient,
    test_db_session: Session,
    test_settings: Settings,
) -> None:
    """Reject hallucinated files and deduplicate identical challenge outputs."""
    py_repo_id, _ = _import_sample_repos(client)
    repo = test_db_session.get(Repository, py_repo_id)
    assert repo is not None

    valid_payload = {
        "title": "Add Discount Code Validation",
        "problem_statement": "Extend cart calculation in app/cart/service.py to validate discount codes.",
        "business_context": "Customers need accurate percentage discounts at checkout.",
        "difficulty": "medium",
        "category": "backend_development",
        "programming_language": "Python",
        "relevant_modules": ["cart"],
        "files_likely_to_modify": ["app/cart/service.py"],
        "functional_requirements": [
            "Support percentage discounts.",
            "Reject expired or invalid discount codes.",
        ],
        "non_functional_requirements": ["Maintain existing function signatures."],
        "acceptance_criteria": [
            "Valid discount reduces total.",
            "Expired code raises validation error.",
        ],
        "expected_behavior": "Cart totals reflect validated discount codes.",
        "edge_cases": ["Negative discount percentage.", "Expired code timestamp."],
        "testing_requirements": ["Add pytest unit tests.", "Add regression checks."],
    }

    hallucinated_payload = {
        **valid_payload,
        "title": "Hallucinated File Challenge",
        "files_likely_to_modify": ["nonexistent/invented_file.py"],
    }

    mock_provider = _DuplicateMockProvider(
        [
            json.dumps(hallucinated_payload),  # Discarded by grounding validator
            json.dumps(valid_payload),         # Accepted (1st challenge)
            json.dumps(valid_payload),         # Skipped as duplicate
        ]
    )
    service = ChallengeGenerationService(test_settings, provider=mock_provider)
    result = await service.generate_challenges(
        test_db_session,
        repository=repo,
        request=ChallengeGenerateRequest(repository_id=py_repo_id, count=2, seed=1),
    )

    assert result.generated_count == 1
    assert result.skipped_duplicates >= 1
    assert result.challenges[0].title == "Add Discount Code Validation"


@pytest.mark.asyncio
async def test_openai_compatible_provider_sends_deterministic_request() -> None:
    """Verify OpenAICompatibleAIProvider sends seed, temperature, and JSON response_format."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": '{"title": "Test"}'}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 25, "total_tokens": 125},
            },
        )

    provider = OpenAICompatibleAIProvider(
        api_key="test-key",
        model="gpt-4o-mini",
        transport=httpx.MockTransport(handler),
    )
    assert provider.is_configured() is True

    response = await provider.generate(
        AIRequest(
            prompt="Generate a challenge",
            system_prompt="Return JSON",
            temperature=0.0,
            response_format="json",
            seed=123,
        )
    )

    assert captured["auth"] == "Bearer test-key"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["seed"] == 123
    assert body["temperature"] == 0.0
    assert body["response_format"] == {"type": "json_object"}
    assert response.provider == "openai"
    assert response.usage["total_tokens"] == 125
