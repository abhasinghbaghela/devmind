import { useEffect, useState } from 'react'
import { fetchCurrentUser, fetchHealth, setUnauthorizedHandler } from './api/devmind'
import type { HealthResponse, Repository, User } from './api/devmind'
import { AuthForm } from './components/AuthForm'
import { RepoDashboard } from './components/RepoDashboard'
import { StatusBadge } from './components/ui/Primitives'
import {
  CloseIcon,
  CodeIcon,
  CompassIcon,
  DevMindLogo,
  GitPrIcon,
  GraphIcon,
  MenuIcon,
  RepoIcon,
  ShieldIcon,
} from './components/ui/Icons'

const TOKEN_STORAGE_KEY = 'devmind_token'

export type WorkspaceTab =
  | 'explorer'
  | 'architecture'
  | 'insights'
  | 'pr'
  | 'onboarding'

const WORKSPACE_NAV: Array<{
  id: WorkspaceTab
  label: string
  Icon: typeof CodeIcon
}> = [
  { id: 'explorer', label: 'Code & AI Chat', Icon: CodeIcon },
  { id: 'architecture', label: 'Architecture & Hotspots', Icon: GraphIcon },
  { id: 'insights', label: 'Code Review & Insights', Icon: ShieldIcon },
  { id: 'pr', label: 'PR & Blast Radius', Icon: GitPrIcon },
  { id: 'onboarding', label: 'Developer Onboarding', Icon: CompassIcon },
]

