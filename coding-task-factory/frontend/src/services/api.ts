export interface HealthResponse {
  status: "ok" | "degraded";
  app_name: string;
  version: string;
  environment: string;
  timestamp: string;
  database: {
    connected: boolean;
    dialect: string;
  };
  ai_provider: {
    provider: string;
    configured: boolean;
  };
}

export type SourceType = "github_url" | "zip_upload" | "local_path";

export interface GitMetadata {
  is_git_repo: boolean;
  branch: string | null;
  commit_sha: string | null;
  short_sha: string | null;
  commit_timestamp: string | null;
  commit_message: string | null;
  remote_url: string | null;
}

export interface LanguageStat {
  language: string;
  file_count: number;
  bytes: number;
}

export interface FolderNode {
  name: string;
  path: string;
  kind: "directory" | "file";
  children: FolderNode[];
}

export interface RepositoryAnalysis {
  repository_name: string;
  language: string | null;
  framework: string | null;
  test_framework: string | null;
  modules: string[];
  languages: LanguageStat[];
  frameworks: string[];
  package_managers: string[];
  dependency_files: string[];
  test_frameworks: string[];
  source_directories: string[];
  test_directories: string[];
  folder_structure: FolderNode[];
  readme_file: string | null;
  readme_summary: string | null;
  git_metadata: GitMetadata;
  file_count: number;
  ignored_secret_files_count: number;
}

export interface RepositorySummary {
  id: string;
  name: string;
  source_type: SourceType;
  source_location: string;
  status: string;
  primary_language: string | null;
  framework: string | null;
  test_framework: string | null;
  modules: string[];
  created_at: string;
  updated_at: string;
}

export interface RepositoryImportResponse {
  repository: RepositorySummary;
  analysis: RepositoryAnalysis;
}

export interface ModuleAnalysis {
  name: string;
  files: string[];
  functions: string[];
  classes: string[];
  dependencies: string[];
  dependents: string[];
  external_dependencies: string[];
  endpoints_count: number;
  models_count: number;
  test_files: string[];
}

export interface ModuleDependencyEdge {
  source_module: string;
  target_module: string;
  import_count: number;
}

export interface ApiEndpointInfo {
  method: string;
  path: string;
  handler: string;
  file: string;
  line: number;
  framework: string | null;
}

export interface DatabaseModelInfo {
  name: string;
  file: string;
  line: number;
  orm: string | null;
  bases: string[];
  fields: string[];
}

export interface DiscoveredTestFile {
  file: string;
  framework: string | null;
  test_cases: string[];
  target_modules: string[];
}

export interface ExtensionOpportunity {
  module: string;
  suggestion: string;
  rationale: string;
  complexity: "low" | "medium" | "high";
  target_files: string[];
  required_tests: string[];
}

export interface FileModificationHint {
  file: string;
  module: string;
  reason: string;
}

export interface CompatibleInterface {
  kind: "api_endpoint" | "class" | "function" | "database_model";
  identifier: string;
  file: string;
  reason: string;
}

export interface RiskyModification {
  target: string;
  severity: "low" | "medium" | "high";
  reason: string;
}

export interface TestCoverageSummary {
  total_test_files: number;
  total_test_cases: number;
  covered_modules: string[];
  uncovered_modules: string[];
  module_coverage_ratio: number;
}

export interface CodebaseAnalysisReport {
  repository_id: string;
  repository_name: string;
  primary_language: string | null;
  analyzed_at: string;
  indexed_files_count: number;
  modules: ModuleAnalysis[];
  dependency_map: ModuleDependencyEdge[];
  external_dependencies: string[];
  api_endpoints: ApiEndpointInfo[];
  database_models: DatabaseModelInfo[];
  existing_tests: DiscoveredTestFile[];
  test_coverage: TestCoverageSummary;
  extension_opportunities: ExtensionOpportunity[];
  files_likely_to_modify: FileModificationHint[];
  compatible_interfaces: CompatibleInterface[];
  risky_modifications: RiskyModification[];
}

export type ChallengeDifficulty = "easy" | "medium" | "hard";

export type ChallengeCategory =
  | "backend_development"
  | "frontend_development"
  | "api_development"
  | "database_development"
  | "bug_fixing"
  | "refactoring"
  | "performance_optimization"
  | "security_improvements"
  | "integration_development";

