import { useState } from "react";
import { PageId } from "../components/Sidebar";
import { StatusBadge } from "../components/StatusBadge";
import { ChallengeDetail } from "../services/api";

interface ChallengeDetailsPageProps {
  challenges: ChallengeDetail[];
  selectedChallengeId: string | null;
  onSelectChallenge: (id: string) => void;
  onReview: (
    challengeId: string,
    decision: "approved" | "rejected",
    notes?: string
  ) => Promise<void>;
  onNavigate: (page: PageId) => void;
}

export function ChallengeDetailsPage({
  challenges,
  selectedChallengeId,
  onSelectChallenge,
  onReview,
  onNavigate,
}: ChallengeDetailsPageProps) {
  const [notes, setNotes] = useState("");
  const [showPrompt, setShowPrompt] = useState(false);

  const challenge =
    challenges.find((c) => c.id === selectedChallengeId) ?? challenges[0] ?? null;

  return (
    <div className="page-stack">
      <header className="page-header">
        <div>
          <h1>Challenge Details</h1>
          <p className="subtitle">
            Review requirements, acceptance criteria, edge cases, and prompt traceability.
          </p>
        </div>
        <select
          aria-label="Select Challenge"
          value={challenge?.id ?? ""}
          onChange={(e) => onSelectChallenge(e.target.value)}
        >
          {challenges.length === 0 ? (
            <option value="">No challenges generated</option>
          ) : (
            challenges.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title} ({c.status})
              </option>
            ))
          )}
        </select>
      </header>

      {!challenge ? (
        <section className="panel">
          <p className="muted-text">
            No challenge selected. Generate a challenge in Challenge Generator first.
          </p>
        </section>
      ) : (
        <section className="panel" aria-label="Challenge Specification">
          <div className="panel-header">
            <div>
              <h2>{challenge.title}</h2>
              <p className="panel-subtitle">
                ID: <code>{challenge.id}</code> · {challenge.programming_language} ·{" "}
                {challenge.category.replace(/_/g, " ")}
              </p>
            </div>
            <div className="tab-actions">
              <StatusBadge status={challenge.difficulty} />
              <StatusBadge status={challenge.status} />
            </div>
          </div>

          <div className="analysis-sections">
            <div>
              <h3>Problem Statement</h3>
              <p className="meta-line">{challenge.problem_statement}</p>
            </div>

            <div>
              <h3>Business Context</h3>
              <p className="meta-line">{challenge.business_context}</p>
            </div>

            <div className="pill-row">
              {challenge.relevant_modules.map((m) => (
                <span key={m} className="pill">
                  Module: {m}
                </span>
              ))}
              {challenge.files_likely_to_modify.map((f) => (
                <span key={f} className="pill">
                  Target File: {f}
                </span>
              ))}
            </div>

            <div className="analysis-grid">
              <div>
                <h3>Functional Requirements</h3>
                <ul className="compact-list">
                  {challenge.functional_requirements.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>

              <div>
                <h3>Non-Functional Requirements</h3>
                <ul className="compact-list">
                  {challenge.non_functional_requirements.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>

              <div>
                <h3>Acceptance Criteria</h3>
                <ul className="compact-list">
                  {challenge.acceptance_criteria.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>

              <div>
                <h3>Edge Cases</h3>
                <ul className="compact-list">
                  {challenge.edge_cases.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div>
              <h3>Expected Behavior</h3>
              <p className="meta-line">{challenge.expected_behavior}</p>
            </div>

            <div>
              <h3>Testing Requirements</h3>
              <ul className="compact-list">
                {challenge.testing_requirements.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>

            <div className="git-box">
              <h3>Review Decision</h3>
              <label className="field">
                <span>Review Notes</span>
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder={challenge.review_notes ?? "Optional feedback..."}
                />
              </label>
              <div className="review-actions">
                <button
                  type="button"
                  className="approve-button"
                  onClick={() => void onReview(challenge.id, "approved", notes)}
                >
                  Approve Challenge
                </button>
                <button
                  type="button"
                  className="reject-button"
                  onClick={() => void onReview(challenge.id, "rejected", notes)}
                >
                  Reject Challenge
                </button>
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => onNavigate("reference-solutions")}
                >
                  Go to Reference Solutions
                </button>
                <a
                  className="refresh-button"
                  href={`/api/challenges/${encodeURIComponent(challenge.id)}/export`}
                  download
                >
                  Export Candidate Package (.zip)
                </a>
                <button
                  type="button"
                  className="refresh-button"
                  onClick={() => setShowPrompt((p) => !p)}
                >
                  {showPrompt ? "Hide Prompt Metadata" : "Show Prompt Metadata"}
                </button>
              </div>
            </div>

            {showPrompt && (
              <pre className="json-preview">
                {JSON.stringify(
                  {
                    ai_provider: challenge.ai_provider,
                    ai_model: challenge.ai_model,
                    generation_params: challenge.generation_params,
                    prompt_text: challenge.prompt_text,
                  },
                  null,
                  2
                )}
              </pre>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
