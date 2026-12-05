import { useState } from "react";
import { CodebaseAnalysisPanel } from "../components/CodebaseAnalysisPanel";
import { RepositoryAnalysisPanel } from "../components/RepositoryAnalysisPanel";
import {
  CodebaseAnalysisReport,
  RepositoryAnalysis,
  RepositorySummary,
} from "../services/api";

interface RepositoryAnalysisPageProps {
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  onSelectRepository: (id: string) => void;
  staticAnalysis: RepositoryAnalysis | null;
  loadingStatic: boolean;
  codebaseReport: CodebaseAnalysisReport | null;
  loadingCodebase: boolean;
  codebaseError: string | null;
  onRunCodebaseAnalysis: () => void;
}

export function RepositoryAnalysisPage({
  repositories,
  selectedRepoId,
  onSelectRepository,
  staticAnalysis,
  loadingStatic,
  codebaseReport,
  loadingCodebase,
  codebaseError,
  onRunCodebaseAnalysis,
}: RepositoryAnalysisPageProps) {
  const [subTab, setSubTab] = useState<"overview" | "architecture">("overview");

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Repository Analysis</h1>
          <p className="subtitle">
            Inspect language breakdown, AST symbol maps, module dependencies, and extension points.
          </p>
        </div>
        <select
          aria-label="Select Repository for Analysis"
          value={selectedRepoId ?? ""}
          onChange={(e) => onSelectRepository(e.target.value)}
        >
          {repositories.length === 0 ? (
            <option value="">No repositories imported</option>
          ) : (
            repositories.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.primary_language ?? "Unknown"})
              </option>
            ))
          )}
        </select>
      </header>

      <div className="tab-group" role="tablist" aria-label="Analysis View">
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "overview"}
          className={`tab-button ${subTab === "overview" ? "tab-active" : ""}`}
          onClick={() => setSubTab("overview")}
        >
          Static Metadata &amp; Structure
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "architecture"}
          className={`tab-button ${subTab === "architecture" ? "tab-active" : ""}`}
          onClick={() => setSubTab("architecture")}
        >
          Codebase AST &amp; Extension Points
        </button>
      </div>

      {subTab === "overview" ? (
        <RepositoryAnalysisPanel analysis={staticAnalysis} loading={loadingStatic} />
      ) : (
        <CodebaseAnalysisPanel
          report={codebaseReport}
          loading={loadingCodebase}
          error={codebaseError}
          onRunAnalysis={onRunCodebaseAnalysis}
        />
      )}
    </div>
  );
}
