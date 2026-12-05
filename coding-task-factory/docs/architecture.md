# Architecture Overview

Coding Task Factory is structured as a modular, incremental benchmark-factory pipeline separating repository storage, AST analysis, AI challenge synthesis, isolated reference patching, separated test suites, Docker-isolated validation, and multi-repo benchmarking.

```text
Imported Repo (Read-Only)
  ├──► Phase 2: RepositoryIngestionService + RepositoryAnalyzer (static metadata)
  ├──► Phase 3: CodebaseAnalysisEngine (Python AST + tree-sitter JS/TS + module graph)
  └──► Phase 4: ChallengeGenerationService (AIProvider + Grounding Validator + Deduplicator)
          │ [Human Review: Approved]
          ├──► Phase 5: ReferenceSolutionService (isolated Git copy + patch + syntax/test check)
          ├──► Phase 6: AutomatedTestGenerator + TestSuiteService
          │       ├── public_tests/      (candidate-visible)
          │       ├── hidden_tests/      (isolated evaluator-only + Hypothesis)
          │       └── regression_tests/  (baseline compatibility)
          ├──► Phase 7: ChallengeValidationEngine + DockerSandboxRunner
          │       ├── Candidate Container  (--network none, no hidden_tests)
          │       └── Evaluator Container  (separate hidden/regression evaluation)
          ├──► Phase 9: BenchmarkEvaluationEngine (multi-repo diversity, semantic reproducibility, fault injection)
          └──► Phase 10: ChallengePackageExporter (candidate-safe or full evaluator .zip)
```

## Key Architectural Invariants

1. **Non-Mutation of Imported Codebases**: Analysis, reference generation, test execution, and validation always run on isolated copies.
2. **Hidden Test Isolation**: `hidden_tests/` are written to separate directories, never mounted in candidate containers, never returned by default API views (`include_hidden=false`), and omitted from candidate `TASK.md` and `.zip` exports.
3. **Provider Independence**: `AIProvider` abstracts `LocalGroundedAIProvider` and `OpenAICompatibleAIProvider` (plus any custom adapter) behind normalized `AIRequest` / `AIResponse`.
4. **Honest Execution**: Validation and benchmark metrics come strictly from actual tool/test execution; when Docker is absent on the host, `DockerSandboxRunner` refuses host execution of untrusted code and reports `execution_error`.
