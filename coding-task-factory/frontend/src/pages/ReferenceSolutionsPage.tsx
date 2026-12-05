import { useCallback, useEffect, useMemo, useState } from "react";
import { PaginationControls } from "../components/PaginationControls";
import { StatusBadge } from "../components/StatusBadge";
import {
  ChallengeDetail,
  fetchAllReferenceSolutions,
  generateReferenceSolution,
  ReferenceSolutionReport,
} from "../services/api";

interface ReferenceSolutionsPageProps {
  challenges: ChallengeDetail[];
  selectedChallengeId: string | null;
  onSelectChallenge: (id: string) => void;
}

const PAGE_SIZE = 5;

export function ReferenceSolutionsPage({
  challenges,
  selectedChallengeId,
  onSelectChallenge,
}: ReferenceSolutionsPageProps) {
  const [reports, setReports] = useState<ReferenceSolutionReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const [showPatch, setShowPatch] = useState(false);

  const loadReports = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchAllReferenceSolutions(controller.signal)
      .then((items) => setReports(items))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load reference solutions");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadReports(), [loadReports]);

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
      const created = await generateReferenceSolution(targetChallengeId);
      setReports((prev) => [created, ...prev.filter((r) => r.id !== created.id)]);
      setSelectedReportId(created.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Reference generation failed");
    } finally {
      setGenerating(false);
    }
  };

  const filtered = useMemo(
    () =>
      statusFilter === "all"
        ? reports
        : reports.filter((r) => r.status === statusFilter),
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
          <h1>Reference Solutions</h1>
          <p className="subtitle">
            Isolated Git-patched implementations verified with syntax, lint, baseline, and feature checks.
          </p>
        </div>
      </header>

      <section className="panel" aria-label="Generate Reference Solution">
        <div className="toolbar-row">
          <select
            aria-label="Select Approved Challenge"
            value={targetChallengeId}
            onChange={(e) => onSelectChallenge(e.target.value)}
          >
            {approvedChallenges.length === 0 ? (
              <option value="">Approve a challenge first</option>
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
            {generating ? "Generating & Validating..." : "Generate Reference Solution"}
          </button>
        </div>
        {error && (
          <div className="alert-error" role="alert">
            {error}
          </div>
        )}
      </section>

      <div className="workspace-grid">
        <section className="panel" aria-label="Reference Solutions List">
          <div className="panel-header">
            <h2>Solutions ({filtered.length})</h2>
            <select
              aria-label="Filter reference solutions"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All</option>
              <option value="validated">Validated</option>
              <option value="failed">Failed</option>
            </select>
          </div>

          {loading ? (
            <p className="muted-text">Loading reference solutions...</p>
          ) : paged.length === 0 ? (
            <p className="muted-text">No reference solutions generated yet.</p>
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
                      <StatusBadge status={rep.status} />
                    </div>
                    <div className="repo-item-meta">
                      <span>{rep.changed_files.length} changed file(s)</span>
                      <span>· {rep.ai_provider}</span>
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

        <section className="panel" aria-label="Reference Solution Report">
          {!activeReport ? (
            <p className="muted-text">Select a reference solution to inspect its patch and logs.</p>
          ) : (
            <div className="analysis-sections">
              <div className="panel-header">
                <div>
                  <h2>{challengeTitle(activeReport.challenge_id)}</h2>
                  <p className="panel-subtitle">
                    Commit: <code>{activeReport.base_commit_sha ?? "N/A"}</code> ·{" "}
                    {activeReport.ai_provider} ({activeReport.ai_model})
                  </p>
                </div>
                <StatusBadge status={activeReport.status} />
              </div>

              {activeReport.error_message && (
                <div className="alert-error" role="alert">
                  {activeReport.error_message}
                </div>
              )}

              <p className="meta-line">{activeReport.patch_summary}</p>

              <div className="pill-row">
                <span className="pill">
                  Syntax: {activeReport.execution_results.syntax_check.status}
                </span>
                <span className="pill">
                  Lint: {activeReport.execution_results.lint_check.status}
                </span>
                <span className="pill">
                  Baseline: {activeReport.execution_results.baseline_tests.status}
                </span>
                <span className="pill">
                  Feature: {activeReport.execution_results.feature_tests.status}
                </span>
              </div>

              <div className="analysis-grid">
                <div>
                  <h3>Changed Files</h3>
                  <ul className="compact-list">
                    {activeReport.changed_files.map((f) => (
                      <li key={f}>
                        <code>{f}</code>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h3>Added / Modified Functions</h3>
                  <ul className="compact-list">
                    {activeReport.added_functions.map((f) => (
                      <li key={`add-${f}`}>
                        + <code>{f}</code>
                      </li>
                    ))}
                    {activeReport.modified_functions.map((f) => (
                      <li key={`mod-${f}`}>
                        ~ <code>{f}</code>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <div>
                <button
                  type="button"
                  className="refresh-button"
                  onClick={() => setShowPatch((p) => !p)}
                >
                  {showPatch ? "Hide Git Patch" : "Show Git Patch"}
                </button>
              </div>
              {showPatch && (
                <pre className="json-preview">{activeReport.git_patch || "Empty patch"}</pre>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
