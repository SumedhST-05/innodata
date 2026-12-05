import { useState } from "react";
import { FolderNode, RepositoryAnalysis } from "../services/api";

interface RepositoryAnalysisPanelProps {
  analysis: RepositoryAnalysis | null;
  loading: boolean;
}

function FolderTree({ nodes }: { nodes: FolderNode[] }) {
  if (nodes.length === 0) {
    return <p className="muted-text">No folder entries recorded.</p>;
  }

  return (
    <ul className="folder-tree">
      {nodes.map((node) => (
        <li key={node.path}>
          <span className="tree-item">
            {node.kind === "directory" ? "📁" : "📄"} {node.name}
          </span>
          {node.children.length > 0 && <FolderTree nodes={node.children} />}
        </li>
      ))}
    </ul>
  );
}

export function RepositoryAnalysisPanel({
  analysis,
  loading,
}: RepositoryAnalysisPanelProps) {
  const [showRawJson, setShowRawJson] = useState(false);

  if (loading) {
    return (
      <section className="panel" aria-label="Repository Analysis">
        <p className="muted-text">Loading repository analysis...</p>
      </section>
    );
  }

  if (!analysis) {
    return (
      <section className="panel" aria-label="Repository Analysis">
        <h2>Repository Analysis</h2>
        <p className="muted-text">
          Select an imported repository or import a new codebase to inspect its static metadata.
        </p>
      </section>
    );
  }

  return (
    <section className="panel" aria-label="Repository Analysis">
      <div className="panel-header">
        <div>
          <h2>{analysis.repository_name}</h2>
          <p className="panel-subtitle">
            {analysis.file_count} files analyzed
            {analysis.ignored_secret_files_count > 0
              ? ` · ${analysis.ignored_secret_files_count} secret file(s) excluded`
              : ""}
          </p>
        </div>
        <button
          type="button"
          className="refresh-button"
          onClick={() => setShowRawJson((prev) => !prev)}
        >
          {showRawJson ? "Structured View" : "View JSON"}
        </button>
      </div>

      {showRawJson ? (
        <pre className="json-preview">{JSON.stringify(analysis, null, 2)}</pre>
      ) : (
        <div className="analysis-sections">
          <div className="pill-row">
            <span className="pill">Language: {analysis.language ?? "Unknown"}</span>
            <span className="pill">Framework: {analysis.framework ?? "None detected"}</span>
            <span className="pill">Tests: {analysis.test_framework ?? "None detected"}</span>
          </div>

          <div className="analysis-grid">
            <div>
              <h3>Languages</h3>
              {analysis.languages.length > 0 ? (
                <ul className="compact-list">
                  {analysis.languages.map((lang) => (
                    <li key={lang.language}>
                      {lang.language} ({lang.file_count} files)
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted-text">None detected</p>
              )}
            </div>

            <div>
              <h3>Modules</h3>
              {analysis.modules.length > 0 ? (
                <ul className="compact-list">
                  {analysis.modules.map((mod) => (
                    <li key={mod}>{mod}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted-text">No nested modules detected</p>
              )}
            </div>

            <div>
              <h3>Package Managers &amp; Manifests</h3>
              <p className="meta-line">
                Managers:{" "}
                {analysis.package_managers.length > 0
                  ? analysis.package_managers.join(", ")
                  : "None"}
              </p>
              <p className="meta-line">
                Files:{" "}
                {analysis.dependency_files.length > 0
                  ? analysis.dependency_files.join(", ")
                  : "None"}
              </p>
            </div>

            <div>
              <h3>Directories</h3>
              <p className="meta-line">
                Source:{" "}
                {analysis.source_directories.length > 0
                  ? analysis.source_directories.join(", ")
                  : "Root"}
              </p>
              <p className="meta-line">
                Tests:{" "}
                {analysis.test_directories.length > 0
                  ? analysis.test_directories.join(", ")
                  : "None"}
              </p>
            </div>
          </div>

          {analysis.git_metadata.is_git_repo && (
            <div className="git-box">
              <h3>Git Metadata</h3>
              <p className="meta-line">
                Branch: <strong>{analysis.git_metadata.branch ?? "unknown"}</strong> · Commit:{" "}
                <code>{analysis.git_metadata.short_sha ?? "—"}</code>
                {analysis.git_metadata.commit_message
                  ? ` — ${analysis.git_metadata.commit_message}`
                  : ""}
              </p>
            </div>
          )}

          {analysis.readme_summary && (
            <div>
              <h3>{analysis.readme_file ?? "README"}</h3>
              <pre className="readme-preview">{analysis.readme_summary}</pre>
            </div>
          )}

          <div>
            <h3>Folder Structure</h3>
            <FolderTree nodes={analysis.folder_structure} />
          </div>
        </div>
      )}
    </section>
  );
}
