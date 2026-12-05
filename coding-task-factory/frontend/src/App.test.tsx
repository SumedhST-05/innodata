import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

function mockJsonResponse(body: unknown, ok = true, status = 200): Response {
  return {
    ok,
    status,
    json: async () => body,
  } as Response;
}

describe("Coding Task Factory 10-page Dashboard App", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.location.hash = "";
  });

  it("navigates across all 10 pages and completes an end-to-end API workflow", async () => {
    const repo = {
      id: "repo-1",
      name: "shopping-app",
      source_type: "github_url",
      source_location: "https://github.com/example/shopping-app.git",
      status: "ready",
      primary_language: "Python",
      framework: "FastAPI",
      test_framework: "pytest",
      modules: ["cart"],
      created_at: "2026-12-05T06:00:00Z",
      updated_at: "2026-12-05T06:00:00Z",
    };

    const repoAnalysis = {
      repository_name: "shopping-app",
      language: "Python",
      framework: "FastAPI",
      test_framework: "pytest",
      modules: ["cart"],
      languages: [{ language: "Python", file_count: 5, bytes: 900 }],
      frameworks: ["FastAPI"],
      package_managers: ["pip"],
      dependency_files: ["requirements.txt"],
      test_frameworks: ["pytest"],
      source_directories: ["app"],
      test_directories: ["tests"],
      folder_structure: [],
      readme_file: "README.md",
      readme_summary: "# Shopping App",
      git_metadata: { is_git_repo: true, branch: "main", commit_sha: "abc123", short_sha: "abc123", commit_timestamp: null, commit_message: null, remote_url: null },
      file_count: 5,
      ignored_secret_files_count: 0,
    };

    const codebaseReport = {
      repository_id: "repo-1",
      repository_name: "shopping-app",
      primary_language: "Python",
      analyzed_at: "2026-12-05T06:05:00Z",
      indexed_files_count: 5,
      modules: [
        {
          name: "cart",
          files: ["app/cart/service.py"],
          functions: ["calculate_cart_total"],
          classes: [],
          dependencies: [],
          dependents: [],
          external_dependencies: [],
          endpoints_count: 0,
          models_count: 0,
          test_files: ["tests/test_cart.py"],
        },
      ],
      dependency_map: [],
      external_dependencies: [],
      api_endpoints: [],
      database_models: [],
      existing_tests: [],
      test_coverage: {
        total_test_files: 1,
        total_test_cases: 1,
        covered_modules: ["cart"],
        uncovered_modules: [],
        module_coverage_ratio: 1.0,
      },
      extension_opportunities: [
        {
          module: "cart",
          suggestion: "Add Discount Code Support",
          rationale: "Cart calculates totals.",
          complexity: "medium",
          target_files: ["app/cart/service.py"],
          required_tests: ["Discount tests"],
        },
      ],
      files_likely_to_modify: [],
      compatible_interfaces: [],
      risky_modifications: [],
    };

    const challenge = {
      id: "ch-1",
      repository_id: "repo-1",
      title: "Add Discount Code Support to Cart",
      problem_statement: "Support discount codes in app/cart/service.py.",
      business_context: "Enable promotional discounts.",
      difficulty: "medium",
      category: "backend_development",
      programming_language: "Python",
      relevant_modules: ["cart"],
      files_likely_to_modify: ["app/cart/service.py"],
      functional_requirements: ["Apply percentage discount", "Reject expired codes"],
      non_functional_requirements: ["Backwards compatible"],
      acceptance_criteria: ["Valid discount reduces total"],
      expected_behavior: "Valid codes discount totals cleanly.",
      edge_cases: ["Expired code", "Negative percentage"],
      testing_requirements: ["Add pytest unit tests"],
      status: "pending_review",
      review_notes: null,
      reviewed_at: null,
      ai_provider: "local-grounded",
      ai_model: "codebase-context-v1",
      system_prompt: "sys",
      prompt_text: "prompt",
      generation_params: { seed: 42, generation_duration_ms: 15 },
      content_fingerprint: "fp1",
      created_at: "2026-12-05T06:10:00Z",
      updated_at: "2026-12-05T06:10:00Z",
    };

    const refSolution = {
      id: "ref-1",
      challenge_id: "ch-1",
      repository_id: "repo-1",
      status: "validated",
      workspace_path: "/tmp/ref",
      base_commit_sha: "abc123",
      changed_files: ["app/cart/service.py"],
      added_functions: ["app/cart/service.py:apply_discount_to_total"],
      modified_functions: [],
      unintended_changes: [],
      patch_summary: "Added discount code support.",
      git_patch: "diff --git a/app/cart/service.py b/app/cart/service.py",
      execution_results: {
        isolation_mode: "isolated_workspace",
        syntax_check: { name: "syntax_check", status: "passed", command: "", exit_code: 0, duration_ms: 10, stdout: "", stderr: "", detail: "" },
        lint_check: { name: "lint_check", status: "skipped", command: "", exit_code: null, duration_ms: 0, stdout: "", stderr: "", detail: "" },
        baseline_tests: { name: "baseline_tests", status: "passed", command: "", exit_code: 0, duration_ms: 20, stdout: "", stderr: "", detail: "" },
        feature_tests: { name: "feature_tests", status: "passed", command: "", exit_code: 0, duration_ms: 20, stdout: "", stderr: "", detail: "" },
      },
      known_limitations: [],
      error_message: null,
      ai_provider: "local-grounded",
      ai_model: "codebase-context-v1",
      implementation_metadata: {},
      created_at: "2026-12-05T06:15:00Z",
      updated_at: "2026-12-05T06:15:00Z",
    };

    const testSuite = {
      id: "suite-1",
      challenge_id: "ch-1",
      repository_id: "repo-1",
      status: "validated",
      test_framework: "pytest",
      hidden_tests_isolated: true,
      public_tests_dir: "/tmp/pub",
      hidden_tests_dir: null,
      regression_tests_dir: "/tmp/reg",
      public_test_files: [{ category: "public", path: "test_public.py", framework: "pytest", test_names: ["test_ok"], content: "def test_ok(): assert True" }],
      hidden_test_files: [],
      regression_test_files: [],
      requirement_mappings: [{ requirement_index: 0, requirement: "Apply percentage discount", test_category: "public", test_file: "test_public.py", test_names: ["test_ok"] }],
      scenarios_covered: ["normal_execution"],
      coverage_report: { measured: true, total_statements: 20, covered_statements: 19, coverage_percent: 95, detail: "" },
      reference_execution: {
        public: { category: "public", status: "passed", exit_code: 0, passed_count: 4, failed_count: 0, duration_ms: 10, detail: "" },
        hidden: { category: "hidden", status: "passed", exit_code: 0, passed_count: 7, failed_count: 0, duration_ms: 10, detail: "" },
        regression: { category: "regression", status: "passed", exit_code: 0, passed_count: 2, failed_count: 0, duration_ms: 10, detail: "" },
      },
      mutation_verification: { starter_feature_tests_failed: true, starter_regression_tests_passed: true, buggy_mutant_detected: true, mutant_exit_code: 1 },
      error_message: null,
      created_at: "2026-12-05T06:18:00Z",
      updated_at: "2026-12-05T06:18:00Z",
    };

    const validationReport = {
      id: "val-1",
      challenge_id: "ch-1",
      repository_id: "repo-1",
      target_type: "reference",
      original_repo_valid: true,
      reference_impl_valid: true,
      syntax_valid: true,
      baseline_tests_passed: true,
      public_tests_passed: true,
      hidden_tests_passed: true,
      regression_tests_passed: true,
      overall_status: "passed",
      total_tests: 13,
      passed_tests: 13,
      failed_tests: 0,
      pass_rate: 100.0,
      resource_limits: { cpu_limit: "1.0", memory_limit: "512m", pids_limit: 128, timeout_seconds: 60, network_disabled: true, read_only_root: true, non_root_user: "10001:10001", hidden_tests_isolated: true },
      execution_logs: [{ stage: "public_tests", status: "passed", isolated_container: true, container_name: "ctf-1", command: "pytest", exit_code: 0, passed_count: 4, failed_count: 0, duration_ms: 20, timed_out: false, stdout: "4 passed", stderr: "", detail: "" }],
      error_message: null,
      created_at: "2026-12-05T06:20:00Z",
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/health")) {
        return mockJsonResponse({ status: "ok", app_name: "Coding Task Factory", version: "0.1.0", environment: "development", timestamp: "2026-12-05T06:00:00Z", database: { connected: true, dialect: "sqlite" }, ai_provider: { provider: "unconfigured", configured: false } });
      }
      if (url.endsWith("/api/dashboard/metrics")) {
        return mockJsonResponse({ total_repositories: 1, challenges_generated: 1, challenges_approved: 1, challenges_rejected: 0, challenges_pending_review: 0, reference_solutions_validated: 1, test_suites_validated: 1, validation_runs_total: 1, challenges_validated: 1, failed_challenges: 0, validation_success_rate: 100.0, average_generation_time_ms: 15.0 });
      }
      if (url.endsWith("/api/repositories") && (!init?.method || init.method === "GET")) {
        return mockJsonResponse([]);
      }
      if (url.endsWith("/api/repositories/import")) {
        return mockJsonResponse({ repository: repo, analysis: repoAnalysis }, true, 201);
      }
      if (url.endsWith("/api/repositories/repo-1/analysis")) {
        return mockJsonResponse(repoAnalysis);
      }
      if (url.endsWith("/api/repositories/repo-1/codebase-analysis")) {
        return mockJsonResponse(codebaseReport);
      }
      if (url.endsWith("/api/challenges") && (!init?.method || init.method === "GET")) {
        return mockJsonResponse([]);
      }
      if (url.endsWith("/api/challenges/generate")) {
        return mockJsonResponse({ repository_id: "repo-1", requested_count: 3, generated_count: 1, skipped_duplicates: 0, challenges: [challenge] }, true, 201);
      }
      if (url.endsWith("/api/challenges/ch-1/review")) {
        return mockJsonResponse({ ...challenge, status: "approved" });
      }
      if (url.endsWith("/api/reference-solutions")) {
        return mockJsonResponse([refSolution]);
      }
      if (url.endsWith("/api/test-suites")) {
        return mockJsonResponse([testSuite]);
      }
      if (url.endsWith("/api/validation-reports")) {
        return mockJsonResponse([validationReport]);
      }
      if (url.endsWith("/api/analytics/benchmarks")) {
        return mockJsonResponse({ total_challenges: 1, unique_fingerprints_count: 1, uniqueness_rate: 100, seeded_challenges_count: 1, reproducibility_rate: 100, difficulty_distribution: [{ label: "medium", count: 1 }], category_distribution: [{ label: "backend_development", count: 1 }], language_distribution: [{ label: "Python", count: 1 }], unique_modules_covered: 1, reference_validation_rate: 100, test_suite_validation_rate: 100, validation_pass_rate: 100, average_coverage_percent: 95, mutant_detection_rate: 100, starter_failure_rate: 100, starter_regression_pass_rate: 100 });
      }
      if (url.endsWith("/api/benchmarks/experiments")) {
        return mockJsonResponse([]);
      }
      if (url.endsWith("/api/benchmarks/run")) {
        return mockJsonResponse({
          id: "exp-1",
          status: "completed",
          methodology: {},
          dataset_details: [{ repository_id: "repo-1", repository_name: "shopping-app", language: "Python", framework: "FastAPI", source_type: "github_url", commit_sha: "abc123", modules_count: 1 }],
          metrics: { challenge_generation_success_rate: 100, reference_implementation_success_rate: 100, test_pass_rate: 100, diversity_categories_count: 4, diversity_difficulties_count: 3, diversity_languages_count: 1, diversity_modules_count: 1, duplicate_challenge_rate: 0, regression_failure_rate: 0, reproducibility_rate: 100, test_effectiveness_rate: 100 },
          per_repository_results: [{ repository_id: "repo-1", repository_name: "shopping-app", language: "Python", requested_challenges: 10, generated_challenges: 10, skipped_duplicates: 0, generation_success_rate: 100, duplicate_challenge_rate: 0, references_attempted: 3, references_validated: 3, reference_success_rate: 100, test_suites_verified: 3, tests_executed: 30, tests_passed: 30, test_pass_rate: 100, regression_failure_rate: 0, unique_categories: ["backend_development"], unique_difficulties: ["easy", "medium", "hard"], unique_modules: ["cart"] }],
          reproducibility_report: { repeat_runs: 2, seed: 42, temperature: 0.2, provider: "local-grounded", model_version: "codebase-context-v1", comparisons_count: 3, equivalent_count: 3, reproducibility_rate: 100, average_semantic_similarity: 1, average_module_overlap: 1, pairs: [] },
          test_effectiveness_report: { total_faults_injected: 9, faults_detected: 9, fault_detection_rate: 100, cases: [] },
          failed_experiments: [],
          limitations: [],
          duration_ms: 500,
          created_at: "2026-12-05T06:30:00Z",
        }, true, 201);
      }
      if (url.endsWith("/api/settings")) {
        return mockJsonResponse({ app_name: "Coding Task Factory", app_version: "0.1.0", app_env: "development", database_dialect: "sqlite", database_connected: true, ai_provider: "unconfigured", ai_model: "codebase-context-v1", ai_api_key_configured: false, ai_base_url: "https://api.openai.com/v1", allow_local_repo_import: true, max_upload_size_bytes: 52428800, max_extracted_size_bytes: 209715200, max_archive_files: 5000, docker_available: false, docker_sandbox_image: "coding-task-factory-sandbox:latest", sandbox_cpu_limit: "1.0", sandbox_memory_limit: "512m", sandbox_pids_limit: 128, sandbox_timeout_seconds: 60, sandbox_user: "10001:10001" });
      }
      return mockJsonResponse({ detail: "Not found" }, false, 404);
    });

    render(<App />);

    // 1. Dashboard Overview
    await waitFor(() => {
      expect(screen.getByText("100%")).toBeInTheDocument();
    });
    expect(screen.getByText("15 ms")).toBeInTheDocument();

    // 2. Repository Management
    fireEvent.click(screen.getByRole("button", { name: "Repository Management" }));
    const urlInput = screen.getByPlaceholderText("https://github.com/owner/repository");
    fireEvent.change(urlInput, { target: { value: "https://github.com/example/shopping-app" } });
    fireEvent.click(screen.getByRole("button", { name: /import & analyze repository/i }));
    await waitFor(() => {
      expect(screen.getByText("shopping-app")).toBeInTheDocument();
    });

    // 3. Repository Analysis
    fireEvent.click(screen.getByRole("button", { name: "Repository Analysis" }));
    await waitFor(() => {
      expect(screen.getByText("Language: Python")).toBeInTheDocument();
    });

    // 4. Challenge Generator
    fireEvent.click(screen.getByRole("button", { name: "Challenge Generator" }));
    fireEvent.click(screen.getByRole("button", { name: /generate challenges/i }));
    await waitFor(() => {
      expect(screen.getByText("Add Discount Code Support to Cart")).toBeInTheDocument();
    });

    // 5. Challenge Details + Approve
    fireEvent.click(screen.getByRole("button", { name: /open details/i }));
    expect(screen.getByRole("heading", { name: "Add Discount Code Support to Cart" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /approve challenge/i }));
    await waitFor(() => {
      expect(screen.getByText("approved")).toBeInTheDocument();
    });

    // 6. Reference Solutions
    fireEvent.click(screen.getByRole("button", { name: "Reference Solutions" }));
    await waitFor(() => {
      expect(screen.getByText("Added discount code support.")).toBeInTheDocument();
    });

    // 7. Test Management
    fireEvent.click(screen.getByRole("button", { name: "Test Management" }));
    await waitFor(() => {
      expect(screen.getByText(/Mutant Caught: Yes/i)).toBeInTheDocument();
    });

    // 8. Validation Results
    fireEvent.click(screen.getByRole("button", { name: "Validation Results" }));
    await waitFor(() => {
      expect(screen.getByText("public_tests")).toBeInTheDocument();
    });

    // 9. Benchmark Reports + Run Benchmark Experiment
    fireEvent.click(screen.getByRole("button", { name: "Benchmark Reports" }));
    await waitFor(() => {
      expect(screen.getByText(/Mutant Detection Rate/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /run benchmark experiment/i }));
    await waitFor(() => {
      expect(screen.getByText(/Fault Detection: 100%/i)).toBeInTheDocument();
    });

    // 10. Settings
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    await waitFor(() => {
      expect(screen.getByText("coding-task-factory-sandbox:latest")).toBeInTheDocument();
    });
  });
});
