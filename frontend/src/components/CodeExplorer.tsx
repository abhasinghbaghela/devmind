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
import { ArchitecturePanel } from './ArchitecturePanel'
import { ChatPanel } from './ChatPanel'
import type { ChatPanelHandle } from './ChatPanel'
import { InsightsPanel } from './InsightsPanel'
import { OnboardingPanel } from './OnboardingPanel'
import { PrAnalyzerPanel } from './PrAnalyzerPanel'

interface CodeExplorerProps {
  token: string
  repo: Repository
  onBack: () => void
}

const SYMBOL_BADGE_STYLES: Record<string, string> = {
  class: 'bg-amber-500/15 text-amber-300',
  method: 'bg-sky-500/15 text-sky-300',
  function: 'bg-emerald-500/15 text-emerald-300',
  interface: 'bg-purple-500/15 text-purple-300',
  type: 'bg-fuchsia-500/15 text-fuchsia-300',
}

const MATCH_BADGE_STYLES: Record<string, string> = {
  hybrid: 'bg-emerald-500/15 text-emerald-300',
  semantic: 'bg-indigo-500/15 text-indigo-300',
  keyword: 'bg-amber-500/15 text-amber-300',
}

export function CodeExplorer({ token, repo, onBack }: CodeExplorerProps) {
  const [files, setFiles] = useState<CodeFileSummary[]>([])
  const [loadingFiles, setLoadingFiles] = useState(true)
  const [filterText, setFilterText] = useState('')
  const [selectedFile, setSelectedFile] = useState<CodeFileDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [activeSymbolId, setActiveSymbolId] = useState<string | null>(null)
  const [activeRange, setActiveRange] = useState<{ start: number; end: number } | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchResults, setSearchResults] = useState<SearchResultItem[] | null>(null)
  const [activeTab, setActiveTab] = useState<
    'explorer' | 'architecture' | 'insights' | 'pr' | 'onboarding'
  >('explorer')
  const [archVisited, setArchVisited] = useState(false)
  const [insightsVisited, setInsightsVisited] = useState(false)
  const [prVisited, setPrVisited] = useState(false)
  const [onboardingVisited, setOnboardingVisited] = useState(false)
  const [error, setError] = useState<string | null>(null)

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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900 px-5 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 cursor-pointer"
          >
            &larr; Repositories
          </button>
          <div>
            <h2 className="text-base font-semibold text-white">{repo.name}</h2>
            <p className="text-xs text-slate-400">
              {repo.default_branch ?? 'branch'}
              {repo.commit_sha ? ` @ ${repo.commit_sha.slice(0, 7)}` : ''} &bull;{' '}
              {files.length} indexed files
            </p>
          </div>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setActiveTab('explorer')}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
              activeTab === 'explorer'
                ? 'bg-indigo-600 text-white'
                : 'border border-slate-700 text-slate-300 hover:bg-slate-800'
            }`}
          >
            Code &amp; AI Chat
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab('architecture')
              setArchVisited(true)
            }}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
              activeTab === 'architecture'
                ? 'bg-indigo-600 text-white'
                : 'border border-slate-700 text-slate-300 hover:bg-slate-800'
            }`}
          >
            Architecture &amp; Hotspots
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab('insights')
              setInsightsVisited(true)
            }}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
              activeTab === 'insights'
                ? 'bg-indigo-600 text-white'
                : 'border border-slate-700 text-slate-300 hover:bg-slate-800'
            }`}
          >
            Code Review &amp; Insights
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab('pr')
              setPrVisited(true)
            }}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
              activeTab === 'pr'
                ? 'bg-indigo-600 text-white'
                : 'border border-slate-700 text-slate-300 hover:bg-slate-800'
            }`}
          >
            PR &amp; Blast Radius
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab('onboarding')
              setOnboardingVisited(true)
            }}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
              activeTab === 'onboarding'
                ? 'bg-indigo-600 text-white'
                : 'border border-slate-700 text-slate-300 hover:bg-slate-800'
            }`}
          >
            Developer Onboarding
          </button>
        </div>
      </div>

      {error && (
        <p className="rounded-lg bg-rose-500/10 px-4 py-2 text-xs text-rose-400">
          {error}
        </p>
      )}

      <div className={activeTab === 'explorer' ? 'space-y-4' : 'hidden'}>

      {/* Smart Hybrid Code Search */}
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-4">
        <form onSubmit={(e) => void handleSearch(e)} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Smart code search (e.g. 'compute gradients via chain rule' or 'verify_password')..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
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
                className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer"
              >
                Clear
              </button>
            )}
          </div>
        </form>

        {searchResults !== null && (
          <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-3">
            {searchResults.length === 0 ? (
              <p className="text-xs text-slate-400">No matching code chunks found.</p>
            ) : (
              searchResults.map((hit) => {
                const matchStyle =
                  MATCH_BADGE_STYLES[hit.match_type] ?? 'bg-slate-700 text-slate-300'
                return (
                  <button
                    key={hit.id}
                    type="button"
                    onClick={() =>
                      void handleSelectFile(hit.file_id, {
                        start: hit.start_line,
                        end: hit.end_line,
                      })
                    }
                    className="flex w-full flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-left text-xs transition hover:border-indigo-500/40 cursor-pointer"
                  >
                    <div className="min-w-0">
                      <span className="font-mono text-indigo-300">{hit.file_path}</span>
                      <span className="ml-2 text-slate-500">
                        L{hit.start_line}&ndash;L{hit.end_line}
                      </span>
                      {hit.symbol_name && (
                        <span className="ml-2 font-mono text-white">
                          ({hit.symbol_name})
                        </span>
                      )}
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${matchStyle}`}
                    >
                      {hit.match_type}
                    </span>
                  </button>
                )
              })
            )}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Pane: File Tree List */}
        <aside className="rounded-xl border border-slate-800 bg-slate-900 p-4 lg:col-span-3">
          <input
            type="text"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder="Filter files..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />

          <div className="mt-3 max-h-[540px] space-y-1 overflow-y-auto pr-1">
            {loadingFiles && (
              <p className="text-xs text-slate-400">Loading files...</p>
            )}
            {!loadingFiles && filteredFiles.length === 0 && (
              <p className="text-xs text-slate-500">No matching source files.</p>
            )}
            {filteredFiles.map((file) => {
              const isSelected = selectedFile?.id === file.id
              return (
                <button
                  key={file.id}
                  type="button"
                  onClick={() => void handleSelectFile(file.id)}
                  className={`w-full rounded-lg px-2.5 py-2 text-left text-xs transition cursor-pointer ${
                    isSelected
                      ? 'bg-indigo-600/20 text-indigo-300 border border-indigo-500/40'
                      : 'text-slate-300 hover:bg-slate-800/70'
                  }`}
                >
                  <div className="truncate font-mono">{file.path}</div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    {file.language} &bull; {file.loc} lines
                  </div>
                </button>
              )
            })}
          </div>
        </aside>

        {/* Center Pane: Line-Numbered Code Viewer */}
        <section className="rounded-xl border border-slate-800 bg-slate-900 p-4 lg:col-span-6">
          <div className="border-b border-slate-800 pb-2 text-xs text-slate-400 font-mono">
            {selectedFile ? selectedFile.path : 'Select a file'}
          </div>

          <div className="mt-3 max-h-[540px] overflow-auto rounded-lg bg-slate-950 p-3 font-mono text-xs leading-5">
            {loadingDetail && (
              <p className="text-slate-400">Loading source code...</p>
            )}
            {!loadingDetail && !selectedFile && (
              <p className="text-slate-500">Choose a file from the left panel.</p>
            )}
            {!loadingDetail &&
              selectedFile &&
              lines.map((lineText, idx) => {
                const lineNumber = idx + 1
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
                    className={`flex gap-3 px-2 ${
                      isHighlighted
                        ? 'bg-indigo-500/20 border-l-2 border-indigo-400'
                        : ''
                    }`}
                  >
                    <span className="w-9 shrink-0 select-none text-right text-slate-600">
                      {lineNumber}
                    </span>
                    <span className="whitespace-pre text-slate-200">
                      {lineText || ' '}
                    </span>
                  </div>
                )
              })}
          </div>
        </section>

        {/* Right Pane: AST Symbol Outline */}
        <aside className="rounded-xl border border-slate-800 bg-slate-900 p-4 lg:col-span-3">
          <h3 className="border-b border-slate-800 pb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            AST Symbols ({selectedFile?.symbols.length ?? 0})
          </h3>

          <div className="mt-3 max-h-[540px] space-y-1.5 overflow-y-auto pr-1">
            {!selectedFile || selectedFile.symbols.length === 0 ? (
              <p className="text-xs text-slate-500">
                No functions or classes detected in this file.
              </p>
            ) : (
              selectedFile.symbols.map((sym) => {
                const badgeClass =
                  SYMBOL_BADGE_STYLES[sym.symbol_type] ??
                  'bg-slate-700 text-slate-300'
                const isActive = activeSymbolId === sym.id

                return (
                  <div
                    key={sym.id}
                    className={`rounded-lg px-2.5 py-2 transition ${
                      isActive
                        ? 'bg-indigo-600/20 border border-indigo-500/40'
                        : 'hover:bg-slate-800/70'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => handleSelectSymbol(sym)}
                      className="w-full text-left cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-xs text-white">
                          {sym.name}
                        </span>
                        <span
                          className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium ${badgeClass}`}
                        >
                          {sym.symbol_type}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-500">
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
                      className="mt-1.5 rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 text-[10px] font-medium text-indigo-300 transition hover:bg-indigo-500/20 cursor-pointer"
                    >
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
              setActiveTab('explorer')
              void handleSelectFile(fileId)
            }}
            onAskAboutFile={(filePath, reasons) => {
              setActiveTab('explorer')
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
              setActiveTab('explorer')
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
              setActiveTab('explorer')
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
              setActiveTab('explorer')
              void handleSelectFile(fileId, range ?? null)
            }}
            onAskQuestion={(question) => {
              setActiveTab('explorer')
              chatRef.current?.askQuestion(question)
            }}
          />
        </div>
      )}
    </div>
  )
}
