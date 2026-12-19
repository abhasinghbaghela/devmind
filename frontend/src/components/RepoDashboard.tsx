import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  analyzeRepository,
  createRepository,
  deleteRepository,
  getJobStatus,
  listRepositories,
  listRepositoryJobs,
} from '../api/devmind'
import type { IngestionJob, Repository, User } from '../api/devmind'
import { CodeExplorer } from './CodeExplorer'

interface RepoDashboardProps {
  token: string
  user: User
  onLogout: () => void
}

const POLL_INTERVAL_MS = 800

const STATUS_BADGE_STYLES: Record<string, string> = {
  ready: 'bg-emerald-500/15 text-emerald-300',
  queued: 'bg-indigo-500/15 text-indigo-300',
  analyzing: 'bg-indigo-500/15 text-indigo-300',
  failed: 'bg-rose-500/15 text-rose-300',
  pending: 'bg-amber-500/15 text-amber-300',
}

export function RepoDashboard({ token, user, onLogout }: RepoDashboardProps) {
  const [repos, setRepos] = useState<Repository[]>([])
  const [loading, setLoading] = useState(true)
  const [githubUrl, setGithubUrl] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [activeJobs, setActiveJobs] = useState<Record<string, IngestionJob>>({})
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [exploringRepo, setExploringRepo] = useState<Repository | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function loadRepos() {
      try {
        const items = await listRepositories(token)
        if (cancelled) return
        setRepos(items)

        const inFlight = items.filter(
          (item) => item.status === 'queued' || item.status === 'analyzing',
        )
        for (const repo of inFlight) {
          const jobs = await listRepositoryJobs(token, repo.id)
          if (cancelled) return
          const active = jobs.find(
            (j) => j.status === 'queued' || j.status === 'running',
          )
          if (active) {
            setActiveJobs((prev) => ({ ...prev, [repo.id]: active }))
          }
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

  const pollingTargets = Object.values(activeJobs).filter(
    (job) => job.status === 'queued' || job.status === 'running',
  )
  const pollingKey = pollingTargets.map((j) => j.id).join(',')

  useEffect(() => {
    if (!pollingKey) return
    let cancelled = false

    const intervalId = setInterval(() => {
      void (async () => {
        for (const target of pollingTargets) {
          try {
            const updated = await getJobStatus(token, target.id)
            if (cancelled) return

            if (updated.status === 'completed' || updated.status === 'failed') {
              setActiveJobs((prev) => {
                const next = { ...prev }
                delete next[updated.repo_id]
                return next
              })
              const refreshed = await listRepositories(token)
              if (cancelled) return
              setRepos(refreshed)

              if (updated.status === 'completed') {
                const finishedRepo = refreshed.find((item) => item.id === updated.repo_id)
                if (finishedRepo?.error_message) {
                  setNotice(
                    `Indexed ${updated.files_indexed} files and ${updated.symbols_indexed} symbols (AST/Graph/Keyword ready; ${finishedRepo.error_message})`,
                  )
                } else {
                  setNotice(
                    `Indexed ${updated.files_indexed} files, ${updated.symbols_indexed} symbols, and ${updated.chunks_indexed} vector chunks.`,
                  )
                }
              } else {
                setError(updated.error_message ?? 'Repository analysis failed')
              }
            } else {
              setActiveJobs((prev) => ({
                ...prev,
                [updated.repo_id]: updated,
              }))
            }
          } catch {
            // Keep polling on transient network errors
          }
        }
      })()
    }, POLL_INTERVAL_MS)

    return () => {
      cancelled = true
      clearInterval(intervalId)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pollingKey, token])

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
    setError(null)
    setNotice(null)

    try {
      const job = await analyzeRepository(token, repoId)
      setRepos((prev) =>
        prev.map((item) =>
          item.id === repoId ? { ...item, status: 'queued', error_message: null } : item,
        ),
      )
      setActiveJobs((prev) => ({ ...prev, [repoId]: job }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start analysis')
    }
  }

  async function handleDelete(repoId: string) {
    setDeletingId(repoId)
    setError(null)
    setNotice(null)
    try {
      await deleteRepository(token, repoId)
      setRepos((prev) => prev.filter((item) => item.id !== repoId))
      setActiveJobs((prev) => {
        const next = { ...prev }
        delete next[repoId]
        return next
      })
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
              const activeJob = activeJobs[repo.id]
              const isAnalyzing = Boolean(
                activeJob && (activeJob.status === 'queued' || activeJob.status === 'running'),
              )
              const displayStatus = isAnalyzing ? activeJob.current_step : repo.status
              const badgeStyle =
                STATUS_BADGE_STYLES[isAnalyzing ? 'analyzing' : repo.status] ??
                STATUS_BADGE_STYLES.pending

              return (
                <li
                  key={repo.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-white">{repo.name}</span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${badgeStyle}`}
                      >
                        {displayStatus}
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
                    {isAnalyzing && activeJob && (
                      <div className="mt-2 max-w-xs space-y-1">
                        <div className="flex justify-between text-[11px] text-indigo-300">
                          <span>Step: {activeJob.current_step}</span>
                          <span>{activeJob.progress_pct}%</span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                          <div
                            className="h-full rounded-full bg-indigo-500 transition-all duration-300"
                            style={{ width: `${activeJob.progress_pct}%` }}
                          />
                        </div>
                      </div>
                    )}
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
                    {repo.status === 'ready' && repo.error_message && (
                      <p className="mt-0.5 text-[11px] text-amber-300">
                        {repo.error_message}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleAnalyze(repo.id)}
                      disabled={isAnalyzing}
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
                      disabled={deletingId === repo.id}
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
