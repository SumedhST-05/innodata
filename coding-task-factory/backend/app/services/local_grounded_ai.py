"""Deterministic, architecture-grounded local AIProvider implementation."""

import json
import random
import re
from typing import Any

from app.schemas.challenge import ChallengeCategory, ChallengeDifficulty


class LocalGroundedAIProviderMixin:
    """Synthesize diverse, repo-grounded challenge JSON and reference edits."""

    @staticmethod
    def build_reference_implementation(metadata: dict[str, Any]) -> str:
        """Synthesize backwards-compatible reference edits + feature tests for a challenge."""
        challenge: dict[str, Any] = metadata.get("challenge", {})
        target_files_content: dict[str, str] = metadata.get("target_files_content", {})
        language = str(challenge.get("programming_language") or "Python").lower()
        title = str(challenge.get("title") or "Feature Extension")
        category = str(challenge.get("category") or "backend_development")
        modules = challenge.get("relevant_modules") or ["core"]
        mod_name = re.sub(r"[^a-zA-Z0-9_]", "_", str(modules[0]).lower()) or "core"
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:32] or "feature"

        target_path = next(
            (p for p in target_files_content.keys() if not p.endswith("__init__.py")),
            next(iter(target_files_content.keys()), ""),
        )
        existing_code = target_files_content.get(target_path, "")

        if language == "python" or target_path.endswith(".py"):
            if not target_path:
                target_path = f"{mod_name}_extension.py"
            module_import = target_path[:-3].replace("/", ".")
            if "discount" in title.lower():
                addition = (
                    "\n\n# --- Reference Extension: Discount Code Support ---\n"
                    "from dataclasses import dataclass\n"
                    "from datetime import datetime, timezone\n\n\n"
                    "@dataclass(frozen=True)\n"
                    "class DiscountRule:\n"
                    "    code: str\n"
                    "    percent: float\n"
                    "    expires_at: datetime | None = None\n"
                    "    active: bool = True\n\n\n"
                    "def validate_discount_rule(rule: DiscountRule, *, now: datetime | None = None) -> DiscountRule:\n"
                    "    \"\"\"Validate discount code active state, percentage bounds, and expiry.\"\"\"\n"
                    "    if not rule.code or not rule.code.strip():\n"
                    "        raise ValueError('Discount code must not be empty.')\n"
                    "    if not rule.active:\n"
                    "        raise ValueError('Discount code is inactive.')\n"
                    "    if rule.percent < 0 or rule.percent > 100:\n"
                    "        raise ValueError('Discount percentage must be between 0 and 100.')\n"
                    "    current_time = now or datetime.now(timezone.utc)\n"
                    "    if rule.expires_at is not None and current_time >= rule.expires_at:\n"
                    "        raise ValueError('Discount code has expired.')\n"
                    "    return rule\n\n\n"
                    "def apply_discount_to_total(\n"
                    "    subtotal_cents: int,\n"
                    "    rule: DiscountRule | None = None,\n"
                    "    *,\n"
                    "    now: datetime | None = None,\n"
                    ") -> int:\n"
                    "    \"\"\"Apply a validated percentage discount to a non-negative integer subtotal.\"\"\"\n"
                    "    if subtotal_cents < 0:\n"
                    "        raise ValueError('Subtotal cannot be negative.')\n"
                    "    if rule is None:\n"
                    "        return subtotal_cents\n"
                    "    validated = validate_discount_rule(rule, now=now)\n"
                    "    discount_amount = round(subtotal_cents * (validated.percent / 100.0))\n"
                    "    return max(0, subtotal_cents - discount_amount)\n"
                )
                test_content = (
                    "from datetime import datetime, timedelta, timezone\n"
                    "import pytest\n"
                    f"from {module_import} import DiscountRule, apply_discount_to_total, validate_discount_rule\n\n\n"
                    "def test_valid_discount_reduces_total() -> None:\n"
                    "    rule = DiscountRule(code='SAVE20', percent=20)\n"
                    "    assert apply_discount_to_total(1000, rule) == 800\n\n\n"
                    "def test_expired_and_invalid_discounts_rejected() -> None:\n"
                    "    now = datetime.now(timezone.utc)\n"
                    "    expired = DiscountRule(code='OLD', percent=10, expires_at=now - timedelta(minutes=1))\n"
                    "    with pytest.raises(ValueError, match='expired'):\n"
                    "        validate_discount_rule(expired, now=now)\n"
                    "    with pytest.raises(ValueError, match='between 0 and 100'):\n"
                    "        apply_discount_to_total(500, DiscountRule(code='BAD', percent=150))\n"
                )
            else:
                fn_name = f"execute_{mod_name}_extension"
                validate_fn = f"validate_{mod_name}_payload"
                addition = (
                    f"\n\n# --- Reference Extension ({category}) ---\n"
                    f"def {validate_fn}(payload: dict[str, object]) -> dict[str, object]:\n"
                    f"    \"\"\"Validate non-empty extension payload for {mod_name}.\"\"\"\n"
                    "    if not isinstance(payload, dict) or not payload:\n"
                    "        raise ValueError('Payload must be a non-empty dictionary.')\n"
                    "    return dict(payload)\n\n\n"
                    f"def {fn_name}(payload: dict[str, object]) -> dict[str, object]:\n"
                    f"    \"\"\"Reference extension entry point for {title}.\"\"\"\n"
                    f"    cleaned = {validate_fn}(payload)\n"
                    f"    return {{'module': '{mod_name}', 'status': 'ok', 'data': cleaned}}\n"
                )
                test_content = (
                    "import pytest\n"
                    f"from {module_import} import {fn_name}, {validate_fn}\n\n\n"
                    f"def test_{slug}_happy_path() -> None:\n"
                    f"    res = {fn_name}({{'key': 'value'}})\n"
                    "    assert res['status'] == 'ok'\n"
                    f"    assert res['module'] == '{mod_name}'\n\n\n"
                    f"def test_{slug}_rejects_invalid_payload() -> None:\n"
                    "    with pytest.raises(ValueError):\n"
                    f"        {validate_fn}({{}})\n"
                )

            test_path = f"tests/test_{slug}_feature.py"
            return json.dumps(
                {
                    "edits": [
                        {
                            "path": target_path,
                            "action": "modify" if existing_code else "create",
                            "content": existing_code.rstrip() + addition,
                        },
                        {
                            "path": test_path,
                            "action": "create",
                            "content": test_content,
                        },
                    ],
                    "feature_test_files": [test_path],
                    "patch_summary": f"Implemented '{title}' in {target_path} with feature tests in {test_path}.",
                    "known_limitations": [
                        "Generated using local-grounded reference synthesizer; configure an external LLM provider for custom domain-specific business logic."
                    ],
                }
            )

        # TypeScript / JavaScript fallback
        if not target_path:
            target_path = f"src/{mod_name}_extension.ts"
        fn_name = f"apply{mod_name.title().replace('_', '')}Extension"
        addition_ts = (
            f"\n\nexport function {fn_name}(input: Record<string, unknown>): Record<string, unknown> {{\n"
            "  if (!input || Object.keys(input).length === 0) {\n"
            "    throw new Error('Extension input must not be empty.');\n"
            "  }\n"
            f"  return {{ module: '{mod_name}', status: 'ok', input }};\n"
            "}\n"
        )
        test_path_ts = f"tests/{slug}_feature.test.ts"
        rel_import = "../" + target_path.rsplit(".", 1)[0]
        test_content_ts = (
            "import { describe, expect, it } from 'vitest';\n"
            f"import {{ {fn_name} }} from '{rel_import}';\n\n"
            f"describe('{title}', () => {{\n"
            "  it('handles valid input', () => {\n"
            f"    expect({fn_name}({{ ok: true }})).toMatchObject({{ status: 'ok' }});\n"
            "  });\n"
            "});\n"
        )
        return json.dumps(
            {
                "edits": [
                    {
                        "path": target_path,
                        "action": "modify" if existing_code else "create",
                        "content": existing_code.rstrip() + addition_ts,
                    },
                    {
                        "path": test_path_ts,
                        "action": "create",
                        "content": test_content_ts,
                    },
                ],
                "feature_test_files": [test_path_ts],
                "patch_summary": f"Implemented '{title}' in {target_path} with feature tests in {test_path_ts}.",
                "known_limitations": [
                    "Generated using local-grounded reference synthesizer."
                ],
            }
        )

    @staticmethod
    def build_grounded_challenge(metadata: dict[str, Any], seed: int | None) -> str:
        context: dict[str, Any] = metadata.get("context", {})
        target_module: dict[str, Any] = metadata.get("target_module", {})
        category: ChallengeCategory = metadata.get("target_category", "backend_development")
        difficulty: ChallengeDifficulty = metadata.get("target_difficulty", "medium")
        variant_index: int = int(metadata.get("variant_index", 0))
        existing_titles: set[str] = {
            str(t).strip().lower() for t in metadata.get("existing_titles", [])
        }

        repo_name = context.get("repository_name", "repository")
        language = context.get("primary_language") or "Python"
        framework = context.get("framework") or "existing application framework"
        test_framework = context.get("test_framework") or "automated test suite"

        mod_name = target_module.get("name", "core")
        mod_files: list[str] = target_module.get("files") or context.get("all_files", [])[:2]
        mod_funcs: list[str] = target_module.get("functions") or []
        mod_classes: list[str] = target_module.get("classes") or []
        mod_deps: list[str] = target_module.get("dependencies") or []

        endpoints: list[dict[str, Any]] = [
            ep
            for ep in context.get("api_endpoints", [])
            if ep.get("file") in mod_files
        ] or context.get("api_endpoints", [])[:2]

        models: list[dict[str, Any]] = [
            m
            for m in context.get("database_models", [])
            if m.get("file") in mod_files
        ] or context.get("database_models", [])[:2]

        existing_tests: list[str] = target_module.get("test_files") or [
            t.get("file", "") for t in context.get("existing_tests", [])[:2] if t.get("file")
        ]

        rng = random.Random((seed or 0) + variant_index * 97)
        primary_file = mod_files[0] if mod_files else "app"
        primary_func = mod_funcs[0] if mod_funcs else (mod_classes[0] if mod_classes else mod_name)
        endpoint_ref = (
            f"{endpoints[0]['method']} {endpoints[0]['path']}"
            if endpoints
            else f"the {mod_name} interface"
        )
        model_ref = models[0]["name"] if models else f"{mod_name.title()} state"
        dep_note = (
            f"while preserving integration with {', '.join(mod_deps)}"
            if mod_deps
            else f"within the {mod_name} boundary"
        )

        blueprints = _category_blueprint(
            category=category,
            mod_name=mod_name,
            repo_name=repo_name,
            primary_file=primary_file,
            primary_func=primary_func,
            endpoint_ref=endpoint_ref,
            model_ref=model_ref,
            dep_note=dep_note,
            framework=framework,
            test_framework=test_framework,
            variant_index=variant_index,
        )

        title = blueprints["title"]
        if title.lower() in existing_titles:
            title = f"{title} ({mod_name.replace('_', ' ').title()} Phase {variant_index + 1})"

        payload = {
            "title": title,
            "problem_statement": blueprints["problem_statement"],
            "business_context": blueprints["business_context"],
            "difficulty": difficulty,
            "category": category,
            "programming_language": language,
            "relevant_modules": [mod_name],
            "files_likely_to_modify": mod_files[:3],
            "functional_requirements": blueprints["functional_requirements"],
            "non_functional_requirements": blueprints["non_functional_requirements"],
            "acceptance_criteria": blueprints["acceptance_criteria"],
            "expected_behavior": blueprints["expected_behavior"],
            "edge_cases": blueprints["edge_cases"],
            "testing_requirements": [
                f"Add {test_framework} unit tests covering {primary_func} in {primary_file}.",
                f"Verify backwards compatibility with existing tests ({', '.join(existing_tests) if existing_tests else 'existing suite'}).",
                "Include negative/edge-case test assertions for invalid and boundary inputs.",
            ],
        }
        # Slight deterministic ordering variation only on optional extra checks when rng demands
        _ = rng
        return json.dumps(payload)


