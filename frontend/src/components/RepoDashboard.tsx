import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  analyzeRepository,
  createRepository,
  deleteRepository,
  listRepositories,
} from '../api/devmind'
import type { Repository, User } from '../api/devmind'
import { CodeExplorer } from './CodeExplorer'

interface RepoDashboardProps {
  token: string
  user: User
  onLogout: () => void
}

const STATUS_BADGE_STYLES: Record<string, string> = {
  ready: 'bg-emerald-500/15 text-emerald-300',
  analyzing: 'bg-indigo-500/15 text-indigo-300',
  failed: 'bg-rose-500/15 text-rose-300',
  pending: 'bg-amber-500/15 text-amber-300',
}

export function RepoDashboard({ token, user, onLogout }: RepoDashboardProps) {
  const [repos, setRepos] = useState<Repository[]>([])
  const [loading, setLoading] = useState(true)
  const [githubUrl, setGithubUrl] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [analyzingId, setAnalyzingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [exploringRepo, setExploringRepo] = useState<Repository | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function loadRepos() {
      setLoading(true)
      setError(null)
      try {
        const items = await listRepositories(token)
        if (!cancelled) {
          setRepos(items)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load repositories')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadRepos()
    return () => {
      cancelled = true
    }
  }, [token])

  async function handleAddRepo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)

    try {
      const created = await createRepository(token, githubUrl)
      setRepos((prev) => [created, ...prev])
      setGithubUrl('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add repository')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleAnalyze(repoId: string) {
    setAnalyzingId(repoId)
    setError(null)
    setNotice(null)

    try {
      const result = await analyzeRepository(token, repoId)
      setRepos((prev) =>
        prev.map((item) => (item.id === repoId ? result.repository : item)),
      )
      setNotice(
        `Indexed ${result.files_indexed} files, ${result.symbols_indexed} symbols, and ${result.chunks_indexed ?? 0} vector chunks for ${result.repository.name}.`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Repository analysis failed')
      try {
        const refreshed = await listRepositories(token)
        setRepos(refreshed)
      } catch {
        // Keep existing state if background refresh fails
      }
    } finally {
      setAnalyzingId(null)
    }
  }

  async function handleDelete(repoId: string) {
    setDeletingId(repoId)
    setError(null)
    setNotice(null)
    try {
      await deleteRepository(token, repoId)
      setRepos((prev) => prev.filter((item) => item.id !== repoId))
      if (exploringRepo?.id === repoId) {
        setExploringRepo(null)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete repository')
    } finally {
      setDeletingId(null)
    }
  }

  if (exploringRepo) {
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900 px-5 py-3">
          <div className="text-sm">
            <span className="text-slate-400">Signed in as </span>
            <span className="font-medium text-white">{user.email}</span>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 cursor-pointer"
          >
            Sign Out
          </button>
        </div>

        <CodeExplorer
          key={exploringRepo.id}
          token={token}
          repo={exploringRepo}
          onBack={() => setExploringRepo(null)}
        />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900 px-5 py-4">
        <div className="text-sm">
          <span className="text-slate-400">Signed in as </span>
          <span className="font-medium text-white">{user.email}</span>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 cursor-pointer"
        >
          Sign Out
        </button>
      </div>

      <section className="rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-lg">
        <h2 className="text-base font-semibold text-white">Add GitHub Repository</h2>
        <p className="mt-1 text-xs text-slate-400">
          Paste a public HTTPS GitHub repository URL (for example: https://github.com/pallets/flask).
        </p>

        <form onSubmit={(e) => void handleAddRepo(e)} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            type="url"
            required
            value={githubUrl}
            onChange={(e) => setGithubUrl(e.target.value)}
            placeholder="https://github.com/owner/repo"
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={submitting}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {submitting ? 'Adding...' : 'Add Repository'}
          </button>
        </form>

        {notice && (
          <p className="mt-3 rounded-lg bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
            {notice}
          </p>
        )}

        {error && (
          <p className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {error}
          </p>
        )}
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-lg">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <h2 className="text-base font-semibold text-white">Your Repositories</h2>
          <span className="text-xs text-slate-400">{repos.length} total</span>
        </div>

        {loading && <p className="mt-4 text-sm text-slate-400">Loading repositories...</p>}

        {!loading && repos.length === 0 && (
          <p className="mt-4 text-sm text-slate-400">
            No repositories registered yet. Add one above to get started!
          </p>
        )}

        {!loading && repos.length > 0 && (
          <ul className="mt-4 divide-y divide-slate-800">
            {repos.map((repo) => {
              const badgeStyle =
                STATUS_BADGE_STYLES[repo.status] ?? STATUS_BADGE_STYLES.pending
              const isAnalyzing = analyzingId === repo.id

              return (
                <li
                  key={repo.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-white">{repo.name}</span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${badgeStyle}`}
                      >
                        {isAnalyzing ? 'analyzing...' : repo.status}
                      </span>
                    </div>
                    <a
                      href={repo.github_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-0.5 block truncate text-xs text-slate-400 hover:text-indigo-400"
                    >
                      {repo.github_url}
                    </a>
                    {repo.commit_sha && (
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        Snapshot: {repo.default_branch ?? 'default'} @{' '}
                        {repo.commit_sha.slice(0, 7)}
                      </p>
                    )}
                    {repo.status === 'failed' && repo.error_message && (
                      <p className="mt-0.5 text-[11px] text-rose-400">
                        {repo.error_message}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleAnalyze(repo.id)}
                      disabled={isAnalyzing || analyzingId !== null}
                      className="rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-3 py-1.5 text-xs font-medium text-indigo-300 transition hover:bg-indigo-500/20 disabled:opacity-50 cursor-pointer"
                    >
                      {isAnalyzing
                        ? 'Analyzing...'
                        : repo.status === 'ready'
                          ? 'Re-analyze'
                          : 'Analyze'}
                    </button>

                    {repo.status === 'ready' && (
                      <button
                        type="button"
                        onClick={() => setExploringRepo(repo)}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-emerald-500 cursor-pointer"
                      >
                        Explore Code
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => void handleDelete(repo.id)}
                      disabled={deletingId === repo.id || isAnalyzing}
                      className="rounded-lg border border-rose-500/30 px-3 py-1.5 text-xs font-medium text-rose-400 transition hover:bg-rose-500/10 disabled:opacity-50 cursor-pointer"
                    >
                      {deletingId === repo.id ? 'Deleting...' : 'Delete'}
                    </button>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </div>
  )
}
