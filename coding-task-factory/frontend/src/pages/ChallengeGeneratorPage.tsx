import { FormEvent, useMemo, useState } from "react";
import { PaginationControls } from "../components/PaginationControls";
import { PageId } from "../components/Sidebar";
import { StatusBadge } from "../components/StatusBadge";
import {
  ChallengeCategory,
  ChallengeDetail,
  ChallengeDifficulty,
  RepositorySummary,
} from "../services/api";

interface ChallengeGeneratorPageProps {
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  onSelectRepository: (id: string) => void;
  challenges: ChallengeDetail[];
  loading: boolean;
  generating: boolean;
  error: string | null;
  onGenerate: (params: {
    repository_id: string;
    count: number;
    difficulty?: ChallengeDifficulty;
    category?: ChallengeCategory;
    seed?: number;
  }) => Promise<void>;
  onReview: (challengeId: string, decision: "approved" | "rejected") => Promise<void>;
  onSelectChallenge: (id: string) => void;
  onNavigate: (page: PageId) => void;
}

const CATEGORIES: Array<{ value: ChallengeCategory; label: string }> = [
  { value: "backend_development", label: "Backend Development" },
  { value: "frontend_development", label: "Frontend Development" },
  { value: "api_development", label: "API Development" },
  { value: "database_development", label: "Database Development" },
  { value: "bug_fixing", label: "Bug Fixing" },
  { value: "refactoring", label: "Refactoring" },
  { value: "performance_optimization", label: "Performance Optimization" },
  { value: "security_improvements", label: "Security Improvements" },
  { value: "integration_development", label: "Integration Development" },
];

const PAGE_SIZE = 6;

export function ChallengeGeneratorPage({
  repositories,
  selectedRepoId,
  onSelectRepository,
  challenges,
  loading,
  generating,
  error,
  onGenerate,
  onReview,
  onSelectChallenge,
  onNavigate,
}: ChallengeGeneratorPageProps) {
  const [count, setCount] = useState(3);
  const [difficulty, setDifficulty] = useState("auto");
  const [category, setCategory] = useState("diverse");
  const [seed, setSeed] = useState(42);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [diffFilter, setDiffFilter] = useState("all");
  const [page, setPage] = useState(1);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return challenges.filter((ch) => {
      if (statusFilter !== "all" && ch.status !== statusFilter) {
        return false;
      }
      if (diffFilter !== "all" && ch.difficulty !== diffFilter) {
        return false;
      }
      if (
        q &&
        !ch.title.toLowerCase().includes(q) &&
        !ch.relevant_modules.some((m) => m.toLowerCase().includes(q))
      ) {
        return false;
      }
      return true;
    });
  }, [challenges, search, statusFilter, diffFilter]);

  const paged = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedRepoId) {
      return;
    }
    await onGenerate({
      repository_id: selectedRepoId,
      count,
      difficulty: difficulty === "auto" ? undefined : (difficulty as ChallengeDifficulty),
      category: category === "diverse" ? undefined : (category as ChallengeCategory),
      seed,
    });
  };

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Challenge Generator</h1>
          <p className="subtitle">
            Generate repository-grounded engineering tasks and triage review decisions.
          </p>
        </div>
      </header>

      <section className="panel" aria-label="Generate Challenges Form">
        <form className="generator-controls" onSubmit={handleSubmit}>
          <label className="field">
            <span>Target Repository</span>
            <select
              value={selectedRepoId ?? ""}
              onChange={(e) => onSelectRepository(e.target.value)}
            >
              {repositories.length === 0 ? (
                <option value="">Import a repository first</option>
              ) : (
                repositories.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))
              )}
            </select>
          </label>

          <label className="field">
            <span>Count</span>
            <input
              type="number"
              min={1}
              max={20}
              value={count}
              onChange={(e) => setCount(Math.max(1, Math.min(20, Number(e.target.value) || 1)))}
            />
          </label>

          <label className="field">
            <span>Difficulty</span>
            <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
              <option value="auto">Auto (Mix)</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </label>

          <label className="field">
            <span>Category</span>
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="diverse">Diverse Mix</option>
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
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

          <button
            type="submit"
            className="primary-button"
            disabled={generating || !selectedRepoId}
          >
            {generating ? "Generating..." : "Generate Challenges"}
          </button>
        </form>

        {error && (
          <div className="alert-error" role="alert">
            {error}
          </div>
        )}
      </section>

      <section className="panel" aria-label="Generated Challenges Catalog">
        <div className="panel-header">
          <h2>Challenges ({filtered.length})</h2>
        </div>

        <div className="toolbar-row">
          <input
            type="search"
            aria-label="Search challenges"
            placeholder="Search title or module..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">All Statuses</option>
            <option value="pending_review">Pending Review</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
          <select
            aria-label="Filter by difficulty"
            value={diffFilter}
            onChange={(e) => {
              setDiffFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">All Difficulties</option>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
        </div>

        {loading ? (
          <p className="muted-text">Loading challenges...</p>
        ) : paged.length === 0 ? (
          <p className="muted-text">No challenges match the current filters.</p>
        ) : (
          <ul className="repo-list">
            {paged.map((ch) => (
              <li key={ch.id} className="repo-card">
                <div className="repo-item-top">
                  <strong>{ch.title}</strong>
                  <div className="tab-actions">
                    <StatusBadge status={ch.difficulty} />
                    <StatusBadge status={ch.status} />
                  </div>
                </div>
                <p className="meta-line">
                  {ch.category.replace(/_/g, " ")} · {ch.programming_language} · Modules:{" "}
                  {ch.relevant_modules.join(", ")}
                </p>
                <div className="review-actions">
                  <button
                    type="button"
                    className="refresh-button"
                    onClick={() => {
                      onSelectChallenge(ch.id);
                      onNavigate("challenge-details");
                    }}
                  >
                    Open Details
                  </button>
                  <button
                    type="button"
                    className="approve-button"
                    onClick={() => void onReview(ch.id, "approved")}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    className="reject-button"
                    onClick={() => void onReview(ch.id, "rejected")}
                  >
                    Reject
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
  );
}