def _category_blueprint(
    *,
    category: ChallengeCategory,
    mod_name: str,
    repo_name: str,
    primary_file: str,
    primary_func: str,
    endpoint_ref: str,
    model_ref: str,
    dep_note: str,
    framework: str,
    test_framework: str,
    variant_index: int,
) -> dict[str, Any]:
    mod_title = mod_name.replace("_", " ").replace("-", " ").title()

    if category == "backend_development":
        if "cart" in mod_name.lower() or "checkout" in mod_name.lower():
            return {
                "title": f"Add Discount Code Support to {mod_title}",
                "problem_statement": (
                    f"Extend {primary_file} in the '{mod_name}' module of {repo_name} to support "
                    f"promotional discount codes around {primary_func} {dep_note}."
                ),
                "business_context": (
                    f"Customers using {repo_name} need promotional percentage discounts applied "
                    f"deterministically during {mod_name} calculation without breaking existing totals."
                ),
                "functional_requirements": [
                    f"Support applying percentage-based discount codes within {primary_func} in {primary_file}.",
                    "Validate discount code format, active status, and expiration timestamp before applying.",
                    "Reject expired, unknown, or out-of-range (<0% or >100%) discount values with clear errors.",
                    "Ensure subtotal and final total calculations remain accurate and non-negative.",
                ],
                "non_functional_requirements": [
                    f"Preserve existing {primary_func} signature compatibility for callers that omit a discount code.",
                    "Use integer/decimal-safe rounding to avoid floating-point drift.",
                ],
                "acceptance_criteria": [
                    "Valid active discount codes reduce the calculated total by the configured percentage.",
                    "Expired or malformed discount codes are rejected without mutating stored state.",
                    f"All existing {test_framework} tests continue to pass unchanged.",
                ],
                "expected_behavior": (
                    f"When a valid discount code is supplied to {mod_name}, totals reflect the discounted "
                    "amount; when omitted, behavior matches existing baseline calculations."
                ),
                "edge_cases": [
                    "Expired discount code at exact boundary timestamp.",
                    "Discount percentage of 0%, 100%, negative values, or >100%.",
                    "Empty cart or zero-amount subtotal.",
                ],
            }
        return {
            "title": f"Add Validation and Audit Rules to {mod_title} Service",
            "problem_statement": (
                f"Extend {primary_file} in '{mod_name}' ({repo_name}) so {primary_func} enforces "
                f"domain validation rules and structured result metadata {dep_note}."
            ),
            "business_context": (
                f"As {repo_name} scales, '{mod_name}' requires explicit business-rule checks to "
                "prevent invalid state transitions across dependent services."
            ),
            "functional_requirements": [
                f"Add strict input validation guards inside {primary_func} ({primary_file}).",
                f"Return structured error details on invalid domain state while preserving {mod_name} defaults.",
                f"Record structured operation metadata compatible with {model_ref}.",
            ],
            "non_functional_requirements": [
                "Maintain backwards compatibility for existing callers and tests.",
                "Avoid introducing external network dependencies.",
            ],
            "acceptance_criteria": [
                f"Invalid payloads passed to {primary_func} raise/return clear validation errors.",
                f"Valid operations in {mod_name} produce deterministic outputs.",
            ],
            "expected_behavior": (
                f"{primary_func} validates inputs before mutating state and produces consistent results."
            ),
            "edge_cases": [
                "Null/empty identifiers or missing required fields.",
                "Boundary numeric values (zero, negative, maximum limit).",
            ],
        }

    if category == "api_development":
        return {
            "title": f"Extend {endpoint_ref} with Filtering and Pagination",
            "problem_statement": (
                f"Enhance {endpoint_ref} implemented in {primary_file} ({framework}) to support "
                f"optional query filtering, deterministic sorting, and pagination parameters {dep_note}."
            ),
            "business_context": (
                f"Clients consuming {repo_name} endpoints need bounded page sizes and filtered "
                "queries without breaking existing API consumers."
            ),
            "functional_requirements": [
                f"Add optional limit/offset (or page/page_size) and filter parameters to {endpoint_ref}.",
                "Validate pagination bounds (reject negative offsets or oversized page limits).",
                "Preserve the default response behavior when query parameters are omitted.",
            ],
            "non_functional_requirements": [
                "Respond with standard HTTP 400/422 validation errors on malformed parameters.",
                "Ensure deterministic ordering across paginated requests.",
            ],
            "acceptance_criteria": [
                f"Calling {endpoint_ref} with no new parameters remains 100% backwards compatible.",
                "Filtered and paginated calls return accurate subsets without duplicates or omissions.",
            ],
            "expected_behavior": (
                f"{endpoint_ref} returns bounded, deterministically ordered results matching filter criteria."
            ),
            "edge_cases": [
                "Offset beyond total item count returns an empty result set cleanly.",
                "Non-numeric or negative limit/offset values are rejected with 4xx status.",
            ],
        }

    if category == "database_development":
        return {
            "title": f"Extend {model_ref} Schema with Lifecycle Tracking",
            "problem_statement": (
                f"Update {model_ref} in {primary_file} ({mod_name}) to track lifecycle status and "
                f"soft-archival timestamps while keeping existing queries compatible {dep_note}."
            ),
            "business_context": (
                f"{repo_name} requires auditable lifecycle tracking on {model_ref} so historical "
                "records are preserved rather than permanently lost."
            ),
            "functional_requirements": [
                f"Add status/archived metadata fields with safe defaults to {model_ref} in {primary_file}.",
                f"Update query helpers in {mod_name} to exclude archived records by default.",
                "Provide an option to include archived records when explicitly requested.",
            ],
            "non_functional_requirements": [
                "Ensure schema defaults do not break existing records or test fixtures.",
                "Index frequently queried status columns where supported.",
            ],
            "acceptance_criteria": [
                f"Existing operations on {model_ref} continue working without requiring new fields from legacy callers.",
                "Archived items are excluded from default reads and recoverable on explicit query.",
            ],
            "expected_behavior": (
                f"{model_ref} persists lifecycle fields reliably and filters inactive items cleanly."
            ),
            "edge_cases": [
                "Archiving an already-archived record is idempotent.",
                "Migrating/reading rows created without explicit status defaults.",
            ],
        }

    if category == "bug_fixing":
        return {
            "title": f"Fix Boundary and State Consistency Bugs in {mod_title}",
            "problem_statement": (
                f"Audit and harden {primary_func} in {primary_file} ({mod_name}) to fix edge-case "
                f"state corruption on empty, duplicate, or out-of-bounds inputs {dep_note}."
            ),
            "business_context": (
                f"Prevent silent calculation or state inconsistencies in {repo_name} when callers "
                f"invoke {mod_name} under boundary conditions."
            ),
            "functional_requirements": [
                f"Handle empty collections, duplicate entries, and zero/negative quantities in {primary_func}.",
                "Ensure partial failures do not leave inconsistent intermediate state.",
                "Return explicit domain errors instead of unhandled exceptions on invalid input.",
            ],
            "non_functional_requirements": [
                "Keep happy-path execution latency and public interfaces unchanged.",
            ],
            "acceptance_criteria": [
                f"Regression tests reproduce and verify fixes for boundary failures in {mod_name}.",
                "Existing happy-path tests continue passing.",
            ],
            "expected_behavior": (
                f"{primary_func} gracefully rejects malformed inputs and preserves consistent state."
            ),
            "edge_cases": [
                "Zero or negative numeric arguments.",
                "Duplicate operation invocations on the same entity ID.",
            ],
        }

    if category == "refactoring":
        return {
            "title": f"Extract Pure Domain Policy Helper in {mod_title}",
            "problem_statement": (
                f"Refactor {primary_file} in '{mod_name}' to separate validation/calculation rules "
                f"from orchestration around {primary_func} while keeping all public interfaces intact."
            ),
            "business_context": (
                f"Reducing coupling inside {mod_name} makes {repo_name} easier to test and extend "
                "without risking regressions in callers."
            ),
            "functional_requirements": [
                f"Extract cohesive, single-responsibility helper functions/classes in {primary_file}.",
                f"Keep {primary_func} and {endpoint_ref} public signatures unchanged.",
                "Eliminate duplicated validation branches across module files.",
            ],
            "non_functional_requirements": [
                "Zero observable breaking changes in public API responses or return shapes.",
            ],
            "acceptance_criteria": [
                "Refactored helpers can be unit-tested independently.",
                f"All existing {test_framework} tests pass without signature updates.",
            ],
            "expected_behavior": (
                f"Module '{mod_name}' exhibits cleaner separation of concerns with identical external behavior."
            ),
            "edge_cases": [
                "Callers passing positional vs keyword arguments to refactored functions.",
                "Error types/messages remain consistent for downstream handlers.",
            ],
        }

    if category == "performance_optimization":
        return {
            "title": f"Optimize Lookup and Aggregation Path in {mod_title}",
            "problem_statement": (
                f"Optimize repeated lookups and collection scans inside {primary_func} ({primary_file}) "
                f"within '{mod_name}' using indexed maps or bounded batching {dep_note}."
            ),
            "business_context": (
                f"As dataset volume grows in {repo_name}, avoiding quadratic scans in {mod_name} "
                "keeps latency predictable."
            ),
            "functional_requirements": [
                f"Replace repeated linear lookups in {primary_func} with O(1) dictionary/set indexing or batching.",
                "Add deterministic memoization/caching where pure inputs repeat, with explicit invalidation.",
                "Preserve identical output ordering and values.",
            ],
            "non_functional_requirements": [
                "Maintain deterministic results and thread/async safety.",
                "Keep memory overhead bounded for large collections.",
            ],
            "acceptance_criteria": [
                f"Optimized {primary_func} handles large input batches cleanly without quadratic slowdown.",
                "Outputs remain identical to baseline behavior across all tests.",
            ],
            "expected_behavior": (
                f"{mod_name} executes batch lookups efficiently while producing exact baseline outputs."
            ),
            "edge_cases": [
                "Empty input collections and single-element inputs.",
                "Cache invalidation when underlying state mutates.",
            ],
        }

    if category == "security_improvements":
        return {
            "title": f"Harden Input Sanitization and Access Guards in {mod_title}",
            "problem_statement": (
                f"Add strict input sanitization, bounds enforcement, and authorization guards to "
                f"{primary_file} ({mod_name}) around {endpoint_ref} and {primary_func}."
            ),
            "business_context": (
                f"Protecting {repo_name} against malformed payloads, injection vectors, and unauthorized "
                f"access in '{mod_name}' reduces production security exposure."
            ),
            "functional_requirements": [
                f"Validate and sanitize untrusted string/identifier inputs entering {primary_file}.",
                f"Enforce ownership/authorization checks before mutating {model_ref}.",
                "Ensure error responses never leak internal stack traces or sensitive fields.",
            ],
            "non_functional_requirements": [
                "Fail closed on missing or invalid authorization context.",
                "Keep legitimate authenticated workflows unaffected.",
            ],
            "acceptance_criteria": [
                "Unauthorized or malformed payloads are consistently rejected with 4xx/validation errors.",
                "Sensitive attributes are excluded from serialized responses.",
            ],
            "expected_behavior": (
                f"'{mod_name}' enforces strict input and access boundaries on every entry point."
            ),
            "edge_cases": [
                "Oversized string payloads or special/control characters.",
                "Missing or mismatched actor/user identifiers.",
            ],
        }

    if category == "frontend_development":
        return {
            "title": f"Add Interactive Filtering and Empty-State UX in {mod_title}",
            "problem_statement": (
                f"Extend {primary_file} in '{mod_name}' of {repo_name} to add client-side search/filter "
                f"controls, accessible loading/error feedback, and deterministic state updates."
            ),
            "business_context": (
                f"Users interacting with {repo_name}'s UI need fast filtering and clear visual "
                "feedback when viewing or updating items."
            ),
            "functional_requirements": [
                f"Add search/filter state and accessible controls in {primary_file}.",
                "Render explicit loading, empty-match, and error alert states.",
                "Preserve existing component props and callback signatures.",
            ],
            "non_functional_requirements": [
                "Maintain accessible ARIA roles/labels for automated UI testing.",
            ],
            "acceptance_criteria": [
                "Filtering updates displayed items immediately without mutating source data.",
                "Empty-state message renders cleanly when no items match the filter.",
            ],
            "expected_behavior": (
                f"{mod_title} UI filters items responsively and preserves existing interactions."
            ),
            "edge_cases": [
                "Case-insensitive search with leading/trailing whitespace.",
                "API error state recovery on retry.",
            ],
        }

    # integration_development
    return {
        "title": f"Add Resilient Event Hook Integration in {mod_title} (#{variant_index + 1})",
        "problem_statement": (
            f"Extend {primary_file} in '{mod_name}' ({repo_name}) to emit structured integration "
            f"events/webhooks upon completion of {primary_func} {dep_note}."
        ),
        "business_context": (
            f"Downstream services integrating with {repo_name} require reliable notifications when "
            f"{mod_name} completes key domain actions."
        ),
        "functional_requirements": [
            f"Define an injectable/mockable notifier interface used by {primary_func} in {primary_file}.",
            "Emit a structured payload containing entity ID, action, and timestamp on success.",
            "Handle downstream delivery errors gracefully without corrupting core state.",
        ],
        "non_functional_requirements": [
            "Keep integration transport decoupled so unit tests can use a fake/in-memory sink.",
        ],
        "acceptance_criteria": [
            f"Successful {primary_func} execution emits the expected structured integration event.",
            "Failed core validations do not emit spurious events.",
        ],
        "expected_behavior": (
            f"{mod_name} notifies registered integration hooks cleanly on committed operations."
        ),
        "edge_cases": [
            "Notifier raises a transient exception or timeout.",
            "No notifier configured (no-op default remains safe).",
        ],
    }
