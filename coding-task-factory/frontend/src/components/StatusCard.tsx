interface StatusCardProps {
  title: string;
  statusLabel: string;
  tone: "healthy" | "warning" | "error" | "neutral";
  details: Array<{ label: string; value: string }>;
}

export function StatusCard({ title, statusLabel, tone, details }: StatusCardProps) {
  return (
    <section className="status-card" aria-label={title}>
      <div className="status-card-header">
        <h2>{title}</h2>
        <span className={`badge badge-${tone}`}>{statusLabel}</span>
      </div>
      <dl className="status-details">
        {details.map((item) => (
          <div key={item.label} className="status-detail-row">
            <dt>{item.label}</dt>
            <dd>{item.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
