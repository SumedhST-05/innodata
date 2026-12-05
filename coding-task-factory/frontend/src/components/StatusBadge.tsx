interface StatusBadgeProps {
  status: string;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const norm = status.toLowerCase();
  const tone =
    norm === "passed" ||
    norm === "validated" ||
    norm === "approved" ||
    norm === "ok" ||
    norm === "ready" ||
    norm === "connected"
      ? "healthy"
      : norm === "partially_passed" ||
          norm === "pending_review" ||
          norm === "medium" ||
          norm === "skipped" ||
          norm === "degraded"
        ? "warning"
        : norm === "failed" ||
            norm === "rejected" ||
            norm === "execution_error" ||
            norm === "invalid_challenge" ||
            norm === "error" ||
            norm === "offline" ||
            norm === "hard"
          ? "error"
          : "neutral";

  return <span className={`badge badge-${tone}`}>{status.replace(/_/g, " ")}</span>;
}
