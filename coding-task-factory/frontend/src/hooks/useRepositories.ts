import { useCallback, useEffect, useState } from "react";
import {
  ChallengeCategory,
  ChallengeDetail,
  ChallengeDifficulty,
  CodebaseAnalysisReport,
  fetchChallenges,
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
} from "../services/api";

export interface UseRepositoriesResult {
  repositories: RepositorySummary[];
  selectedId: string | null;
  selectedAnalysis: RepositoryAnalysis | null;
  codebaseReport: CodebaseAnalysisReport | null;
  challenges: ChallengeDetail[];
  loadingList: boolean;
  loadingAnalysis: boolean;
  loadingCodebase: boolean;
  loadingChallenges: boolean;
  generatingChallenges: boolean;
  importing: boolean;
  listError: string | null;
  importError: string | null;
  codebaseError: string | null;
  challengeError: string | null;
  refreshRepositories: () => void;
  selectRepository: (id: string) => void;
  loadCodebaseReport: (forceRefresh?: boolean) => Promise<void>;
  loadChallenges: () => Promise<void>;
  generateForSelected: (params: {
    count: number;
    difficulty?: ChallengeDifficulty;
    category?: ChallengeCategory;
    seed?: number;
  }) => Promise<void>;
  submitChallengeReview: (
    challengeId: string,
    decision: "approved" | "rejected",
    notes?: string
  ) => Promise<void>;
  importFromSource: (payload: {
    source_type: "github_url" | "local_path";
    source: string;
    name?: string;
  }) => Promise<boolean>;
  importFromZip: (file: File, name?: string) => Promise<boolean>;
}

