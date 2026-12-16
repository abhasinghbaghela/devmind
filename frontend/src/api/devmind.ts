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

export interface AnalyzeResponse {
  repository: Repository
  files_indexed: number
  symbols_indexed: number
  chunks_indexed?: number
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
): Promise<AnalyzeResponse> {
  return requestJson<AnalyzeResponse>(
    `/api/repositories/${repoId}/analyze`,
    { method: 'POST' },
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
