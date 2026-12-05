import { useCallback, useEffect, useState } from "react";
import { PageId, Sidebar } from "./components/Sidebar";
import { useHealth } from "./hooks/useHealth";
import { BenchmarkReportsPage } from "./pages/BenchmarkReportsPage";
import { ChallengeDetailsPage } from "./pages/ChallengeDetailsPage";
import { ChallengeGeneratorPage } from "./pages/ChallengeGeneratorPage";
import { DashboardOverviewPage } from "./pages/DashboardOverviewPage";
import { ReferenceSolutionsPage } from "./pages/ReferenceSolutionsPage";
import { RepositoryAnalysisPage } from "./pages/RepositoryAnalysisPage";
import { RepositoryManagementPage } from "./pages/RepositoryManagementPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TestManagementPage } from "./pages/TestManagementPage";
import { ValidationResultsPage } from "./pages/ValidationResultsPage";
import {
  ChallengeCategory,
  ChallengeDetail,
  ChallengeDifficulty,
  CodebaseAnalysisReport,
  fetchAllChallenges,
  fetchCodebaseAnalysis,
  fetchRepositories,
  fetchRepositoryAnalysis,
  generateChallenges,
  importRepositoryBySource,
  importRepositoryZip,
  RepositoryAnalysis,
  RepositorySummary,
  reviewChallenge,
  runCodebaseAnalysis,
} from "./services/api";

const VALID_PAGES: Set<PageId> = new Set([
  "dashboard",
  "repositories",
  "repository-analysis",
  "challenge-generator",
  "challenge-details",
  "reference-solutions",
  "test-management",
  "validation-results",
  "benchmark-reports",
  "settings",
]);