export type ChallengeReviewStatus = "pending_review" | "approved" | "rejected";

export interface ChallengeDetail {
  id: string;
  repository_id: string;
  title: string;
  problem_statement: string;
  business_context: string;
  difficulty: ChallengeDifficulty;
  category: ChallengeCategory;
  programming_language: string;
  relevant_modules: string[];
  files_likely_to_modify: string[];
  functional_requirements: string[];
  non_functional_requirements: string[];
  acceptance_criteria: string[];
  expected_behavior: string;
  edge_cases: string[];
  testing_requirements: string[];
  status: ChallengeReviewStatus;
  review_notes: string | null;
  reviewed_at: string | null;
  ai_provider: string;
  ai_model: string;
  system_prompt: string;
  prompt_text: string;
  generation_params: Record<string, unknown>;
  content_fingerprint: string;
  created_at: string;
  updated_at: string;
}

export interface ChallengeGeneratePayload {
  repository_id: string;
  count: number;
  difficulty?: ChallengeDifficulty;
  category?: ChallengeCategory;
  seed?: number;
}

export interface ChallengeGenerationResponse {
  repository_id: string;
  requested_count: number;
  generated_count: number;
  skipped_duplicates: number;
  challenges: ChallengeDetail[];
}

export interface CommandCheckResult {
  name: string;
  status: "passed" | "failed" | "skipped";
  command: string;
  exit_code: number | null;
  duration_ms: number;
  stdout: string;
  stderr: string;
  detail: string;
}

export interface ExecutionResultsSummary {
  isolation_mode: string;
  syntax_check: CommandCheckResult;
  lint_check: CommandCheckResult;
  baseline_tests: CommandCheckResult;
  feature_tests: CommandCheckResult;
}

export interface UnintendedChangeWarning {
  file: string;
  reason: string;
}

