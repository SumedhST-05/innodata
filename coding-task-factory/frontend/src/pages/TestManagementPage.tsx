import { useCallback, useEffect, useMemo, useState } from "react";
import { PaginationControls } from "../components/PaginationControls";
import { StatusBadge } from "../components/StatusBadge";
import {
  ChallengeDetail,
  fetchAllTestSuites,
  generateTestSuite,
  TestSuiteReport,
} from "../services/api";

interface TestManagementPageProps {
  challenges: ChallengeDetail[];
  selectedChallengeId: string | null;
  onSelectChallenge: (id: string) => void;
}

const PAGE_SIZE = 5;

export function TestManagementPage({
  challenges,
  selectedChallengeId,
  onSelectChallenge,
}: TestManagementPageProps) {
  const [suites, setSuites] = useState<TestSuiteReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [selectedSuiteId, setSelectedSuiteId] = useState<string | null>(null);

  const loadSuites = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchAllTestSuites(controller.signal)
      .then((items) => setSuites(items))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load test suites");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadSuites(), [loadSuites]);

  const approvedChallenges = useMemo(
    () => challenges.filter((c) => c.status === "approved"),
    [challenges]
  );
  const targetChallengeId =
    approvedChallenges.find((c) => c.id === selectedChallengeId)?.id ??
    approvedChallenges[0]?.id ??
    "";

  const handleGenerate = async () => {
    if (!targetChallengeId) {
      return;
    }
    setGenerating(true);
    setError(null);
    try {
      const created = await generateTestSuite(targetChallengeId);
      setSuites((prev) => [created, ...prev.filter((s) => s.id !== created.id)]);
      setSelectedSuiteId(created.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Test suite generation failed");
    } finally {
      setGenerating(false);
    }
  };

  const paged = suites.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const activeSuite =
    suites.find((s) => s.id === selectedSuiteId) ?? paged[0] ?? null;

  const challengeTitle = (id: string) =>
    challenges.find((c) => c.id === id)?.title ?? id.slice(0, 8);

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Test Management</h1>
          <p className="subtitle">
            Public, isolated hidden, and regression test suites with statement coverage and mutant verification.
          </p>
        </div>
      </header>

      <section className="panel" aria-label="Generate Test Suite">
        <div className="toolbar-row">
          <select
            aria-label="Select Challenge for Test Suite"
            value={targetChallengeId}
            onChange={(e) => onSelectChallenge(e.target.value)}
          >
            {approvedChallenges.length === 0 ? (
              <option value="">Approve and validate a reference solution first</option>
            ) : (
              approvedChallenges.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))
            )}
          </select>
          <button
            type="button"
            className="primary-button"
            disabled={generating || !targetChallengeId}
            onClick={() => void handleGenerate()}
          >
            {generating ? "Generating & Verifying..." : "Generate & Verify Test Suite"}
          </button>
        </div>
        {error && (
          <div className="alert-error" role="alert">
            {error}
          </div>
        )}
      </section>

      <div className="workspace-grid">
        <section className="panel" aria-label="Test Suites List">
          <div className="panel-header">
            <h2>Test Suites ({suites.length})</h2>
          </div>

          {loading ? (
            <p className="muted-text">Loading test suites...</p>
          ) : paged.length === 0 ? (
            <p className="muted-text">No test suites generated yet.</p>
          ) : (
            <ul className="repo-list">
              {paged.map((suite) => (
                <li key={suite.id}>
                  <button
                    type="button"
                    className={`repo-item ${
                      activeSuite?.id === suite.id ? "repo-item-active" : ""
                    }`}
                    onClick={() => setSelectedSuiteId(suite.id)}
                  >
                    <div className="repo-item-top">
                      <strong>{challengeTitle(suite.challenge_id)}</strong>
                      <StatusBadge status={suite.status} />
                    </div>
                    <div className="repo-item-meta">
                      <span>{suite.test_framework}</span>
                      <span>
                        · Coverage:{" "}
                        {suite.coverage_report.measured
                          ? `${suite.coverage_report.coverage_percent}%`
                          : "N/A"}
                      </span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}

          <PaginationControls
            page={page}
            pageSize={PAGE_SIZE}
            totalItems={suites.length}
            onPageChange={setPage}
          />
        </section>

        <section className="panel" aria-label="Test Suite Details">
          {!activeSuite ? (
            <p className="muted-text">Select a test suite to view coverage and requirement mappings.</p>
          ) : (
            <div className="analysis-sections">
              <div className="panel-header">
                <div>
                  <h2>{challengeTitle(activeSuite.challenge_id)}</h2>
                  <p className="panel-subtitle">
                    Framework: {activeSuite.test_framework} · Hidden tests isolated:{" "}
                    {activeSuite.hidden_tests_isolated ? "Yes" : "No"}
                  </p>
                </div>
                <StatusBadge status={activeSuite.status} />
              </div>

              <div className="pill-row">
                <span className="pill">
                  Public: {activeSuite.reference_execution.public.status} (
                  {activeSuite.reference_execution.public.passed_count} passed)
                </span>
                <span className="pill">
                  Hidden: {activeSuite.reference_execution.hidden.status} (
                  {activeSuite.reference_execution.hidden.passed_count} passed)
                </span>
                <span className="pill">
                  Regression: {activeSuite.reference_execution.regression.status} (
                  {activeSuite.reference_execution.regression.passed_count} passed)
                </span>
                <span className="pill">
                  Coverage:{" "}
                  {activeSuite.coverage_report.measured
                    ? `${activeSuite.coverage_report.coverage_percent}%`
                    : "N/A"}
                </span>
                <span className="pill">
                  Mutant Caught:{" "}
                  {activeSuite.mutation_verification.buggy_mutant_detected ? "Yes" : "No"}
                </span>
              </div>

              <div>
                <h3>Requirement-to-Test Mapping</h3>
                <ul className="compact-list">
                  {activeSuite.requirement_mappings.map((m) => (
                    <li key={m.requirement_index}>
                      <strong>[{m.test_category}]</strong> {m.requirement} →{" "}
                      <code>{m.test_names.join(", ")}</code>
                    </li>
                  ))}
                </ul>
              </div>

              {activeSuite.public_test_files[0]?.content && (
                <div>
                  <h3>Public Test Preview ({activeSuite.public_test_files[0].path})</h3>
                  <pre className="json-preview">
                    {activeSuite.public_test_files[0].content}
                  </pre>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
