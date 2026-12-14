import { useEffect, useState } from 'react'
import { fetchCurrentUser, fetchHealth } from './api/devmind'
import type { HealthResponse, User } from './api/devmind'
import { AuthForm } from './components/AuthForm'
import { RepoDashboard } from './components/RepoDashboard'

const TOKEN_STORAGE_KEY = 'devmind_token'

function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY),
  )
  const [user, setUser] = useState<User | null>(null)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)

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
    setToken(newToken)
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    setToken(null)
    setUser(null)
  }

  const checkingSession = Boolean(token) && user === null
  const isHealthy = health?.status === 'ok' && health?.database === 'connected'
  const isSignedIn = !checkingSession && Boolean(token && user)

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 px-4 py-10">
      <div
        className={`mx-auto w-full space-y-6 ${
          isSignedIn ? 'max-w-6xl' : 'max-w-2xl'
        }`}
      >
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">DevMind</h1>
            <p className="text-xs text-slate-400">
              AI-powered Codebase Intelligence Assistant
            </p>
          </div>

          <span
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              isHealthy
                ? 'bg-emerald-500/15 text-emerald-400'
                : 'bg-rose-500/15 text-rose-400'
            }`}
          >
            {healthError ? healthError : isHealthy ? 'API Connected' : 'API Checking...'}
          </span>
        </header>

        {checkingSession && (
          <p className="text-sm text-slate-400">Restoring your session...</p>
        )}

        {!checkingSession && (!token || !user) && (
          <AuthForm onAuthenticated={handleAuthenticated} />
        )}

        {!checkingSession && token && user && (
          <RepoDashboard token={token} user={user} onLogout={handleLogout} />
        )}
      </div>
    </main>
  )
}

export default App
