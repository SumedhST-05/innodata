import { useMemo, useState } from "react";
import { PaginationControls } from "../components/PaginationControls";
import { RepositoryImportForm } from "../components/RepositoryImportForm";
import { PageId } from "../components/Sidebar";
import { StatusBadge } from "../components/StatusBadge";
import { RepositorySummary } from "../services/api";

interface RepositoryManagementPageProps {
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  loading: boolean;
  importing: boolean;
  listError: string | null;
  importError: string | null;
  onSelectRepository: (id: string) => void;
  onNavigate: (page: PageId) => void;
  onImportSource: (payload: {
    source_type: "github_url" | "local_path";
    source: string;
    name?: string;
  }) => Promise<boolean>;
  onImportZip: (file: File, name?: string) => Promise<boolean>;
}

const PAGE_SIZE = 6;

export function RepositoryManagementPage({
  repositories,
  selectedRepoId,
  loading,
  importing,
  listError,
  importError,
  onSelectRepository,
  onNavigate,
  onImportSource,
  onImportZip,
}: RepositoryManagementPageProps) {
  const [search, setSearch] = useState("");
  const [languageFilter, setLanguageFilter] = useState("all");
  const [sourceFilter, setSourceFilter] = useState("all");
  const [page, setPage] = useState(1);

  const languages = useMemo(
    () =>
      Array.from(
        new Set(repositories.map((r) => r.primary_language).filter((x): x is string => Boolean(x)))
      ).sort(),
    [repositories]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return repositories.filter((repo) => {
      if (languageFilter !== "all" && repo.primary_language !== languageFilter) {
        return false;
      }
      if (sourceFilter !== "all" && repo.source_type !== sourceFilter) {
        return false;
      }
      if (
        q &&
        !repo.name.toLowerCase().includes(q) &&
        !(repo.framework ?? "").toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [repositories, search, languageFilter, sourceFilter]);

  const paged = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Repository Management</h1>
          <p className="subtitle">
            Import GitHub URLs, ZIP archives, or local workspaces and browse ingested codebases.
          </p>
        </div>
      </header>

      <div className="workspace-grid">
        <div className="workspace-left">
          <RepositoryImportForm
            importing={importing}
            error={importError}
            onImportSource={onImportSource}
            onImportZip={onImportZip}
          />
        </div>

        <section className="panel" aria-label="Repositories Directory">
          <div className="panel-header">
            <h2>Repositories ({filtered.length})</h2>
          </div>

          <div className="toolbar-row">
            <input
              type="search"
              aria-label="Search repositories"
              placeholder="Search name or framework..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
            <select
              aria-label="Filter by language"
              value={languageFilter}
              onChange={(e) => {
                setLanguageFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All Languages</option>
              {languages.map((lang) => (
                <option key={lang} value={lang}>
                  {lang}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by source type"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All Sources</option>
              <option value="github_url">GitHub URL</option>
              <option value="zip_upload">ZIP Upload</option>
              <option value="local_path">Local Path</option>
            </select>
          </div>

          {listError && (
            <div className="alert-error" role="alert">
              {listError}
            </div>
          )}

          {loading ? (
            <p className="muted-text">Loading repositories...</p>
          ) : paged.length === 0 ? (
            <p className="muted-text">No repositories match the current filters.</p>
          ) : (
            <ul className="repo-list">
              {paged.map((repo) => (
                <li
                  key={repo.id}
                  className={`repo-card ${selectedRepoId === repo.id ? "repo-item-active" : ""}`}
                >
                  <div className="repo-item-top">
                    <strong>{repo.name}</strong>
                    <div className="tab-actions">
                      <StatusBadge status={repo.primary_language ?? "Unknown"} />
                      <StatusBadge status={repo.status} />
                    </div>
                  </div>
                  <p className="meta-line">
                    Source: {repo.source_type}
                    {repo.framework ? ` · Framework: ${repo.framework}` : ""}
                    {repo.test_framework ? ` · Tests: ${repo.test_framework}` : ""}
                  </p>
                  {repo.modules.length > 0 && (
                    <p className="meta-line">Modules: {repo.modules.join(", ")}</p>
                  )}
                  <div className="review-actions">
                    <button
                      type="button"
                      className="refresh-button"
                      onClick={() => {
                        onSelectRepository(repo.id);
                        onNavigate("repository-analysis");
                      }}
                    >
                      View Analysis
                    </button>
                    <button
                      type="button"
                      className="primary-button"
                      onClick={() => {
                        onSelectRepository(repo.id);
                        onNavigate("challenge-generator");
                      }}
                    >
                      Generate Challenges
                    </button>
                  </div>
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
      </div>
    </div>
  );
}