export interface ReferenceSolutionReport {
  id: string;
  challenge_id: string;
  repository_id: string;
  status: "validated" | "failed";
  workspace_path: string;
  base_commit_sha: string | null;
  changed_files: string[];
  added_functions: string[];
  modified_functions: string[];
  unintended_changes: UnintendedChangeWarning[];
  patch_summary: string;
  git_patch: string;
  execution_results: ExecutionResultsSummary;
  known_limitations: string[];
  error_message: string | null;
  ai_provider: string;
  ai_model: string;
  implementation_metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface GeneratedTestFileSpec {
  category: "public" | "hidden" | "regression";
  path: string;
  framework: string;
  test_names: string[];
  content: string | null;
}

export interface RequirementTestMapping {
  requirement_index: number;
  requirement: string;
  test_category: "public" | "hidden" | "regression";
  test_file: string;
  test_names: string[];
}

export interface SuiteExecutionResult {
  category: "public" | "hidden" | "regression";
  status: "passed" | "failed" | "skipped";
  exit_code: number | null;
  passed_count: number;
  failed_count: number;
  duration_ms: number;
  detail: string;
}

export interface TestSuiteReport {
  id: string;
  challenge_id: string;
  repository_id: string;
  status: "validated" | "failed";
  test_framework: string;
  hidden_tests_isolated: boolean;
  public_tests_dir: string;
  hidden_tests_dir: string | null;
  regression_tests_dir: string;
  public_test_files: GeneratedTestFileSpec[];
  hidden_test_files: GeneratedTestFileSpec[];
  regression_test_files: GeneratedTestFileSpec[];
  requirement_mappings: RequirementTestMapping[];
  scenarios_covered: string[];
  coverage_report: {
    measured: boolean;
    total_statements: number;
    covered_statements: number;
    coverage_percent: number;
    detail: string;
  };
  reference_execution: {
    public: SuiteExecutionResult;
    hidden: SuiteExecutionResult;
    regression: SuiteExecutionResult;
  };
  mutation_verification: {
    starter_feature_tests_failed: boolean;
    starter_regression_tests_passed: boolean;
    buggy_mutant_detected: boolean;
    mutant_exit_code: number | null;
  };
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export type ValidationOverallStatus =
  | "passed"
  | "failed"
  | "partially_passed"
  | "invalid_challenge"
  | "execution_error";

export interface StageExecutionLog {
  stage: string;
  status: "passed" | "failed" | "skipped" | "error";
  isolated_container: boolean;
  container_name: string;
  command: string;
  exit_code: number | null;
  passed_count: number;
  failed_count: number;
  duration_ms: number;
  timed_out: boolean;
  stdout: string;
  stderr: string;
  detail: string;
}

export interface ValidationReport {
  id: string;
  challenge_id: string;
  repository_id: string;
  target_type: "reference" | "candidate";
  original_repo_valid: boolean;
  reference_impl_valid: boolean;
  syntax_valid: boolean;
  baseline_tests_passed: boolean;
  public_tests_passed: boolean;
  hidden_tests_passed: boolean;
  regression_tests_passed: boolean;
  overall_status: ValidationOverallStatus;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  pass_rate: number;
  resource_limits: {
    cpu_limit: string;
    memory_limit: string;
    pids_limit: number;
    timeout_seconds: number;
    network_disabled: boolean;
    read_only_root: boolean;
    non_root_user: string;
    hidden_tests_isolated: boolean;
  };
  execution_logs: StageExecutionLog[];
  error_message: string | null;
  created_at: string;
}

export interface DashboardMetrics {
  total_repositories: number;
  challenges_generated: number;
  challenges_approved: number;
  challenges_rejected: number;
  challenges_pending_review: number;
  reference_solutions_validated: number;
  test_suites_validated: number;
  validation_runs_total: number;
  challenges_validated: number;
  failed_challenges: number;
  validation_success_rate: number | null;
  average_generation_time_ms: number | null;
}

export interface CountBreakdown {
  label: string;
  count: number;
}

export interface BenchmarkReport {
  total_challenges: number;
  unique_fingerprints_count: number;
  uniqueness_rate: number | null;
  seeded_challenges_count: number;
  reproducibility_rate: number | null;
  difficulty_distribution: CountBreakdown[];
  category_distribution: CountBreakdown[];
  language_distribution: CountBreakdown[];
  unique_modules_covered: number;
  reference_validation_rate: number | null;
  test_suite_validation_rate: number | null;
  validation_pass_rate: number | null;
  average_coverage_percent: number | null;
  mutant_detection_rate: number | null;
  starter_failure_rate: number | null;
  starter_regression_pass_rate: number | null;
}

export interface SafeRuntimeSettings {
  app_name: string;
  app_version: string;
  app_env: string;
  database_dialect: string;
  database_connected: boolean;
  ai_provider: string;
  ai_model: string;
  ai_api_key_configured: boolean;
  ai_base_url: string;
  allow_local_repo_import: boolean;
  max_upload_size_bytes: number;
  max_extracted_size_bytes: number;
  max_archive_files: number;
  docker_available: boolean;
  docker_sandbox_image: string;
  sandbox_cpu_limit: string;
  sandbox_memory_limit: string;
  sandbox_pids_limit: number;
  sandbox_timeout_seconds: number;
  sandbox_user: string;
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function apiUrl(path: string): string {
  const base = API_BASE_URL.replace(/\/$/, "");
  return `${base}${path}`;
}

async function extractErrorDetail(response: Response, fallback: string): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: unknown };
    if (typeof payload.detail === "string" && payload.detail.trim()) {
      return payload.detail;
    }
  } catch {
    // Ignore non-JSON error responses
  }
  return `${fallback} (status ${response.status})`;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(apiUrl("/api/v1/health"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return (await response.json()) as HealthResponse;
}

export async function fetchRepositories(signal?: AbortSignal): Promise<RepositorySummary[]> {
  const response = await fetch(apiUrl("/api/repositories"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load repositories"));
  }

  return (await response.json()) as RepositorySummary[];
}

export async function fetchRepositoryAnalysis(
  repositoryId: string,
  signal?: AbortSignal
): Promise<RepositoryAnalysis> {
  const response = await fetch(apiUrl(`/api/repositories/${encodeURIComponent(repositoryId)}/analysis`), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load repository analysis"));
  }

  return (await response.json()) as RepositoryAnalysis;
}

export async function importRepositoryBySource(payload: {
  source_type: "github_url" | "local_path";
  source: string;
  name?: string;
}): Promise<RepositoryImportResponse> {
  const response = await fetch(apiUrl("/api/repositories/import"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Repository import failed"));
  }

  return (await response.json()) as RepositoryImportResponse;
}

export async function importRepositoryZip(
  file: File,
  name?: string
): Promise<RepositoryImportResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (name && name.trim()) {
    formData.append("name", name.trim());
  }

  const response = await fetch(apiUrl("/api/repositories/import"), {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "ZIP upload failed"));
  }

  return (await response.json()) as RepositoryImportResponse;
}

export async function fetchCodebaseAnalysis(
  repositoryId: string,
  signal?: AbortSignal
): Promise<CodebaseAnalysisReport> {
  const response = await fetch(
    apiUrl(`/api/repositories/${encodeURIComponent(repositoryId)}/codebase-analysis`),
    {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load codebase analysis"));
  }

  return (await response.json()) as CodebaseAnalysisReport;
}

export async function runCodebaseAnalysis(
  repositoryId: string
): Promise<CodebaseAnalysisReport> {
  const response = await fetch(
    apiUrl(`/api/repositories/${encodeURIComponent(repositoryId)}/codebase-analysis`),
    {
      method: "POST",
      headers: { Accept: "application/json" },
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to run codebase analysis"));
  }

  return (await response.json()) as CodebaseAnalysisReport;
}

export async function fetchChallenges(
  repositoryId: string,
  signal?: AbortSignal
): Promise<ChallengeDetail[]> {
  const response = await fetch(
    apiUrl(`/api/challenges?repository_id=${encodeURIComponent(repositoryId)}`),
    {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load challenges"));
  }

  return (await response.json()) as ChallengeDetail[];
}

export async function generateChallenges(
  payload: ChallengeGeneratePayload
): Promise<ChallengeGenerationResponse> {
  const response = await fetch(apiUrl("/api/challenges/generate"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Challenge generation failed"));
  }

  return (await response.json()) as ChallengeGenerationResponse;
}

export async function reviewChallenge(
  challengeId: string,
  decision: "approved" | "rejected",
  reviewNotes?: string
): Promise<ChallengeDetail> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/review`),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        decision,
        review_notes: reviewNotes?.trim() || undefined,
      }),
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Challenge review failed"));
  }

  return (await response.json()) as ChallengeDetail;
}

export async function generateReferenceSolution(
  challengeId: string
): Promise<ReferenceSolutionReport> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/reference-solution`),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({}),
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Reference solution generation failed"));
  }

  return (await response.json()) as ReferenceSolutionReport;
}

export async function fetchReferenceSolution(
  challengeId: string,
  signal?: AbortSignal
): Promise<ReferenceSolutionReport | null> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/reference-solution`),
    {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    }
  );

  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load reference solution"));
  }

  return (await response.json()) as ReferenceSolutionReport;
}

export async function generateTestSuite(
  challengeId: string
): Promise<TestSuiteReport> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/test-suite`),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ include_property_tests: true }),
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Test suite generation failed"));
  }

  return (await response.json()) as TestSuiteReport;
}

