import { FormEvent, useState } from "react";
import { SourceType } from "../services/api";

interface RepositoryImportFormProps {
  importing: boolean;
  error: string | null;
  onImportSource: (payload: {
    source_type: "github_url" | "local_path";
    source: string;
    name?: string;
  }) => Promise<boolean>;
  onImportZip: (file: File, name?: string) => Promise<boolean>;
}

export function RepositoryImportForm({
  importing,
  error,
  onImportSource,
  onImportZip,
}: RepositoryImportFormProps) {
  const [sourceType, setSourceType] = useState<SourceType>("github_url");
  const [sourceValue, setSourceValue] = useState<string>("");
  const [repoName, setRepoName] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLocalError(null);

    if (sourceType === "zip_upload") {
      if (!selectedFile) {
        setLocalError("Please choose a .zip archive to upload.");
        return;
      }
      const ok = await onImportZip(selectedFile, repoName.trim() || undefined);
      if (ok) {
        setSelectedFile(null);
        setRepoName("");
      }
      return;
    }

    if (!sourceValue.trim()) {
      setLocalError(
        sourceType === "github_url"
          ? "Please enter a public GitHub repository URL."
          : "Please enter an authorized local repository directory path."
      );
      return;
    }

    const ok = await onImportSource({
      source_type: sourceType,
      source: sourceValue.trim(),
      name: repoName.trim() || undefined,
    });
    if (ok) {
      setSourceValue("");
      setRepoName("");
    }
  };

  const activeError = localError || error;

  return (
    <section className="panel" aria-label="Import Repository">
      <div className="panel-header">
        <div>
          <h2>Import Repository</h2>
          <p className="panel-subtitle">
            Ingest a codebase via GitHub URL, ZIP archive, or local workspace path.
          </p>
        </div>
      </div>

      <div className="tab-group" role="tablist" aria-label="Import Source Type">
        <button
          type="button"
          role="tab"
          aria-selected={sourceType === "github_url"}
          className={`tab-button ${sourceType === "github_url" ? "tab-active" : ""}`}
          onClick={() => {
            setSourceType("github_url");
            setLocalError(null);
          }}
        >
          GitHub URL
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={sourceType === "zip_upload"}
          className={`tab-button ${sourceType === "zip_upload" ? "tab-active" : ""}`}
          onClick={() => {
            setSourceType("zip_upload");
            setLocalError(null);
          }}
        >
          ZIP Archive
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={sourceType === "local_path"}
          className={`tab-button ${sourceType === "local_path" ? "tab-active" : ""}`}
          onClick={() => {
            setSourceType("local_path");
            setLocalError(null);
          }}
        >
          Local Path
        </button>
      </div>

      <form className="import-form" onSubmit={handleSubmit}>
        {sourceType === "zip_upload" ? (
          <label className="field">
            <span>Repository ZIP Archive</span>
            <input
              type="file"
              accept=".zip"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
            />
          </label>
        ) : (
          <label className="field">
            <span>
              {sourceType === "github_url"
                ? "Public GitHub Repository URL"
                : "Local Repository Directory Path"}
            </span>
            <input
              type="text"
              value={sourceValue}
              onChange={(e) => setSourceValue(e.target.value)}
              placeholder={
                sourceType === "github_url"
                  ? "https://github.com/owner/repository"
                  : "E:\\projects\\my-repo"
              }
            />
          </label>
        )}

        <label className="field">
          <span>Custom Display Name (optional)</span>
          <input
            type="text"
            value={repoName}
            onChange={(e) => setRepoName(e.target.value)}
            placeholder="Auto-detected from repository"
          />
        </label>

        {activeError && (
          <div className="alert-error" role="alert">
            {activeError}
          </div>
        )}

        <button type="submit" className="primary-button" disabled={importing}>
          {importing ? "Ingesting & Analyzing..." : "Import & Analyze Repository"}
        </button>
      </form>
    </section>
  );
}
