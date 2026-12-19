import { useState } from 'react'
import type { FormEvent } from 'react'
import { analyzePullRequest, calculateBlastRadius } from '../api/devmind'
import type {
  BlastRadiusResponse,
  CodeFileDetail,
  CodeFileSummary,
  PRAnalysisResponse,
} from '../api/devmind'

interface PrAnalyzerPanelProps {
  token: string
  repoId: string
  files: CodeFileSummary[]
  selectedFile: CodeFileDetail | null
  onOpenFile: (fileId: string) => void
}

const RISK_BADGES: Record<string, string> = {
  high: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  medium: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
}

function BlastRadiusSummaryView({
  report,
  onOpenFile,
}: {
  report: BlastRadiusResponse
  onOpenFile: (fileId: string) => void
}) {
  const riskClass = RISK_BADGES[report.risk_level] ?? RISK_BADGES.low

  return (
    <div className="space-y-3 border-t border-slate-800 pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`rounded border px-2 py-0.5 text-[11px] font-semibold uppercase ${riskClass}`}
        >
          Blast Risk: {report.risk_level}
        </span>
        <span className="text-xs text-slate-300">
          {report.total_impacted_files} downstream file(s) impacted &bull;{' '}
          {report.impacted_tests.length} test file(s) matched
        </span>
      </div>

      {report.risk_reasons.length > 0 && (
        <ul className="list-inside list-disc space-y-0.5 text-xs text-slate-400">
          {report.risk_reasons.map((reason, idx) => (
            <li key={idx}>{reason}</li>
          ))}
        </ul>
      )}

      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Direct Callers (Hop 1)
          </div>
          {report.direct_impacted.length === 0 ? (
            <p className="text-xs text-slate-500">No direct importers.</p>
          ) : (
            <div className="space-y-1.5">
              {report.direct_impacted.map((item) => (
                <button
                  key={item.file_id}
                  type="button"
                  onClick={() => onOpenFile(item.file_id)}
                  className="flex w-full items-center justify-between gap-2 rounded border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-left text-xs hover:border-indigo-500/40 cursor-pointer"
                >
                  <span className="truncate font-mono text-indigo-300">{item.path}</span>
                  <span className="shrink-0 text-[10px] text-slate-400">
                    via {item.via_path}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Transitive Ripple (Hop 2+) &amp; Tests
          </div>
          {report.transitive_impacted.length === 0 && report.impacted_tests.length === 0 ? (
            <p className="text-xs text-slate-500">No transitive callers or linked tests.</p>
          ) : (
            <div className="space-y-1.5">
              {report.transitive_impacted.map((item) => (
                <button
                  key={item.file_id}
                  type="button"
                  onClick={() => onOpenFile(item.file_id)}
                  className="flex w-full items-center justify-between gap-2 rounded border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-left text-xs hover:border-indigo-500/40 cursor-pointer"
                >
                  <span className="truncate font-mono text-slate-200">{item.path}</span>
                  <span className="shrink-0 text-[10px] text-amber-300">
                    hop {item.hop_distance}
                  </span>
                </button>
              ))}
              {report.impacted_tests.map((testPath) => (
                <div
                  key={testPath}
                  className="rounded border border-emerald-500/20 bg-emerald-500/5 px-2.5 py-1 font-mono text-[11px] text-emerald-300"
                >
                  test: {testPath}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export function PrAnalyzerPanel({
  token,
  repoId,
  files,
  selectedFile,
  onOpenFile,
}: PrAnalyzerPanelProps) {
  const [selectedPath, setSelectedPath] = useState('')
  const [simulating, setSimulating] = useState(false)
  const [simError, setSimError] = useState<string | null>(null)
  const [blastReport, setBlastReport] = useState<BlastRadiusResponse | null>(null)

  const [prInput, setPrInput] = useState('')
  const [analyzingPr, setAnalyzingPr] = useState(false)
  const [prError, setPrError] = useState<string | null>(null)
  const [prResult, setPrResult] = useState<PRAnalysisResponse | null>(null)

  const effectivePath = selectedPath || selectedFile?.path || files[0]?.path || ''
  const fileIdByPath = new Map(files.map((f) => [f.path, f.id]))

  async function handleBlastSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!effectivePath) return
    setSimulating(true)
    setSimError(null)
    try {
      const report = await calculateBlastRadius(token, repoId, [effectivePath])
      setBlastReport(report)
    } catch (err) {
      setSimError(err instanceof Error ? err.message : 'Blast radius calculation failed')
    } finally {
      setSimulating(false)
    }
  }

  async function handlePrSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = prInput.trim()
    if (!trimmed) return
    setAnalyzingPr(true)
    setPrError(null)
    try {
      const result = await analyzePullRequest(token, repoId, trimmed)
      setPrResult(result)
    } catch (err) {
      setPrError(err instanceof Error ? err.message : 'Pull request analysis failed')
    } finally {
      setAnalyzingPr(false)
    }
  }

  return (
    <div className="space-y-5">
      {/* Offline Change Blast Radius Simulator */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-white">Change Blast Radius Simulator</h3>
          <p className="text-xs text-slate-400">
            Select any indexed file to trace direct and transitive callers via reverse-dependency BFS
          </p>
        </div>

        <form onSubmit={(e) => void handleBlastSubmit(e)} className="flex flex-col gap-2 sm:flex-row">
          <select
            aria-label="Changed file for blast radius"
            value={effectivePath}
            onChange={(e) => setSelectedPath(e.target.value)}
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white focus:border-indigo-500 focus:outline-none"
          >
            {files.map((f) => (
              <option key={f.id} value={f.path}>
                {f.path}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={simulating || !effectivePath}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {simulating ? 'Calculating...' : 'Calculate Blast Radius'}
          </button>
        </form>

        {simError && (
          <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {simError}
          </p>
        )}

        {blastReport && (
          <BlastRadiusSummaryView report={blastReport} onOpenFile={onOpenFile} />
        )}
      </section>

      {/* GitHub Pull Request Analyzer */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-white">GitHub Pull Request Analyzer</h3>
          <p className="text-xs text-slate-400">
            Fetch PR diffs from GitHub, map reverse-dependency blast radius, and generate an AI review
          </p>
        </div>

        <form onSubmit={(e) => void handlePrSubmit(e)} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={prInput}
            onChange={(e) => setPrInput(e.target.value)}
            placeholder="PR number (e.g. 12) or https://github.com/owner/repo/pull/12"
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={analyzingPr || !prInput.trim()}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {analyzingPr ? 'Analyzing PR...' : 'Analyze PR'}
          </button>
        </form>

        {prError && (
          <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {prError}
          </p>
        )}

        {prResult && (
          <div className="space-y-4 border-t border-slate-800 pt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h4 className="text-sm font-semibold text-white">
                  PR #{prResult.pr_number}: {prResult.title}
                </h4>
                <p className="text-xs text-slate-400">
                  by {prResult.author} &bull; {prResult.head_branch} &rarr; {prResult.base_branch}{' '}
                  &bull; {prResult.state}
                </p>
              </div>
              <span
                className={`rounded border px-2 py-0.5 text-[11px] font-semibold uppercase ${
                  RISK_BADGES[prResult.ai_review.overall_risk] ?? RISK_BADGES.medium
                }`}
              >
                AI Risk: {prResult.ai_review.overall_risk}
              </span>
            </div>

            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                Changed Files ({prResult.changed_files.length})
              </div>
              <div className="flex flex-wrap gap-2">
                {prResult.changed_files.map((cf) => {
                  const fileId = fileIdByPath.get(cf.filename)
                  return (
                    <button
                      key={cf.filename}
                      type="button"
                      disabled={!fileId}
                      onClick={() => fileId && onOpenFile(fileId)}
                      className="rounded border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-[11px] text-slate-200 hover:border-indigo-500/40 disabled:opacity-60 cursor-pointer"
                    >
                      {cf.filename}{' '}
                      <span className="text-emerald-400">+{cf.additions}</span>{' '}
                      <span className="text-rose-400">-{cf.deletions}</span>
                      {cf.touched_symbols && cf.touched_symbols.length > 0 && (
                        <span className="ml-1.5 text-cyan-300">
                          [{cf.touched_symbols.join(', ')}]
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>

            {prResult.risk_intelligence && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/90 p-4 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                      Transparent PR Change-Risk Scorecard
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">
                      {prResult.risk_intelligence.methodology_note}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-xs font-semibold text-white">
                      {prResult.risk_intelligence.risk_score.toFixed(1)} / 100
                    </span>
                    <span
                      className={`rounded border px-2 py-1 text-[11px] font-semibold uppercase ${
                        RISK_BADGES[prResult.risk_intelligence.risk_level] ??
                        RISK_BADGES.medium
                      }`}
                    >
                      Risk Score: {prResult.risk_intelligence.risk_level}
                    </span>
                  </div>
                </div>

                <div className="grid gap-3 md:grid-cols-2">
                  {prResult.risk_intelligence.factors.map((factor) => {
                    const pct = Math.min(
                      100,
                      Math.round((factor.score / Math.max(factor.max_score, 1)) * 100),
                    )
                    return (
                      <div
                        key={factor.key}
                        className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 space-y-1.5"
                      >
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium text-slate-200">{factor.label}</span>
                          <span className="font-mono text-indigo-300">
                            {factor.score.toFixed(1)} / {factor.max_score}
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                          <div
                            className="h-full rounded-full bg-indigo-500"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <p className="text-[11px] text-slate-400">{factor.summary}</p>
                      </div>
                    )
                  })}
                </div>

                {prResult.risk_intelligence.risky_modifications.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                      Risky Modifications &amp; Touched Functions
                    </div>
                    <div className="space-y-1.5">
                      {prResult.risk_intelligence.risky_modifications.map((mod) => {
                        const fileId = fileIdByPath.get(mod.file_path)
                        return (
                          <div
                            key={mod.file_path}
                            className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-xs space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <button
                                type="button"
                                disabled={!fileId}
                                onClick={() => fileId && onOpenFile(fileId)}
                                className="font-mono text-indigo-300 hover:underline disabled:opacity-70 cursor-pointer"
                              >
                                {mod.file_path}
                              </button>
                              <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                                <span
                                  className={`rounded border px-1.5 py-0.5 ${
                                    mod.is_tested
                                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                                      : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                                  }`}
                                >
                                  {mod.is_tested ? 'tests detected' : 'missing tests'}
                                </span>
                                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300">
                                  hotspot {mod.hotspot_score.toFixed(1)}
                                </span>
                              </div>
                            </div>
                            {mod.touched_symbols.length > 0 && (
                              <div className="text-[11px] text-cyan-300">
                                Touched symbols: {mod.touched_symbols.join(', ')}
                              </div>
                            )}
                            {mod.flags.length > 0 && (
                              <div className="flex flex-wrap gap-1.5 pt-0.5">
                                {mod.flags.map((flag) => (
                                  <span
                                    key={flag}
                                    className="rounded bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-200"
                                  >
                                    {flag}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  </div>
                )}

                {prResult.risk_intelligence.recommended_tests.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                      Recommended Test Targets (
                      {prResult.risk_intelligence.recommended_tests.length})
                    </div>
                    <div className="space-y-1.5">
                      {prResult.risk_intelligence.recommended_tests.map((rec) => (
                        <div
                          key={`${rec.action}-${rec.target_path}`}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs"
                        >
                          <div className="min-w-0">
                            <span
                              className={`mr-2 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                                rec.action === 'add_test'
                                  ? 'bg-amber-500/15 text-amber-300'
                                  : 'bg-emerald-500/15 text-emerald-300'
                              }`}
                            >
                              {rec.action === 'add_test' ? 'Add Test' : 'Re-run'}
                            </span>
                            <span className="font-mono text-slate-200">{rec.target_path}</span>
                          </div>
                          <span className="text-[11px] text-slate-400">{rec.reason}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            <BlastRadiusSummaryView
              report={prResult.blast_radius}
              onOpenFile={onOpenFile}
            />

            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                AI PR Review Summary
              </div>
              <p className="text-xs text-slate-200">{prResult.ai_review.summary}</p>
            </div>

            {prResult.ai_review.review_comments.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  File Comments ({prResult.ai_review.review_comments.length})
                </div>
                {prResult.ai_review.review_comments.map((item, idx) => (
                  <div
                    key={`${item.file_path}-${idx}`}
                    className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                          RISK_BADGES[item.severity] ?? RISK_BADGES.low
                        }`}
                      >
                        {item.severity}
                      </span>
                      <span className="font-mono text-xs text-indigo-300">
                        {item.file_path}
                      </span>
                      <span className="text-xs font-medium text-white">{item.title}</span>
                    </div>
                    <p className="text-xs text-slate-300">{item.comment}</p>
                    <p className="text-[11px] text-emerald-300/90">
                      Suggestion: {item.suggestion}
                    </p>
                  </div>
                ))}
              </div>
            )}

            {prResult.ai_review.recommended_checks.length > 0 && (
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Recommended Verification Checks
                </div>
                <ul className="mt-1 list-inside list-disc space-y-0.5 text-xs text-slate-300">
                  {prResult.ai_review.recommended_checks.map((chk, idx) => (
                    <li key={idx}>{chk}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
