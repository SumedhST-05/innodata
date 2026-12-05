# User Guide & Demonstration Workflow

## End-to-End Walkthrough

1. **Start the Platform**
   - Run `.\run.bat` (or `.\run.bat -Mode dev`) from `coding-task-factory/` and open `http://127.0.0.1:5173`.
2. **Import Repositories (`Repository Management`)**
   - Submit a public GitHub URL (`https://github.com/owner/repo`), upload a `.zip` codebase, or enter an authorized local directory path.
3. **Inspect Architecture (`Repository Analysis`)**
   - Review detected languages, frameworks, package managers, Git metadata, AST modules, dependency graph, endpoints, database models, and extension opportunities.
4. **Generate & Triage Challenges (`Challenge Generator` & `Challenge Details`)**
   - Select a repository, choose challenge count, difficulty, category, and deterministic seed, then click **Generate Challenges**.
   - Open a challenge in **Challenge Details**, inspect its functional/non-functional requirements, acceptance criteria, and edge cases, then **Approve** or **Reject**.
5. **Generate & Validate Reference Solution (`Reference Solutions`)**
   - Select an approved challenge and click **Generate Reference Solution** to produce an isolated Git patch (`patch.diff`) and verify syntax, baseline tests, and feature tests.
6. **Generate Public, Hidden & Regression Tests (`Test Management`)**
   - Click **Generate & Verify Test Suite** to build separated test suites (with Hypothesis property-based tests), measure real statement coverage via `pytest-cov`, and verify AST mutant detection.
7. **Run Isolated Validation (`Validation Results`)**
   - Click **Run Docker Validation** to execute the 10-step container pipeline (requires Docker Engine + `coding-task-factory-sandbox:latest`).
8. **Run Multi-Repository Benchmarks (`Benchmark Reports`)**
   - Configure **Challenges per Repo** (e.g. `10`) and **Seed**, then click **Run Benchmark Experiment** to measure diversity, semantic reproducibility, and fault-injection effectiveness across all imported repositories.
9. **Export Reusable Challenge Package**
   - In **Challenge Details**, click **Export Candidate Package (.zip)** to download a self-contained bundle (`TASK.md`, `challenge.json`, `starter/`, `public_tests/`, `regression_tests/`) with hidden tests excluded.
