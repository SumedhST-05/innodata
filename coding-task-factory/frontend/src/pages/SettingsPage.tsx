import { useCallback, useEffect, useState } from "react";
import { StatusBadge } from "../components/StatusBadge";
import { fetchRuntimeSettings, SafeRuntimeSettings } from "../services/api";

export function SettingsPage() {
  const [settings, setSettings] = useState<SafeRuntimeSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSettings = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchRuntimeSettings(controller.signal)
      .then((res) => setSettings(res))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load runtime settings");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadSettings(), [loadSettings]);

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Settings &amp; Environment</h1>
          <p className="subtitle">
            Sanitized platform configuration, AI provider status, and Docker sandbox resource limits.
          </p>
        </div>
        <button type="button" className="refresh-button" onClick={() => loadSettings()}>
          Refresh Settings
        </button>
      </header>

      {error && (
        <div className="alert-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <section className="panel">
          <p className="muted-text">Loading runtime configuration...</p>
        </section>
      ) : settings ? (
        <div className="analysis-grid">
          <section className="panel">
            <div className="panel-header">
              <h2>Application &amp; Database</h2>
              <StatusBadge status={settings.database_connected ? "connected" : "offline"} />
            </div>
            <dl className="status-details">
              <div className="status-detail-row">
                <dt>Application</dt>
                <dd>{settings.app_name} v{settings.app_version}</dd>
              </div>
              <div className="status-detail-row">
                <dt>Environment</dt>
                <dd>{settings.app_env}</dd>
              </div>
              <div className="status-detail-row">
                <dt>Database Dialect</dt>
                <dd>{settings.database_dialect}</dd>
              </div>
            </dl>
          </section>

          <section className="panel">
            <div className="panel-header">
              <h2>AI Provider</h2>
              <StatusBadge status={settings.ai_api_key_configured ? "validated" : "pending"} />
            </div>
            <dl className="status-details">
              <div className="status-detail-row">
                <dt>Provider</dt>
                <dd>{settings.ai_provider}</dd>
              </div>
              <div className="status-detail-row">
                <dt>Model</dt>
                <dd>{settings.ai_model}</dd>
              </div>
              <div className="status-detail-row">
                <dt>API Key Configured</dt>
                <dd>{settings.ai_api_key_configured ? "Yes (redacted)" : "No (using local-grounded)"}</dd>
              </div>
            </dl>
          </section>

          <section className="panel">
            <div className="panel-header">
              <h2>Docker Sandbox</h2>
              <StatusBadge status={settings.docker_available ? "ready" : "offline"} />
            </div>
            <dl className="status-details">
              <div className="status-detail-row">
                <dt>Sandbox Image</dt>
                <dd>{settings.docker_sandbox_image}</dd>
              </div>
              <div className="status-detail-row">
                <dt>CPU / Memory</dt>
                <dd>{settings.sandbox_cpu_limit} CPU · {settings.sandbox_memory_limit}</dd>
              </div>
              <div className="status-detail-row">
                <dt>PIDs / Timeout</dt>
                <dd>{settings.sandbox_pids_limit} PIDs · {settings.sandbox_timeout_seconds}s</dd>
              </div>
              <div className="status-detail-row">
                <dt>Non-root User</dt>
                <dd>{settings.sandbox_user}</dd>
              </div>
            </dl>
          </section>

          <section className="panel">
            <div className="panel-header">
              <h2>Ingestion Limits</h2>
              <StatusBadge status={settings.allow_local_repo_import ? "ready" : "restricted"} />
            </div>
            <dl className="status-details">
              <div className="status-detail-row">
                <dt>Local Path Import</dt>
                <dd>{settings.allow_local_repo_import ? "Enabled" : "Disabled"}</dd>
              </div>
              <div className="status-detail-row">
                <dt>Max Upload Size</dt>
                <dd>{Math.round(settings.max_upload_size_bytes / (1024 * 1024))} MB</dd>
              </div>
              <div className="status-detail-row">
                <dt>Max Extracted Size</dt>
                <dd>{Math.round(settings.max_extracted_size_bytes / (1024 * 1024))} MB</dd>
              </div>
              <div className="status-detail-row">
                <dt>Max Archive Files</dt>
                <dd>{settings.max_archive_files}</dd>
              </div>
            </dl>
          </section>
        </div>
      ) : null}
    </div>
  );
}
