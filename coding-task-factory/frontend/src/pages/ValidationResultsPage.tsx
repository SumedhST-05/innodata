import { useCallback, useEffect, useMemo, useState } from "react";
import { PaginationControls } from "../components/PaginationControls";
import { StatusBadge } from "../components/StatusBadge";
import {
  ChallengeDetail,
  fetchAllValidationReports,
  runChallengeValidation,
  ValidationReport,
} from "../services/api";

interface ValidationResultsPageProps {
  challenges: ChallengeDetail[];
  selectedChallengeId: string | null;
  onSelectChallenge: (id: string) => void;
}

const PAGE_SIZE = 6;

export function ValidationResultsPage({
  challenges,
  selectedChallengeId,
  onSelectChallenge,
}: ValidationResultsPageProps) {
  const [reports, setReports] = useState<ValidationReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [validating, setValidating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);

  const loadReports = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchAllValidationReports(controller.signal)
      .then((items) => setReports(items))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load validation reports");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadReports(), [loadReports]);

  const targetChallengeId =
    challenges.find((c) => c.id === selectedChallengeId)?.id ??
    challenges[0]?.id ??
    "";

  const handleRunValidation = async () => {
    if (!targetChallengeId) {
      return;
    }
    setValidating(true);
    setError(null);
    try {
      const report = await runChallengeValidation(targetChallengeId);
      setReports((prev) => [report, ...prev]);
      setSelectedReportId(report.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Validation run failed");
    } finally {
      setValidating(false);
    }
  };

  const filtered = useMemo(
    () =>
      statusFilter === "all"
        ? reports
        : reports.filter((r) => r.overall_status === statusFilter),
    [reports, statusFilter]
  );
  const paged = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const activeReport =
    filtered.find((r) => r.id === selectedReportId) ?? paged[0] ?? null;

  const challengeTitle = (id: string) =>
    challenges.find((c) => c.id === id)?.title ?? id.slice(0, 8);

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Validation Results</h1>
          <p className="subtitle">
            Containerized 10-step challenge validation results, pass rates, and stage execution logs.
          </p>
        </div>
      </header>

      <section className="panel" aria-label="Trigger Isolated Validation">
        <div className="toolbar-row">
          <select
            aria-label="Select Challenge to Validate"
            value={targetChallengeId}
            onChange={(e) => onSelectChallenge(e.target.value)}
          >
            {challenges.length === 0 ? (
              <option value="">No challenges available</option>
            ) : (
              challenges.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} ({c.status})
                </option>
              ))
            )}
          </select>
          <button
            type="button"
            className="primary-button"
            disabled={validating || !targetChallengeId}
            onClick={() => void handleRunValidation()}
          >
            {validating ? "Running Docker Validation..." : "Run Docker Validation"}
          </button>
        </div>
        {error && (
          <div className="alert-error" role="alert">
            {error}
          </div>
        )}
      </section>

      <div className="workspace-grid">
        <section className="panel" aria-label="Validation History">
          <div className="panel-header">
            <h2>Runs ({filtered.length})</h2>
            <select
              aria-label="Filter validation status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All Statuses</option>
              <option value="passed">Passed</option>
              <option value="partially_passed">Partially Passed</option>
              <option value="failed">Failed</option>
              <option value="invalid_challenge">Invalid Challenge</option>
              <option value="execution_error">Execution Error</option>
            </select>
          </div>

          {loading ? (
            <p className="muted-text">Loading validation reports...</p>
          ) : paged.length === 0 ? (
            <p className="muted-text">No validation runs recorded yet.</p>
          ) : (
            <ul className="repo-list">
              {paged.map((rep) => (
                <li key={rep.id}>
                  <button
                    type="button"
                    className={`repo-item ${
                      activeReport?.id === rep.id ? "repo-item-active" : ""
                    }`}
                    onClick={() => setSelectedReportId(rep.id)}
                  >
                    <div className="repo-item-top">
                      <strong>{challengeTitle(rep.challenge_id)}</strong>
                      <StatusBadge status={rep.overall_status} />
                    </div>
                    <div className="repo-item-meta">
                      <span>{rep.target_type}</span>
                      <span>
                        · {rep.pass_rate}% ({rep.passed_tests}/{rep.total_tests})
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
            totalItems={filtered.length}
            onPageChange={setPage}
          />
        </section>

        <section className="panel" aria-label="Validation Stage Logs">
          {!activeReport ? (
            <p className="muted-text">Select a validation run to view stage execution logs.</p>
          ) : (
            <div className="analysis-sections">
              <div className="panel-header">
                <div>
                  <h2>{challengeTitle(activeReport.challenge_id)}</h2>
                  <p className="panel-subtitle">
                    Target: {activeReport.target_type} · Pass Rate: {activeReport.pass_rate}% (
                    {activeReport.passed_tests}/{activeReport.total_tests})
                  </p>
                </div>
                <StatusBadge status={activeReport.overall_status} />
              </div>

              {activeReport.error_message && (
                <div className="alert-error" role="alert">
                  {activeReport.error_message}
                </div>
              )}

              <div className="pill-row">
                <span className="pill">
                  Syntax: {activeReport.syntax_valid ? "ok" : "fail"}
                </span>
                <span className="pill">
                  Baseline: {activeReport.baseline_tests_passed ? "ok" : "fail"}
                </span>
                <span className="pill">
                  Public: {activeReport.public_tests_passed ? "ok" : "fail"}
                </span>
                <span className="pill">
                  Hidden: {activeReport.hidden_tests_passed ? "ok" : "fail"}
                </span>
                <span className="pill">
                  Regression: {activeReport.regression_tests_passed ? "ok" : "fail"}
                </span>
              </div>

              <div>
                <h3>Execution Stage Logs</h3>
                <ul className="opportunity-list">
                  {activeReport.execution_logs.map((log, idx) => (
                    <li key={`${log.stage}-${idx}`} className="opportunity-card">
                      <div className="repo-item-top">
                        <strong>{log.stage}</strong>
                        <StatusBadge status={log.status} />
                      </div>
                      {log.command && (
                        <p className="meta-line">
                          Command: <code>{log.command}</code> (exit: {log.exit_code ?? "—"}, {log.duration_ms} ms)
                        </p>
                      )}
                      {log.detail && <p className="meta-line">{log.detail}</p>}
                      {(log.stdout || log.stderr) && (
                        <pre className="json-preview">
                          {[log.stdout, log.stderr].filter(Boolean).join("\n")}
                        </pre>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
