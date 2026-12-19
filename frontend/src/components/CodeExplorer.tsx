import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import {
  getRepositoryFileDetail,
  listRepositoryFiles,
  searchRepositoryCode,
} from '../api/devmind'
import type {
  CitationItem,
  CodeFileDetail,
  CodeFileSummary,
  CodeSymbol,
  Repository,
  SearchResultItem,
} from '../api/devmind'
import type { WorkspaceTab } from '../App'
import { ArchitecturePanel } from './ArchitecturePanel'
import { ChatPanel } from './ChatPanel'
import type { ChatPanelHandle } from './ChatPanel'
import { InsightsPanel } from './InsightsPanel'
import { OnboardingPanel } from './OnboardingPanel'
import { PrAnalyzerPanel } from './PrAnalyzerPanel'
import { HighlightedCodeLine } from './ui/CodeHighlight'
import {
  BranchIcon,
  CheckIcon,
  CodeIcon,
  CompassIcon,
  CopyIcon,
  GitPrIcon,
  GraphIcon,
  SearchIcon,
  ShieldIcon,
  SparklesIcon,
} from './ui/Icons'
import { SkeletonBlock, StatusBadge, type BadgeTone } from './ui/Primitives'

interface CodeExplorerProps {
  token: string
  repo: Repository
  activeTab?: WorkspaceTab
  onChangeTab?: (tab: WorkspaceTab) => void
  onBack: () => void
}

const SYMBOL_BADGE_STYLES: Record<string, string> = {
  class: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  method: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  function: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  interface: 'border-purple-500/30 bg-purple-500/10 text-purple-300',
  type: 'border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300',
}

const MATCH_TONE: Record<string, BadgeTone> = {
  hybrid: 'emerald',
  semantic: 'indigo',
  keyword: 'amber',
}

const LANG_DOT: Record<string, string> = {
  python: 'bg-sky-400',
  typescript: 'bg-indigo-400',
  tsx: 'bg-cyan-400',
  javascript: 'bg-amber-400',
}

