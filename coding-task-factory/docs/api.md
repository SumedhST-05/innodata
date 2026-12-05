# API Reference

Base URL (local dev): `http://127.0.0.1:8000` (interactive OpenAPI docs at `/docs`).

## Health & Configuration

- `GET /api/v1/health` (and `GET /health`): Returns service, database, and AI provider readiness.
- `GET /api/settings`: Returns sanitized runtime settings and Docker/DB status (`ai_api_key` is never exposed).

## Repository Ingestion & Analysis

- `POST /api/repositories/import`
  - JSON body: `{"source_type": "github_url" | "local_path", "source": "...", "name": "..."}`
  - Multipart form: `file=@repo.zip`, optional `name`
- `GET /api/repositories`: Lists imported repositories.
- `GET /api/repositories/{repository_id}`: Returns summary metadata for one repository.
- `GET /api/repositories/{repository_id}/analysis`: Returns static Phase 2 metadata (languages, frameworks, package managers, Git info, folder tree).
- `POST /api/repositories/{repository_id}/codebase-analysis`: Runs AST / tree-sitter codebase analysis and persists report.
- `GET /api/repositories/{repository_id}/codebase-analysis`: Returns stored Phase 3 architectural & extension report.

## Challenge Generation & Review

- `POST /api/challenges/generate`: Body `{"repository_id": "...", "count": 3, "difficulty": "easy|medium|hard", "category": "...", "seed": 42, "temperature": 0.2}`.
- `GET /api/challenges`: Lists challenges (optional query filters: `repository_id`, `status`, `difficulty`, `category`).
- `GET /api/challenges/{challenge_id}`: Returns challenge details and prompt/model traceability.
- `POST /api/challenges/{challenge_id}/review`: Body `{"decision": "approved" | "rejected", "review_notes": "..."}`.
- `GET /api/challenges/{challenge_id}/export`: Downloads reusable challenge `.zip` package (`include_hidden=false` by default omits `hidden_tests/`, `reference_solution/`, and `patch.diff`).

## Reference Solutions, Tests & Validation

- `POST /api/challenges/{challenge_id}/reference-solution`: Generates isolated reference implementation, Git patch, AST function diff, and executes syntax/lint/baseline/feature checks.
- `GET /api/challenges/{challenge_id}/reference-solution`: Returns stored reference report.
- `GET /api/reference-solutions`: Lists all reference solutions.
- `POST /api/challenges/{challenge_id}/test-suite`: Generates separated `public_tests/`, `hidden_tests/` (including Hypothesis tests), and `regression_tests/`, measures `pytest-cov` coverage, and runs AST mutant verification.
- `GET /api/challenges/{challenge_id}/test-suite`: Returns test suite report (`include_hidden=false` strips hidden test contents).
- `GET /api/test-suites`: Lists all generated test suites (hidden contents excluded).
- `POST /api/challenges/{challenge_id}/validate`: Runs 10-step Docker-isolated validation (`target: "reference" | "candidate"`, optional `candidate_files`).
- `GET /api/challenges/{challenge_id}/validation-reports`: Lists validation reports for a challenge.
- `GET /api/validation-reports`: Lists all validation reports.

## Dashboard & Benchmarks

- `GET /api/dashboard/metrics`: Real aggregated counts, validation success rate, and generation latency.
- `GET /api/analytics/benchmarks`: Real diversity, reliability, reproducibility, and test effectiveness analytics.
- `POST /api/benchmarks/run`: Executes multi-repository benchmark, semantic reproducibility, and fault-injection experiment.
- `GET /api/benchmarks/experiments`: Lists persisted benchmark experiments.
- `GET /api/benchmarks/experiments/{experiment_id}`: Returns detailed benchmark experiment report.