export function useRepositories(): UseRepositoriesResult {
  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedAnalysis, setSelectedAnalysis] = useState<RepositoryAnalysis | null>(null);
  const [codebaseReport, setCodebaseReport] = useState<CodebaseAnalysisReport | null>(null);
  const [challenges, setChallenges] = useState<ChallengeDetail[]>([]);
  const [loadingList, setLoadingList] = useState<boolean>(true);
  const [loadingAnalysis, setLoadingAnalysis] = useState<boolean>(false);
  const [loadingCodebase, setLoadingCodebase] = useState<boolean>(false);
  const [loadingChallenges, setLoadingChallenges] = useState<boolean>(false);
  const [generatingChallenges, setGeneratingChallenges] = useState<boolean>(false);
  const [importing, setImporting] = useState<boolean>(false);
  const [listError, setListError] = useState<string | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [codebaseError, setCodebaseError] = useState<string | null>(null);
  const [challengeError, setChallengeError] = useState<string | null>(null);
  const [nonce, setNonce] = useState<number>(0);

  const refreshRepositories = useCallback(() => {
    setNonce((prev) => prev + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingList(true);
    setListError(null);

    fetchRepositories(controller.signal)
      .then((items) => {
        setRepositories(items);
        if (items.length > 0 && !selectedId) {
          setSelectedId(items[0].id);
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setListError(err instanceof Error ? err.message : "Unable to load repositories");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingList(false);
        }
      });

    return () => controller.abort();
  }, [nonce]);

  useEffect(() => {
    if (!selectedId) {
      setSelectedAnalysis(null);
      setCodebaseReport(null);
      setChallenges([]);
      return;
    }

    const controller = new AbortController();
    setLoadingAnalysis(true);
    setCodebaseReport(null);
    setCodebaseError(null);
    setChallenges([]);
    setChallengeError(null);

    fetchRepositoryAnalysis(selectedId, controller.signal)
      .then((analysis) => {
        setSelectedAnalysis(analysis);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setListError(err instanceof Error ? err.message : "Unable to load repository analysis");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingAnalysis(false);
        }
      });

    return () => controller.abort();
  }, [selectedId]);

  const selectRepository = useCallback((id: string) => {
    setSelectedId(id);
  }, []);

  const loadCodebaseReport = useCallback(
    async (forceRefresh = false): Promise<void> => {
      if (!selectedId) {
        return;
      }
      setLoadingCodebase(true);
      setCodebaseError(null);
      try {
        const report = forceRefresh
          ? await runCodebaseAnalysis(selectedId)
          : await fetchCodebaseAnalysis(selectedId);
        setCodebaseReport(report);
      } catch (err: unknown) {
        setCodebaseError(
          err instanceof Error ? err.message : "Unable to analyze repository architecture"
        );
      } finally {
        setLoadingCodebase(false);
      }
    },
    [selectedId]
  );

  const loadChallenges = useCallback(async (): Promise<void> => {
    if (!selectedId) {
      return;
    }
    setLoadingChallenges(true);
    setChallengeError(null);
    try {
      const items = await fetchChallenges(selectedId);
      setChallenges(items);
    } catch (err: unknown) {
      setChallengeError(
        err instanceof Error ? err.message : "Unable to load challenges"
      );
    } finally {
      setLoadingChallenges(false);
    }
  }, [selectedId]);

  const generateForSelected = useCallback(
    async (params: {
      count: number;
      difficulty?: ChallengeDifficulty;
      category?: ChallengeCategory;
      seed?: number;
    }): Promise<void> => {
      if (!selectedId) {
        return;
      }
      setGeneratingChallenges(true);
      setChallengeError(null);
      try {
        const res = await generateChallenges({
          repository_id: selectedId,
          ...params,
        });
        setChallenges((prev) => {
          const newIds = new Set(res.challenges.map((c) => c.id));
          return [...res.challenges, ...prev.filter((c) => !newIds.has(c.id))];
        });
      } catch (err: unknown) {
        setChallengeError(
          err instanceof Error ? err.message : "Failed to generate challenges"
        );
      } finally {
        setGeneratingChallenges(false);
      }
    },
    [selectedId]
  );

  const submitChallengeReview = useCallback(
    async (
      challengeId: string,
      decision: "approved" | "rejected",
      notes?: string
    ): Promise<void> => {
      setChallengeError(null);
      try {
        const updated = await reviewChallenge(challengeId, decision, notes);
        setChallenges((prev) =>
          prev.map((item) => (item.id === updated.id ? updated : item))
        );
      } catch (err: unknown) {
        setChallengeError(
          err instanceof Error ? err.message : "Failed to submit challenge review"
        );
      }
    },
    []
  );

  const importFromSource = useCallback(
    async (payload: {
      source_type: "github_url" | "local_path";
      source: string;
      name?: string;
    }): Promise<boolean> => {
      setImporting(true);
      setImportError(null);
      try {
        const result = await importRepositoryBySource(payload);
        setRepositories((prev) => [
          result.repository,
          ...prev.filter((item) => item.id !== result.repository.id),
        ]);
        setSelectedId(result.repository.id);
        setSelectedAnalysis(result.analysis);
        setCodebaseReport(null);
        setChallenges([]);
        return true;
      } catch (err: unknown) {
        setImportError(err instanceof Error ? err.message : "Import failed");
        return false;
      } finally {
        setImporting(false);
      }
    },
    []
  );

  const importFromZip = useCallback(async (file: File, name?: string): Promise<boolean> => {
    setImporting(true);
    setImportError(null);
    try {
      const result = await importRepositoryZip(file, name);
      setRepositories((prev) => [
        result.repository,
        ...prev.filter((item) => item.id !== result.repository.id),
      ]);
      setSelectedId(result.repository.id);
      setSelectedAnalysis(result.analysis);
      setCodebaseReport(null);
      setChallenges([]);
      return true;
    } catch (err: unknown) {
      setImportError(err instanceof Error ? err.message : "ZIP upload failed");
      return false;
    } finally {
      setImporting(false);
    }
  }, []);

  return {
    repositories,
    selectedId,
    selectedAnalysis,
    codebaseReport,
    challenges,
    loadingList,
    loadingAnalysis,
    loadingCodebase,
    loadingChallenges,
    generatingChallenges,
    importing,
    listError,
    importError,
    codebaseError,
    challengeError,
    refreshRepositories,
    selectRepository,
    loadCodebaseReport,
    loadChallenges,
    generateForSelected,
    submitChallengeReview,
    importFromSource,
    importFromZip,
  };
}
