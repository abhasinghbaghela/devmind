import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  getCoverageInsights,
  investigateRepositoryBug,
  reviewRepositoryFile,
} from '../api/devmind'
import type {
  BugInvestigationResponse,
  CodeFileDetail,
  CodeFileSummary,
  CodeReviewResponse,
  CoverageInsightsResponse,
} from '../api/devmind'

interface InsightsPanelProps {
  token: string
  repoId: string
  files: CodeFileSummary[]
  selectedFile: CodeFileDetail | null
  onJumpToLocation: (fileId: string, range?: { start: number; end: number }) => void
}

const SEVERITY_BADGES: Record<string, string> = {
  high: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  medium: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  low: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
}

export function InsightsPanel({
  token,
  repoId,
  files,
  selectedFile,
  onJumpToLocation,
}: InsightsPanelProps) {
  const [coverage, setCoverage] = useState<CoverageInsightsResponse | null>(null)
  const [loadingCoverage, setLoadingCoverage] = useState(true)
  const [coverageError, setCoverageError] = useState<string | null>(null)

  const [reviewFileId, setReviewFileId] = useState<string>('')
  const [reviewFocus, setReviewFocus] = useState('')
  const [reviewing, setReviewing] = useState(false)
  const [reviewError, setReviewError] = useState<string | null>(null)
  const [reviewResult, setReviewResult] = useState<CodeReviewResponse | null>(null)

  const [errorText, setErrorText] = useState('')
  const [investigating, setInvestigating] = useState(false)
  const [bugError, setBugError] = useState<string | null>(null)
  const [bugResult, setBugResult] = useState<BugInvestigationResponse | null>(null)

  const effectiveReviewFileId = reviewFileId || selectedFile?.id || files[0]?.id || ''

  async function refreshCoverage() {
    setLoadingCoverage(true)
    setCoverageError(null)
    try {
      const data = await getCoverageInsights(token, repoId)
      setCoverage(data)
    } catch (err) {
      setCoverageError(
        err instanceof Error ? err.message : 'Failed to load coverage insights',
      )
    } finally {
      setLoadingCoverage(false)
    }
  }

  useEffect(() => {
    let cancelled = false

    async function loadInitialCoverage() {
      try {
        const data = await getCoverageInsights(token, repoId)
        if (!cancelled) {
          setCoverage(data)
          setCoverageError(null)
        }
      } catch (err) {
        if (!cancelled) {
          setCoverageError(
            err instanceof Error ? err.message : 'Failed to load coverage insights',
          )
        }
      } finally {
        if (!cancelled) {
          setLoadingCoverage(false)
        }
      }
    }

    void loadInitialCoverage()
    return () => {
      cancelled = true
    }
  }, [token, repoId])

  async function runReviewForFile(targetFileId: string) {
    if (!targetFileId) return
    setReviewFileId(targetFileId)
    setReviewing(true)
    setReviewError(null)
    try {
      const result = await reviewRepositoryFile(token, repoId, targetFileId, {
        focus: reviewFocus,
      })
      setReviewResult(result)
    } catch (err) {
      setReviewError(err instanceof Error ? err.message : 'AI code review failed')
    } finally {
      setReviewing(false)
    }
  }

  async function handleReviewSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await runReviewForFile(effectiveReviewFileId)
  }

  async function handleBugSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = errorText.trim()
    if (trimmed.length < 3) return
    setInvestigating(true)
    setBugError(null)
    try {
      const result = await investigateRepositoryBug(token, repoId, trimmed)
      setBugResult(result)
    } catch (err) {
      setBugError(err instanceof Error ? err.message : 'Bug investigation failed')
    } finally {
      setInvestigating(false)
    }
  }

  return (
    <div className="space-y-5">
      {/* Test Coverage Insights */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-white">Test Coverage Insights</h3>
            <p className="text-xs text-slate-400">
              Static link analysis between test suites and production hotspots
            </p>
          </div>
          <button
            type="button"
            onClick={() => void refreshCoverage()}
            disabled={loadingCoverage}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
          >
            {loadingCoverage ? 'Refreshing...' : 'Refresh'}
          </button>
        </div>

        {coverageError && (
          <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {coverageError}
          </p>
        )}

        {coverage && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="text-[11px] text-slate-400">Estimated Coverage</div>
                <div className="mt-1 text-lg font-semibold text-emerald-400">
                  {coverage.coverage_ratio_pct}%
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="text-[11px] text-slate-400">Source Files</div>
                <div className="mt-1 text-lg font-semibold text-white">
                  {coverage.total_source_files}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="text-[11px] text-slate-400">Detected Test Files</div>
                <div className="mt-1 text-lg font-semibold text-indigo-300">
                  {coverage.total_test_files}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="text-[11px] text-slate-400">Untested Files</div>
                <div className="mt-1 text-lg font-semibold text-amber-300">
                  {coverage.untested_source_files}
                </div>
              </div>
            </div>

            {coverage.untested_hotspots.length === 0 ? (
              <p className="text-xs text-emerald-400">
                All detected source files are linked to at least one test file.
              </p>
            ) : (
              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Untested High-Risk Hotspots
                </h4>
                <div className="space-y-2">
                  {coverage.untested_hotspots.slice(0, 6).map((item) => (
                    <div
                      key={item.file_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-mono text-xs text-slate-200">
                          {item.path}
                        </div>
                        <div className="text-[11px] text-slate-400">
                          Score {item.hotspot_score} &bull; {item.reasons.join(' • ')}
                        </div>
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => onJumpToLocation(item.file_id)}
                          className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-800 cursor-pointer"
                        >
                          View
                        </button>
                        <button
                          type="button"
                          onClick={() => void runReviewForFile(item.file_id)}
                          disabled={reviewing}
                          className="rounded border border-indigo-500/40 bg-indigo-500/10 px-2.5 py-1 text-[11px] text-indigo-300 hover:bg-indigo-500/20 disabled:opacity-50 cursor-pointer"
                        >
                          Review File
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </section>

      {/* AI Code Review */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-white">AI Code Review</h3>
          <p className="text-xs text-slate-400">
            Line-verified findings grounded in AST symbols and dependency callers/callees
          </p>
        </div>

        <form onSubmit={(e) => void handleReviewSubmit(e)} className="flex flex-col gap-2 sm:flex-row">
          <select
            aria-label="File to review"
            value={effectiveReviewFileId}
            onChange={(e) => setReviewFileId(e.target.value)}
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white focus:border-indigo-500 focus:outline-none"
          >
            {files.map((f) => (
              <option key={f.id} value={f.id}>
                {f.path}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={reviewFocus}
            onChange={(e) => setReviewFocus(e.target.value)}
            placeholder="Optional focus (e.g. security, edge cases)"
            className="sm:w-64 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={reviewing || !effectiveReviewFileId}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {reviewing ? 'Reviewing...' : 'Run AI Review'}
          </button>
        </form>

        {reviewError && (
          <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {reviewError}
          </p>
        )}

        {reviewResult && (
          <div className="space-y-3 border-t border-slate-800 pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold text-indigo-300">
                {reviewResult.path}
              </span>
              <span className="text-[11px] text-slate-400">
                {reviewResult.findings.length} verified finding(s)
              </span>
            </div>
            <p className="text-xs text-slate-300">{reviewResult.summary}</p>

            {reviewResult.findings.length === 0 ? (
              <p className="text-xs text-emerald-400">
                No critical issues found in this file.
              </p>
            ) : (
              <div className="space-y-2.5">
                {reviewResult.findings.map((finding, idx) => {
                  const badgeStyle =
                    SEVERITY_BADGES[finding.severity] ??
                    'bg-slate-800 text-slate-300 border-slate-700'
                  return (
                    <div
                      key={`${finding.title}-${idx}`}
                      className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${badgeStyle}`}
                          >
                            {finding.severity}
                          </span>
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                            {finding.category}
                          </span>
                          <span className="text-xs font-medium text-white">
                            {finding.title}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            onJumpToLocation(reviewResult.file_id, {
                              start: finding.start_line,
                              end: finding.end_line,
                            })
                          }
                          className="rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 font-mono text-[11px] text-indigo-300 hover:bg-indigo-500/20 cursor-pointer"
                        >
                          {reviewResult.path}:{finding.start_line}-{finding.end_line}
                        </button>
                      </div>
                      <p className="text-xs text-slate-300">{finding.explanation}</p>
                      <p className="text-[11px] text-emerald-300/90">
                        Suggestion: {finding.suggestion}
                      </p>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        )}
      </section>

      {/* AI Bug Investigation */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-white">Bug Investigation Assistant</h3>
          <p className="text-xs text-slate-400">
            Paste an error message or stack trace to locate suspect files and root cause
          </p>
        </div>

        <form onSubmit={(e) => void handleBugSubmit(e)} className="space-y-2.5">
          <textarea
            rows={4}
            value={errorText}
            onChange={(e) => setErrorText(e.target.value)}
            placeholder="Paste Python/JS stack trace or error message..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={investigating || errorText.trim().length < 3}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {investigating ? 'Investigating...' : 'Investigate Bug'}
          </button>
        </form>

        {bugError && (
          <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {bugError}
          </p>
        )}

        {bugResult && (
          <div className="space-y-3 border-t border-slate-800 pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium text-indigo-300 uppercase">
                Confidence: {bugResult.confidence}
              </span>
              {bugResult.matched_traceback_files.length > 0 && (
                <span className="text-[11px] text-slate-400">
                  Matched frames: {bugResult.matched_traceback_files.join(', ')}
                </span>
              )}
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                Likely Root Cause
              </div>
              <p className="mt-1 text-xs text-slate-200">{bugResult.likely_root_cause}</p>
            </div>

            {bugResult.suspect_locations.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Verified Suspect Locations
                </div>
                {bugResult.suspect_locations.map((loc, idx) => (
                  <div
                    key={`${loc.file_id}-${loc.start_line}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2"
                  >
                    <p className="text-xs text-slate-300">{loc.reason}</p>
                    <button
                      type="button"
                      onClick={() =>
                        onJumpToLocation(loc.file_id, {
                          start: loc.start_line,
                          end: loc.end_line,
                        })
                      }
                      className="rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 font-mono text-[11px] text-indigo-300 hover:bg-indigo-500/20 cursor-pointer"
                    >
                      {loc.file_path}:{loc.start_line}-{loc.end_line}
                    </button>
                  </div>
                ))}
              </div>
            )}

            {bugResult.investigation_steps.length > 0 && (
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Investigation Steps
                </div>
                <ol className="mt-1 list-inside list-decimal space-y-1 text-xs text-slate-300">
                  {bugResult.investigation_steps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ol>
              </div>
            )}

            <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-emerald-300">
                Suggested Fix
              </div>
              <p className="mt-1 text-xs text-slate-200">{bugResult.suggested_fix}</p>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
