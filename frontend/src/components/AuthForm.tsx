import { useState } from 'react'
import type { FormEvent } from 'react'
import { loginUser, registerUser } from '../api/devmind'
import {
  CodeIcon,
  CompassIcon,
  DevMindLogo,
  GitPrIcon,
  GraphIcon,
} from './ui/Icons'

interface AuthFormProps {
  onAuthenticated: (token: string) => void
  notice?: string | null
}

const CAPABILITIES = [
  {
    Icon: CodeIcon,
    title: 'AST-Aware Code Explorer & Hybrid RAG',
    desc: 'Tree-sitter symbol indexing paired with pgvector + keyword RRF search.',
  },
  {
    Icon: GraphIcon,
    title: 'Interactive Call & Dependency Graphs',
    desc: 'Inspect cross-file symbol calls, cycles, and modification blast radius.',
  },
  {
    Icon: GitPrIcon,
    title: 'Transparent PR Risk Intelligence',
    desc: 'Diff-hunk symbol mapping, coverage gap flags, and weighted risk scorecards.',
  },
  {
    Icon: CompassIcon,
    title: 'Onboarding & Safe Unit Test Candidates',
    desc: 'Guided contributor reading paths and branch-aware pytest/vitest drafts.',
  },
]

export function AuthForm({ onAuthenticated, notice }: AuthFormProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)

    try {
      if (mode === 'register') {
        await registerUser(email, password)
      }
      const tokenData = await loginUser(email, password)
      onAuthenticated(tokenData.access_token)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="grid w-full max-w-4xl gap-8 md:grid-cols-[1.15fr_1fr] md:items-center">
      {/* Left: Product Positioning */}
      <div className="hidden space-y-6 md:block">
        <div className="inline-flex items-center gap-2 rounded-full border border-indigo-500/25 bg-indigo-500/10 px-3 py-1 text-[11px] font-medium text-indigo-300">
          <DevMindLogo className="h-4 w-4" />
          <span>AI-Powered Engineering Intelligence</span>
        </div>

        <div className="space-y-2.5">
          <h2 className="text-3xl font-semibold tracking-tight text-white">
            Understand any codebase in minutes, not days.
          </h2>
          <p className="text-sm leading-relaxed text-zinc-400">
            Index public GitHub repositories with Tree-sitter AST parsing, interactive dependency graphs, line-cited Q&amp;A, and pull request risk analysis.
          </p>
        </div>

        <div className="space-y-3 pt-1">
          {CAPABILITIES.map(({ Icon, title, desc }) => (
            <div
              key={title}
              className="flex items-start gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3"
            >
              <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-indigo-500/25 bg-indigo-500/10 text-indigo-300">
                <Icon className="h-4 w-4" />
              </div>
              <div>
                <div className="text-xs font-medium text-zinc-100">{title}</div>
                <div className="mt-0.5 text-[11px] leading-relaxed text-zinc-400">
                  {desc}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Right: Auth Card */}
      <section className="rounded-2xl border border-white/[0.09] bg-[#12151c] p-6 shadow-2xl shadow-black/40 sm:p-7">
        <div className="mb-5 space-y-1">
          <h2 className="text-lg font-semibold tracking-tight text-white">
            {mode === 'login' ? 'Welcome back' : 'Create your workspace'}
          </h2>
          <p className="text-xs text-zinc-400">
            {mode === 'login'
              ? 'Sign in to access your indexed repositories and AI tools.'
              : 'Register a developer account to start analyzing GitHub repositories.'}
          </p>
        </div>

        <div className="grid grid-cols-2 gap-1 rounded-xl border border-white/[0.07] bg-[#090b10] p-1">
          <button
            type="button"
            onClick={() => {
              setMode('login')
              setError(null)
            }}
            className={`rounded-lg px-3 py-2 text-xs font-medium transition cursor-pointer ${
              mode === 'login'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register')
              setError(null)
            }}
            className={`rounded-lg px-3 py-2 text-xs font-medium transition cursor-pointer ${
              mode === 'register'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          {notice && (
            <div
              role="status"
              className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200"
            >
              {notice}
            </div>
          )}
          <div>
            <label htmlFor="auth-email" className="block text-xs font-medium text-zinc-300">
              Email
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="mt-1.5 w-full rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 text-sm text-white placeholder:text-zinc-500 transition focus:border-indigo-400/60 focus:outline-none focus:ring-2 focus:ring-indigo-500/25"
            />
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="auth-password" className="block text-xs font-medium text-zinc-300">
                Password{' '}
                {mode === 'register' && (
                  <span className="text-zinc-500">(min 8 chars)</span>
                )}
              </label>
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="text-[11px] text-zinc-400 hover:text-zinc-200 cursor-pointer"
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
            <input
              id="auth-password"
              type={showPassword ? 'text' : 'password'}
              required
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              minLength={mode === 'register' ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1.5 w-full rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 text-sm text-white placeholder:text-zinc-500 transition focus:border-indigo-400/60 focus:outline-none focus:ring-2 focus:ring-indigo-500/25"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {submitting
              ? 'Please wait...'
              : mode === 'login'
                ? 'Sign In'
                : 'Create Account'}
          </button>
        </form>
      </section>
    </div>
  )
}