function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY),
  )
  const [user, setUser] = useState<User | null>(null)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)

  const [exploringRepo, setExploringRepo] = useState<Repository | null>(null)
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('explorer')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [sessionNotice, setSessionNotice] = useState<string | null>(null)

  useEffect(() => {
    setUnauthorizedHandler(() => {
      localStorage.removeItem(TOKEN_STORAGE_KEY)
      setToken(null)
      setUser(null)
      setExploringRepo(null)
      setActiveTab('explorer')
      setMobileNavOpen(false)
      setSessionNotice('Your session expired. Please sign in again.')
    })
    return () => setUnauthorizedHandler(null)
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    async function loadHealth() {
      try {
        const data = await fetchHealth(controller.signal)
        setHealth(data)
        setHealthError(null)
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return
        }
        setHealth(null)
        setHealthError('Backend unreachable')
      }
    }

    void loadHealth()
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!token) {
      return
    }

    let cancelled = false

    async function loadUser(activeToken: string) {
      try {
        const currentUser = await fetchCurrentUser(activeToken)
        if (!cancelled) {
          setUser(currentUser)
        }
      } catch {
        if (!cancelled) {
          localStorage.removeItem(TOKEN_STORAGE_KEY)
          setToken(null)
          setUser(null)
        }
      }
    }

    void loadUser(token)
    return () => {
      cancelled = true
    }
  }, [token])

  function handleAuthenticated(newToken: string) {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken)
    setSessionNotice(null)
    setToken(newToken)
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    setSessionNotice(null)
    setToken(null)
    setUser(null)
    setExploringRepo(null)
    setActiveTab('explorer')
    setMobileNavOpen(false)
  }

  const checkingSession = Boolean(token) && user === null
  const isHealthy = health?.status === 'ok' && health?.database === 'connected'
  const isSignedIn = !checkingSession && Boolean(token && user)
  const healthLabel = healthError
    ? healthError
    : isHealthy
      ? 'API Connected'
      : 'API Checking...'

  if (!isSignedIn) {
    return (
      <main className="min-h-screen bg-[#09090b] text-zinc-100 flex flex-col">
        <header className="border-b border-white/[0.07] bg-[#09090b]/85 backdrop-blur-md">
          <div className="mx-auto flex h-14 w-full max-w-5xl items-center justify-between px-4 sm:px-6">
            <div className="flex items-center gap-2.5">
              <DevMindLogo className="h-7 w-7 text-indigo-300" />
              <div className="flex items-baseline gap-2">
                <h1 className="text-sm font-semibold tracking-tight text-white">
                  DevMind
                </h1>
                <span className="hidden text-xs text-zinc-500 sm:inline">
                  Codebase Intelligence Platform
                </span>
              </div>
            </div>

            <StatusBadge tone={isHealthy ? 'emerald' : 'rose'}>
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  isHealthy ? 'bg-emerald-400' : 'bg-rose-400'
                }`}
              />
              {healthLabel}
            </StatusBadge>
          </div>
        </header>

        <div className="flex flex-1 items-center justify-center px-4 py-10">
          {checkingSession ? (
            <div className="w-full max-w-sm rounded-2xl border border-white/[0.08] bg-[#12151c] p-6 text-center">
              <div className="mx-auto mb-3 h-5 w-5 animate-spin rounded-full border-2 border-indigo-400 border-t-transparent" />
              <p className="text-sm text-zinc-300">Restoring your session...</p>
            </div>
          ) : (
            <AuthForm onAuthenticated={handleAuthenticated} notice={sessionNotice} />
          )}
        </div>
      </main>
    )
  }

  const activeNavMeta = WORKSPACE_NAV.find((item) => item.id === activeTab)

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div className="space-y-6">
        <div className="flex items-center justify-between px-2">
          <div className="flex items-center gap-2.5">
            <DevMindLogo className="h-7 w-7 text-indigo-300" />
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-white">
                DevMind
              </h1>
              <p className="text-[11px] text-zinc-500">Engineering AI</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileNavOpen(false)}
            aria-label="Close navigation"
            className="rounded-lg p-1 text-zinc-400 hover:bg-white/[0.06] hover:text-white lg:hidden"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <nav aria-label="Primary navigation" className="space-y-1">
          <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
            Workspace
          </div>
          <button
            type="button"
            onClick={() => {
              setExploringRepo(null)
              setActiveTab('explorer')
              setMobileNavOpen(false)
            }}
            className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition cursor-pointer ${
              !exploringRepo
                ? 'bg-white/[0.08] text-white shadow-[inset_0_1px_0_0_rgba(255,255,255,0.05)]'
                : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200'
            }`}
          >
            <RepoIcon className="h-4 w-4 shrink-0 text-indigo-400" />
            <span>Repositories</span>
          </button>
        </nav>

        {exploringRepo && (
          <nav aria-label="Repository tools" className="space-y-1 border-t border-white/[0.06] pt-4">
            <div className="px-2 pb-1">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                Active Repository
              </div>
              <div className="mt-1 truncate font-mono text-xs font-medium text-indigo-300">
                {exploringRepo.name}
              </div>
            </div>
            {WORKSPACE_NAV.map(({ id, label, Icon }) => {
              const selected = activeTab === id
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    setActiveTab(id)
                    setMobileNavOpen(false)
                  }}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition cursor-pointer ${
                    selected
                      ? 'bg-indigo-500/15 text-indigo-200 border border-indigo-500/30'
                      : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200 border border-transparent'
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${selected ? 'text-indigo-300' : 'text-zinc-500'}`} />
                  <span className="truncate">{label}</span>
                </button>
              )
            })}
          </nav>
        )}
      </div>

      <div className="space-y-3 border-t border-white/[0.06] pt-4">
        <div className="rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2.5">
          <div className="text-[10px] uppercase tracking-wider text-zinc-500">
            Signed in
          </div>
          <div className="mt-0.5 truncate text-xs font-medium text-zinc-200">
            {user?.email}
          </div>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="w-full rounded-lg border border-white/[0.08] bg-white/[0.02] px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:bg-white/[0.07] hover:text-white cursor-pointer"
        >
          Sign Out
        </button>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:shrink-0 lg:flex-col border-r border-white/[0.07] bg-[#0d0f14] p-4">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-xs"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-10 flex w-64 flex-col border-r border-white/[0.08] bg-[#0d0f14] p-4">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-white/[0.07] bg-[#09090b]/85 px-4 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation"
              className="rounded-lg border border-white/[0.08] p-1.5 text-zinc-400 hover:bg-white/[0.06] hover:text-white lg:hidden"
            >
              <MenuIcon className="h-4 w-4" />
            </button>
            <div className="flex min-w-0 items-center gap-2 text-xs">
              <span className="text-zinc-500">Workspace</span>
              <span className="text-zinc-600">/</span>
              <span className="truncate font-medium text-zinc-200">
                {exploringRepo ? exploringRepo.name : 'Repositories'}
              </span>
              {exploringRepo && activeNavMeta && (
                <>
                  <span className="hidden text-zinc-600 sm:inline">/</span>
                  <span className="hidden truncate text-indigo-300 sm:inline">
                    {activeNavMeta.label}
                  </span>
                </>
              )}
            </div>
          </div>

          <StatusBadge tone={isHealthy ? 'emerald' : 'rose'}>
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                isHealthy ? 'bg-emerald-400' : 'bg-rose-400'
              }`}
            />
            {healthLabel}
          </StatusBadge>
        </header>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-7xl">
            <RepoDashboard
              token={token!}
              exploringRepo={exploringRepo}
              onExploreRepo={(repo) => {
                setExploringRepo(repo)
                setActiveTab('explorer')
              }}
              activeWorkspaceTab={activeTab}
              onChangeWorkspaceTab={setActiveTab}
            />
          </div>
        </main>
      </div>
    </div>
  )
}

export default App
