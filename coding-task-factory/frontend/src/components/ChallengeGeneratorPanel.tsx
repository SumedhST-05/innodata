import { FormEvent, useEffect, useState } from "react";
import {
  ChallengeCategory,
  ChallengeDetail,
  ChallengeDifficulty,
  ChallengeReviewStatus,
  fetchReferenceSolution,
  fetchTestSuite,
  fetchValidationReports,
  generateReferenceSolution,
  generateTestSuite,
  ReferenceSolutionReport,
  runChallengeValidation,
  TestSuiteReport,
  ValidationReport,
} from "../services/api";

interface ChallengeGeneratorPanelProps {
  repositoryId: string | null;
  challenges: ChallengeDetail[];
  loading: boolean;
  generating: boolean;
  error: string | null;
  onGenerate: (params: {
    count: number;
    difficulty?: ChallengeDifficulty;
    category?: ChallengeCategory;
    seed?: number;
  }) => Promise<void>;
  onReview: (
    challengeId: string,
    decision: "approved" | "rejected",
    notes?: string
  ) => Promise<void>;
}

const CATEGORIES: Array<{ value: ChallengeCategory; label: string }> = [
  { value: "backend_development", label: "Backend Development" },
  { value: "frontend_development", label: "Frontend Development" },
  { value: "api_development", label: "API Development" },
  { value: "database_development", label: "Database Development" },
  { value: "bug_fixing", label: "Bug Fixing" },
  { value: "refactoring", label: "Refactoring" },
  { value: "performance_optimization", label: "Performance Optimization" },
  { value: "security_improvements", label: "Security Improvements" },
  { value: "integration_development", label: "Integration Development" },
];

