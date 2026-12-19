import { useEffect, useState } from 'react'
import {
  generateOnboardingWalkthrough,
  getRepositoryOnboarding,
} from '../api/devmind'
import type {
  OnboardingBlueprintResponse,
  OnboardingWalkthroughResponse,
} from '../api/devmind'
import { CompassIcon, SparklesIcon } from './ui/Icons'
import { SectionCard, SkeletonBlock, StatusBadge } from './ui/Primitives'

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
      <div className="space-y-4">
        <SkeletonBlock className="h-44 w-full" />
        <SkeletonBlock className="h-56 w-full" />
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
      <SectionCard
        title={
          <span className="inline-flex items-center gap-2">
            <CompassIcon className="h-4 w-4 text-indigo-400" />
            <span>Developer Onboarding Blueprint &mdash; {blueprint.repo_name}</span>
          </span>
        }
        subtitle="Entry points, dependency reading order, setup commands, and environment variable references."
        actions={
          <div className="flex flex-wrap gap-1.5">
            {blueprint.detected_stack.map((tech) => (
              <StatusBadge key={tech} tone="indigo">
                {tech}
              </StatusBadge>
            ))}
          </div>
        }
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-4 space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
              How to Configure &amp; Run Locally
            </div>
            <ol className="list-inside list-decimal space-y-1.5 text-xs leading-relaxed text-zinc-200">
              {blueprint.setup_steps.map((step, idx) => (
                <li key={idx}>{step}</li>
              ))}
            </ol>
          </div>

          <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-4 space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
              Environment Variables Referenced ({blueprint.env_vars.length})
            </div>
            <p className="text-[11px] text-zinc-500">{blueprint.env_security_note}</p>
            {blueprint.env_vars.length === 0 ? (
              <p className="text-xs text-zinc-400">
                No environment variable lookups detected in source files.
              </p>
            ) : (
              <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                {blueprint.env_vars.map((envItem) => (
                  <div
                    key={envItem.name}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#12151c] px-2.5 py-1.5 text-xs"
                  >
                    <code className="font-mono font-semibold text-emerald-300">
                      {envItem.name}
                    </code>
                    <span className="font-mono text-[11px] text-zinc-400">
                      {envItem.locations.join(', ')}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </SectionCard>

      {/* AI Onboarding Walkthrough */}
      <SectionCard
        title="AI Contributor Walkthrough"
        subtitle="Source-cited execution flow and architectural walkthrough tailored for new contributors."
        actions={
          <button
            type="button"
            disabled={generating}
            onClick={() => void handleGenerateWalkthrough()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            <SparklesIcon className="h-3.5 w-3.5" />
            {generating
              ? 'Generating Walkthrough...'
              : walkthrough
                ? 'Regenerate Walkthrough'
                : 'Generate AI Walkthrough'}
          </button>
        }
      >
        {!walkthrough ? (
          <p className="text-xs text-zinc-400">
            Click <strong>Generate AI Walkthrough</strong> to create a grounded walkthrough of request/execution flow with verified line citations.
          </p>
        ) : (
          <div className="space-y-4">
            <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-3.5 text-xs leading-relaxed text-zinc-200">
              {walkthrough.overview}
            </div>

            {walkthrough.execution_flow_steps.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Execution Flow
                </div>
                <div className="space-y-2">
                  {walkthrough.execution_flow_steps.map((step, idx) => (
                    <div
                      key={`${step.file_path}-${idx}`}
                      className="rounded-lg border border-white/[0.07] bg-[#090b10] p-3 space-y-1 text-xs"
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
                      <p className="text-zinc-300">{step.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {walkthrough.citations.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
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
                      className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] text-emerald-200 hover:bg-emerald-500/20 cursor-pointer"
                    >
                      {cit.file_path}:{cit.start_line}-{cit.end_line}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </SectionCard>

      {/* Entry Points & Suggested Reading Path */}
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={`Detected Entry Points (${blueprint.entry_points.length})`}>
          {blueprint.entry_points.length === 0 ? (
            <p className="text-xs text-zinc-400">No explicit entry point files detected.</p>
          ) : (
            <div className="space-y-2">
              {blueprint.entry_points.map((ep) => (
                <button
                  key={ep.file_id}
                  type="button"
                  onClick={() => onOpenFile(ep.file_id)}
                  className="w-full rounded-lg border border-white/[0.07] bg-[#090b10] p-3 text-left text-xs transition hover:border-indigo-500/40 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium text-indigo-300">{ep.path}</span>
                    <StatusBadge tone="neutral">{ep.kind}</StatusBadge>
                  </div>
                  <p className="mt-1 text-[11px] text-zinc-400">{ep.reason}</p>
                </button>
              ))}
            </div>
          )}
        </SectionCard>

        <SectionCard title={`Suggested Contributor Reading Path (${blueprint.reading_path.length})`}>
          <div className="space-y-2">
            {blueprint.reading_path.map((step) => (
              <div
                key={step.file_id}
                className="flex items-start justify-between gap-3 rounded-lg border border-white/[0.07] bg-[#090b10] p-3 text-xs"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone="indigo">
                      Step {step.step_number} &bull; {step.stage}
                    </StatusBadge>
                    <span className="truncate font-mono text-zinc-100">{step.path}</span>
                  </div>
                  <p className="text-[11px] text-zinc-400">{step.reason}</p>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenFile(step.file_id)}
                  className="shrink-0 rounded-lg border border-white/[0.09] px-2.5 py-1 text-[11px] text-zinc-200 hover:bg-white/[0.06] cursor-pointer"
                >
                  Open File
                </button>
              </div>
            ))}
          </div>
        </SectionCard>
      </div>

      {/* Starter Onboarding Questions */}
      {blueprint.starter_questions.length > 0 && (
        <SectionCard title="Ask AI Onboarding Assistant">
          <div className="flex flex-wrap gap-2">
            {blueprint.starter_questions.map((question) => (
              <button
                key={question}
                type="button"
                onClick={() => onAskQuestion(question)}
                className="rounded-lg border border-white/[0.08] bg-[#090b10] px-3 py-2 text-left text-xs text-zinc-200 transition hover:border-indigo-500/40 hover:text-white cursor-pointer"
              >
                {question}
              </button>
            ))}
          </div>
        </SectionCard>
      )}
    </div>
  )
}
