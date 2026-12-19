export const API_BASE_URL =
  import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

export interface HealthResponse {
  status: string
  service: string
  database: string
}

export interface User {
  id: string
  email: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface Repository {
  id: string
  user_id: string
  name: string
  github_url: string
  status: string
  default_branch: string | null
  commit_sha: string | null
  last_indexed_at: string | null
  error_message: string | null
  created_at: string
}

export interface CodeSymbol {
  id: string
  name: string
  symbol_type: string
  start_line: number
  end_line: number
}

export interface CodeFileSummary {
  id: string
  path: string
  language: string
  loc: number
}

export interface CodeFileDetail extends CodeFileSummary {
  repo_id: string
  content: string
  symbols: CodeSymbol[]
}

export interface IngestionJob {
  id: string
  repo_id: string
  status: 'queued' | 'running' | 'completed' | 'failed' | string
  current_step: string
  progress_pct: number
  files_indexed: number
  symbols_indexed: number
  chunks_indexed: number
  error_message: string | null
  created_at: string
  finished_at: string | null
}

export interface SearchResultItem {
  id: string
  file_id: string
  file_path: string
  language: string
  symbol_name: string | null
  chunk_type: string
  start_line: number
  end_line: number
  content: string
  score: number
  match_type: 'hybrid' | 'semantic' | 'keyword' | string
}

export interface SearchResponse {
  query: string
  results: SearchResultItem[]
}

export interface CitationItem {
  file_id: string
  file_path: string
  start_line: number
  end_line: number
  symbol_name: string | null
  verified: boolean
}

export interface Conversation {
  id: string
  repo_id: string
  user_id: string
  title: string
  created_at: string
}

export interface ChatMessage {
  id: string
  conversation_id: string
  role: 'user' | 'assistant' | string
  content: string
  citations_json: CitationItem[] | null
  created_at: string
}

export interface StreamCallbacks {
  onSources?: (sources: CitationItem[]) => void
  onToken: (text: string) => void
  onDone: (payload: { message_id: string; citations: CitationItem[] }) => void
}

export interface ArchitectureEdge {
  source_file_id: string
  source_path: string
  target_file_id: string
  target_path: string
  import_name: string
}

export interface HotspotFileItem {
  file_id: string
  path: string
  language: string
  loc: number
  branch_count: number
  in_degree: number
  out_degree: number
  hotspot_score: number
  reasons: string[]
}

export interface ArchitectureResponse {
  repo_id: string
  repo_name: string
  total_files: number
  total_edges: number
  language_breakdown: Record<string, number>
  cycles: string[][]
  mermaid_diagram: string
  edges: ArchitectureEdge[]
  hotspots: HotspotFileItem[]
  architecture_summary: string | null
}

export interface ArchitectureSummaryResponse {
  architecture_summary: string
}

export interface GraphSymbolSummary {
  id: string
  name: string
  symbol_type: string
  start_line: number
  end_line: number
}

export interface InteractiveGraphNode {
  file_id: string
  path: string
  language: string
  loc: number
  branch_count: number
  in_degree: number
  out_degree: number
  depth: number
  hotspot_score: number
  in_cycle: boolean
  symbols: GraphSymbolSummary[]
}

export interface SymbolCallEdgeItem {
  id: string
  source_file_id: string
  source_path: string
  caller_symbol_id: string | null
  caller_name: string
  target_file_id: string
  target_path: string
  callee_symbol_id: string
  callee_name: string
  line_number: number
}

export interface InteractiveGraphResponse {
  repo_id: string
  repo_name: string
  total_files: number
  total_import_edges: number
  total_call_edges: number
  max_depth: number
  cycles: string[][]
  nodes: InteractiveGraphNode[]
  import_edges: ArchitectureEdge[]
  call_edges: SymbolCallEdgeItem[]
}

export interface CoveredFileItem {
  file_id: string
  path: string
  language: string
  loc: number
  hotspot_score: number
  matched_tests: string[]
  match_reasons: string[]
}

export interface UntestedHotspotItem {
  file_id: string
  path: string
  language: string
  loc: number
  branch_count: number
  in_degree: number
  hotspot_score: number
  reasons: string[]
}

export interface CoverageInsightsResponse {
  repo_id: string
  repo_name: string
  total_source_files: number
  total_test_files: number
  tested_source_files: number
  untested_source_files: number
  coverage_ratio_pct: number
  test_files: string[]
  covered_files: CoveredFileItem[]
  untested_hotspots: UntestedHotspotItem[]
}

export interface ReviewFindingItem {
  severity: 'high' | 'medium' | 'low' | string
  category: 'bug' | 'security' | 'performance' | 'maintainability' | string
  title: string
  start_line: number
  end_line: number
  explanation: string
  suggestion: string
}

export interface CodeReviewResponse {
  file_id: string
  path: string
  language: string
  loc: number
  hotspot_score: number
  symbol_name: string | null
  summary: string
  findings: ReviewFindingItem[]
}

export interface SuspectLocationItem {
  file_id: string
  file_path: string
  start_line: number
  end_line: number
  reason: string
}

export interface BugInvestigationResponse {
  repo_id: string
  matched_traceback_files: string[]
  likely_root_cause: string
  confidence: 'high' | 'medium' | 'low' | string
  suspect_locations: SuspectLocationItem[]
  investigation_steps: string[]
  suggested_fix: string
}

export interface ImpactedFileItem {
  file_id: string
  path: string
  language: string
  hotspot_score: number
  hop_distance: number
  via_path: string
}

export interface BlastRadiusResponse {
  changed_files: string[]
  unmatched_paths: string[]
  direct_impacted: ImpactedFileItem[]
  transitive_impacted: ImpactedFileItem[]
  impacted_tests: string[]
  affected_hotspots: ImpactedFileItem[]
  total_impacted_files: number
  risk_level: 'low' | 'medium' | 'high' | string
  risk_reasons: string[]
}

export interface PRChangedFileItem {
  filename: string
  status: string
  additions: number
  deletions: number
  patch: string | null
  touched_symbols?: string[]
}

export interface PRRiskFactorItem {
  key: string
  label: string
  score: number
  max_score: number
  summary: string
}

export interface RiskyModificationItem {
  file_path: string
  touched_symbols: string[]
  additions: number
  deletions: number
  hotspot_score: number
  in_degree: number
  is_tested: boolean
  flags: string[]
}

export interface RecommendedTestItem {
  target_path: string
  action: 're_run' | 'add_test' | string
  reason: string
}

export interface PRRiskScorecard {
  risk_score: number
  risk_level: 'low' | 'medium' | 'high' | string
  methodology_note: string
  factors: PRRiskFactorItem[]
  missing_test_coverage_files: string[]
  risky_modifications: RiskyModificationItem[]
  recommended_tests: RecommendedTestItem[]
}

export interface PRReviewCommentItem {
  file_path: string
  severity: 'high' | 'medium' | 'low' | string
  title: string
  comment: string
  suggestion: string
}

export interface PRReviewSummaryItem {
  summary: string
  overall_risk: 'low' | 'medium' | 'high' | string
  review_comments: PRReviewCommentItem[]
  recommended_checks: string[]
}

export interface PRAnalysisResponse {
  repo_id: string
  pr_number: number
  title: string
  author: string
  state: string
  html_url: string
  base_branch: string
  head_branch: string
  changed_files: PRChangedFileItem[]
  blast_radius: BlastRadiusResponse
  risk_intelligence?: PRRiskScorecard
  ai_review: PRReviewSummaryItem
}

export interface OnboardingEntryPoint {
  file_id: string
  path: string
  language: string
  kind: string
  reason: string
}

export interface OnboardingImportantModule {
  file_id: string
  path: string
  language: string
  loc: number
  in_degree: number
  out_degree: number
  depth: number
  hotspot_score: number
  role_summary: string
}

export interface OnboardingEnvVar {
  name: string
  locations: string[]
}

export interface OnboardingReadingStep {
  step_number: number
  file_id: string
  path: string
  stage: string
  reason: string
  depth: number
}

export interface OnboardingBlueprintResponse {
  repo_id: string
  repo_name: string
  default_branch: string | null
  detected_stack: string[]
  entry_points: OnboardingEntryPoint[]
  important_modules: OnboardingImportantModule[]
  env_vars: OnboardingEnvVar[]
  env_security_note: string
  reading_path: OnboardingReadingStep[]
  setup_steps: string[]
  starter_questions: string[]
}

export interface OnboardingFlowStep {
  title: string
  description: string
  file_id: string
  file_path: string
  symbol_name: string | null
}

export interface OnboardingCitation {
  file_id: string
  file_path: string
  start_line: number
  end_line: number
  reason: string
}

export interface OnboardingWalkthroughResponse {
  repo_id: string
  overview: string
  execution_flow_steps: OnboardingFlowStep[]
  run_and_config_notes: string[]
  citations: OnboardingCitation[]
}

export interface TestBranchPointItem {
  line_number: number
  branch_type: string
  condition: string
}

export interface GeneratedTestCaseItem {
  name: string
  category: 'normal' | 'boundary' | 'edge' | 'error' | string
  description: string
  covered_branch_line: number | null
}

export interface GeneratedTestsResponse {
  file_id: string
  path: string
  language: string
  symbol_name: string | null
  framework: string
  suggested_test_path: string
  summary: string
  detected_branches: TestBranchPointItem[]
  mock_targets: string[]
  test_cases: GeneratedTestCaseItem[]
  test_code: string
  syntax_valid: boolean
  syntax_warning: string | null
  execution_notice: string
}

let onUnauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorizedHandler = handler
}

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: string | Array<{ msg?: string }>
    }

    if (typeof body.detail === 'string') {
      return body.detail
    }
    if (Array.isArray(body.detail) && body.detail[0]?.msg) {
      return body.detail[0].msg.replace(/^Value error,\s*/i, '')
    }
  } catch {
    // Response had no JSON body
  }
  return `Request failed with status ${response.status}`
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(options.headers)
  if (!headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  })

  if (!response.ok) {
    if (token && response.status === 401) {
      onUnauthorizedHandler?.()
      throw new Error('Your session expired. Please sign in again.')
    }
    throw new Error(await extractErrorMessage(response))
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/api/health`, { signal })
  const data = (await response.json()) as HealthResponse
  if (!response.ok) {
    throw new Error(`API responded with status ${response.status}`)
  }
  return data
}

export function registerUser(email: string, password: string): Promise<User> {
  return requestJson<User>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
}

export function loginUser(
  email: string,
  password: string,
): Promise<TokenResponse> {
  return requestJson<TokenResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
}

export function fetchCurrentUser(token: string): Promise<User> {
  return requestJson<User>('/api/auth/me', { method: 'GET' }, token)
}

export function listRepositories(token: string): Promise<Repository[]> {
  return requestJson<Repository[]>('/api/repositories', { method: 'GET' }, token)
}

export function createRepository(
  token: string,
  githubUrl: string,
): Promise<Repository> {
  return requestJson<Repository>(
    '/api/repositories',
    {
      method: 'POST',
      body: JSON.stringify({ github_url: githubUrl }),
    },
    token,
  )
}

export function deleteRepository(token: string, repoId: string): Promise<void> {
  return requestJson<void>(
    `/api/repositories/${repoId}`,
    { method: 'DELETE' },
    token,
  )
}

export function analyzeRepository(
  token: string,
  repoId: string,
): Promise<IngestionJob> {
  return requestJson<IngestionJob>(
    `/api/repositories/${repoId}/analyze`,
    { method: 'POST' },
    token,
  )
}

export function getJobStatus(
  token: string,
  jobId: string,
): Promise<IngestionJob> {
  return requestJson<IngestionJob>(`/api/jobs/${jobId}`, { method: 'GET' }, token)
}

export function listRepositoryJobs(
  token: string,
  repoId: string,
): Promise<IngestionJob[]> {
  return requestJson<IngestionJob[]>(
    `/api/repositories/${repoId}/jobs`,
    { method: 'GET' },
    token,
  )
}

export function listRepositoryFiles(
  token: string,
  repoId: string,
): Promise<CodeFileSummary[]> {
  return requestJson<CodeFileSummary[]>(
    `/api/repositories/${repoId}/files`,
    { method: 'GET' },
    token,
  )
}

export function getRepositoryFileDetail(
  token: string,
  repoId: string,
  fileId: string,
): Promise<CodeFileDetail> {
  return requestJson<CodeFileDetail>(
    `/api/repositories/${repoId}/files/${fileId}`,
    { method: 'GET' },
    token,
  )
}

export function searchRepositoryCode(
  token: string,
  repoId: string,
  query: string,
  limit = 8,
): Promise<SearchResponse> {
  return requestJson<SearchResponse>(
    `/api/repositories/${repoId}/search`,
    {
      method: 'POST',
      body: JSON.stringify({ query, limit }),
    },
    token,
  )
}

export function createConversation(
  token: string,
  repoId: string,
  title?: string,
): Promise<Conversation> {
  return requestJson<Conversation>(
    `/api/repositories/${repoId}/conversations`,
    {
      method: 'POST',
      body: JSON.stringify(title ? { title } : {}),
    },
    token,
  )
}

export function listConversations(
  token: string,
  repoId: string,
): Promise<Conversation[]> {
  return requestJson<Conversation[]>(
    `/api/repositories/${repoId}/conversations`,
    { method: 'GET' },
    token,
  )
}

export function deleteConversation(
  token: string,
  convId: string,
): Promise<void> {
  return requestJson<void>(
    `/api/conversations/${convId}`,
    { method: 'DELETE' },
    token,
  )
}

export function listMessages(
  token: string,
  convId: string,
): Promise<ChatMessage[]> {
  return requestJson<ChatMessage[]>(
    `/api/conversations/${convId}/messages`,
    { method: 'GET' },
    token,
  )
}

export async function streamConversationMessage(
  token: string,
  convId: string,
  content: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/conversations/${convId}/messages`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ content }),
    signal,
  })

  if (!response.ok) {
    if (response.status === 401) {
      onUnauthorizedHandler?.()
      throw new Error('Your session expired. Please sign in again.')
    }
    throw new Error(await extractErrorMessage(response))
  }
  if (!response.body) {
    throw new Error('Streaming response body is unavailable')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (value) {
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    }

    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const frame = buffer.slice(0, boundary).trim()
      buffer = buffer.slice(boundary + 2)

      if (frame) {
        let eventName = ''
        let dataLine = ''
        for (const line of frame.split('\n')) {
          if (line.startsWith('event: ')) {
            eventName = line.slice(7).trim()
          } else if (line.startsWith('data: ')) {
            dataLine = line.slice(6)
          }
        }

        if (eventName && dataLine) {
          const parsed = JSON.parse(dataLine) as Record<string, unknown>
          if (eventName === 'sources') {
            callbacks.onSources?.(parsed as unknown as CitationItem[])
          } else if (eventName === 'token') {
            callbacks.onToken(String(parsed.text ?? ''))
          } else if (eventName === 'done') {
            callbacks.onDone(
              parsed as unknown as { message_id: string; citations: CitationItem[] },
            )
          } else if (eventName === 'error') {
            throw new Error(String(parsed.detail ?? 'Streaming error'))
          }
        }
      }

      boundary = buffer.indexOf('\n\n')
    }

    if (done) {
      break
    }
  }
}

