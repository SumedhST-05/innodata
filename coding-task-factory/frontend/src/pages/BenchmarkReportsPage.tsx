import { FormEvent, useCallback, useEffect, useState } from "react";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import {
  BenchmarkExperimentReport,
  BenchmarkReport,
  fetchBenchmarkExperiments,
  fetchBenchmarkReport,
  runBenchmarkExperiment,
} from "../services/api";

function pct(val: number | null | undefined): string {
  return val !== null && val !== undefined ? `${val}%` : "N/A";
}

export function BenchmarkReportsPage() {
  const [report, setReport] = useState<BenchmarkReport | null>(null);
  const [experiments, setExperiments] = useState<BenchmarkExperimentReport[]>([]);
  const [selectedExpId, setSelectedExpId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [challengesPerRepo, setChallengesPerRepo] = useState(10);
  const [seed, setSeed] = useState(42);

  const loadData = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    Promise.all([
      fetchBenchmarkReport(controller.signal),
      fetchBenchmarkExperiments(controller.signal),
    ])
      .then(([summary, expList]) => {
        setReport(summary);
        setExperiments(expList);
        if (expList.length > 0) {
          setSelectedExpId((prev) => prev ?? expList[0].id);
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load benchmark report");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadData(), [loadData]);

  const handleRunExperiment = async (e: FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const created = await runBenchmarkExperiment({
        challenges_per_repo: challengesPerRepo,
        seed,
      });
      setExperiments((prev) => [created, ...prev]);
      setSelectedExpId(created.id);
      const updatedSummary = await fetchBenchmarkReport();
      setReport(updatedSummary);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Benchmark experiment failed");
    } finally {
      setRunning(false);
    }
  };

  const activeExp =
    experiments.find((e) => e.id === selectedExpId) ?? experiments[0] ?? null;

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Benchmark Reports</h1>
          <p className="subtitle">
            Multi-repository quality, semantic reproducibility, and fault-injection evidence.
          </p>
        </div>
        <button type="button" className="refresh-button" onClick={() => loadData()}>
          Refresh Report
        </button>
      </header>

      <section className="panel" aria-label="Run Benchmark Experiment">
        <div className="panel-header">
          <div>
            <h2>Run Multi-Repository Benchmark Experiment</h2>
            <p className="panel-subtitle">
              Generates challenges across all imported repositories, compares repeated runs semantically, and runs AST fault injection.
            </p>
          </div>
        </div>
        <form className="generator-controls" onSubmit={handleRunExperiment}>
          <label className="field">
            <span>Challenges per Repo</span>
            <input
              type="number"
              min={1}
              max={20}
              value={challengesPerRepo}
              onChange={(e) =>
                setChallengesPerRepo(Math.max(1, Math.min(20, Number(e.target.value) || 1)))
              }
            />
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
          <button type="submit" className="primary-button" disabled={running}>
            {running ? "Running Experiment..." : "Run Benchmark Experiment"}
          </button>
        </form>
      </section>

      {error && (
        <div className="alert-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <section className="panel">
          <p className="muted-text">Computing benchmark analytics...</p>
        </section>
      ) : report ? (
        <>
          <section className="stats-grid" aria-label="Benchmark Summary">
            <StatCard
              label="Total Challenges"
              value={report.total_challenges}
              hint={`${report.unique_modules_covered} unique modules covered`}
            />
            <StatCard
              label="Uniqueness Rate"
              value={pct(report.uniqueness_rate)}
              hint={`${report.unique_fingerprints_count} unique fingerprints`}
            />
            <StatCard
              label="Reproducibility Rate"
              value={pct(report.reproducibility_rate)}
              hint={`${report.seeded_challenges_count} seeded challenges`}
            />
            <StatCard
              label="Reference Reliability"
              value={pct(report.reference_validation_rate)}
              hint="Validated reference solutions"
            />
            <StatCard
              label="Avg Test Coverage"
              value={pct(report.average_coverage_percent)}
              hint="Measured via pytest-cov"
            />
            <StatCard
              label="Mutant Detection Rate"
              value={pct(report.mutant_detection_rate)}
              hint="Intentionally buggy mutants caught"
            />
          </section>

          <div className="analysis-grid">
            <section className="panel" aria-label="Difficulty Distribution">
              <h2>Difficulty Distribution</h2>
              {report.difficulty_distribution.length === 0 ? (
                <p className="muted-text">No challenges recorded yet.</p>
              ) : (
                <ul className="compact-list">
                  {report.difficulty_distribution.map((item) => (
                    <li key={item.label}>
                      {item.label}: <strong>{item.count}</strong>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel" aria-label="Category Distribution">
              <h2>Category Distribution</h2>
              {report.category_distribution.length === 0 ? (
                <p className="muted-text">No challenges recorded yet.</p>
              ) : (
                <ul className="compact-list">
                  {report.category_distribution.map((item) => (
                    <li key={item.label}>
                      {item.label.replace(/_/g, " ")}: <strong>{item.count}</strong>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel" aria-label="Language Distribution">
              <h2>Language Distribution</h2>
              {report.language_distribution.length === 0 ? (
                <p className="muted-text">No challenges recorded yet.</p>
              ) : (
                <ul className="compact-list">
                  {report.language_distribution.map((item) => (
                    <li key={item.label}>
                      {item.label}: <strong>{item.count}</strong>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel" aria-label="Test Effectiveness">
              <h2>Verification &amp; Effectiveness</h2>
              <ul className="compact-list">
                <li>Test Suite Verification Rate: {pct(report.test_suite_validation_rate)}</li>
                <li>Docker Validation Pass Rate: {pct(report.validation_pass_rate)}</li>
                <li>Starter Feature Failure Rate: {pct(report.starter_failure_rate)}</li>
                <li>Starter Regression Pass Rate: {pct(report.starter_regression_pass_rate)}</li>
              </ul>
            </section>
          </div>

          {activeExp && (
            <section className="panel" aria-label="Latest Benchmark Experiment Report">
              <div className="panel-header">
                <div>
                  <h2>Experiment Report · {activeExp.id.slice(0, 8)}</h2>
                  <p className="panel-subtitle">
                    {activeExp.dataset_details.length} repositories · {activeExp.duration_ms} ms
                  </p>
                </div>
                <div className="tab-actions">
                  {experiments.length > 1 && (
                    <select
                      aria-label="Select Experiment"
                      value={activeExp.id}
                      onChange={(e) => setSelectedExpId(e.target.value)}
                    >
                      {experiments.map((exp) => (
                        <option key={exp.id} value={exp.id}>
                          {exp.id.slice(0, 8)} ({exp.status})
                        </option>
                      ))}
                    </select>
                  )}
                  <StatusBadge status={activeExp.status} />
                </div>
              </div>

              <div className="analysis-sections">
                <div className="pill-row">
                  <span className="pill">
                    Gen Success: {activeExp.metrics.challenge_generation_success_rate}%
                  </span>
                  <span className="pill">
                    Ref Success: {pct(activeExp.metrics.reference_implementation_success_rate)}
                  </span>
                  <span className="pill">
                    Test Pass: {pct(activeExp.metrics.test_pass_rate)}
                  </span>
                  <span className="pill">
                    Duplicate Rate: {activeExp.metrics.duplicate_challenge_rate}%
                  </span>
                  <span className="pill">
                    Regression Failure: {pct(activeExp.metrics.regression_failure_rate)}
                  </span>
                  <span className="pill">
                    Reproducibility: {pct(activeExp.metrics.reproducibility_rate)}
                  </span>
                  <span className="pill">
                    Fault Detection: {pct(activeExp.metrics.test_effectiveness_rate)}
                  </span>
                </div>

                <div>
                  <h3>Per-Repository Results</h3>
                  <div className="analysis-grid">
                    {activeExp.per_repository_results.map((r) => (
                      <div key={r.repository_id} className="git-box">
                        <strong>{r.repository_name}</strong> ({r.language ?? "Unknown"})
                        <p className="meta-line">
                          Generated: {r.generated_challenges}/{r.requested_challenges} (
                          {r.generation_success_rate}%) · Duplicates skipped: {r.skipped_duplicates}
                        </p>
                        <p className="meta-line">
                          Ref Validated: {r.references_validated}/{r.references_attempted} · Test Pass:{" "}
                          {pct(r.test_pass_rate)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3>
                    Reproducibility Evidence (
                    {activeExp.reproducibility_report.equivalent_count}/
                    {activeExp.reproducibility_report.comparisons_count} equivalent)
                  </h3>
                  <ul className="compact-list">
                    {activeExp.reproducibility_report.pairs.slice(0, 8).map((p, idx) => (
                      <li key={idx}>
                        <strong>[{p.repository_name}]</strong> {p.run1_title} ↔ {p.run2_title} (intent{" "}
                        {Math.round(p.semantic_intent_similarity * 100)}%, modules{" "}
                        {Math.round(p.module_overlap_rate * 100)}%) —{" "}
                        {p.equivalent ? "Equivalent" : "Divergent"}
                      </li>
                    ))}
                  </ul>
                </div>

                {activeExp.limitations.length > 0 && (
                  <div>
                    <h3>Methodology &amp; Limitations</h3>
                    <ul className="compact-list">
                      {activeExp.limitations.map((lim, idx) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {activeExp.failed_experiments.length > 0 && (
                  <div>
                    <h3>Failed Experiments ({activeExp.failed_experiments.length})</h3>
                    <ul className="compact-list">
                      {activeExp.failed_experiments.map((f, idx) => (
                        <li key={idx}>
                          [{f.stage}] {f.reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
