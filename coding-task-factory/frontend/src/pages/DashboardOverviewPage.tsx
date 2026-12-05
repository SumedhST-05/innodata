import { useCallback, useEffect, useState } from "react";
import { PageId } from "../components/Sidebar";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import {
  ChallengeDetail,
  DashboardMetrics,
  fetchDashboardMetrics,
  HealthResponse,
  RepositorySummary,
} from "../services/api";

interface DashboardOverviewPageProps {
  health: HealthResponse | null;
  healthLoading: boolean;
  healthError: string | null;
  repositories: RepositorySummary[];
  challenges: ChallengeDetail[];
  onNavigate: (page: PageId) => void;
  onSelectRepository: (id: string) => void;
  onSelectChallenge: (id: string) => void;
}

export function DashboardOverviewPage({
  health,
  healthLoading,
  healthError,
  repositories,
  challenges,
  onNavigate,
  onSelectRepository,
  onSelectChallenge,
}: DashboardOverviewPageProps) {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [loadingMetrics, setLoadingMetrics] = useState<boolean>(true);
  const [metricsError, setMetricsError] = useState<string | null>(null);

  const loadMetrics = useCallback(() => {
    const controller = new AbortController();
    setLoadingMetrics(true);
    setMetricsError(null);
    fetchDashboardMetrics(controller.signal)
      .then((res) => setMetrics(res))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setMetricsError(err instanceof Error ? err.message : "Failed to load dashboard metrics");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingMetrics(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadMetrics(), [loadMetrics]);

  const successRateDisplay =
    metrics?.validation_success_rate !== null && metrics?.validation_success_rate !== undefined
      ? `${metrics.validation_success_rate}%`
      : "N/A";

  const avgGenDisplay =
    metrics?.average_generation_time_ms !== null && metrics?.average_generation_time_ms !== undefined
      ? metrics.average_generation_time_ms >= 1000
        ? `${(metrics.average_generation_time_ms / 1000).toFixed(2)} s`
        : `${metrics.average_generation_time_ms} ms`
      : "N/A";

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Platform Overview</h1>
          <p className="subtitle">
            Live metrics computed directly from ingested repositories, challenges, and isolated validations.
          </p>
        </div>
        <div className="tab-actions">
          <StatusBadge
            status={
              healthLoading ? "checking" : healthError ? "offline" : health?.status ?? "unknown"
            }
          />
          <button type="button" className="refresh-button" onClick={() => loadMetrics()}>
            Refresh Metrics
          </button>
        </div>
      </header>

      {healthError && (
        <div className="alert-error" role="alert">
          Backend connection error: {healthError}
        </div>
      )}
      {metricsError && (
        <div className="alert-error" role="alert">
          {metricsError}
        </div>
      )}

      <section aria-label="Dashboard Statistics" className="stats-grid">
        <StatCard
          label="Total Repositories"
          value={loadingMetrics ? "..." : (metrics?.total_repositories ?? 0)}
          hint="Ingested codebases"
        />
        <StatCard
          label="Challenges Generated"
          value={loadingMetrics ? "..." : (metrics?.challenges_generated ?? 0)}
          hint={`${metrics?.challenges_approved ?? 0} approved · ${metrics?.challenges_pending_review ?? 0} pending`}
        />
        <StatCard
          label="Challenges Validated"
          value={loadingMetrics ? "..." : (metrics?.challenges_validated ?? 0)}
          hint={`${metrics?.validation_runs_total ?? 0} validation runs`}
        />
        <StatCard
          label="Validation Success Rate"
          value={loadingMetrics ? "..." : successRateDisplay}
          hint="Passed validation runs"
        />
        <StatCard
          label="Failed Challenges"
          value={loadingMetrics ? "..." : (metrics?.failed_challenges ?? 0)}
          hint="Failed validations or rejected"
        />
        <StatCard
          label="Avg Generation Time"
          value={loadingMetrics ? "..." : avgGenDisplay}
          hint="Observed AI generation latency"
        />
      </section>

      <div className="two-col-grid">
        <section className="panel" aria-label="Recent Repositories">
          <div className="panel-header">
            <h2>Recent Repositories</h2>
            <button
              type="button"
              className="refresh-button"
              onClick={() => onNavigate("repositories")}
            >
              Manage Repositories
            </button>
          </div>
          {repositories.length === 0 ? (
            <p className="muted-text">No repositories imported yet.</p>
          ) : (
            <ul className="repo-list">
              {repositories.slice(0, 5).map((repo) => (
                <li key={repo.id}>
                  <button
                    type="button"
                    className="repo-item"
                    onClick={() => {
                      onSelectRepository(repo.id);
                      onNavigate("repository-analysis");
                    }}
                  >
                    <div className="repo-item-top">
                      <strong>{repo.name}</strong>
                      <StatusBadge status={repo.primary_language ?? "Unknown"} />
                    </div>
                    <div className="repo-item-meta">
                      <span>{repo.source_type}</span>
                      {repo.framework && <span>· {repo.framework}</span>}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel" aria-label="Recent Challenges">
          <div className="panel-header">
            <h2>Recent Challenges</h2>
            <button
              type="button"
              className="refresh-button"
              onClick={() => onNavigate("challenge-generator")}
            >
              Generate Challenges
            </button>
          </div>
          {challenges.length === 0 ? (
            <p className="muted-text">No challenges generated yet.</p>
          ) : (
            <ul className="repo-list">
              {challenges.slice(0, 5).map((ch) => (
                <li key={ch.id}>
                  <button
                    type="button"
                    className="repo-item"
                    onClick={() => {
                      onSelectChallenge(ch.id);
                      onNavigate("challenge-details");
                    }}
                  >
                    <div className="repo-item-top">
                      <strong>{ch.title}</strong>
                      <StatusBadge status={ch.status} />
                    </div>
                    <div className="repo-item-meta">
                      <span>{ch.difficulty}</span>
                      <span>· {ch.category.replace(/_/g, " ")}</span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