export function getRepositoryArchitecture(
  token: string,
  repoId: string,
): Promise<ArchitectureResponse> {
  return requestJson<ArchitectureResponse>(
    `/api/repositories/${repoId}/architecture`,
    { method: 'GET' },
    token,
  )
}

export function generateArchitectureSummary(
  token: string,
  repoId: string,
  refresh = false,
): Promise<ArchitectureSummaryResponse> {
  const query = refresh ? '?refresh=true' : ''
  return requestJson<ArchitectureSummaryResponse>(
    `/api/repositories/${repoId}/architecture/summary${query}`,
    { method: 'POST' },
    token,
  )
}

export function getInteractiveGraph(
  token: string,
  repoId: string,
  options?: { search?: string; maxNodes?: number },
): Promise<InteractiveGraphResponse> {
  const params = new URLSearchParams()
  if (options?.search?.trim()) {
    params.set('search', options.search.trim())
  }
  if (options?.maxNodes !== undefined) {
    params.set('max_nodes', String(options.maxNodes))
  }
  const query = params.toString()
  return requestJson<InteractiveGraphResponse>(
    `/api/repositories/${repoId}/graph${query ? `?${query}` : ''}`,
    { method: 'GET' },
    token,
  )
}

export function getCoverageInsights(
  token: string,
  repoId: string,
): Promise<CoverageInsightsResponse> {
  return requestJson<CoverageInsightsResponse>(
    `/api/repositories/${repoId}/coverage-insights`,
    { method: 'GET' },
    token,
  )
}