export function ChallengeGeneratorPanel({
  repositoryId,
  challenges,
  loading,
  generating,
  error,
  onGenerate,
  onReview,
}: ChallengeGeneratorPanelProps) {
  const [count, setCount] = useState<number>(3);
  const [difficulty, setDifficulty] = useState<string>("auto");
  const [category, setCategory] = useState<string>("diverse");
  const [seed, setSeed] = useState<number>(42);
  const [statusFilter, setStatusFilter] = useState<"all" | ChallengeReviewStatus>("all");
  const [selectedChallengeId, setSelectedChallengeId] = useState<string | null>(null);
  const [reviewNotes, setReviewNotes] = useState<string>("");
  const [showTraceability, setShowTraceability] = useState<boolean>(false);
  const [refSolution, setRefSolution] = useState<ReferenceSolutionReport | null>(null);
  const [loadingRefSolution, setLoadingRefSolution] = useState<boolean>(false);
  const [generatingRefSolution, setGeneratingRefSolution] = useState<boolean>(false);
  const [refError, setRefError] = useState<string | null>(null);
  const [showPatch, setShowPatch] = useState<boolean>(false);
  const [testSuite, setTestSuite] = useState<TestSuiteReport | null>(null);
  const [generatingSuite, setGeneratingSuite] = useState<boolean>(false);
  const [suiteError, setSuiteError] = useState<string | null>(null);
  const [validationReport, setValidationReport] = useState<ValidationReport | null>(null);
  const [validating, setValidating] = useState<boolean>(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  const filtered =
    statusFilter === "all"
      ? challenges
      : challenges.filter((c) => c.status === statusFilter);

  const activeChallenge =
    filtered.find((c) => c.id === selectedChallengeId) ?? filtered[0] ?? null;

  useEffect(() => {
    if (!activeChallenge) {
      setRefSolution(null);
      return;
    }
    const controller = new AbortController();
    setLoadingRefSolution(true);
    setRefError(null);
    fetchReferenceSolution(activeChallenge.id, controller.signal)
      .then((res) => setRefSolution(res))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setRefSolution(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingRefSolution(false);
        }
      });

    setSuiteError(null);
    fetchTestSuite(activeChallenge.id, controller.signal)
      .then((res) => setTestSuite(res))
      .catch(() => setTestSuite(null));

    setValidationError(null);
    fetchValidationReports(activeChallenge.id, controller.signal)
      .then((items) => setValidationReport(items[0] ?? null))
      .catch(() => setValidationReport(null));

    return () => controller.abort();
  }, [activeChallenge?.id]);

  if (!repositoryId) {
    return (
      <section className="panel" aria-label="Challenge Generator">
        <h2>AI Challenge Generator &amp; Review</h2>
        <p className="muted-text">
          Import and select a repository first to generate coding challenges.
        </p>
      </section>
    );
  }

  const handleGenerateReference = async () => {
    if (!activeChallenge) {
      return;
    }
    setGeneratingRefSolution(true);
    setRefError(null);
    try {
      const report = await generateReferenceSolution(activeChallenge.id);
      setRefSolution(report);
    } catch (err: unknown) {
      setRefError(
        err instanceof Error ? err.message : "Failed to generate reference solution"
      );
    } finally {
      setGeneratingRefSolution(false);
    }
  };

  const handleGenerateTestSuite = async () => {
    if (!activeChallenge) {
      return;
    }
    setGeneratingSuite(true);
    setSuiteError(null);
    try {
      const report = await generateTestSuite(activeChallenge.id);
      setTestSuite(report);
    } catch (err: unknown) {
      setSuiteError(
        err instanceof Error ? err.message : "Failed to generate test suite"
      );
    } finally {
      setGeneratingSuite(false);
    }
  };

  const handleRunValidation = async () => {
    if (!activeChallenge) {
      return;
    }
    setValidating(true);
    setValidationError(null);
    try {
      const report = await runChallengeValidation(activeChallenge.id);
      setValidationReport(report);
    } catch (err: unknown) {
      setValidationError(
        err instanceof Error ? err.message : "Failed to run isolated validation"
      );
    } finally {
      setValidating(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await onGenerate({
      count,
      difficulty: difficulty === "auto" ? undefined : (difficulty as ChallengeDifficulty),
      category: category === "diverse" ? undefined : (category as ChallengeCategory),
      seed,
    });
  };

  return (
    <section className="panel" aria-label="Challenge Generator">
      <div className="panel-header">
        <div>
          <h2>AI Challenge Generator &amp; Review</h2>
          <p className="panel-subtitle">
            Generate repository-grounded tasks and approve or reject them for evaluation.
          </p>
        </div>
        <span className="badge badge-neutral">{challenges.length} Challenges</span>
      </div>

      <form className="generator-controls" onSubmit={handleSubmit}>
        <label className="field">
          <span>Count</span>
          <input
            type="number"
            min={1}
            max={20}
            value={count}
            onChange={(e) => setCount(Math.max(1, Math.min(20, Number(e.target.value) || 1)))}
          />
        </label>

        <label className="field">
          <span>Difficulty</span>
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="auto">Auto (Easy / Medium / Hard)</option>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
        </label>

        <label className="field">
          <span>Category</span>
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="diverse">Diverse Mix</option>
            {CATEGORIES.map((cat) => (
              <option key={cat.value} value={cat.value}>
                {cat.label}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span>Seed</span>
          <input
            type="number"
            min={0}
            value={seed}
            onChange={(e) => setSeed(Math.max(0, Number(e.target.value) || 0))}
          />
        </label>

        <button type="submit" className="primary-button" disabled={generating}>
          {generating ? "Generating..." : "Generate Challenges"}
        </button>
      </form>

      {error && (
        <div className="alert-error" role="alert">
          {error}
        </div>
      )}

      <div className="filter-row" role="group" aria-label="Challenge Status Filter">
        {(["all", "pending_review", "approved", "rejected"] as const).map((statusKey) => (
          <button
            key={statusKey}
            type="button"
            className={`tab-button ${statusFilter === statusKey ? "tab-active" : ""}`}
            onClick={() => setStatusFilter(statusKey)}
          >
            {statusKey.replace("_", " ")}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="muted-text">Loading generated challenges...</p>
      ) : filtered.length === 0 ? (
        <p className="muted-text">No challenges match the current filter.</p>
      ) : (
        <div className="challenge-split">
          <ul className="repo-list">
            {filtered.map((ch) => (
              <li key={ch.id}>
                <button
                  type="button"
                  className={`repo-item ${
                    activeChallenge?.id === ch.id ? "repo-item-active" : ""
                  }`}
                  onClick={() => {
                    setSelectedChallengeId(ch.id);
                    setReviewNotes(ch.review_notes ?? "");
                  }}
                >
                  <div className="repo-item-top">
                    <strong>{ch.title}</strong>
                    <span
                      className={`badge ${
                        ch.status === "approved"
                          ? "badge-healthy"
                          : ch.status === "rejected"
                            ? "badge-error"
                            : "badge-warning"
                      }`}
                    >
                      {ch.status.replace("_", " ")}
                    </span>
                  </div>
                  <div className="repo-item-meta">
                    <span>{ch.difficulty}</span>
                    <span>· {ch.category.replace(/_/g, " ")}</span>
                    <span>· {ch.relevant_modules.join(", ")}</span>
                  </div>
                </button>
              </li>
            ))}
          </ul>

          {activeChallenge && (
            <div className="challenge-detail" aria-label="Challenge Details">
              <div className="panel-header">
                <div>
                  <h3>{activeChallenge.title}</h3>
                  <p className="panel-subtitle">
                    ID: <code>{activeChallenge.id.slice(0, 8)}</code> ·{" "}
                    {activeChallenge.programming_language} · {activeChallenge.difficulty} ·{" "}
                    {activeChallenge.category.replace(/_/g, " ")}
                  </p>
                </div>
                <span
                  className={`badge ${
                    activeChallenge.status === "approved"
                      ? "badge-healthy"
                      : activeChallenge.status === "rejected"
                        ? "badge-error"
                        : "badge-warning"
                  }`}
                >
                  {activeChallenge.status}
                </span>
              </div>

              <div className="analysis-sections">
                <div>
                  <h3>Problem Statement</h3>
                  <p className="meta-line">{activeChallenge.problem_statement}</p>
                </div>

                <div>
                  <h3>Business Context</h3>
                  <p className="meta-line">{activeChallenge.business_context}</p>
                </div>

                <div className="pill-row">
                  {activeChallenge.relevant_modules.map((mod) => (
                    <span key={mod} className="pill">
                      Module: {mod}
                    </span>
                  ))}
                  {activeChallenge.files_likely_to_modify.map((file) => (
                    <span key={file} className="pill">
                      File: {file}
                    </span>
                  ))}
                </div>

                <div>
                  <h3>Functional Requirements</h3>
                  <ul className="compact-list">
                    {activeChallenge.functional_requirements.map((req, idx) => (
                      <li key={idx}>{req}</li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3>Non-Functional Requirements</h3>
                  <ul className="compact-list">
                    {activeChallenge.non_functional_requirements.map((req, idx) => (
                      <li key={idx}>{req}</li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3>Acceptance Criteria</h3>
                  <ul className="compact-list">
                    {activeChallenge.acceptance_criteria.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3>Expected Behavior</h3>
                  <p className="meta-line">{activeChallenge.expected_behavior}</p>
                </div>

                <div className="analysis-grid">
                  <div>
                    <h3>Edge Cases</h3>
                    <ul className="compact-list">
                      {activeChallenge.edge_cases.map((edge, idx) => (
                        <li key={idx}>{edge}</li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <h3>Testing Requirements</h3>
                    <ul className="compact-list">
                      {activeChallenge.testing_requirements.map((tst, idx) => (
                        <li key={idx}>{tst}</li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div className="git-box">
                  <h3>Challenge Review</h3>
                  <label className="field">
                    <span>Review Notes (optional)</span>
                    <input
                      type="text"
                      value={reviewNotes}
                      onChange={(e) => setReviewNotes(e.target.value)}
                      placeholder="Add quality or acceptance feedback..."
                    />
                  </label>
                  <div className="review-actions">
                    <button
                      type="button"
                      className="approve-button"
                      onClick={() => onReview(activeChallenge.id, "approved", reviewNotes)}
                    >
                      Approve Challenge
                    </button>
                    <button
                      type="button"
                      className="reject-button"
                      onClick={() => onReview(activeChallenge.id, "rejected", reviewNotes)}
                    >
                      Reject Challenge
                    </button>
                    <button
                      type="button"
                      className="refresh-button"
                      onClick={() => setShowTraceability((prev) => !prev)}
                    >
                      {showTraceability ? "Hide Prompt Metadata" : "Show Prompt Metadata"}
                    </button>
                  </div>
                </div>

                {showTraceability && (
                  <pre className="json-preview">
                    {JSON.stringify(
                      {
                        ai_provider: activeChallenge.ai_provider,
                        ai_model: activeChallenge.ai_model,
                        generation_params: activeChallenge.generation_params,
                        prompt_text: activeChallenge.prompt_text,
                      },
                      null,
                      2
                    )}
                  </pre>
                )}

                <div className="git-box" aria-label="Reference Solution Section">
                  <div className="panel-header">
                    <div>
                      <h3>Reference Solution &amp; Validation</h3>
                      <p className="panel-subtitle">
                        Isolated workspace implementation, Git patch, and real test checks.
                      </p>
                    </div>
                    {refSolution && (
                      <span
                        className={`badge ${
                          refSolution.status === "validated"
                            ? "badge-healthy"
                            : "badge-error"
                        }`}
                      >
                        {refSolution.status}
                      </span>
                    )}
                  </div>

                  {activeChallenge.status !== "approved" ? (
                    <p className="muted-text">
                      Approve this challenge to generate and validate its reference solution.
                    </p>
                  ) : (
                    <div>
                      <div className="review-actions">
                        <button
                          type="button"
                          className="primary-button"
                          disabled={generatingRefSolution}
                          onClick={handleGenerateReference}
                        >
                          {generatingRefSolution
                            ? "Generating & Validating..."
                            : refSolution
                              ? "Regenerate Reference Solution"
                              : "Generate Reference Solution"}
                        </button>
                        {refSolution && (
                          <button
                            type="button"
                            className="refresh-button"
                            onClick={() => setShowPatch((prev) => !prev)}
                          >
                            {showPatch ? "Hide Git Patch" : "Show Git Patch"}
                          </button>
                        )}
                      </div>

                      {refError && (
                        <div className="alert-error" role="alert">
                          {refError}
                        </div>
                      )}

                      {loadingRefSolution ? (
                        <p className="muted-text">Checking reference solution...</p>
                      ) : refSolution ? (
                        <div className="analysis-sections" style={{ marginTop: "0.75rem" }}>
                          {refSolution.error_message && (
                            <div className="alert-error" role="alert">
                              {refSolution.error_message}
                            </div>
                          )}
                          <p className="meta-line">{refSolution.patch_summary}</p>
                          <p className="meta-line">
                            Changed files:{" "}
                            <code>
                              {refSolution.changed_files.join(", ") || "None"}
                            </code>
                          </p>
                          <p className="meta-line">
                            Added functions:{" "}
                            <code>
                              {refSolution.added_functions.join(", ") || "None"}
                            </code>
                          </p>
                          <div className="pill-row">
                            <span className="pill">
                              Syntax: {refSolution.execution_results.syntax_check.status}
                            </span>
                            <span className="pill">
                              Lint: {refSolution.execution_results.lint_check.status}
                            </span>
                            <span className="pill">
                              Baseline: {refSolution.execution_results.baseline_tests.status}
                            </span>
                            <span className="pill">
                              Feature: {refSolution.execution_results.feature_tests.status}
                            </span>
                          </div>
                          {showPatch && refSolution.git_patch && (
                            <pre className="json-preview">{refSolution.git_patch}</pre>
                          )}
                        </div>
                      ) : null}
                    </div>
                  )}
                </div>

                <div className="git-box" aria-label="Automated Test Suite Section">
                  <div className="panel-header">
                    <div>
                      <h3>Automated Test Suite &amp; Coverage</h3>
                      <p className="panel-subtitle">
                        Public, hidden (isolated), and regression suites with mutation verification.
                      </p>
                    </div>
                    {testSuite && (
                      <span
                        className={`badge ${
                          testSuite.status === "validated"
                            ? "badge-healthy"
                            : "badge-error"
                        }`}
                      >
                        {testSuite.status}
                      </span>
                    )}
                  </div>

                  {refSolution?.status !== "validated" ? (
                    <p className="muted-text">
                      Validate the reference solution first to generate and verify test suites.
                    </p>
                  ) : (
                    <div>
                      <div className="review-actions">
                        <button
                          type="button"
                          className="primary-button"
                          disabled={generatingSuite}
                          onClick={handleGenerateTestSuite}
                        >
                          {generatingSuite
                            ? "Generating & Verifying Tests..."
                            : testSuite
                              ? "Regenerate Test Suite"
                              : "Generate & Verify Test Suite"}
                        </button>
                      </div>

                      {suiteError && (
                        <div className="alert-error" role="alert">
                          {suiteError}
                        </div>
                      )}

                      {testSuite && (
                        <div className="analysis-sections" style={{ marginTop: "0.75rem" }}>
                          <div className="pill-row">
                            <span className="pill">
                              Public: {testSuite.reference_execution.public.status} (
                              {testSuite.reference_execution.public.passed_count} passed)
                            </span>
                            <span className="pill">
                              Hidden: {testSuite.reference_execution.hidden.status} (
                              {testSuite.reference_execution.hidden.passed_count} passed)
                            </span>
                            <span className="pill">
                              Regression: {testSuite.reference_execution.regression.status} (
                              {testSuite.reference_execution.regression.passed_count} passed)
                            </span>
                            <span className="pill">
                              Coverage:{" "}
                              {testSuite.coverage_report.measured
                                ? `${testSuite.coverage_report.coverage_percent}%`
                                : "N/A"}
                            </span>
                            <span className="pill">
                              Mutant Caught:{" "}
                              {testSuite.mutation_verification.buggy_mutant_detected
                                ? "Yes"
                                : "No"}
                            </span>
                          </div>

                          <div>
                            <h3>Requirement-to-Test Mapping</h3>
                            <ul className="compact-list">
                              {testSuite.requirement_mappings.map((m) => (
                                <li key={m.requirement_index}>
                                  <strong>[{m.test_category}]</strong> {m.requirement} →{" "}
                                  <code>{m.test_names.join(", ")}</code>
                                </li>
                              ))}
                            </ul>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <div className="git-box" aria-label="Docker Validation Section">
                  <div className="panel-header">
                    <div>
                      <h3>Isolated Docker Validation Engine</h3>
                      <p className="panel-subtitle">
                        10-step verification with separated candidate &amp; hidden-test containers.
                      </p>
                    </div>
                    {validationReport && (
                      <span
                        className={`badge ${
                          validationReport.overall_status === "passed"
                            ? "badge-healthy"
                            : validationReport.overall_status === "partially_passed"
                              ? "badge-warning"
                              : "badge-error"
                        }`}
                      >
                        {validationReport.overall_status}
                      </span>
                    )}
                  </div>

                  <div className="review-actions">
                    <button
                      type="button"
                      className="primary-button"
                      disabled={validating}
                      onClick={handleRunValidation}
                    >
                      {validating ? "Validating in Docker..." : "Run Docker Validation"}
                    </button>
                  </div>

                  {validationError && (
                    <div className="alert-error" role="alert">
                      {validationError}
                    </div>
                  )}

                  {validationReport && (
                    <div className="analysis-sections" style={{ marginTop: "0.75rem" }}>
                      {validationReport.error_message && (
                        <div className="alert-error" role="alert">
                          {validationReport.error_message}
                        </div>
                      )}
                      <div className="pill-row">
                        <span className="pill">
                          Pass Rate: {validationReport.pass_rate}% (
                          {validationReport.passed_tests}/{validationReport.total_tests})
                        </span>
                        <span className="pill">
                          Syntax: {validationReport.syntax_valid ? "ok" : "fail"}
                        </span>
                        <span className="pill">
                          Baseline: {validationReport.baseline_tests_passed ? "ok" : "fail"}
                        </span>
                        <span className="pill">
                          Public: {validationReport.public_tests_passed ? "ok" : "fail"}
                        </span>
                        <span className="pill">
                          Hidden: {validationReport.hidden_tests_passed ? "ok" : "fail"}
                        </span>
                        <span className="pill">
                          Regression: {validationReport.regression_tests_passed ? "ok" : "fail"}
                        </span>
                      </div>
                      <p className="meta-line">
                        Limits: {validationReport.resource_limits.cpu_limit} CPU ·{" "}
                        {validationReport.resource_limits.memory_limit} RAM · Network{" "}
                        {validationReport.resource_limits.network_disabled ? "disabled" : "enabled"}{" "}
                        · User {validationReport.resource_limits.non_root_user}
                      </p>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
