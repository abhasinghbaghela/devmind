import { useEffect, useState } from 'react'
import mermaid from 'mermaid'
import Markdown from 'react-markdown'
import rehypeSanitize from 'rehype-sanitize'
import {
  generateArchitectureSummary,
  getInteractiveGraph,
  getRepositoryArchitecture,
} from '../api/devmind'
import type { ArchitectureResponse, InteractiveGraphResponse } from '../api/devmind'
import { InteractiveGraphView } from './InteractiveGraphView'
import { sanitizeMermaidSvg } from '../utils/sanitize'

interface ArchitecturePanelProps {
  token: string
  repoId: string
  onOpenFile: (fileId: string) => void
  onAskAboutFile: (filePath: string, reasons: string[]) => void
}

function scoreBadgeClass(score: number): string {
  if (score >= 65) return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
  if (score >= 35) return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
}

export function ArchitecturePanel({
  token,
  repoId,
  onOpenFile,
  onAskAboutFile,
}: ArchitecturePanelProps) {
  const [data, setData] = useState<ArchitectureResponse | null>(null)
  const [graphData, setGraphData] = useState<InteractiveGraphResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [generatingSummary, setGeneratingSummary] = useState(false)
  const [svgMarkup, setSvgMarkup] = useState<string | null>(null)
  const [diagramTab, setDiagramTab] = useState<'interactive' | 'mermaid'>('interactive')
  const [showMermaidCode, setShowMermaidCode] = useState(false)
  const [copiedDiagram, setCopiedDiagram] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function loadArchitecture() {
      try {
        const [archResult, interactiveResult] = await Promise.all([
          getRepositoryArchitecture(token, repoId),
          getInteractiveGraph(token, repoId).catch(() => null),
        ])
        if (!cancelled) {
          setData(archResult)
          setGraphData(interactiveResult)
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : 'Failed to load architecture',
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadArchitecture()
    return () => {
      cancelled = true
    }
  }, [token, repoId])

  useEffect(() => {
    if (!data?.mermaid_diagram) return
    let cancelled = false

    async function renderDiagram(diagramText: string) {
      try {
        // securityLevel: 'strict' blocks embedded scripts/HTML inside Mermaid labels
        mermaid.initialize({
          startOnLoad: false,
          theme: 'dark',
          securityLevel: 'strict',
        })
        const renderId = `devmind-arch-${Date.now()}`
        const { svg } = await mermaid.render(renderId, diagramText)
        if (!cancelled) {
          setSvgMarkup(sanitizeMermaidSvg(svg))
        }
      } catch {
        // Gracefully fall back to raw Mermaid source (e.g., inside jsdom unit tests)
        if (!cancelled) {
          setSvgMarkup(null)
        }
      }
    }

    void renderDiagram(data.mermaid_diagram)
    return () => {
      cancelled = true
    }
  }, [data?.mermaid_diagram])

  async function handleGenerateSummary(refresh: boolean) {
    setGeneratingSummary(true)
    setError(null)
    try {
      const res = await generateArchitectureSummary(token, repoId, refresh)
      setData((prev) =>
        prev ? { ...prev, architecture_summary: res.architecture_summary } : prev,
      )
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to generate AI overview',
      )
    } finally {
      setGeneratingSummary(false)
    }
  }

  async function handleCopyMermaid() {
    if (!data?.mermaid_diagram) return
    try {
      await navigator.clipboard?.writeText(data.mermaid_diagram)
      setCopiedDiagram(true)
      setTimeout(() => setCopiedDiagram(false), 2000)
    } catch {
      setShowMermaidCode(true)
    }
  }

  function handleDownloadDocs() {
    if (!data) return
    const mdParts = [
      `# ${data.repo_name} — Architecture Overview\n`,
      data.architecture_summary ? `${data.architecture_summary}\n` : '',
      '## Dependency Diagram\n',
      '```mermaid\n' + data.mermaid_diagram + '\n```\n',
    ]
    const blob = new Blob([mdParts.join('\n')], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${data.repo_name.replace('/', '-')}-architecture.md`
    link.click()
    URL.revokeObjectURL(url)
  }

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-6 text-xs text-slate-400">
        Loading dependency graph &amp; structural insights...
      </div>
    )
  }

  if (!data) {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300">
        {error ?? 'Architecture data is unavailable.'}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {error && (
        <p className="rounded-lg bg-rose-500/10 px-4 py-2 text-xs text-rose-400">
          {error}
        </p>
      )}

      {/* Structural Summary Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <p className="text-xs text-slate-400">Indexed Source Files</p>
          <p className="mt-1 text-2xl font-semibold text-white">{data.total_files}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {Object.entries(data.language_breakdown).map(([lang, count]) => (
              <span
                key={lang}
                className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300"
              >
                {lang}: {count}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <p className="text-xs text-slate-400">Internal Import Edges</p>
          <p className="mt-1 text-2xl font-semibold text-white">{data.total_edges}</p>
          <p className="mt-2 text-[11px] text-slate-500">
            Directed dependencies extracted from AST imports
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <p className="text-xs text-slate-400">Circular Dependencies</p>
          <p
            className={`mt-1 text-2xl font-semibold ${
              data.cycles.length === 0 ? 'text-emerald-400' : 'text-rose-400'
            }`}
          >
            {data.cycles.length}
          </p>
          <p className="mt-2 text-[11px] text-slate-500">
            {data.cycles.length === 0
              ? 'Clean acyclic dependency graph'
              : 'Cycles detected via 3-color DFS'}
          </p>
        </div>
      </div>

      {data.cycles.length > 0 && (
        <section className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-rose-300">
            Circular Imports Detected
          </h3>
          <ul className="mt-2 space-y-1 font-mono text-xs text-rose-200">
            {data.cycles.map((cycle, idx) => (
              <li key={idx}>{cycle.join(' -> ')}</li>
            ))}
          </ul>
        </section>
      )}

      {/* AI Architecture Overview */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              AI Architecture Overview
            </h3>
            <p className="text-[11px] text-slate-400">
              Synthesized from real dependency edges, AST symbols, and file metrics
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() =>
                void handleGenerateSummary(Boolean(data.architecture_summary))
              }
              disabled={generatingSummary}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
            >
              {generatingSummary
                ? 'Generating...'
                : data.architecture_summary
                  ? 'Regenerate Overview'
                  : 'Generate AI Overview'}
            </button>
            <button
              type="button"
              onClick={handleDownloadDocs}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer"
            >
              Export Markdown
            </button>
          </div>
        </div>

        <div className="mt-3 text-xs leading-relaxed text-slate-200">
          {data.architecture_summary ? (
            <div className="space-y-2 [&_h1]:text-sm [&_h1]:font-semibold [&_h2]:text-sm [&_h2]:font-semibold [&_h3]:text-xs [&_h3]:font-semibold [&_code]:rounded [&_code]:bg-slate-800 [&_code]:px-1 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4">
              <Markdown rehypePlugins={[rehypeSanitize]}>
                {data.architecture_summary}
              </Markdown>
            </div>
          ) : (
            <p className="text-slate-400">
              Click <strong>Generate AI Overview</strong> to create and cache an onboarding guide for this repository.
            </p>
          )}
        </div>
      </section>

      {/* Interactive Codebase & Call Graph Explorer + Mermaid Fallback */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Interactive Codebase &amp; Call Graph Explorer
            </h3>
            <p className="text-[11px] text-slate-400">
              Explore file imports, resolved cross-file symbol calls, dependency depth, and modification blast radius
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {graphData && (
              <div className="flex rounded-lg border border-slate-700 bg-slate-950 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setDiagramTab('interactive')}
                  className={`rounded-md px-2.5 py-1 transition cursor-pointer ${
                    diagramTab === 'interactive'
                      ? 'bg-indigo-600 font-medium text-white'
                      : 'text-slate-300 hover:text-white'
                  }`}
                >
                  Interactive Graph
                </button>
                <button
                  type="button"
                  onClick={() => setDiagramTab('mermaid')}
                  className={`rounded-md px-2.5 py-1 transition cursor-pointer ${
                    diagramTab === 'mermaid'
                      ? 'bg-indigo-600 font-medium text-white'
                      : 'text-slate-300 hover:text-white'
                  }`}
                >
                  Mermaid Diagram
                </button>
              </div>
            )}

            {(diagramTab === 'mermaid' || !graphData) && (
              <>
                <button
                  type="button"
                  onClick={() => setShowMermaidCode((prev) => !prev)}
                  className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer"
                >
                  {showMermaidCode ? 'View Diagram' : 'View Mermaid Code'}
                </button>
                <button
                  type="button"
                  onClick={() => void handleCopyMermaid()}
                  className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer"
                >
                  {copiedDiagram ? 'Copied!' : 'Copy Mermaid'}
                </button>
              </>
            )}
          </div>
        </div>

        <div className="mt-4">
          {diagramTab === 'interactive' && graphData ? (
            <InteractiveGraphView
              token={token}
              repoId={repoId}
              graph={graphData}
              onOpenFile={onOpenFile}
              onAskAboutFile={onAskAboutFile}
            />
          ) : (
            <div className="overflow-auto rounded-lg bg-slate-950 p-4">
              {!showMermaidCode && svgMarkup ? (
                <div
                  className="min-w-[320px]"
                  dangerouslySetInnerHTML={{ __html: svgMarkup }}
                />
              ) : (
                <pre className="font-mono text-xs text-slate-300 whitespace-pre-wrap">
                  {data.mermaid_diagram}
                </pre>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Ranked Explainable Hotspot Files */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <div className="border-b border-slate-800 pb-3">
          <h3 className="text-sm font-semibold text-white">
            High-Impact &amp; Complexity Hotspots
          </h3>
          <p className="text-[11px] text-slate-400">
            Ranked transparently by fan-in centrality, AST branching, and lines of code
          </p>
        </div>

        <ul className="mt-3 divide-y divide-slate-800">
          {data.hotspots.slice(0, 15).map((item) => (
            <li
              key={item.file_id}
              className="flex flex-wrap items-center justify-between gap-3 py-3"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate font-mono text-xs font-medium text-white">
                    {item.path}
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${scoreBadgeClass(
                      item.hotspot_score,
                    )}`}
                  >
                    Score {item.hotspot_score}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {item.reasons.map((reason) => (
                    <span
                      key={reason}
                      className="rounded bg-slate-800/80 px-2 py-0.5 text-[11px] text-slate-300"
                    >
                      {reason}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex shrink-0 gap-2">
                <button
                  type="button"
                  onClick={() => onOpenFile(item.file_id)}
                  className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800 cursor-pointer"
                >
                  Open File
                </button>
                <button
                  type="button"
                  onClick={() => onAskAboutFile(item.path, item.reasons)}
                  className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-1 text-xs text-indigo-300 hover:bg-indigo-500/20 cursor-pointer"
                >
                  Ask AI
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