export function reviewRepositoryFile(
  token: string,
  repoId: string,
  fileId: string,
  options?: { symbolId?: string; focus?: string },
): Promise<CodeReviewResponse> {
  const payload: Record<string, string> = {}
  if (options?.symbolId) payload.symbol_id = options.symbolId
  if (options?.focus?.trim()) payload.focus = options.focus.trim()

  return requestJson<CodeReviewResponse>(
    `/api/repositories/${repoId}/files/${fileId}/review`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    token,
  )
}

export function investigateRepositoryBug(
  token: string,
  repoId: string,
  errorText: string,
  filePath?: string,
): Promise<BugInvestigationResponse> {
  const payload: Record<string, string> = { error_text: errorText }
  if (filePath?.trim()) payload.file_path = filePath.trim()

  return requestJson<BugInvestigationResponse>(
    `/api/repositories/${repoId}/investigate-bug`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    token,
  )
}

export function calculateBlastRadius(
  token: string,
  repoId: string,
  changedPaths: string[],
): Promise<BlastRadiusResponse> {
  return requestJson<BlastRadiusResponse>(
    `/api/repositories/${repoId}/blast-radius`,
    {
      method: 'POST',
      body: JSON.stringify({ changed_paths: changedPaths }),
    },
    token,
  )
}

