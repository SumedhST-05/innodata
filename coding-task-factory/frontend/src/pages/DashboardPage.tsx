import { useEffect, useState } from "react";
import { ChallengeGeneratorPanel } from "../components/ChallengeGeneratorPanel";
import { CodebaseAnalysisPanel } from "../components/CodebaseAnalysisPanel";
import { RepositoryAnalysisPanel } from "../components/RepositoryAnalysisPanel";
import { RepositoryImportForm } from "../components/RepositoryImportForm";
import { StatusCard } from "../components/StatusCard";
import { useHealth } from "../hooks/useHealth";
import { useRepositories } from "../hooks/useRepositories";

type InspectorTab = "overview" | "codebase" | "challenges";

export function DashboardPage() {
  const [activeTab, setActiveTab] = useState<InspectorTab>("overview");
  const { data, loading, error, refresh } = useHealth();
  const {
    repositories,
    selectedId,
    selectedAnalysis,
    codebaseReport,
    challenges,
    loadingList,
    loadingAnalysis,
    loadingCodebase,
    loadingChallenges,
    generatingChallenges,
    importing,
    listError,
    importError,
    codebaseError,
    challengeError,
    refreshRepositories,
    selectRepository,
    loadCodebaseReport,
    loadChallenges,
    generateForSelected,
    submitChallengeReview,
    importFromSource,
    importFromZip,
  } = useRepositories();

  const apiTone = loading
    ? "neutral"
    : error
      ? "error"
      : data?.status === "ok"
        ? "healthy"
        : "warning";

  const apiLabel = loading
    ? "Checking..."
    : error
      ? "Offline"
      : data?.status === "ok"
        ? "Healthy"
        : "Degraded";

  useEffect(() => {
    if (
      activeTab === "codebase" &&
      selectedId &&
      !codebaseReport &&
      !loadingCodebase &&
      !codebaseError
    ) {
      void loadCodebaseReport(false);
    }
  }, [activeTab, selectedId, codebaseReport, loadingCodebase, codebaseError, loadCodebaseReport]);

  useEffect(() => {
    if (
      activeTab === "challenges" &&
      selectedId &&
      challenges.length === 0 &&
      !loadingChallenges &&
      !challengeError
    ) {
      void loadChallenges();
    }
  }, [activeTab, selectedId, challenges.length, loadingChallenges, challengeError, loadChallenges]);

  return (
    <main className="dashboard">
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Phase 4 · AI Challenge Generator</p>
          <h1>Coding Task Factory</h1>
          <p className="subtitle">
            AI-powered coding challenge generation and sandboxed evaluation platform.
          </p>
        </div>
        <button
          type="button"
          className="refresh-button"
          onClick={() => {
            refresh();
            refreshRepositories();
          }}
          disabled={loading}
        >
          {loading ? "Refreshing..." : "Refresh Status"}
        </button>
      </header>

      {error && (
        <div className="alert-error" role="alert">
          Backend connection error: {error}
        </div>
      )}

      <div className="cards-grid">
        <StatusCard
          title="Backend API"
          statusLabel={apiLabel}
          tone={apiTone}
          details={[
            { label: "Service", value: data?.app_name ?? "Coding Task Factory" },
            { label: "Version", value: data?.version ?? "—" },
            { label: "Environment", value: data?.environment ?? "—" },
          ]}
        />

        <StatusCard
          title="Database"
          statusLabel={
            data?.database.connected ? "Connected" : loading ? "Checking..." : "Disconnected"
          }
          tone={data?.database.connected ? "healthy" : loading ? "neutral" : "error"}
          details={[
            { label: "Dialect", value: data?.database.dialect ?? "—" },
            { label: "Compatibility", value: "SQLite / PostgreSQL" },
          ]}
        />

        <StatusCard
          title="Codebase Analysis"
          statusLabel={`${repositories.length} Repositories`}
          tone="healthy"
          details={[
            { label: "AST Parsers", value: "Python AST · Tree-sitter JS/TS" },
            { label: "Outputs", value: "Modules · Endpoints · Extensions" },
          ]}
        />

        <StatusCard
          title="Challenge Generator"
          statusLabel={`${challenges.length} Tasks`}
          tone="healthy"
          details={[
            {
              label: "AI Provider",
              value: data?.ai_provider.configured
                ? data.ai_provider.provider
                : "local-grounded (standby for OpenAI)",
            },
            { label: "Review Workflow", value: "Approve / Reject Ready" },
          ]}
        />
      </div>

      <section className="workspace-grid" aria-label="Repository Workspace">
        <div className="workspace-left">
          <RepositoryImportForm
            importing={importing}
            error={importError}
            onImportSource={importFromSource}
            onImportZip={importFromZip}
          />

          <section className="panel" aria-label="Imported Repositories">
            <div className="panel-header">
              <h2>Imported Repositories</h2>
              <span className="badge badge-neutral">{repositories.length}</span>
            </div>

            {listError && (
              <div className="alert-error" role="alert">
                {listError}
              </div>
            )}

            {loadingList ? (
              <p className="muted-text">Loading repositories...</p>
            ) : repositories.length === 0 ? (
              <p className="muted-text">No repositories imported yet.</p>
            ) : (
              <ul className="repo-list">
                {repositories.map((repo) => (
                  <li key={repo.id}>
                    <button
                      type="button"
                      className={`repo-item ${selectedId === repo.id ? "repo-item-active" : ""}`}
                      onClick={() => selectRepository(repo.id)}
                    >
                      <div className="repo-item-top">
                        <strong>{repo.name}</strong>
                        <span className="badge badge-neutral">
                          {repo.primary_language ?? "Unknown"}
                        </span>
                      </div>
                      <div className="repo-item-meta">
                        <span>{repo.source_type}</span>
                        {repo.framework && <span>· {repo.framework}</span>}
                        {repo.test_framework && <span>· {repo.test_framework}</span>}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <div className="workspace-right">
          <div className="tab-group" role="tablist" aria-label="Inspector Mode">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "overview"}
              className={`tab-button ${activeTab === "overview" ? "tab-active" : ""}`}
              onClick={() => setActiveTab("overview")}
            >
              Repository Overview
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "codebase"}
              className={`tab-button ${activeTab === "codebase" ? "tab-active" : ""}`}
              onClick={() => setActiveTab("codebase")}
            >
              Architecture &amp; Extension Points
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "challenges"}
              className={`tab-button ${activeTab === "challenges" ? "tab-active" : ""}`}
              onClick={() => setActiveTab("challenges")}
            >
              Challenge Generator &amp; Review
            </button>
          </div>

          {activeTab === "overview" ? (
            <RepositoryAnalysisPanel
              analysis={selectedAnalysis}
              loading={loadingAnalysis}
            />
          ) : activeTab === "codebase" ? (
            <CodebaseAnalysisPanel
              report={codebaseReport}
              loading={loadingCodebase}
              error={codebaseError}
              onRunAnalysis={() => {
                void loadCodebaseReport(true);
              }}
            />
          ) : (
            <ChallengeGeneratorPanel
              repositoryId={selectedId}
              challenges={challenges}
              loading={loadingChallenges}
              generating={generatingChallenges}
              error={challengeError}
              onGenerate={generateForSelected}
              onReview={submitChallengeReview}
            />
          )}
        </div>
      </section>
    </main>
  );
}
