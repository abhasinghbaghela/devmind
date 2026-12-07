import { useCallback, useEffect, useState } from 'react'

interface HealthResponse {
  status: string
  service: string
  database: string
}

const API_BASE_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const checkHealth = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)

    try {
      const response = await fetch(`${API_BASE_URL}/api/health`, { signal })
      const data = (await response.json()) as HealthResponse
      setHealth(data)

      if (!response.ok) {
        setError(`API responded with status ${response.status}`)
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return
      }
      setHealth(null)
      setError('Could not reach the FastAPI backend. Is Uvicorn running?')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void checkHealth(controller.signal)
    return () => controller.abort()
  }, [checkHealth])

  const isHealthy = health?.status === 'ok' && health?.database === 'connected'

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
      <div className="w-full max-w-lg space-y-6">
        <header>
          <h1 className="text-3xl font-bold tracking-tight text-white">DevMind</h1>
          <p className="mt-1 text-sm text-slate-400">
            AI-powered Codebase Intelligence Assistant
          </p>
        </header>

        <section className="rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-lg">
          <div className="flex items-center justify-between gap-4 border-b border-slate-800 pb-4">
            <h2 className="text-base font-semibold text-slate-100">
              System Health Check
            </h2>
            {!loading && (
              <span
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  isHealthy
                    ? 'bg-emerald-500/15 text-emerald-400'
                    : 'bg-rose-500/15 text-rose-400'
                }`}
              >
                {isHealthy ? 'Connected' : 'Disconnected'}
              </span>
            )}
          </div>

          <div className="mt-4 space-y-2 text-sm">
            {loading && <p className="text-slate-400">Checking backend connection...</p>}

            {!loading && health && (
              <div className="space-y-2 text-slate-300">
                <p>
                  <span className="text-slate-400">API Status:</span> {health.status}
                </p>
                <p>
                  <span className="text-slate-400">Service:</span> {health.service}
                </p>
                <p>
                  <span className="text-slate-400">Database:</span> {health.database}
                </p>
              </div>
            )}

            {!loading && error && (
              <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-rose-400">
                {error}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={() => void checkHealth()}
            disabled={loading}
            className="mt-5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {loading ? 'Checking...' : 'Re-check Connection'}
          </button>
        </section>
      </div>
    </main>
  )
}

export default App