export function analyzePullRequest(
  token: string,
  repoId: string,
  prInput: string,
): Promise<PRAnalysisResponse> {
  return requestJson<PRAnalysisResponse>(
    `/api/repositories/${repoId}/analyze-pr`,
    {
      method: 'POST',
      body: JSON.stringify({ pr_input: prInput }),
    },
    token,
  )
}

export function getRepositoryOnboarding(
  token: string,
  repoId: string,
): Promise<OnboardingBlueprintResponse> {
  return requestJson<OnboardingBlueprintResponse>(
    `/api/repositories/${repoId}/onboarding`,
    { method: 'GET' },
    token,
  )
}

export function generateOnboardingWalkthrough(
  token: string,
  repoId: string,
): Promise<OnboardingWalkthroughResponse> {
  return requestJson<OnboardingWalkthroughResponse>(
    `/api/repositories/${repoId}/onboarding/guide`,
    { method: 'POST' },
    token,
  )
}

export function generateRepositoryFileTests(
  token: string,
  repoId: string,
  fileId: string,
  options?: { symbolId?: string; focus?: string },
): Promise<GeneratedTestsResponse> {
  const payload: Record<string, string> = {}
  if (options?.symbolId) payload.symbol_id = options.symbolId
  if (options?.focus?.trim()) payload.focus = options.focus.trim()

  return requestJson<GeneratedTestsResponse>(
    `/api/repositories/${repoId}/files/${fileId}/generate-tests`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    token,
  )
}
