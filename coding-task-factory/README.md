# Coding Task Factory

**AI-Powered Coding Challenge Generation and Evaluation Platform**

Coding Task Factory analyzes existing software repositories and automatically generates, implements, tests, validates, and benchmarks realistic software engineering challenges for evaluating AI coding agents.

## Quick Run (Windows)

From `coding-task-factory/`:

```powershell
# Run all automated tests + build check, then start backend & frontend servers
.\run.bat

# Run automated tests and TypeScript/Vite build check only
.\run.bat -Mode test

# Start backend (port 8000) and frontend (port 5173) dev servers only
.\run.bat -Mode dev
```

## Features by Phase

1. **Foundation**: Modular FastAPI + SQLAlchemy (SQLite / PostgreSQL) + React/TypeScript + Docker stack.
2. **Repository Ingestion**: Safe GitHub URL clone, ZIP upload (traversal/symlink/size guards), and local path ingestion with static language/framework/dependency/Git analysis across Python, JS, TS, Java, Go, and Rust.
3. **Codebase Analysis**: Python AST and JS/TS `tree-sitter` parsers, module dependency mapping, endpoint & ORM model discovery, static test coverage, and extension-point detection.
4. **Challenge Generator**: Provider-independent AI architecture (`local-grounded` + `OpenAICompatibleAIProvider`), 3 difficulties, 9 categories, strict grounding validation, duplicate detection, and review workflow.
5. **Reference Solution Generator**: Isolated repository copy, unified Git patch (`git diff HEAD`), AST function diffing, unintended change detection, and syntax/baseline/feature verification.
6. **Automated Test Generation**: Separated `public_tests/`, `hidden_tests/` (with Hypothesis property-based tests), and `regression_tests/`, real `pytest-cov` coverage, and AST mutant verification.
7. **Isolated Docker Validation**: Hardened `DockerSandboxRunner` (`--network none`, CPU/RAM/PID/timeout caps, non-root user, read-only root, separated candidate vs. hidden-evaluator containers).
8. **10-Page React Dashboard**: Real metrics, management, analysis, review, test/validation logs, benchmarks, and settings.
9. **Benchmark & Reproducibility Engine**: Multi-repository experiments measuring all 8 quality metrics, semantic reproducibility, and multi-strategy AST fault injection.
10. **Package Export & Production Deployment**: Candidate-safe / full evaluator `.zip` exporter, production Docker Compose + Nginx + PostgreSQL setup, demonstration dataset, and final QA report.

## Documentation

- [Installation Guide](docs/installation.md)
- [User Guide & Demo Workflow](docs/user_guide.md)
- [Deployment Guide](docs/deployment.md)
- [API Reference](docs/api.md)
- [Architecture Overview](docs/architecture.md)
- [Environment Variables](docs/environment.md)
- [Project Status](PROJECT_STATUS.md)
- [Final QA Report](FINAL_REPORT.md)