function readInitialPage(): PageId {
  const hash = window.location.hash.replace(/^#\/?/, "") as PageId;
  return VALID_PAGES.has(hash) ? hash : "dashboard";
}

export function App() {
  const [activePage, setActivePage] = useState<PageId>(readInitialPage);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const { data: health, loading: healthLoading, error: healthError } = useHealth();

  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string | null>(null);
  const [loadingRepos, setLoadingRepos] = useState(true);
  const [repoListError, setRepoListError] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);

  const [staticAnalysis, setStaticAnalysis] = useState<RepositoryAnalysis | null>(null);
  const [loadingStatic, setLoadingStatic] = useState(false);
  const [codebaseReport, setCodebaseReport] = useState<CodebaseAnalysisReport | null>(null);
  const [loadingCodebase, setLoadingCodebase] = useState(false);
  const [codebaseError, setCodebaseError] = useState<string | null>(null);

  const [challenges, setChallenges] = useState<ChallengeDetail[]>([]);
  const [selectedChallengeId, setSelectedChallengeId] = useState<string | null>(null);
  const [loadingChallenges, setLoadingChallenges] = useState(true);
  const [generatingChallenges, setGeneratingChallenges] = useState(false);
  const [challengeError, setChallengeError] = useState<string | null>(null);

  const navigate = useCallback((page: PageId) => {
    setActivePage(page);
    window.location.hash = `#/${page}`;
  }, []);

  // Load initial repositories & challenges
  useEffect(() => {
    const controller = new AbortController();

    setLoadingRepos(true);
    fetchRepositories(controller.signal)
      .then((items) => {
        setRepositories(items);
        if (items.length > 0) {
          setSelectedRepoId((prev) => prev ?? items[0].id);
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setRepoListError(err instanceof Error ? err.message : "Failed to load repositories");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingRepos(false);
        }
      });

    setLoadingChallenges(true);
    fetchAllChallenges(controller.signal)
      .then((items) => {
        setChallenges(items);
        if (items.length > 0) {
          setSelectedChallengeId((prev) => prev ?? items[0].id);
        }
      })
      .catch(() => {
        // Error surfaced per-page if needed
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingChallenges(false);
        }
      });

    return () => controller.abort();
  }, []);

  // Load static + codebase analysis for selected repository when viewing Repository Analysis
  useEffect(() => {
    if (!selectedRepoId) {
      setStaticAnalysis(null);
      setCodebaseReport(null);
      return;
    }

    const controller = new AbortController();
    setLoadingStatic(true);
    fetchRepositoryAnalysis(selectedRepoId, controller.signal)
      .then((res) => setStaticAnalysis(res))
      .catch(() => setStaticAnalysis(null))
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingStatic(false);
        }
      });

    if (activePage === "repository-analysis") {
      setLoadingCodebase(true);
      setCodebaseError(null);
      fetchCodebaseAnalysis(selectedRepoId, controller.signal)
        .then((res) => setCodebaseReport(res))
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === "AbortError") {
            return;
          }
          setCodebaseError(err instanceof Error ? err.message : "Failed to analyze codebase");
        })
        .finally(() => {
          if (!controller.signal.aborted) {
            setLoadingCodebase(false);
          }
        });
    }

    return () => controller.abort();
  }, [selectedRepoId, activePage]);

  const handleRunCodebaseAnalysis = useCallback(async () => {
    if (!selectedRepoId) {
      return;
    }
    setLoadingCodebase(true);
    setCodebaseError(null);
    try {
      const report = await runCodebaseAnalysis(selectedRepoId);
      setCodebaseReport(report);
    } catch (err: unknown) {
      setCodebaseError(err instanceof Error ? err.message : "Failed to analyze codebase");
    } finally {
      setLoadingCodebase(false);
    }
  }, [selectedRepoId]);

  const handleImportSource = useCallback(
    async (payload: {
      source_type: "github_url" | "local_path";
      source: string;
      name?: string;
    }): Promise<boolean> => {
      setImporting(true);
      setImportError(null);
      try {
        const res = await importRepositoryBySource(payload);
        setRepositories((prev) => [
          res.repository,
          ...prev.filter((r) => r.id !== res.repository.id),
        ]);
        setSelectedRepoId(res.repository.id);
        setStaticAnalysis(res.analysis);
        setCodebaseReport(null);
        return true;
      } catch (err: unknown) {
        setImportError(err instanceof Error ? err.message : "Repository import failed");
        return false;
      } finally {
        setImporting(false);
      }
    },
    []
  );

  const handleImportZip = useCallback(async (file: File, name?: string): Promise<boolean> => {
    setImporting(true);
    setImportError(null);
    try {
      const res = await importRepositoryZip(file, name);
      setRepositories((prev) => [
        res.repository,
        ...prev.filter((r) => r.id !== res.repository.id),
      ]);
      setSelectedRepoId(res.repository.id);
      setStaticAnalysis(res.analysis);
      setCodebaseReport(null);
      return true;
    } catch (err: unknown) {
      setImportError(err instanceof Error ? err.message : "ZIP upload failed");
      return false;
    } finally {
      setImporting(false);
    }
  }, []);

  const handleGenerateChallenges = useCallback(
    async (params: {
      repository_id: string;
      count: number;
      difficulty?: ChallengeDifficulty;
      category?: ChallengeCategory;
      seed?: number;
    }) => {
      setGeneratingChallenges(true);
      setChallengeError(null);
      try {
        const res = await generateChallenges(params);
        setChallenges((prev) => {
          const newIds = new Set(res.challenges.map((c) => c.id));
          return [...res.challenges, ...prev.filter((c) => !newIds.has(c.id))];
        });
        if (res.challenges.length > 0) {
          setSelectedChallengeId(res.challenges[0].id);
        }
      } catch (err: unknown) {
        setChallengeError(err instanceof Error ? err.message : "Challenge generation failed");
      } finally {
        setGeneratingChallenges(false);
      }
    },
    []
  );

  const handleReviewChallenge = useCallback(
    async (challengeId: string, decision: "approved" | "rejected", notes?: string) => {
      setChallengeError(null);
      try {
        const updated = await reviewChallenge(challengeId, decision, notes);
        setChallenges((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      } catch (err: unknown) {
        setChallengeError(err instanceof Error ? err.message : "Review failed");
      }
    },
    []
  );

  return (
    <div className="app-shell">
      <Sidebar
        activePage={activePage}
        onNavigate={navigate}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="main-content">
        <div className="mobile-topbar">
          <button
            type="button"
            className="refresh-button"
            aria-label="Toggle Navigation"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
          >
            Menu
          </button>
          <strong>Coding Task Factory</strong>
        </div>

        <main className="page-container">
          {activePage === "dashboard" && (
            <DashboardOverviewPage
              health={health}
              healthLoading={healthLoading}
              healthError={healthError}
              repositories={repositories}
              challenges={challenges}
              onNavigate={navigate}
              onSelectRepository={setSelectedRepoId}
              onSelectChallenge={setSelectedChallengeId}
            />
          )}

          {activePage === "repositories" && (
            <RepositoryManagementPage
              repositories={repositories}
              selectedRepoId={selectedRepoId}
              loading={loadingRepos}
              importing={importing}
              listError={repoListError}
              importError={importError}
              onSelectRepository={setSelectedRepoId}
              onNavigate={navigate}
              onImportSource={handleImportSource}
              onImportZip={handleImportZip}
            />
          )}

          {activePage === "repository-analysis" && (
            <RepositoryAnalysisPage
              repositories={repositories}
              selectedRepoId={selectedRepoId}
              onSelectRepository={setSelectedRepoId}
              staticAnalysis={staticAnalysis}
              loadingStatic={loadingStatic}
              codebaseReport={codebaseReport}
              loadingCodebase={loadingCodebase}
              codebaseError={codebaseError}
              onRunCodebaseAnalysis={() => void handleRunCodebaseAnalysis()}
            />
          )}

          {activePage === "challenge-generator" && (
            <ChallengeGeneratorPage
              repositories={repositories}
              selectedRepoId={selectedRepoId}
              onSelectRepository={setSelectedRepoId}
              challenges={challenges}
              loading={loadingChallenges}
              generating={generatingChallenges}
              error={challengeError}
              onGenerate={handleGenerateChallenges}
              onReview={handleReviewChallenge}
              onSelectChallenge={setSelectedChallengeId}
              onNavigate={navigate}
            />
          )}

          {activePage === "challenge-details" && (
            <ChallengeDetailsPage
              challenges={challenges}
              selectedChallengeId={selectedChallengeId}
              onSelectChallenge={setSelectedChallengeId}
              onReview={handleReviewChallenge}
              onNavigate={navigate}
            />
          )}

          {activePage === "reference-solutions" && (
            <ReferenceSolutionsPage
              challenges={challenges}
              selectedChallengeId={selectedChallengeId}
              onSelectChallenge={setSelectedChallengeId}
            />
          )}

          {activePage === "test-management" && (
            <TestManagementPage
              challenges={challenges}
              selectedChallengeId={selectedChallengeId}
              onSelectChallenge={setSelectedChallengeId}
            />
          )}

          {activePage === "validation-results" && (
            <ValidationResultsPage
              challenges={challenges}
              selectedChallengeId={selectedChallengeId}
              onSelectChallenge={setSelectedChallengeId}
            />
          )}

          {activePage === "benchmark-reports" && <BenchmarkReportsPage />}

          {activePage === "settings" && <SettingsPage />}
        </main>
      </div>
    </div>
  );
}

export default App;
