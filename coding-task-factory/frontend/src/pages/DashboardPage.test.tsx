import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DashboardPage } from "./DashboardPage";

function mockJsonResponse(body: unknown, ok = true, status = 200): Response {
  return {
    ok,
    status,
    json: async () => body,
  } as Response;
}

describe("DashboardPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("imports repository, inspects architecture, and generates/approves a challenge", async () => {
    const importedRepo = {
      id: "repo-1",
      name: "shopping-app",
      source_type: "github_url",
      source_location: "https://github.com/example/shopping-app.git",
      status: "ready",
      primary_language: "Python",
      framework: "FastAPI",
      test_framework: "pytest",
      modules: ["products", "cart"],
      created_at: "2026-12-05T06:00:00Z",
      updated_at: "2026-12-05T06:00:00Z",
    };

    const importedAnalysis = {
      repository_name: "shopping-app",
      language: "Python",
      framework: "FastAPI",
      test_framework: "pytest",
      modules: ["products", "cart"],
      languages: [{ language: "Python", file_count: 8, bytes: 1200 }],
      frameworks: ["FastAPI"],
      package_managers: ["pip"],
      dependency_files: ["requirements.txt"],
      test_frameworks: ["pytest"],
      source_directories: ["app"],
      test_directories: ["tests"],
      folder_structure: [{ name: "app", path: "app", kind: "directory", children: [] }],
      readme_file: "README.md",
      readme_summary: "# Shopping App",
      git_metadata: {
        is_git_repo: true,
        branch: "main",
        commit_sha: "abcdef123456",
        short_sha: "abcdef1",
        commit_timestamp: "2026-12-05T06:00:00Z",
        commit_message: "Initial commit",
        remote_url: "https://github.com/example/shopping-app.git",
      },
      file_count: 10,
      ignored_secret_files_count: 0,
    };

    const codebaseReport = {
      repository_id: "repo-1",
      repository_name: "shopping-app",
      primary_language: "Python",
      analyzed_at: "2026-12-05T06:05:00Z",
      indexed_files_count: 8,
      modules: [
        {
          name: "cart",
          files: ["app/cart/service.py"],
          functions: ["add_item"],
          classes: [],
          dependencies: ["products"],
          dependents: [],
          external_dependencies: ["fastapi"],
          endpoints_count: 1,
          models_count: 0,
          test_files: ["tests/test_cart.py"],
        },
      ],
      dependency_map: [],
      external_dependencies: ["fastapi"],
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
          suggestion: "Add promotional discount code and subtotal recalculation support",
          rationale: "Cart module manages line-item state.",
          complexity: "medium",
          target_files: ["app/cart/service.py"],
          required_tests: ["Discount unit tests"],
        },
      ],
      files_likely_to_modify: [],
      compatible_interfaces: [],
      risky_modifications: [],
    };

    const generatedChallenge = {
      id: "ch-1",
      repository_id: "repo-1",
      title: "Add Discount Code Support to Cart",
      problem_statement: "Extend app/cart/service.py to support promotional discount codes.",
      business_context: "Customers need percentage discount codes during checkout.",
      difficulty: "medium",
      category: "backend_development",
      programming_language: "Python",
      relevant_modules: ["cart"],
      files_likely_to_modify: ["app/cart/service.py"],
      functional_requirements: ["Support percentage discounts", "Reject expired codes"],
      non_functional_requirements: ["Preserve existing API compatibility"],
      acceptance_criteria: ["Valid discount reduces total", "Invalid code rejected"],
      expected_behavior: "Cart totals reflect discount codes when valid.",
      edge_cases: ["Expired code", "Negative percentage"],
      testing_requirements: ["Add pytest unit tests", "Preserve regression tests"],
      status: "pending_review",
      review_notes: null,
      reviewed_at: null,
      ai_provider: "local-grounded",
      ai_model: "codebase-context-v1",
      system_prompt: "sys",
      prompt_text: "prompt",
      generation_params: { seed: 42 },
      content_fingerprint: "abc",
      created_at: "2026-12-05T06:10:00Z",
      updated_at: "2026-12-05T06:10:00Z",
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/health")) {
        return mockJsonResponse({
          status: "ok",
          app_name: "Coding Task Factory",
          version: "0.1.0",
          environment: "development",
          timestamp: "2026-12-05T06:00:00Z",
          database: { connected: true, dialect: "sqlite" },
          ai_provider: { provider: "unconfigured", configured: false },
        });
      }
      if (url.endsWith("/api/repositories") && (!init?.method || init.method === "GET")) {
        return mockJsonResponse([]);
      }
      if (url.endsWith("/api/repositories/import") && init?.method === "POST") {
        return mockJsonResponse({ repository: importedRepo, analysis: importedAnalysis }, true, 201);
      }
      if (url.endsWith("/api/repositories/repo-1/analysis")) {
        return mockJsonResponse(importedAnalysis);
      }
      if (url.endsWith("/api/repositories/repo-1/codebase-analysis")) {
        return mockJsonResponse(codebaseReport);
      }
      if (url.includes("/api/challenges?repository_id=repo-1")) {
        return mockJsonResponse([]);
      }
      if (url.endsWith("/api/challenges/generate") && init?.method === "POST") {
        return mockJsonResponse(
          {
            repository_id: "repo-1",
            requested_count: 3,
            generated_count: 1,
            skipped_duplicates: 0,
            challenges: [generatedChallenge],
          },
          true,
          201
        );
      }
      if (url.endsWith("/api/challenges/ch-1/review") && init?.method === "POST") {
        return mockJsonResponse({ ...generatedChallenge, status: "approved" });
      }
      if (url.endsWith("/api/challenges/ch-1/reference-solution") && (!init?.method || init.method === "GET")) {
        return mockJsonResponse({ detail: "Not found" }, false, 404);
      }
      if (url.endsWith("/api/challenges/ch-1/test-suite") && (!init?.method || init.method === "GET")) {
        return mockJsonResponse({ detail: "Not found" }, false, 404);
      }
      if (url.endsWith("/api/challenges/ch-1/validation-reports")) {
        return mockJsonResponse([]);
      }
      if (url.endsWith("/api/challenges/ch-1/validate") && init?.method === "POST") {
        return mockJsonResponse(
          {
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
            resource_limits: {
              cpu_limit: "1.0",
              memory_limit: "512m",
              pids_limit: 128,
              timeout_seconds: 60,
              network_disabled: true,
              read_only_root: true,
              non_root_user: "10001:10001",
              hidden_tests_isolated: true,
            },
            execution_logs: [],
            error_message: null,
            created_at: "2026-12-05T06:25:00Z",
          },
          true,
          201
        );
      }
      if (url.endsWith("/api/challenges/ch-1/test-suite") && init?.method === "POST") {
        return mockJsonResponse(
          {
            id: "suite-1",
            challenge_id: "ch-1",
            repository_id: "repo-1",
            status: "validated",
            test_framework: "pytest",
            hidden_tests_isolated: true,
            public_tests_dir: "/tmp/public_tests",
            hidden_tests_dir: null,
            regression_tests_dir: "/tmp/regression_tests",
            public_test_files: [],
            hidden_test_files: [],
            regression_test_files: [],
            requirement_mappings: [
              {
                requirement_index: 0,
                requirement: "Support percentage discounts",
                test_category: "public",
                test_file: "test_public.py",
                test_names: ["test_public_discount_normal_execution"],
              },
            ],
            scenarios_covered: ["normal_execution", "property_based"],
            coverage_report: {
              measured: true,
              total_statements: 20,
              covered_statements: 19,
              coverage_percent: 95.0,
              detail: "Measured via pytest-cov",
            },
            reference_execution: {
              public: { category: "public", status: "passed", exit_code: 0, passed_count: 4, failed_count: 0, duration_ms: 30, detail: "" },
              hidden: { category: "hidden", status: "passed", exit_code: 0, passed_count: 7, failed_count: 0, duration_ms: 80, detail: "" },
              regression: { category: "regression", status: "passed", exit_code: 0, passed_count: 2, failed_count: 0, duration_ms: 20, detail: "" },
            },
            mutation_verification: {
              starter_feature_tests_failed: true,
              starter_regression_tests_passed: true,
              buggy_mutant_detected: true,
              mutant_exit_code: 1,
            },
            error_message: null,
            created_at: "2026-12-05T06:20:00Z",
            updated_at: "2026-12-05T06:20:00Z",
          },
          true,
          201
        );
      }
      if (url.endsWith("/api/challenges/ch-1/reference-solution") && init?.method === "POST") {
        return mockJsonResponse(
          {
            id: "ref-1",
            challenge_id: "ch-1",
            repository_id: "repo-1",
            status: "validated",
            workspace_path: "/tmp/ref",
            base_commit_sha: "abcdef1",
            changed_files: ["app/cart/service.py"],
            added_functions: ["app/cart/service.py:apply_discount_to_total"],
            modified_functions: [],
            unintended_changes: [],
            patch_summary: "Implemented discount code support.",
            git_patch: "diff --git a/app/cart/service.py b/app/cart/service.py",
            execution_results: {
              isolation_mode: "isolated_workspace",
              syntax_check: { name: "syntax_check", status: "passed", command: "", exit_code: 0, duration_ms: 10, stdout: "", stderr: "", detail: "" },
              lint_check: { name: "lint_check", status: "skipped", command: "", exit_code: null, duration_ms: 0, stdout: "", stderr: "", detail: "" },
              baseline_tests: { name: "baseline_tests", status: "passed", command: "", exit_code: 0, duration_ms: 50, stdout: "", stderr: "", detail: "" },
              feature_tests: { name: "feature_tests", status: "passed", command: "", exit_code: 0, duration_ms: 40, stdout: "", stderr: "", detail: "" },
            },
            known_limitations: [],
            error_message: null,
            ai_provider: "local-grounded",
            ai_model: "codebase-context-v1",
            implementation_metadata: {},
            created_at: "2026-12-05T06:15:00Z",
            updated_at: "2026-12-05T06:15:00Z",
          },
          true,
          201
        );
      }
      return mockJsonResponse({ detail: "Not found" }, false, 404);
    });

    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Healthy")).toBeInTheDocument();
    });

    const urlInput = screen.getByPlaceholderText("https://github.com/owner/repository");
    fireEvent.change(urlInput, { target: { value: "https://github.com/example/shopping-app" } });
    fireEvent.click(screen.getByRole("button", { name: /import & analyze repository/i }));

    await waitFor(() => {
      expect(screen.getByText("Language: Python")).toBeInTheDocument();
    });

    // Architecture tab
    fireEvent.click(screen.getByRole("tab", { name: /architecture & extension points/i }));
    await waitFor(() => {
      expect(
        screen.getByText(/Add promotional discount code and subtotal recalculation support/i)
      ).toBeInTheDocument();
    });

    // Challenge Generator & Review tab
    fireEvent.click(screen.getByRole("tab", { name: /challenge generator & review/i }));
    fireEvent.click(screen.getByRole("button", { name: /generate challenges/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Add Discount Code Support to Cart" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /approve challenge/i }));
    await waitFor(() => {
      expect(screen.getAllByText("approved").length).toBeGreaterThanOrEqual(1);
    });

    fireEvent.click(screen.getByRole("button", { name: /generate reference solution/i }));
    await waitFor(() => {
      expect(screen.getByText("validated")).toBeInTheDocument();
    });
    expect(screen.getByText(/Baseline: passed/i)).toBeInTheDocument();
    expect(screen.getByText(/Feature: passed/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /generate & verify test suite/i }));
    await waitFor(() => {
      expect(screen.getByText(/Public: passed \(4 passed\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Coverage: 95%/i)).toBeInTheDocument();
    expect(screen.getByText(/Mutant Caught: Yes/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /run docker validation/i }));
    await waitFor(() => {
      expect(screen.getByText("passed")).toBeInTheDocument();
    });
    expect(screen.getByText(/Pass Rate: 100% \(13\/13\)/i)).toBeInTheDocument();
  });

  it("shows offline alert when API request fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Network down"));

    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getAllByRole("alert")[0]).toHaveTextContent(/network down/i);
    });
    expect(screen.getByText("Offline")).toBeInTheDocument();
  });
});