const WORKSPACE_TABS: Array<{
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

export function CodeExplorer({
  token,
  repo,
  activeTab: controlledTab,
  onChangeTab,
  onBack,
}: CodeExplorerProps) {
  const [files, setFiles] = useState<CodeFileSummary[]>([])
  const [loadingFiles, setLoadingFiles] = useState(true)
  const [filterText, setFilterText] = useState('')
  const [selectedFile, setSelectedFile] = useState<CodeFileDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [activeSymbolId, setActiveSymbolId] = useState<string | null>(null)
  const [activeRange, setActiveRange] = useState<{ start: number; end: number } | null>(null)
  const [copiedFile, setCopiedFile] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchResults, setSearchResults] = useState<SearchResultItem[] | null>(null)
  const [internalTab, setInternalTab] = useState<WorkspaceTab>('explorer')
  const [visitedTabs, setVisitedTabs] = useState<Set<WorkspaceTab>>(() => new Set(['explorer']))
  const [error, setError] = useState<string | null>(null)

  const activeTab = controlledTab ?? internalTab
  const archVisited = visitedTabs.has('architecture') || activeTab === 'architecture'
  const insightsVisited = visitedTabs.has('insights') || activeTab === 'insights'
  const prVisited = visitedTabs.has('pr') || activeTab === 'pr'
  const onboardingVisited = visitedTabs.has('onboarding') || activeTab === 'onboarding'

  function selectTab(nextTab: WorkspaceTab) {
    setVisitedTabs((prev) => {
      if (prev.has(nextTab)) return prev
      const next = new Set(prev)
      next.add(nextTab)
      return next
    })
    if (onChangeTab) {
      onChangeTab(nextTab)
    } else {
      setInternalTab(nextTab)
    }
  }

  const lineRefs = useRef<Record<number, HTMLDivElement | null>>({})
  const chatRef = useRef<ChatPanelHandle | null>(null)

  useEffect(() => {
    if (!selectedFile || !activeRange) return
    const targetEl = lineRefs.current[activeRange.start]
    targetEl?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
  }, [selectedFile, activeRange])

  useEffect(() => {
    let cancelled = false

    async function loadFiles() {
      try {
        const list = await listRepositoryFiles(token, repo.id)
        if (cancelled) return
        setFiles(list)

        if (list.length > 0) {
          setLoadingDetail(true)
          const firstDetail = await getRepositoryFileDetail(token, repo.id, list[0].id)
          if (!cancelled) {
            setSelectedFile(firstDetail)
            setLoadingDetail(false)
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load repository files')
        }
      } finally {
        if (!cancelled) {
          setLoadingFiles(false)
          setLoadingDetail(false)
        }
      }
    }

    void loadFiles()
    return () => {
      cancelled = true
    }
  }, [token, repo.id])

  async function handleSelectFile(
    fileId: string,
    targetRange: { start: number; end: number } | null = null,
  ) {
    if (selectedFile?.id === fileId) {
      setActiveSymbolId(null)
      setActiveRange(targetRange)
      return
    }

    setLoadingDetail(true)
    setError(null)
    setActiveSymbolId(null)
    setActiveRange(targetRange)
    setCopiedFile(false)
    lineRefs.current = {}

    try {
      const detail = await getRepositoryFileDetail(token, repo.id, fileId)
      setSelectedFile(detail)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load file content')
    } finally {
      setLoadingDetail(false)
    }
  }

  function handleSelectSymbol(sym: CodeSymbol) {
    setActiveSymbolId(sym.id)
    setActiveRange({ start: sym.start_line, end: sym.end_line })
  }

  async function handleCopyFile() {
    if (!selectedFile?.content || !navigator.clipboard?.writeText) return
    await navigator.clipboard.writeText(selectedFile.content)
    setCopiedFile(true)
    window.setTimeout(() => setCopiedFile(false), 1800)
  }

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = searchQuery.trim()
    if (!trimmed) return

    setSearching(true)
    setError(null)
    try {
      const response = await searchRepositoryCode(token, repo.id, trimmed)
      setSearchResults(response.results)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Code search failed')
    } finally {
      setSearching(false)
    }
  }

  const filteredFiles = files.filter((file) =>
    file.path.toLowerCase().includes(filterText.trim().toLowerCase()),
  )
  const lines = selectedFile ? selectedFile.content.split(/\r?\n/) : []

  return (
    <div className="space-y-5">
      {/* Compact Workspace Toolbar + Tab Strip */}
      <div className="flex flex-col gap-3 rounded-xl border border-white/[0.08] bg-[#12151c] p-4 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.03)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              className="rounded-lg border border-white/[0.09] bg-white/[0.03] px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:bg-white/[0.08] hover:text-white cursor-pointer"
            >
              &larr; Repositories
            </button>
            <div>
              <h2 className="text-base font-semibold tracking-tight text-white">
                {repo.name}
              </h2>
              <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                <span className="inline-flex items-center gap-1 font-mono">
                  <BranchIcon className="h-3 w-3 text-zinc-500" />
                  {repo.default_branch ?? 'branch'}
                </span>
                {repo.commit_sha && (
                  <span className="font-mono text-zinc-500">
                    @ {repo.commit_sha.slice(0, 7)}
                  </span>
                )}
                <span className="text-zinc-600">&bull;</span>
                <span className="tabular-nums">{files.length} indexed files</span>
              </div>
            </div>
          </div>

          {!onChangeTab && (
            <div className="flex flex-wrap gap-1.5">
              {WORKSPACE_TABS.map(({ id, label, Icon }) => {
                const selected = activeTab === id
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => selectTab(id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
                      selected
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'border border-white/[0.08] bg-white/[0.02] text-zinc-300 hover:bg-white/[0.07] hover:text-white'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{label}</span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300"
        >
          {error}
        </div>
      )}

      <div className={activeTab === 'explorer' ? 'space-y-4' : 'hidden'}>
        {/* Smart Hybrid Code Search */}
        <section className="rounded-xl border border-white/[0.08] bg-[#12151c] p-3.5">
          <form onSubmit={(e) => void handleSearch(e)} className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Smart code search (e.g. 'compute gradients via chain rule' or 'verify_password')..."
                className="w-full rounded-lg border border-white/[0.09] bg-[#090b10] py-2 pl-9 pr-3 text-xs text-white placeholder:text-zinc-500 focus:border-indigo-400/60 focus:outline-none focus:ring-2 focus:ring-indigo-500/25"
              />
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={searching || !searchQuery.trim()}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
              >
                {searching ? 'Searching...' : 'Search Code'}
              </button>
              {searchResults !== null && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchResults(null)
                    setSearchQuery('')
                  }}
                  className="rounded-lg border border-white/[0.08] px-3 py-2 text-xs text-zinc-300 hover:bg-white/[0.06] cursor-pointer"
                >
                  Clear
                </button>
              )}
            </div>
          </form>

          {searchResults !== null && (
            <div className="mt-3 space-y-1.5 border-t border-white/[0.06] pt-3">
              {searchResults.length === 0 ? (
                <p className="text-xs text-zinc-400">No matching code chunks found.</p>
              ) : (
                searchResults.map((hit) => (
                  <button
                    key={hit.id}
                    type="button"
                    onClick={() =>
                      void handleSelectFile(hit.file_id, {
                        start: hit.start_line,
                        end: hit.end_line,
                      })
                    }
                    className="flex w-full flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#090b10] px-3 py-2 text-left text-xs transition hover:border-indigo-500/40 cursor-pointer"
                  >
                    <div className="min-w-0">
                      <span className="font-mono text-indigo-300">{hit.file_path}</span>
                      <span className="ml-2 font-mono text-[11px] text-zinc-500">
                        L{hit.start_line}&ndash;L{hit.end_line}
                      </span>
                      {hit.symbol_name && (
                        <span className="ml-2 font-mono text-zinc-100">
                          ({hit.symbol_name})
                        </span>
                      )}
                    </div>
                    <StatusBadge tone={MATCH_TONE[hit.match_type] ?? 'neutral'}>
                      {hit.match_type}
                    </StatusBadge>
                  </button>
                ))
              )}
            </div>
          )}
        </section>

        {/* 3-Pane IDE Code Workbench */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Left Pane: File Explorer */}
          <aside className="flex flex-col rounded-xl border border-white/[0.08] bg-[#12151c] p-3.5 lg:col-span-3">
            <div className="mb-2.5 flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                Files ({filteredFiles.length})
              </span>
            </div>
            <input
              type="text"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter files..."
              className="w-full rounded-lg border border-white/[0.09] bg-[#090b10] px-2.5 py-1.5 text-xs text-white placeholder:text-zinc-500 focus:border-indigo-400/60 focus:outline-none"
            />

            <div className="mt-2.5 max-h-[540px] space-y-1 overflow-y-auto pr-1">
              {loadingFiles && (
                <div className="space-y-2 py-1">
                  <SkeletonBlock className="h-9 w-full" />
                  <SkeletonBlock className="h-9 w-full" />
                  <SkeletonBlock className="h-9 w-full" />
                </div>
              )}
              {!loadingFiles && filteredFiles.length === 0 && (
                <p className="py-4 text-center text-xs text-zinc-500">
                  No matching source files.
                </p>
              )}
              {filteredFiles.map((file) => {
                const isSelected = selectedFile?.id === file.id
                const parts = file.path.split('/')
                const base = parts[parts.length - 1] ?? file.path
                const dir = parts.length > 1 ? parts.slice(0, -1).join('/') : ''
                return (
                  <button
                    key={file.id}
                    type="button"
                    onClick={() => void handleSelectFile(file.id)}
                    className={`w-full rounded-lg border px-2.5 py-2 text-left text-xs transition cursor-pointer ${
                      isSelected
                        ? 'border-indigo-500/40 bg-indigo-500/15 text-white'
                        : 'border-transparent text-zinc-300 hover:bg-white/[0.04]'
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 shrink-0 rounded-full ${
                          LANG_DOT[file.language] ?? 'bg-zinc-500'
                        }`}
                      />
                      <span className="truncate font-mono text-xs">{base}</span>
                    </div>
                    <div className="mt-0.5 flex items-center justify-between gap-2 pl-4 text-[10px] text-zinc-500">
                      <span className="truncate font-mono">{dir || '.'}</span>
                      <span className="shrink-0 tabular-nums">{file.loc}L</span>
                    </div>
                  </button>
                )
              })}
            </div>
          </aside>

          {/* Center Pane: Syntax-Highlighted Code Viewer */}
          <section className="flex flex-col rounded-xl border border-white/[0.08] bg-[#12151c] lg:col-span-6 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] bg-[#0d0f14] px-4 py-2.5">
              <div className="min-w-0 flex items-center gap-2">
                {selectedFile ? (
                  <>
                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        LANG_DOT[selectedFile.language] ?? 'bg-zinc-500'
                      }`}
                    />
                    <span className="truncate font-mono text-xs font-medium text-zinc-100">
                      {selectedFile.path}
                    </span>
                    <span className="rounded bg-white/[0.05] px-1.5 py-0.5 text-[10px] text-zinc-400">
                      {selectedFile.language}
                    </span>
                    <span className="font-mono text-[10px] tabular-nums text-zinc-500">
                      {selectedFile.loc} LOC
                    </span>
                  </>
                ) : (
                  <span className="font-mono text-xs text-zinc-500">No file selected</span>
                )}
              </div>

              {selectedFile && (
                <button
                  type="button"
                  onClick={() => void handleCopyFile()}
                  className="inline-flex items-center gap-1 rounded-md border border-white/[0.08] bg-white/[0.03] px-2 py-1 text-[11px] text-zinc-300 transition hover:bg-white/[0.08] hover:text-white cursor-pointer"
                >
                  {copiedFile ? (
                    <>
                      <CheckIcon className="h-3 w-3 text-emerald-400" />
                      <span>Copied</span>
                    </>
                  ) : (
                    <>
                      <CopyIcon className="h-3 w-3" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              )}
            </div>

            <div className="max-h-[580px] flex-1 overflow-auto bg-[#090b10] py-3 font-mono text-xs leading-relaxed">
              {loadingDetail && (
                <div className="space-y-2 px-4 py-2">
                  <SkeletonBlock className="h-4 w-3/4" />
                  <SkeletonBlock className="h-4 w-1/2" />
                  <SkeletonBlock className="h-4 w-5/6" />
                </div>
              )}

              {!loadingDetail && !selectedFile && (
                <p className="px-4 py-6 text-zinc-500">
                  Select a file from the left explorer to inspect highlighted source code.
                </p>
              )}

              {!loadingDetail &&
                selectedFile &&
                lines.map((lineText, index) => {
                  const lineNumber = index + 1
                  const isHighlighted =
                    activeRange !== null &&
                    lineNumber >= activeRange.start &&
                    lineNumber <= activeRange.end

                  return (
                    <div
                      key={lineNumber}
                      ref={(el) => {
                        lineRefs.current[lineNumber] = el
                      }}
                      className={`flex gap-3 px-4 transition-colors ${
                        isHighlighted
                          ? 'bg-indigo-500/15 border-l-2 border-indigo-400'
                          : 'border-l-2 border-transparent hover:bg-white/[0.02]'
                      }`}
                    >
                      <span className="w-9 shrink-0 select-none text-right tabular-nums text-zinc-600">
                        {lineNumber}
                      </span>
                      <span className="whitespace-pre">
                        <HighlightedCodeLine
                          line={lineText}
                          language={selectedFile.language}
                        />
                      </span>
                    </div>
                  )
                })}
            </div>
          </section>

          {/* Right Pane: AST Symbol Outline */}
          <aside className="rounded-xl border border-white/[0.08] bg-[#12151c] p-3.5 lg:col-span-3">
            <h3 className="border-b border-white/[0.06] pb-2.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              AST Symbols ({selectedFile?.symbols.length ?? 0})
            </h3>

            <div className="mt-2.5 max-h-[540px] space-y-1.5 overflow-y-auto pr-1">
              {!selectedFile || selectedFile.symbols.length === 0 ? (
                <p className="py-4 text-center text-xs text-zinc-500">
                  No functions or classes detected in this file.
                </p>
              ) : (
                selectedFile.symbols.map((sym) => {
                  const badgeClass =
                    SYMBOL_BADGE_STYLES[sym.symbol_type] ??
                    'border-white/10 bg-white/[0.05] text-zinc-300'
                  const isActive = activeSymbolId === sym.id

                  return (
                    <div
                      key={sym.id}
                      className={`rounded-lg border px-2.5 py-2 transition ${
                        isActive
                          ? 'border-indigo-500/40 bg-indigo-500/15'
                          : 'border-white/[0.05] bg-[#090b10]/70 hover:border-white/[0.12]'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => handleSelectSymbol(sym)}
                        className="w-full text-left cursor-pointer"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate font-mono text-xs font-medium text-white">
                            {sym.name}
                          </span>
                          <span
                            className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-medium ${badgeClass}`}
                          >
                            {sym.symbol_type}
                          </span>
                        </div>
                        <div className="mt-0.5 font-mono text-[10px] text-zinc-500">
                          Lines {sym.start_line}&ndash;{sym.end_line}
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          handleSelectSymbol(sym)
                          chatRef.current?.askQuestion(
                            `Explain what ${sym.symbol_type} "${sym.name}" in ${selectedFile.path} (lines ${sym.start_line}-${sym.end_line}) does, including its inputs, behavior, and any important details.`,
                          )
                        }}
                        className="mt-1.5 inline-flex items-center gap-1 rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 text-[10px] font-medium text-indigo-300 transition hover:bg-indigo-500/20 cursor-pointer"
                      >
                        <SparklesIcon className="h-2.5 w-2.5" />
                        Explain with AI
                      </button>
                    </div>
                  )
                })
              )}
            </div>
          </aside>
        </div>

        <ChatPanel
          ref={chatRef}
          token={token}
          repoId={repo.id}
          repoName={repo.name}
          onJumpToCitation={(citation: CitationItem) =>
            void handleSelectFile(citation.file_id, {
              start: citation.start_line,
              end: citation.end_line,
            })
          }
        />
      </div>

      {archVisited && (
        <div className={activeTab === 'architecture' ? 'block' : 'hidden'}>
          <ArchitecturePanel
            token={token}
            repoId={repo.id}
            onOpenFile={(fileId) => {
              selectTab('explorer')
              void handleSelectFile(fileId)
            }}
            onAskAboutFile={(filePath, reasons) => {
              selectTab('explorer')
              chatRef.current?.askQuestion(
                `Explain the architecture role and potential refactoring improvements for ${filePath} (flagged for: ${reasons.join(', ')}).`,
              )
            }}
          />
        </div>
      )}

      {insightsVisited && (
        <div className={activeTab === 'insights' ? 'block' : 'hidden'}>
          <InsightsPanel
            token={token}
            repoId={repo.id}
            files={files}
            selectedFile={selectedFile}
            onJumpToLocation={(fileId, range) => {
              selectTab('explorer')
              void handleSelectFile(fileId, range ?? null)
            }}
          />
        </div>
      )}

      {prVisited && (
        <div className={activeTab === 'pr' ? 'block' : 'hidden'}>
          <PrAnalyzerPanel
            token={token}
            repoId={repo.id}
            files={files}
            selectedFile={selectedFile}
            onOpenFile={(fileId) => {
              selectTab('explorer')
              void handleSelectFile(fileId)
            }}
          />
        </div>
      )}

      {onboardingVisited && (
        <div className={activeTab === 'onboarding' ? 'block' : 'hidden'}>
          <OnboardingPanel
            token={token}
            repoId={repo.id}
            onOpenFile={(fileId, range) => {
              selectTab('explorer')
              void handleSelectFile(fileId, range ?? null)
            }}
            onAskQuestion={(question) => {
              selectTab('explorer')
              chatRef.current?.askQuestion(question)
            }}
          />
        </div>
      )}
    </div>
  )
}
