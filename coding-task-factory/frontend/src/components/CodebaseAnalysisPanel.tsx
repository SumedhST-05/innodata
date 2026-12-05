import { useState } from "react";
import { CodebaseAnalysisReport } from "../services/api";

interface CodebaseAnalysisPanelProps {
  report: CodebaseAnalysisReport | null;
  loading: boolean;
  error: string | null;
  onRunAnalysis: () => void;
}

export function CodebaseAnalysisPanel({
  report,
  loading,
  error,
  onRunAnalysis,
}: CodebaseAnalysisPanelProps) {
  const [showRawJson, setShowRawJson] = useState(false);

  if (loading) {
    return (
      <section className="panel" aria-label="Codebase Architecture Analysis">
        <p className="muted-text">Analyzing repository architecture, ASTs, and dependencies...</p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="panel" aria-label="Codebase Architecture Analysis">
        <div className="alert-error" role="alert">
          {error}
        </div>
        <button type="button" className="primary-button" onClick={onRunAnalysis}>
          Retry Codebase Analysis
        </button>
      </section>
    );
  }

  if (!report) {
    return (
      <section className="panel" aria-label="Codebase Architecture Analysis">
        <h2>Codebase Architecture &amp; Extension Engine</h2>
        <p className="muted-text">
          Select an imported repository and run codebase analysis to map modules, endpoints,
          models, test coverage, and extension opportunities.
        </p>
      </section>
    );
  }

  return (
    <section className="panel" aria-label="Codebase Architecture Analysis">
      <div className="panel-header">
        <div>
          <h2>{report.repository_name} · Architecture Report</h2>
          <p className="panel-subtitle">
            {report.indexed_files_count} indexed files · {report.modules.length} modules ·{" "}
            {Math.round(report.test_coverage.module_coverage_ratio * 100)}% module test coverage
          </p>
        </div>
        <div className="tab-actions">
          <button type="button" className="refresh-button" onClick={onRunAnalysis}>
            Re-analyze
          </button>
          <button
            type="button"
            className="refresh-button"
            onClick={() => setShowRawJson((prev) => !prev)}
          >
            {showRawJson ? "Structured View" : "View JSON"}
          </button>
        </div>
      </div>

      {showRawJson ? (
        <pre className="json-preview">{JSON.stringify(report, null, 2)}</pre>
      ) : (
        <div className="analysis-sections">
          <div className="pill-row">
            <span className="pill">Endpoints: {report.api_endpoints.length}</span>
            <span className="pill">DB Models: {report.database_models.length}</span>
            <span className="pill">Test Files: {report.test_coverage.total_test_files}</span>
            <span className="pill">Test Cases: {report.test_coverage.total_test_cases}</span>
          </div>

          <div>
            <h3>Extension Opportunities ({report.extension_opportunities.length})</h3>
            {report.extension_opportunities.length === 0 ? (
              <p className="muted-text">No extension opportunities identified.</p>
            ) : (
              <ul className="opportunity-list">
                {report.extension_opportunities.map((opp, idx) => (
                  <li key={`${opp.module}-${idx}`} className="opportunity-card">
                    <div className="repo-item-top">
                      <strong>
                        [{opp.module}] {opp.suggestion}
                      </strong>
                      <span
                        className={`badge ${
                          opp.complexity === "high"
                            ? "badge-error"
                            : opp.complexity === "medium"
                              ? "badge-warning"
                              : "badge-healthy"
                        }`}
                      >
                        {opp.complexity}
                      </span>
                    </div>
                    <p className="meta-line">{opp.rationale}</p>
                    {opp.target_files.length > 0 && (
                      <p className="meta-line">
                        Target files: <code>{opp.target_files.join(", ")}</code>
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h3>Modules &amp; Dependency Map ({report.modules.length})</h3>
            <div className="analysis-grid">
              {report.modules.map((mod) => (
                <div key={mod.name} className="git-box">
                  <strong>{mod.name}</strong>
                  <p className="meta-line">
                    Files: {mod.files.length} · Functions: {mod.functions.length} · Classes:{" "}
                    {mod.classes.length}
                  </p>
                  <p className="meta-line">
                    Depends on:{" "}
                    {mod.dependencies.length > 0 ? mod.dependencies.join(", ") : "None"}
                  </p>
                  <p className="meta-line">
                    Tests: {mod.test_files.length > 0 ? mod.test_files.join(", ") : "Uncovered"}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {report.api_endpoints.length > 0 && (
            <div>
              <h3>Detected API Endpoints ({report.api_endpoints.length})</h3>
              <ul className="compact-list">
                {report.api_endpoints.slice(0, 12).map((ep, idx) => (
                  <li key={`${ep.file}-${ep.line}-${idx}`}>
                    <code>
                      {ep.method} {ep.path}
                    </code>{" "}
                    → {ep.handler} ({ep.file}:{ep.line})
                  </li>
                ))}
              </ul>
            </div>
          )}

          {report.database_models.length > 0 && (
            <div>
              <h3>Database Models ({report.database_models.length})</h3>
              <ul className="compact-list">
                {report.database_models.map((model, idx) => (
                  <li key={`${model.file}-${model.name}-${idx}`}>
                    <strong>{model.name}</strong> ({model.orm ?? "ORM"}) — {model.file}
                    {model.fields.length > 0 ? ` [${model.fields.slice(0, 6).join(", ")}]` : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="analysis-grid">
            <div>
              <h3>Compatible Interfaces ({report.compatible_interfaces.length})</h3>
              {report.compatible_interfaces.length > 0 ? (
                <ul className="compact-list">
                  {report.compatible_interfaces.slice(0, 8).map((iface, idx) => (
                    <li key={`${iface.identifier}-${idx}`}>
                      <code>{iface.identifier}</code> ({iface.file})
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted-text">None flagged</p>
              )}
            </div>

            <div>
              <h3>Risky Modifications ({report.risky_modifications.length})</h3>
              {report.risky_modifications.length > 0 ? (
                <ul className="compact-list">
                  {report.risky_modifications.slice(0, 8).map((risk, idx) => (
                    <li key={`${risk.target}-${idx}`}>
                      <strong>[{risk.severity}]</strong> {risk.target}: {risk.reason}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted-text">No high-risk areas flagged</p>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
