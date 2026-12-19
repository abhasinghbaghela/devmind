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
import type { IngestionJob, Repository } from '../api/devmind'
import type { WorkspaceTab } from '../App'
import { CodeExplorer } from './CodeExplorer'
import {
  AlertIcon,
  BranchIcon,
  RefreshIcon,
  RepoIcon,
} from './ui/Icons'
import {
  EmptyState,
  SectionCard,
  SkeletonBlock,
  StatusBadge,
  type BadgeTone,
} from './ui/Primitives'

interface RepoDashboardProps {
  token: string
  exploringRepo?: Repository | null
  onExploreRepo?: (repo: Repository | null) => void
  activeWorkspaceTab?: WorkspaceTab
  onChangeWorkspaceTab?: (tab: WorkspaceTab) => void
}

const POLL_INTERVAL_MS = 800

const STATUS_TONE: Record<string, BadgeTone> = {
  ready: 'emerald',
  queued: 'indigo',
  analyzing: 'indigo',
  failed: 'rose',
  pending: 'amber',
}

const SAMPLE_REPOS = [
  'https://github.com/karpathy/micrograd',
  'https://github.com/pallets/flask',
]

export function RepoDashboard({
  token,
  exploringRepo: controlledRepo,
  onExploreRepo,
  activeWorkspaceTab,
  onChangeWorkspaceTab,
}: RepoDashboardProps) {
  const [repos, setRepos] = useState<Repository[]>([])
  const [loading, setLoading] = useState(true)
  const [githubUrl, setGithubUrl] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [activeJobs, setActiveJobs] = useState<Record<string, IngestionJob>>({})
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [internalExploringRepo, setInternalExploringRepo] = useState<Repository | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const exploringRepo =
    controlledRepo !== undefined ? controlledRepo : internalExploringRepo

  function setExploring(repo: Repository | null) {
    if (onExploreRepo) {
      onExploreRepo(repo)
    } else {
      setInternalExploringRepo(repo)
    }
  }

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
                const finishedRepo = refreshed.find(
                  (item) => item.id === updated.repo_id,
                )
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
        setExploring(null)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete repository')
    } finally {
      setDeletingId(null)
    }
  }

  if (exploringRepo) {
    return (
      <CodeExplorer
        key={exploringRepo.id}
        token={token}
        repo={exploringRepo}
        activeTab={activeWorkspaceTab}
        onChangeTab={onChangeWorkspaceTab}
        onBack={() => setExploring(null)}
      />
    )
  }

  const readyCount = repos.filter((r) => r.status === 'ready').length
  const failedOrPendingCount = repos.filter(
    (r) => r.status === 'failed' || r.status === 'pending',
  ).length
  const activeCount = Object.values(activeJobs).filter(
    (j) => j.status === 'queued' || j.status === 'running',
  ).length

  return (
    <div className="space-y-6">
      {/* Page Intro + Summary KPIs */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">
            Repositories
          </h2>
          <p className="mt-1 text-xs text-zinc-400">
            Register public GitHub repositories to parse AST symbols, build dependency graphs, and run AI engineering analysis.
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2.5">
          <div className="rounded-xl border border-white/[0.08] bg-[#12151c] px-4 py-2.5">
            <div className="text-[10px] uppercase tracking-wider text-zinc-500">
              Total
            </div>
            <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-white">
              {repos.length}
            </div>
          </div>
          <div className="rounded-xl border border-white/[0.08] bg-[#12151c] px-4 py-2.5">
            <div className="text-[10px] uppercase tracking-wider text-zinc-500">
              Ready
            </div>
            <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-emerald-400">
              {readyCount}
            </div>
          </div>
          <div className="rounded-xl border border-white/[0.08] bg-[#12151c] px-4 py-2.5">
            <div className="text-[10px] uppercase tracking-wider text-zinc-500">
              {activeCount > 0 ? 'Indexing' : 'Pending'}
            </div>
            <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-indigo-300">
              {activeCount > 0 ? activeCount : failedOrPendingCount}
            </div>
          </div>
        </div>
      </div>

      {/* Add GitHub Repository */}
      <SectionCard
        title="Add GitHub Repository"
        subtitle="Paste any public HTTPS GitHub URL to register and queue AST + vector indexing."
      >
        <form
          onSubmit={(e) => void handleAddRepo(e)}
          className="flex flex-col gap-3 sm:flex-row"
        >
          <input
            type="url"
            required
            value={githubUrl}
            onChange={(e) => setGithubUrl(e.target.value)}
            placeholder="https://github.com/owner/repo"
            className="flex-1 rounded-lg border border-white/[0.1] bg-[#090b10] px-3.5 py-2 text-sm text-white placeholder:text-zinc-500 transition focus:border-indigo-400/60 focus:outline-none focus:ring-2 focus:ring-indigo-500/25"
          />
          <button
            type="submit"
            disabled={submitting}
            className="shrink-0 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {submitting ? 'Adding...' : 'Add Repository'}
          </button>
        </form>

        <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
          <span>Quick fill:</span>
          {SAMPLE_REPOS.map((sample) => (
            <button
              key={sample}
              type="button"
              onClick={() => setGithubUrl(sample)}
              className="rounded-md border border-white/[0.07] bg-white/[0.03] px-2 py-0.5 font-mono text-zinc-300 transition hover:border-indigo-500/40 hover:text-white cursor-pointer"
            >
              Try {sample.replace('https://github.com/', '')}
            </button>
          ))}
        </div>

        {notice && (
          <div className="mt-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-300">
            {notice}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300"
          >
            <AlertIcon className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </SectionCard>

      {/* Repository List */}
      <SectionCard
        title="Your Repositories"
        subtitle={`${repos.length} registered repository snapshot(s)`}
      >
        {loading && (
          <div className="grid gap-4 md:grid-cols-2">
            {[0, 1].map((idx) => (
              <div
                key={idx}
                className="rounded-xl border border-white/[0.07] bg-[#090b10] p-4 space-y-3"
              >
                <SkeletonBlock className="h-4 w-44" />
                <SkeletonBlock className="h-3 w-64" />
                <div className="flex gap-2 pt-2">
                  <SkeletonBlock className="h-8 w-24" />
                  <SkeletonBlock className="h-8 w-24" />
                </div>
              </div>
            ))}
          </div>
        )}

        {!loading && repos.length === 0 && (
          <EmptyState
            icon={<RepoIcon className="h-5 w-5" />}
            title="No repositories registered yet"
            description="Add a public GitHub repository above (for example karpathy/micrograd), then click Analyze to generate AST symbols, call graphs, and AI Q&A context."
          />
        )}

        {!loading && repos.length > 0 && (
          <ul className="grid gap-4 md:grid-cols-2">
            {repos.map((repo) => {
              const activeJob = activeJobs[repo.id]
              const isAnalyzing = Boolean(
                activeJob && (activeJob.status === 'queued' || activeJob.status === 'running'),
              )
              const displayStatus = isAnalyzing ? activeJob.current_step : repo.status
              const tone =
                STATUS_TONE[isAnalyzing ? 'analyzing' : repo.status] ?? 'amber'

              return (
                <li
                  key={repo.id}
                  className="flex flex-col justify-between gap-4 rounded-xl border border-white/[0.08] bg-[#0c0e14] p-4 transition hover:border-white/[0.15]"
                >
                  <div className="min-w-0 space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-white">
                          {repo.name}
                        </div>
                        <a
                          href={repo.github_url}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-0.5 block truncate font-mono text-[11px] text-zinc-500 transition hover:text-indigo-300"
                        >
                          {repo.github_url}
                        </a>
                      </div>

                      <StatusBadge tone={tone} className="shrink-0">
                        {isAnalyzing && (
                          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-indigo-300" />
                        )}
                        {displayStatus}
                      </StatusBadge>
                    </div>

                    {repo.commit_sha && (
                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                        <span className="inline-flex items-center gap-1 rounded-md border border-white/[0.07] bg-white/[0.03] px-2 py-0.5 font-mono">
                          <BranchIcon className="h-3 w-3 text-zinc-400" />
                          {repo.default_branch ?? 'default'}
                        </span>
                        <span className="font-mono text-zinc-500">
                          @ {repo.commit_sha.slice(0, 7)}
                        </span>
                      </div>
                    )}

                    {isAnalyzing && activeJob && (
                      <div className="space-y-1.5 rounded-lg border border-indigo-500/20 bg-indigo-500/5 p-2.5">
                        <div className="flex justify-between text-[11px] text-indigo-300">
                          <span>Step: {activeJob.current_step}</span>
                          <span className="font-mono tabular-nums">
                            {activeJob.progress_pct}%
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.07]">
                          <div
                            className="h-full rounded-full bg-indigo-500 transition-all duration-300"
                            style={{ width: `${activeJob.progress_pct}%` }}
                          />
                        </div>
                      </div>
                    )}

                    {repo.status === 'failed' && repo.error_message && (
                      <p className="rounded-lg border border-rose-500/25 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-300">
                        {repo.error_message}
                      </p>
                    )}

                    {repo.status === 'ready' && repo.error_message && (
                      <p className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200">
                        {repo.error_message}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
                    <div className="flex flex-wrap items-center gap-2">
                      {repo.status === 'ready' && (
                        <button
                          type="button"
                          onClick={() => setExploring(repo)}
                          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white shadow-sm transition hover:bg-emerald-500 cursor-pointer"
                        >
                          Explore Code
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => void handleAnalyze(repo.id)}
                        disabled={isAnalyzing}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/35 bg-indigo-500/10 px-3 py-1.5 text-xs font-medium text-indigo-200 transition hover:bg-indigo-500/20 disabled:opacity-50 cursor-pointer"
                      >
                        <RefreshIcon
                          className={`h-3.5 w-3.5 ${isAnalyzing ? 'animate-spin' : ''}`}
                        />
                        {isAnalyzing
                          ? 'Analyzing...'
                          : repo.status === 'ready'
                            ? 'Re-analyze'
                            : 'Analyze'}
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={() => void handleDelete(repo.id)}
                      disabled={deletingId === repo.id}
                      className="rounded-lg border border-rose-500/25 px-2.5 py-1.5 text-xs font-medium text-rose-400 transition hover:bg-rose-500/10 disabled:opacity-50 cursor-pointer"
                    >
                      {deletingId === repo.id ? 'Deleting...' : 'Delete'}
                    </button>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </SectionCard>
    </div>
  )
}