export async function fetchTestSuite(
  challengeId: string,
  signal?: AbortSignal
): Promise<TestSuiteReport | null> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/test-suite`),
    {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    }
  );

  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load test suite"));
  }

  return (await response.json()) as TestSuiteReport;
}

export async function runChallengeValidation(
  challengeId: string
): Promise<ValidationReport> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/validate`),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ target: "reference" }),
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Challenge validation failed"));
  }

  return (await response.json()) as ValidationReport;
}

export async function fetchValidationReports(
  challengeId: string,
  signal?: AbortSignal
): Promise<ValidationReport[]> {
  const response = await fetch(
    apiUrl(`/api/challenges/${encodeURIComponent(challengeId)}/validation-reports`),
    {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    }
  );

  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load validation reports"));
  }

  return (await response.json()) as ValidationReport[];
}

export async function fetchAllChallenges(
  signal?: AbortSignal
): Promise<ChallengeDetail[]> {
  const response = await fetch(apiUrl("/api/challenges"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load challenges"));
  }
  return (await response.json()) as ChallengeDetail[];
}

export async function fetchAllReferenceSolutions(
  signal?: AbortSignal
): Promise<ReferenceSolutionReport[]> {
  const response = await fetch(apiUrl("/api/reference-solutions"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load reference solutions"));
  }
  return (await response.json()) as ReferenceSolutionReport[];
}

export async function fetchAllTestSuites(
  signal?: AbortSignal
): Promise<TestSuiteReport[]> {
  const response = await fetch(apiUrl("/api/test-suites"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load test suites"));
  }
  return (await response.json()) as TestSuiteReport[];
}

export async function fetchAllValidationReports(
  signal?: AbortSignal
): Promise<ValidationReport[]> {
  const response = await fetch(apiUrl("/api/validation-reports"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load validation reports"));
  }
  return (await response.json()) as ValidationReport[];
}

export async function fetchDashboardMetrics(
  signal?: AbortSignal
): Promise<DashboardMetrics> {
  const response = await fetch(apiUrl("/api/dashboard/metrics"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load dashboard metrics"));
  }
  return (await response.json()) as DashboardMetrics;
}

export async function fetchBenchmarkReport(
  signal?: AbortSignal
): Promise<BenchmarkReport> {
  const response = await fetch(apiUrl("/api/analytics/benchmarks"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load benchmark report"));
  }
  return (await response.json()) as BenchmarkReport;
}

export async function fetchRuntimeSettings(
  signal?: AbortSignal
): Promise<SafeRuntimeSettings> {
  const response = await fetch(apiUrl("/api/settings"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load runtime settings"));
  }
  return (await response.json()) as SafeRuntimeSettings;
}

export interface BenchmarkCoreMetrics {
  challenge_generation_success_rate: number;
  reference_implementation_success_rate: number | null;
  test_pass_rate: number | null;
  diversity_categories_count: number;
  diversity_difficulties_count: number;
  diversity_languages_count: number;
  diversity_modules_count: number;
  duplicate_challenge_rate: number;
  regression_failure_rate: number | null;
  reproducibility_rate: number | null;
  test_effectiveness_rate: number | null;
}

export interface RepositoryBenchmarkResult {
  repository_id: string;
  repository_name: string;
  language: string | null;
  requested_challenges: number;
  generated_challenges: number;
  skipped_duplicates: number;
  generation_success_rate: number;
  duplicate_challenge_rate: number;
  references_attempted: number;
  references_validated: number;
  reference_success_rate: number | null;
  test_suites_verified: number;
  tests_executed: number;
  tests_passed: number;
  test_pass_rate: number | null;
  regression_failure_rate: number | null;
  unique_categories: string[];
  unique_difficulties: string[];
  unique_modules: string[];
}

export interface ReproducibilityPairComparison {
  repository_id: string;
  repository_name: string;
  run1_title: string;
  run2_title: string;
  semantic_intent_similarity: number;
  acceptance_criteria_similarity: number;
  module_overlap_rate: number;
  equivalent: boolean;
}

export interface FaultInjectionCase {
  challenge_id: string;
  challenge_title: string;
  fault_type: string;
  detected: boolean;
  exit_code: number | null;
}

export interface BenchmarkExperimentReport {
  id: string;
  status: "completed" | "partial" | "failed";
  methodology: Record<string, unknown>;
  dataset_details: Array<{
    repository_id: string;
    repository_name: string;
    language: string | null;
    framework: string | null;
    source_type: string;
    commit_sha: string | null;
    modules_count: number;
  }>;
  metrics: BenchmarkCoreMetrics;
  per_repository_results: RepositoryBenchmarkResult[];
  reproducibility_report: {
    repeat_runs: number;
    seed: number;
    temperature: number;
    provider: string;
    model_version: string;
    comparisons_count: number;
    equivalent_count: number;
    reproducibility_rate: number | null;
    average_semantic_similarity: number | null;
    average_module_overlap: number | null;
    pairs: ReproducibilityPairComparison[];
  };
  test_effectiveness_report: {
    total_faults_injected: number;
    faults_detected: number;
    fault_detection_rate: number | null;
    cases: FaultInjectionCase[];
  };
  failed_experiments: Array<{
    repository_id: string;
    stage: string;
    challenge_id: string | null;
    reason: string;
  }>;
  limitations: string[];
  duration_ms: number;
  created_at: string;
}

export async function runBenchmarkExperiment(payload: {
  challenges_per_repo: number;
  seed: number;
}): Promise<BenchmarkExperimentReport> {
  const response = await fetch(apiUrl("/api/benchmarks/run"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Benchmark experiment failed"));
  }
  return (await response.json()) as BenchmarkExperimentReport;
}

export async function fetchBenchmarkExperiments(
  signal?: AbortSignal
): Promise<BenchmarkExperimentReport[]> {
  const response = await fetch(apiUrl("/api/benchmarks/experiments"), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "Failed to load benchmark experiments"));
  }
  return (await response.json()) as BenchmarkExperimentReport[];
}
