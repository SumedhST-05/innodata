export type PageId =
  | "dashboard"
  | "repositories"
  | "repository-analysis"
  | "challenge-generator"
  | "challenge-details"
  | "reference-solutions"
  | "test-management"
  | "validation-results"
  | "benchmark-reports"
  | "settings";

export const NAV_ITEMS: Array<{ id: PageId; label: string; group: string }> = [
  { id: "dashboard", label: "Dashboard", group: "Overview" },
  { id: "repositories", label: "Repository Management", group: "Ingestion & Analysis" },
  { id: "repository-analysis", label: "Repository Analysis", group: "Ingestion & Analysis" },
  { id: "challenge-generator", label: "Challenge Generator", group: "Challenges" },
  { id: "challenge-details", label: "Challenge Details", group: "Challenges" },
  { id: "reference-solutions", label: "Reference Solutions", group: "Verification" },
  { id: "test-management", label: "Test Management", group: "Verification" },
  { id: "validation-results", label: "Validation Results", group: "Verification" },
  { id: "benchmark-reports", label: "Benchmark Reports", group: "Insights" },
  { id: "settings", label: "Settings", group: "System" },
];

interface SidebarProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  activePage,
  onNavigate,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  return (
    <aside
      className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}
      aria-label="Sidebar Navigation"
    >
      <div className="sidebar-brand">
        <span className="eyebrow">Platform v0.1</span>
        <h2>Coding Task Factory</h2>
      </div>

      <nav aria-label="Main Navigation" className="sidebar-nav">
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`nav-link ${activePage === item.id ? "nav-link-active" : ""}`}
            aria-current={activePage === item.id ? "page" : undefined}
            onClick={() => {
              onNavigate(item.id);
              onCloseMobile();
            }}
          >
            <span>{item.label}</span>
          </button>
        ))}
      </nav>
    </aside>
  );
}
