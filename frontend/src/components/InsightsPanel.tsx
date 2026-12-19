import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  generateRepositoryFileTests,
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
  GeneratedTestsResponse,
} from '../api/devmind'
import { CheckIcon, CopyIcon, RefreshIcon, ShieldIcon, SparklesIcon } from './ui/Icons'
import { SectionCard, SkeletonBlock, StatusBadge, type BadgeTone } from './ui/Primitives'

interface InsightsPanelProps {
  token: string
  repoId: string
  files: CodeFileSummary[]
  selectedFile: CodeFileDetail | null
  onJumpToLocation: (fileId: string, range?: { start: number; end: number }) => void
}

const SEVERITY_TONE: Record<string, BadgeTone> = {
  high: 'rose',
  medium: 'amber',
  low: 'sky',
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

  const [testFileId, setTestFileId] = useState<string>('')
  const [testSymbolId, setTestSymbolId] = useState<string>('')
  const [testFocus, setTestFocus] = useState('')
  const [generatingTests, setGeneratingTests] = useState(false)
  const [testGenError, setTestGenError] = useState<string | null>(null)
  const [testGenResult, setTestGenResult] = useState<GeneratedTestsResponse | null>(null)
  const [editableTestCode, setEditableTestCode] = useState('')
  const [copiedTests, setCopiedTests] = useState(false)

  const [errorText, setErrorText] = useState('')
  const [investigating, setInvestigating] = useState(false)
  const [bugError, setBugError] = useState<string | null>(null)
  const [bugResult, setBugResult] = useState<BugInvestigationResponse | null>(null)

  const effectiveReviewFileId = reviewFileId || selectedFile?.id || files[0]?.id || ''
  const effectiveTestFileId = testFileId || selectedFile?.id || files[0]?.id || ''
  const availableSymbols =
    selectedFile && selectedFile.id === effectiveTestFileId ? selectedFile.symbols : []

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

  async function runTestGenForFile(targetFileId: string, symbolId?: string) {
    if (!targetFileId) return
    setTestFileId(targetFileId)
    setGeneratingTests(true)
    setTestGenError(null)
    setCopiedTests(false)
    try {
      const result = await generateRepositoryFileTests(token, repoId, targetFileId, {
        symbolId: symbolId || undefined,
        focus: testFocus,
      })
      setTestGenResult(result)
      setEditableTestCode(result.test_code)
    } catch (err) {
      setTestGenError(err instanceof Error ? err.message : 'Unit test generation failed')
    } finally {
      setGeneratingTests(false)
    }
  }

  async function handleTestGenSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await runTestGenForFile(effectiveTestFileId, testSymbolId)
  }

  async function handleCopyGeneratedTests() {
    if (!editableTestCode.trim() || !navigator.clipboard?.writeText) return
    await navigator.clipboard.writeText(editableTestCode)
    setCopiedTests(true)
    window.setTimeout(() => setCopiedTests(false), 1800)
  }

  function handleDownloadGeneratedTests() {
    if (!testGenResult || !editableTestCode.trim()) return
    const segments = testGenResult.suggested_test_path.split('/')
    const filename = segments[segments.length - 1] || 'test_generated.py'
    const blob = new Blob([editableTestCode], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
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
      <SectionCard
        title={
          <span className="inline-flex items-center gap-2">
            <ShieldIcon className="h-4 w-4 text-emerald-400" />
            <span>Test Coverage Insights</span>
          </span>
        }
        subtitle="Static link analysis between test suites and production complexity hotspots."
        actions={
          <button
            type="button"
            onClick={() => void refreshCoverage()}
            disabled={loadingCoverage}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.09] bg-white/[0.03] px-3 py-1.5 text-xs text-zinc-300 hover:bg-white/[0.07] disabled:opacity-50 cursor-pointer"
          >
            <RefreshIcon className={`h-3.5 w-3.5 ${loadingCoverage ? 'animate-spin' : ''}`} />
            {loadingCoverage ? 'Refreshing...' : 'Refresh'}
          </button>
        }
      >
        {coverageError && (
          <p className="mb-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {coverageError}
          </p>
        )}

        {loadingCoverage && !coverage && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <SkeletonBlock className="h-20 w-full" />
            <SkeletonBlock className="h-20 w-full" />
            <SkeletonBlock className="h-20 w-full" />
            <SkeletonBlock className="h-20 w-full" />
          </div>
        )}

        {coverage && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-white/[0.07] bg-[#090b10] p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-zinc-500">
                  Estimated Coverage
                </div>
                <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-emerald-400">
                  {coverage.coverage_ratio_pct}%
                </div>
              </div>
              <div className="rounded-xl border border-white/[0.07] bg-[#090b10] p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-zinc-500">
                  Source Files
                </div>
                <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-white">
                  {coverage.total_source_files}
                </div>
              </div>
              <div className="rounded-xl border border-white/[0.07] bg-[#090b10] p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-zinc-500">
                  Detected Test Files
                </div>
                <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-indigo-300">
                  {coverage.total_test_files}
                </div>
              </div>
              <div className="rounded-xl border border-white/[0.07] bg-[#090b10] p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-zinc-500">
                  Untested Files
                </div>
                <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-amber-300">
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
                <h4 className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Untested High-Risk Hotspots
                </h4>
                <div className="space-y-2">
                  {coverage.untested_hotspots.slice(0, 6).map((item) => (
                    <div
                      key={item.file_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#090b10] px-3.5 py-2.5"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-mono text-xs font-medium text-zinc-100">
                          {item.path}
                        </div>
                        <div className="mt-0.5 text-[11px] text-zinc-400">
                          Score {item.hotspot_score} &bull; {item.reasons.join(' • ')}
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => onJumpToLocation(item.file_id)}
                          className="rounded-lg border border-white/[0.09] px-2.5 py-1 text-[11px] text-zinc-300 hover:bg-white/[0.06] cursor-pointer"
                        >
                          View
                        </button>
                        <button
                          type="button"
                          onClick={() => void runReviewForFile(item.file_id)}
                          disabled={reviewing}
                          className="rounded-lg border border-indigo-500/35 bg-indigo-500/10 px-2.5 py-1 text-[11px] text-indigo-300 hover:bg-indigo-500/20 disabled:opacity-50 cursor-pointer"
                        >
                          Review File
                        </button>
                        <button
                          type="button"
                          onClick={() => void runTestGenForFile(item.file_id)}
                          disabled={generatingTests}
                          className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 text-[11px] text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50 cursor-pointer"
                        >
                          Generate Tests
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </SectionCard>

      {/* AI Code Review */}
      <SectionCard
        title="AI Code Review"
        subtitle="Line-verified findings grounded in AST symbols and dependency callers/callees."
      >
        <form onSubmit={(e) => void handleReviewSubmit(e)} className="flex flex-col gap-2 sm:flex-row">
          <select
            aria-label="File to review"
            value={effectiveReviewFileId}
            onChange={(e) => setReviewFileId(e.target.value)}
            className="flex-1 rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 font-mono text-xs text-white focus:border-indigo-400/60 focus:outline-none"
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
            className="sm:w-64 rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-indigo-400/60 focus:outline-none"
          />
          <button
            type="submit"
            disabled={reviewing || !effectiveReviewFileId}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            <SparklesIcon className="h-3.5 w-3.5" />
            {reviewing ? 'Reviewing...' : 'Run AI Review'}
          </button>
        </form>

        {reviewError && (
          <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {reviewError}
          </p>
        )}

        {reviewResult && (
          <div className="mt-4 space-y-3 border-t border-white/[0.07] pt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold text-indigo-300">
                {reviewResult.path}
              </span>
              <StatusBadge tone="neutral">
                {reviewResult.findings.length} verified finding(s)
              </StatusBadge>
            </div>
            <p className="text-xs leading-relaxed text-zinc-300">{reviewResult.summary}</p>

            {reviewResult.findings.length === 0 ? (
              <p className="text-xs text-emerald-400">
                No critical issues found in this file.
              </p>
            ) : (
              <div className="space-y-2.5">
                {reviewResult.findings.map((finding, idx) => (
                  <div
                    key={`${finding.title}-${idx}`}
                    className="rounded-lg border border-white/[0.07] bg-[#090b10] p-3.5 space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge tone={SEVERITY_TONE[finding.severity] ?? 'neutral'} className="uppercase">
                          {finding.severity}
                        </StatusBadge>
                        <StatusBadge tone="neutral">{finding.category}</StatusBadge>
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
                        className="rounded-md border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 font-mono text-[11px] text-indigo-300 hover:bg-indigo-500/20 cursor-pointer"
                      >
                        {reviewResult.path}:{finding.start_line}-{finding.end_line}
                      </button>
                    </div>
                    <p className="text-xs text-zinc-300">{finding.explanation}</p>
                    <p className="text-[11px] text-emerald-300/90">
                      Suggestion: {finding.suggestion}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </SectionCard>

      {/* AST-Guided Unit Test Candidate Generator (Safe Mode) */}
      <SectionCard
        title="AST-Guided Unit Test Generator (Safe Mode)"
        subtitle="Analyze AST decision branches and dependencies to draft editable pytest/vitest candidates without auto-executing AI code."
      >
        <form onSubmit={(e) => void handleTestGenSubmit(e)} className="flex flex-col gap-2 sm:flex-row">
          <select
            aria-label="File for test generation"
            value={effectiveTestFileId}
            onChange={(e) => {
              setTestFileId(e.target.value)
              setTestSymbolId('')
            }}
            className="flex-1 rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 font-mono text-xs text-white focus:border-indigo-400/60 focus:outline-none"
          >
            {files.map((f) => (
              <option key={f.id} value={f.id}>
                {f.path}
              </option>
            ))}
          </select>
          {availableSymbols.length > 0 && (
            <select
              aria-label="Symbol scope for test generation"
              value={testSymbolId}
              onChange={(e) => setTestSymbolId(e.target.value)}
              className="sm:w-48 rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 font-mono text-xs text-white focus:border-indigo-400/60 focus:outline-none"
            >
              <option value="">Whole file</option>
              {availableSymbols
                .filter((s) => s.symbol_type !== 'module')
                .map((sym) => (
                  <option key={sym.id} value={sym.id}>
                    {sym.symbol_type}: {sym.name}
                  </option>
                ))}
            </select>
          )}
          <input
            type="text"
            value={testFocus}
            onChange={(e) => setTestFocus(e.target.value)}
            placeholder="Optional focus (e.g. boundary inputs)"
            className="sm:w-56 rounded-lg border border-white/[0.1] bg-[#090b10] px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-indigo-400/60 focus:outline-none"
          />
          <button
            type="submit"
            disabled={generatingTests || !effectiveTestFileId}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
          >
            {generatingTests ? 'Generating Tests...' : 'Generate Unit Tests'}
          </button>
        </form>

        {testGenError && (
          <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {testGenError}
          </p>
        )}

        {testGenResult && (
          <div className="mt-4 space-y-4 border-t border-white/[0.07] pt-4">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
              {testGenResult.execution_notice}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <StatusBadge tone="indigo" className="uppercase">
                  {testGenResult.framework}
                </StatusBadge>
                <span className="font-mono text-zinc-200">
                  {testGenResult.suggested_test_path}
                </span>
                <StatusBadge tone={testGenResult.syntax_valid ? 'emerald' : 'rose'}>
                  {testGenResult.syntax_valid ? 'Syntax Verified' : 'Syntax Warning'}
                </StatusBadge>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => void handleCopyGeneratedTests()}
                  className="inline-flex items-center gap-1 rounded-lg border border-white/[0.09] bg-white/[0.03] px-2.5 py-1 text-xs text-zinc-200 hover:bg-white/[0.07] cursor-pointer"
                >
                  {copiedTests ? (
                    <>
                      <CheckIcon className="h-3 w-3 text-emerald-400" />
                      <span>Copied!</span>
                    </>
                  ) : (
                    <>
                      <CopyIcon className="h-3 w-3" />
                      <span>Copy Test Code</span>
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={handleDownloadGeneratedTests}
                  className="rounded-lg border border-white/[0.09] bg-white/[0.03] px-2.5 py-1 text-xs text-zinc-200 hover:bg-white/[0.07] cursor-pointer"
                >
                  Download Test File
                </button>
              </div>
            </div>

            {testGenResult.syntax_warning && (
              <p className="text-xs text-rose-300">{testGenResult.syntax_warning}</p>
            )}

            <p className="text-xs text-zinc-300">{testGenResult.summary}</p>

            <div className="grid gap-3 md:grid-cols-2">
              <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-3 space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Detected AST Branches ({testGenResult.detected_branches.length})
                </div>
                {testGenResult.detected_branches.length === 0 ? (
                  <p className="text-xs text-zinc-500">No conditional branches detected.</p>
                ) : (
                  <ul className="max-h-36 space-y-1 overflow-y-auto font-mono text-[11px] text-zinc-300">
                    {testGenResult.detected_branches.map((branch, idx) => (
                      <li key={`${branch.line_number}-${idx}`}>
                        <span className="text-indigo-300">L{branch.line_number}</span>{' '}
                        ({branch.branch_type}): {branch.condition}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-3 space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Recommended Mock Targets ({testGenResult.mock_targets.length})
                </div>
                {testGenResult.mock_targets.length === 0 ? (
                  <p className="text-xs text-zinc-500">No external module mocks required.</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {testGenResult.mock_targets.map((target) => (
                      <span
                        key={target}
                        className="rounded-md border border-white/[0.08] bg-[#12151c] px-2 py-0.5 font-mono text-[11px] text-sky-300"
                      >
                        {target}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {testGenResult.test_cases.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Planned Test Cases ({testGenResult.test_cases.length})
                </div>
                <div className="grid gap-2 md:grid-cols-2">
                  {testGenResult.test_cases.map((tc, idx) => (
                    <div
                      key={`${tc.name}-${idx}`}
                      className="rounded-lg border border-white/[0.07] bg-[#090b10] p-2.5 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-white">{tc.name}</span>
                        <StatusBadge tone="indigo" className="uppercase">
                          {tc.category}
                        </StatusBadge>
                      </div>
                      <p className="text-[11px] text-zinc-400">{tc.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <label
                htmlFor="editable-generated-tests"
                className="block text-[11px] font-semibold uppercase tracking-wide text-zinc-400"
              >
                Editable Test Candidate Code
              </label>
              <textarea
                id="editable-generated-tests"
                rows={12}
                value={editableTestCode}
                onChange={(e) => setEditableTestCode(e.target.value)}
                spellCheck={false}
                className="w-full rounded-lg border border-white/[0.1] bg-[#090b10] p-3.5 font-mono text-xs text-emerald-200 focus:border-emerald-400/60 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>
          </div>
        )}
      </SectionCard>

      {/* AI Bug Investigation */}
      <SectionCard
        title="Bug Investigation Assistant"
        subtitle="Paste an error message or stack trace to locate suspect files and probable root causes."
      >
        <form onSubmit={(e) => void handleBugSubmit(e)} className="space-y-2.5">
          <textarea
            rows={4}
            value={errorText}
            onChange={(e) => setErrorText(e.target.value)}
            placeholder="Paste Python/JS stack trace or error message..."
            className="w-full rounded-lg border border-white/[0.1] bg-[#090b10] p-3 font-mono text-xs text-white placeholder:text-zinc-500 focus:border-indigo-400/60 focus:outline-none focus:ring-2 focus:ring-indigo-500/25"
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
          <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {bugError}
          </p>
        )}

        {bugResult && (
          <div className="mt-4 space-y-3 border-t border-white/[0.07] pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="indigo" className="uppercase">
                Confidence: {bugResult.confidence}
              </StatusBadge>
              {bugResult.matched_traceback_files.length > 0 && (
                <span className="font-mono text-[11px] text-zinc-400">
                  Matched frames: {bugResult.matched_traceback_files.join(', ')}
                </span>
              )}
            </div>

            <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-3.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                Likely Root Cause
              </div>
              <p className="mt-1 text-xs leading-relaxed text-zinc-200">
                {bugResult.likely_root_cause}
              </p>
            </div>

            {bugResult.suspect_locations.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Verified Suspect Locations
                </div>
                {bugResult.suspect_locations.map((loc, idx) => (
                  <div
                    key={`${loc.file_id}-${loc.start_line}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#090b10] px-3 py-2"
                  >
                    <p className="text-xs text-zinc-300">{loc.reason}</p>
                    <button
                      type="button"
                      onClick={() =>
                        onJumpToLocation(loc.file_id, {
                          start: loc.start_line,
                          end: loc.end_line,
                        })
                      }
                      className="rounded-md border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 font-mono text-[11px] text-indigo-300 hover:bg-indigo-500/20 cursor-pointer"
                    >
                      {loc.file_path}:{loc.start_line}-{loc.end_line}
                    </button>
                  </div>
                ))}
              </div>
            )}

            {bugResult.investigation_steps.length > 0 && (
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                  Investigation Steps
                </div>
                <ol className="mt-1.5 list-inside list-decimal space-y-1 text-xs text-zinc-300">
                  {bugResult.investigation_steps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ol>
              </div>
            )}

            <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/10 p-3.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-emerald-300">
                Suggested Fix
              </div>
              <p className="mt-1 text-xs text-zinc-100">{bugResult.suggested_fix}</p>
            </div>
          </div>
        )}
      </SectionCard>
    </div>
  )
}
