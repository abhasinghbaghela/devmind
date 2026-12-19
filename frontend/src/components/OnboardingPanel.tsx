import { useEffect, useState } from 'react'
import {
  generateOnboardingWalkthrough,
  getRepositoryOnboarding,
} from '../api/devmind'
import type {
  OnboardingBlueprintResponse,
  OnboardingWalkthroughResponse,
} from '../api/devmind'

interface OnboardingPanelProps {
  token: string
  repoId: string
  onOpenFile: (fileId: string, range?: { start: number; end: number }) => void
  onAskQuestion: (question: string) => void
}

export function OnboardingPanel({
  token,
  repoId,
  onOpenFile,
  onAskQuestion,
}: OnboardingPanelProps) {
  const [blueprint, setBlueprint] = useState<OnboardingBlueprintResponse | null>(null)
  const [walkthrough, setWalkthrough] = useState<OnboardingWalkthroughResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function loadBlueprint() {
      try {
        const res = await getRepositoryOnboarding(token, repoId)
        if (!cancelled) {
          setBlueprint(res)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load onboarding blueprint')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadBlueprint()
    return () => {
      cancelled = true
    }
  }, [token, repoId])

  async function handleGenerateWalkthrough() {
    setGenerating(true)
    setError(null)
    try {
      const guide = await generateOnboardingWalkthrough(token, repoId)
      setWalkthrough(guide)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate AI walkthrough')
    } finally {
      setGenerating(false)
    }
  }

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-6 text-sm text-slate-400">
        Analyzing repository onboarding blueprint...
      </div>
    )
  }

  if (!blueprint) {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-300">
        {error ?? 'Onboarding blueprint unavailable.'}
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Header & Detected Stack */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Developer Onboarding Blueprint &mdash; {blueprint.repo_name}
            </h3>
            <p className="text-xs text-slate-400">
              Entry points, dependency reading order, setup steps, and environment variable references
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {blueprint.detected_stack.map((tech) => (
              <span
                key={tech}
                className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 text-[11px] font-medium text-indigo-200"
              >
                {tech}
              </span>
            ))}
          </div>
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          {/* Setup & Run Guide */}
          <div className="rounded-lg border border-slate-800 bg-slate-950 p-4 space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              How to Configure &amp; Run Locally
            </div>
            <ol className="list-inside list-decimal space-y-1.5 text-xs text-slate-200">
              {blueprint.setup_steps.map((step, idx) => (
                <li key={idx}>{step}</li>
              ))}
            </ol>
          </div>

          {/* Safe Environment Variables */}
          <div className="rounded-lg border border-slate-800 bg-slate-950 p-4 space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              Environment Variables Referenced ({blueprint.env_vars.length})
            </div>
            <p className="text-[11px] text-slate-500">{blueprint.env_security_note}</p>
            {blueprint.env_vars.length === 0 ? (
              <p className="text-xs text-slate-400">No environment variable lookups detected in source files.</p>
            ) : (
              <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                {blueprint.env_vars.map((envItem) => (
                  <div
                    key={envItem.name}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs"
                  >
                    <code className="font-mono font-semibold text-emerald-300">{envItem.name}</code>
                    <span className="font-mono text-[11px] text-slate-400">
                      {envItem.locations.join(', ')}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* AI Onboarding Walkthrough */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-white">AI Contributor Walkthrough</h3>
            <p className="text-xs text-slate-400">
              Source-cited execution flow and architectural walkthrough tailored for new contributors
            </p>
          </div>
          <button
            type="button"
            disabled={generating}
            onClick={() => void handleGenerateWalkthrough()}
            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {generating
              ? 'Generating Walkthrough...'
              : walkthrough
                ? 'Regenerate Walkthrough'
                : 'Generate AI Walkthrough'}
          </button>
        </div>

        {!walkthrough ? (
          <p className="text-xs text-slate-400">
            Click <strong>Generate AI Walkthrough</strong> to create a grounded walkthrough of request/execution flow with verified line citations.
          </p>
        ) : (
          <div className="space-y-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3.5 text-xs leading-relaxed text-slate-200">
              {walkthrough.overview}
            </div>

            {walkthrough.execution_flow_steps.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Execution Flow
                </div>
                <div className="space-y-2">
                  {walkthrough.execution_flow_steps.map((step, idx) => (
                    <div
                      key={`${step.file_path}-${idx}`}
                      className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-white">
                          {idx + 1}. {step.title}
                        </span>
                        <button
                          type="button"
                          onClick={() => onOpenFile(step.file_id)}
                          className="font-mono text-[11px] text-indigo-300 hover:underline cursor-pointer"
                        >
                          {step.file_path}
                          {step.symbol_name ? ` :: ${step.symbol_name}` : ''}
                        </button>
                      </div>
                      <p className="text-slate-300">{step.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {walkthrough.citations.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Verified Source Citations ({walkthrough.citations.length})
                </div>
                <div className="flex flex-wrap gap-2">
                  {walkthrough.citations.map((cit, idx) => (
                    <button
                      key={`${cit.file_path}-${cit.start_line}-${idx}`}
                      type="button"
                      onClick={() =>
                        onOpenFile(cit.file_id, {
                          start: cit.start_line,
                          end: cit.end_line,
                        })
                      }
                      title={cit.reason}
                      className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-[11px] text-emerald-200 hover:bg-emerald-500/20 cursor-pointer"
                    >
                      {cit.file_path}:{cit.start_line}-{cit.end_line}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Entry Points & Suggested Reading Path */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">
            Detected Entry Points ({blueprint.entry_points.length})
          </h3>
          {blueprint.entry_points.length === 0 ? (
            <p className="text-xs text-slate-400">No explicit entry point files detected.</p>
          ) : (
            <div className="space-y-2">
              {blueprint.entry_points.map((ep) => (
                <button
                  key={ep.file_id}
                  type="button"
                  onClick={() => onOpenFile(ep.file_id)}
                  className="w-full rounded-lg border border-slate-800 bg-slate-950 p-3 text-left text-xs hover:border-indigo-500/40 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium text-indigo-300">{ep.path}</span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                      {ep.kind}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{ep.reason}</p>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">
            Suggested Contributor Reading Path ({blueprint.reading_path.length})
          </h3>
          <div className="space-y-2">
            {blueprint.reading_path.map((step) => (
              <div
                key={step.file_id}
                className="flex items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-300">
                      Step {step.step_number} &bull; {step.stage}
                    </span>
                    <span className="truncate font-mono text-slate-100">{step.path}</span>
                  </div>
                  <p className="text-[11px] text-slate-400">{step.reason}</p>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenFile(step.file_id)}
                  className="shrink-0 rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800 cursor-pointer"
                >
                  Open File
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Starter Onboarding Questions */}
      {blueprint.starter_questions.length > 0 && (
        <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Ask AI Onboarding Assistant
          </div>
          <div className="flex flex-wrap gap-2">
            {blueprint.starter_questions.map((question) => (
              <button
                key={question}
                type="button"
                onClick={() => onAskQuestion(question)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-left text-xs text-slate-200 hover:border-indigo-500/40 cursor-pointer"
              >
                {question}
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
