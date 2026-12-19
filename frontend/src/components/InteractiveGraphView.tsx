import { useEffect, useMemo, useState } from 'react'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {
  calculateBlastRadius,
  getRepositoryFileDetail,
  type BlastRadiusResponse,
  type CodeFileDetail,
  type GraphSymbolSummary,
  type InteractiveGraphNode,
  type InteractiveGraphResponse,
} from '../api/devmind'
import { HighlightedCodeLine } from './ui/CodeHighlight'
import { SearchIcon } from './ui/Icons'

type EdgeViewMode = 'both' | 'imports' | 'calls'

interface FileNodeData extends Record<string, unknown> {
  node: InteractiveGraphNode
  isSelected: boolean
  isNeighbor: boolean
  isImpacted: boolean
  isDimmed: boolean
}

function FileGraphNode({ data }: NodeProps<Node<FileNodeData>>) {
  const { node, isSelected, isNeighbor, isImpacted, isDimmed } = data
  const segments = node.path.split('/')
  const fileName = segments[segments.length - 1] ?? node.path
  const dirPath = segments.length > 1 ? segments.slice(0, -1).join('/') : '.'

  let borderClass = 'border-white/10 bg-[#12151c]'
  if (isSelected) {
    borderClass = 'border-indigo-400 bg-indigo-950/90 ring-2 ring-indigo-400/40'
  } else if (isImpacted) {
    borderClass = 'border-amber-400 bg-amber-950/70 ring-1 ring-amber-400/35'
  } else if (node.in_cycle) {
    borderClass = 'border-rose-500/75 bg-rose-950/35'
  } else if (node.hotspot_score >= 60) {
    borderClass = 'border-amber-500/50 bg-[#12151c]'
  } else if (isNeighbor) {
    borderClass = 'border-sky-400/65 bg-[#12151c]'
  }

  return (
    <div
      className={`w-[232px] rounded-xl border px-3 py-2.5 text-left shadow-lg transition ${borderClass} ${
        isDimmed ? 'opacity-35' : 'opacity-100'
      }`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-[#090b10] !bg-indigo-400"
      />
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-mono text-xs font-semibold text-zinc-100">
            {fileName}
          </div>
          <div className="truncate font-mono text-[10px] text-zinc-500">{dirPath}</div>
        </div>
        <span className="shrink-0 rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] font-medium text-indigo-300">
          D{node.depth}
        </span>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-1 text-[10px]">
        <span className="rounded bg-white/[0.05] px-1.5 py-0.5 text-zinc-300">
          {node.language}
        </span>
        <span className="rounded bg-white/[0.05] px-1.5 py-0.5 tabular-nums text-zinc-300">
          {node.symbols.length} sym
        </span>
        <span className="rounded bg-white/[0.05] px-1.5 py-0.5 tabular-nums text-zinc-400">
          {node.in_degree} in / {node.out_degree} out
        </span>
        {node.hotspot_score >= 40 && (
          <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-medium tabular-nums text-amber-300">
            {node.hotspot_score.toFixed(0)}
          </span>
        )}
        {node.in_cycle && (
          <span className="rounded bg-rose-500/20 px-1.5 py-0.5 font-medium text-rose-300">
            cycle
          </span>
        )}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-[#090b10] !bg-sky-400"
      />
    </div>
  )
}

const NODE_TYPES = {
  fileNode: FileGraphNode,
}

interface InteractiveGraphViewProps {
  token: string
  repoId: string
  graph: InteractiveGraphResponse
  onOpenFile: (fileId: string) => void
  onAskAboutFile: (filePath: string, reasons: string[]) => void
}

export function InteractiveGraphView({
  token,
  repoId,
  graph,
  onOpenFile,
  onAskAboutFile,
}: InteractiveGraphViewProps) {
  const [edgeMode, setEdgeMode] = useState<EdgeViewMode>('both')
  const [filterText, setFilterText] = useState('')
  const [selectedFileId, setSelectedFileId] = useState<string | null>(
    graph.nodes[0]?.file_id ?? null,
  )
  const [selectedSymbol, setSelectedSymbol] = useState<GraphSymbolSummary | null>(null)
  const [fileDetail, setFileDetail] = useState<CodeFileDetail | null>(null)
  const [sourceErrorState, setSourceErrorState] = useState<{
    fileId: string
    message: string
  } | null>(null)

  const [blastRadius, setBlastRadius] = useState<BlastRadiusResponse | null>(null)
  const [loadingBlast, setLoadingBlast] = useState(false)
  const [blastError, setBlastError] = useState<string | null>(null)

  const effectiveSelectedId = useMemo(() => {
    if (selectedFileId && graph.nodes.some((n) => n.file_id === selectedFileId)) {
      return selectedFileId
    }
    return graph.nodes[0]?.file_id ?? null
  }, [graph.nodes, selectedFileId])

  const selectedNode = useMemo(
    () => graph.nodes.find((n) => n.file_id === effectiveSelectedId) ?? null,
    [graph.nodes, effectiveSelectedId],
  )

  function handleSelectFile(fileId: string) {
    setSelectedFileId(fileId)
    setSelectedSymbol(null)
    setBlastRadius(null)
    setBlastError(null)
    setSourceErrorState(null)
  }

  useEffect(() => {
    if (!effectiveSelectedId) {
      return
    }
    let cancelled = false

    async function loadFile(fileId: string) {
      try {
        const detail = await getRepositoryFileDetail(token, repoId, fileId)
        if (!cancelled) {
          setFileDetail(detail)
        }
      } catch (err) {
        if (!cancelled) {
          setSourceErrorState({
            fileId,
            message: err instanceof Error ? err.message : 'Failed to load file source',
          })
        }
      }
    }

    void loadFile(effectiveSelectedId)
    return () => {
      cancelled = true
    }
  }, [effectiveSelectedId, repoId, token])

  const activeFileDetail =
    effectiveSelectedId && fileDetail?.id === effectiveSelectedId ? fileDetail : null
  const sourceError =
    effectiveSelectedId && sourceErrorState?.fileId === effectiveSelectedId
      ? sourceErrorState.message
      : null
  const loadingSource = Boolean(effectiveSelectedId) && !activeFileDetail && !sourceError

  const filteredNodes = useMemo(() => {
    const query = filterText.trim().toLowerCase()
    if (!query) {
      return graph.nodes
    }
    return graph.nodes.filter(
      (node) =>
        node.path.toLowerCase().includes(query) ||
        node.symbols.some((sym) => sym.name.toLowerCase().includes(query)),
    )
  }, [filterText, graph.nodes])

  const visibleNodeIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.file_id)),
    [filteredNodes],
  )

  const impactedPathSet = useMemo(() => {
    if (!blastRadius) {
      return new Set<string>()
    }
    return new Set([
      ...blastRadius.direct_impacted.map((item) => item.path),
      ...blastRadius.transitive_impacted.map((item) => item.path),
    ])
  }, [blastRadius])

  const neighborIdSet = useMemo(() => {
    const neighbors = new Set<string>()
    if (!effectiveSelectedId) {
      return neighbors
    }
    if (edgeMode === 'both' || edgeMode === 'imports') {
      for (const edge of graph.import_edges) {
        if (edge.source_file_id === effectiveSelectedId) neighbors.add(edge.target_file_id)
        if (edge.target_file_id === effectiveSelectedId) neighbors.add(edge.source_file_id)
      }
    }
    if (edgeMode === 'both' || edgeMode === 'calls') {
      for (const edge of graph.call_edges) {
        if (edge.source_file_id === effectiveSelectedId) neighbors.add(edge.target_file_id)
        if (edge.target_file_id === effectiveSelectedId) neighbors.add(edge.source_file_id)
      }
    }
    return neighbors
  }, [edgeMode, effectiveSelectedId, graph.call_edges, graph.import_edges])

  const flowNodes: Node<FileNodeData>[] = useMemo(() => {
    const columns = new Map<number, InteractiveGraphNode[]>()
    for (const node of filteredNodes) {
      const col = columns.get(node.depth) ?? []
      col.push(node)
      columns.set(node.depth, col)
    }

    const result: Node<FileNodeData>[] = []
    for (const [depth, colNodes] of Array.from(columns.entries()).sort((a, b) => a[0] - b[0])) {
      colNodes.forEach((node, rowIdx) => {
        const isSelected = node.file_id === effectiveSelectedId
        const isNeighbor = neighborIdSet.has(node.file_id)
        const isImpacted = impactedPathSet.has(node.path)
        const isDimmed =
          Boolean(effectiveSelectedId) && !isSelected && !isNeighbor && !isImpacted
        result.push({
          id: node.file_id,
          type: 'fileNode',
          position: { x: depth * 290, y: rowIdx * 130 },
          data: {
            node,
            isSelected,
            isNeighbor,
            isImpacted,
            isDimmed,
          },
        })
      })
    }
    return result
  }, [effectiveSelectedId, filteredNodes, impactedPathSet, neighborIdSet])

  const flowEdges: Edge[] = useMemo(() => {
    const edges: Edge[] = []

    if (edgeMode === 'both' || edgeMode === 'imports') {
      for (const edge of graph.import_edges) {
        if (!visibleNodeIds.has(edge.source_file_id) || !visibleNodeIds.has(edge.target_file_id)) {
          continue
        }
        const touchesSelected =
          edge.source_file_id === effectiveSelectedId ||
          edge.target_file_id === effectiveSelectedId
        edges.push({
          id: `imp-${edge.source_file_id}-${edge.target_file_id}-${edge.import_name}`,
          source: edge.source_file_id,
          target: edge.target_file_id,
          label: touchesSelected ? edge.import_name : undefined,
          animated: touchesSelected,
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: touchesSelected ? '#818cf8' : '#52525b',
          },
          style: {
            stroke: touchesSelected ? '#818cf8' : '#3f3f46',
            strokeWidth: touchesSelected ? 2 : 1.25,
          },
          labelStyle: { fill: '#e4e4e7', fontSize: 10 },
          labelBgStyle: { fill: '#090b10', fillOpacity: 0.9 },
        })
      }
    }

    if (edgeMode === 'both' || edgeMode === 'calls') {
      for (const call of graph.call_edges) {
        if (!visibleNodeIds.has(call.source_file_id) || !visibleNodeIds.has(call.target_file_id)) {
          continue
        }
        const touchesSelected =
          call.source_file_id === effectiveSelectedId ||
          call.target_file_id === effectiveSelectedId
        edges.push({
          id: `call-${call.id}`,
          source: call.source_file_id,
          target: call.target_file_id,
          label: touchesSelected ? `${call.callee_name}() L${call.line_number}` : undefined,
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: touchesSelected ? '#38bdf8' : '#0369a1',
          },
          style: {
            stroke: touchesSelected ? '#38bdf8' : '#075985',
            strokeDasharray: '5 3',
            strokeWidth: touchesSelected ? 2 : 1.15,
          },
          labelStyle: { fill: '#bae6fd', fontSize: 10 },
          labelBgStyle: { fill: '#090b10', fillOpacity: 0.9 },
        })
      }
    }

    return edges
  }, [
    edgeMode,
    effectiveSelectedId,
    graph.call_edges,
    graph.import_edges,
    visibleNodeIds,
  ])

  const selectedImports = useMemo(() => {
    if (!selectedNode) return { incoming: [], outgoing: [] }
    return {
      incoming: graph.import_edges.filter((e) => e.target_file_id === selectedNode.file_id),
      outgoing: graph.import_edges.filter((e) => e.source_file_id === selectedNode.file_id),
    }
  }, [graph.import_edges, selectedNode])

  const selectedCalls = useMemo(() => {
    if (!selectedNode) return { incoming: [], outgoing: [] }
    return {
      incoming: graph.call_edges.filter((e) => e.target_file_id === selectedNode.file_id),
      outgoing: graph.call_edges.filter((e) => e.source_file_id === selectedNode.file_id),
    }
  }, [graph.call_edges, selectedNode])

  async function handleInspectImpact() {
    if (!selectedNode) return
    setLoadingBlast(true)
    setBlastError(null)
    try {
      const response = await calculateBlastRadius(token, repoId, [selectedNode.path])
      setBlastRadius(response)
    } catch (err) {
      setBlastError(err instanceof Error ? err.message : 'Failed to compute modification impact')
    } finally {
      setLoadingBlast(false)
    }
  }

  const sourceLines = useMemo(() => {
    if (!activeFileDetail?.content) return []
    return activeFileDetail.content.split('\n').slice(0, 220)
  }, [activeFileDetail])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-[#090b10] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
            <input
              type="text"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter nodes by path or symbol..."
              aria-label="Filter graph nodes"
              className="w-60 rounded-lg border border-white/[0.09] bg-[#12151c] py-1.5 pl-8 pr-3 text-xs text-zinc-100 placeholder-zinc-500 focus:border-indigo-400/60 focus:outline-none"
            />
          </div>
          <div className="flex items-center rounded-lg border border-white/[0.08] bg-[#12151c] p-0.5 text-xs">
            {(
              [
                ['both', 'Imports + Calls'],
                ['imports', 'File Imports'],
                ['calls', 'Symbol Calls'],
              ] as const
            ).map(([mode, label]) => (
              <button
                key={mode}
                type="button"
                onClick={() => setEdgeMode(mode)}
                className={`rounded-md px-2.5 py-1 transition cursor-pointer ${
                  edgeMode === mode
                    ? 'bg-indigo-600 font-medium text-white'
                    : 'text-zinc-400 hover:text-white'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs text-zinc-400">
          <span>
            Nodes <strong className="font-mono tabular-nums text-zinc-200">{flowNodes.length}</strong>
          </span>
          <span>
            Max depth <strong className="font-mono tabular-nums text-indigo-300">{graph.max_depth}</strong>
          </span>
          <span>
            Imports <strong className="font-mono tabular-nums text-zinc-200">{graph.total_import_edges}</strong>
          </span>
          <span>
            Calls <strong className="font-mono tabular-nums text-sky-300">{graph.total_call_edges}</strong>
          </span>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.65fr_1fr]">
        <div className="h-[540px] w-full overflow-hidden rounded-xl border border-white/[0.08] bg-[#090b10]">
          {flowNodes.length === 0 ? (
            <div className="flex h-full items-center justify-center p-6 text-sm text-zinc-500">
              No graph nodes match your filter.
            </div>
          ) : (
            <ReactFlow
              nodes={flowNodes}
              edges={flowEdges}
              nodeTypes={NODE_TYPES}
              onNodeClick={(_event, node) => handleSelectFile(node.id)}
              fitView
              fitViewOptions={{ padding: 0.2 }}
              minZoom={0.25}
              maxZoom={1.75}
              proOptions={{ hideAttribution: true }}
            >
              <Background color="#1e2230" gap={20} />
              <Controls />
              <MiniMap
                pannable
                zoomable
                className="!border-white/10 !bg-[#12151c]"
                nodeColor={(n) => {
                  const nodeData = n.data as FileNodeData | undefined
                  if (nodeData?.isSelected) return '#818cf8'
                  if (nodeData?.node.in_cycle) return '#f43f5e'
                  if ((nodeData?.node.hotspot_score ?? 0) >= 60) return '#f59e0b'
                  return '#3f3f46'
                }}
              />
            </ReactFlow>
          )}
        </div>

        <aside
          aria-label="Graph Node Inspector"
          className="flex h-[540px] flex-col overflow-hidden rounded-xl border border-white/[0.08] bg-[#0d0f14]"
        >
          {!selectedNode ? (
            <div className="flex flex-1 items-center justify-center p-6 text-sm text-zinc-500">
              Click any node in the graph to inspect dependencies, calls, and source code.
            </div>
          ) : (
            <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
              <div className="border-b border-white/[0.07] pb-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h4 className="truncate font-mono text-sm font-semibold text-zinc-100">
                      {selectedNode.path}
                    </h4>
                    <p className="mt-1 text-zinc-400">
                      {selectedNode.language} &middot; {selectedNode.loc} LOC &middot; {selectedNode.branch_count} branches &middot; Depth {selectedNode.depth}
                    </p>
                  </div>
                  <span className="shrink-0 rounded-full border border-amber-500/30 bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-300">
                    Hotspot {selectedNode.hotspot_score.toFixed(1)}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => onOpenFile(selectedNode.file_id)}
                    className="rounded-lg bg-indigo-600 px-2.5 py-1.5 font-medium text-white hover:bg-indigo-500 cursor-pointer"
                  >
                    Open in Code Explorer
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleInspectImpact()}
                    disabled={loadingBlast}
                    className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-2.5 py-1.5 font-medium text-amber-200 hover:bg-amber-500/20 disabled:opacity-50 cursor-pointer"
                  >
                    {loadingBlast ? 'Calculating...' : 'Show Modification Impact'}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      onAskAboutFile(selectedNode.path, [
                        `depth=${selectedNode.depth}`,
                        `in_degree=${selectedNode.in_degree}`,
                        `hotspot=${selectedNode.hotspot_score.toFixed(1)}`,
                      ])
                    }
                    className="rounded-lg border border-white/[0.1] bg-white/[0.03] px-2.5 py-1.5 text-zinc-200 hover:bg-white/[0.08] cursor-pointer"
                  >
                    Ask AI
                  </button>
                </div>
              </div>

              {blastError && (
                <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-rose-200">
                  {blastError}
                </div>
              )}

              {blastRadius && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-amber-200">
                      Modification Impact ({blastRadius.total_impacted_files} files)
                    </span>
                    <span className="rounded bg-amber-500/20 px-1.5 py-0.5 uppercase text-amber-200">
                      {blastRadius.risk_level} risk
                    </span>
                  </div>
                  {blastRadius.direct_impacted.length > 0 && (
                    <div className="text-zinc-300">
                      Direct: {blastRadius.direct_impacted.map((item) => item.path).join(', ')}
                    </div>
                  )}
                  {blastRadius.transitive_impacted.length > 0 && (
                    <div className="text-zinc-400">
                      Transitive: {blastRadius.transitive_impacted.map((item) => item.path).join(', ')}
                    </div>
                  )}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-2.5">
                  <div className="font-semibold text-zinc-200">
                    Incoming Imports ({selectedImports.incoming.length})
                  </div>
                  {selectedImports.incoming.length === 0 ? (
                    <p className="mt-1 text-zinc-500">None</p>
                  ) : (
                    <ul className="mt-1.5 space-y-1">
                      {selectedImports.incoming.map((edge) => (
                        <li key={`${edge.source_file_id}-${edge.import_name}`}>
                          <button
                            type="button"
                            onClick={() => handleSelectFile(edge.source_file_id)}
                            className="truncate text-left font-mono text-indigo-300 hover:underline cursor-pointer"
                          >
                            &larr; {edge.source_path}
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-2.5">
                  <div className="font-semibold text-zinc-200">
                    Outgoing Imports ({selectedImports.outgoing.length})
                  </div>
                  {selectedImports.outgoing.length === 0 ? (
                    <p className="mt-1 text-zinc-500">None</p>
                  ) : (
                    <ul className="mt-1.5 space-y-1">
                      {selectedImports.outgoing.map((edge) => (
                        <li key={`${edge.target_file_id}-${edge.import_name}`}>
                          <button
                            type="button"
                            onClick={() => handleSelectFile(edge.target_file_id)}
                            className="truncate text-left font-mono text-sky-300 hover:underline cursor-pointer"
                          >
                            &rarr; {edge.target_path}
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-2.5">
                <div className="font-semibold text-zinc-200">
                  Symbol Calls ({selectedCalls.incoming.length} in / {selectedCalls.outgoing.length} out)
                </div>
                {selectedCalls.incoming.length === 0 && selectedCalls.outgoing.length === 0 ? (
                  <p className="mt-1 text-zinc-500">No resolved cross-symbol calls for this file.</p>
                ) : (
                  <div className="mt-1.5 space-y-1 font-mono text-[11px]">
                    {selectedCalls.outgoing.map((call) => (
                      <div key={`out-${call.id}`} className="flex items-center justify-between gap-2">
                        <span className="truncate text-sky-300">
                          {call.caller_name} &rarr; {call.callee_name}()
                        </span>
                        <button
                          type="button"
                          onClick={() => handleSelectFile(call.target_file_id)}
                          className="shrink-0 text-zinc-400 hover:text-zinc-200 cursor-pointer"
                        >
                          {call.target_path}:L{call.line_number}
                        </button>
                      </div>
                    ))}
                    {selectedCalls.incoming.map((call) => (
                      <div key={`in-${call.id}`} className="flex items-center justify-between gap-2">
                        <span className="truncate text-indigo-300">
                          {call.caller_name} &rarr; {call.callee_name}()
                        </span>
                        <button
                          type="button"
                          onClick={() => handleSelectFile(call.source_file_id)}
                          className="shrink-0 text-zinc-400 hover:text-zinc-200 cursor-pointer"
                        >
                          {call.source_path}:L{call.line_number}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-2.5">
                <div className="font-semibold text-zinc-200">
                  Symbols ({selectedNode.symbols.length})
                </div>
                {selectedNode.symbols.length === 0 ? (
                  <p className="mt-1 text-zinc-500">No AST symbols extracted.</p>
                ) : (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {selectedNode.symbols.map((sym) => {
                      const active = selectedSymbol?.id === sym.id
                      return (
                        <button
                          key={sym.id}
                          type="button"
                          onClick={() => setSelectedSymbol(active ? null : sym)}
                          className={`rounded border px-2 py-0.5 font-mono text-[11px] transition cursor-pointer ${
                            active
                              ? 'border-indigo-400 bg-indigo-500/20 text-indigo-200'
                              : 'border-white/[0.08] bg-[#12151c] text-zinc-300 hover:border-white/20'
                          }`}
                        >
                          {sym.symbol_type}: {sym.name} (L{sym.start_line}-{sym.end_line})
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-white/[0.07] bg-[#090b10] p-2.5">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="font-semibold text-zinc-200">Source Preview</span>
                  {selectedSymbol && (
                    <span className="text-[11px] text-indigo-300">
                      Highlighting {selectedSymbol.name} (L{selectedSymbol.start_line}-{selectedSymbol.end_line})
                    </span>
                  )}
                </div>
                {loadingSource ? (
                  <p className="text-zinc-500">Loading source...</p>
                ) : sourceError ? (
                  <p className="text-rose-300">{sourceError}</p>
                ) : sourceLines.length === 0 ? (
                  <p className="text-zinc-500">No source preview available.</p>
                ) : (
                  <pre className="max-h-52 overflow-auto font-mono text-[11px] leading-relaxed">
                    {sourceLines.map((line, index) => {
                      const lineNo = index + 1
                      const isHighlighted =
                        selectedSymbol !== null &&
                        lineNo >= selectedSymbol.start_line &&
                        lineNo <= selectedSymbol.end_line
                      return (
                        <div
                          key={lineNo}
                          className={`flex gap-2 px-1 ${
                            isHighlighted ? 'bg-indigo-500/20' : ''
                          }`}
                        >
                          <span className="w-8 shrink-0 select-none text-right tabular-nums text-zinc-600">
                            {lineNo}
                          </span>
                          <span className="whitespace-pre">
                            <HighlightedCodeLine
                              line={line}
                              language={selectedNode.language}
                            />
                          </span>
                        </div>
                      )
                    })}
                  </pre>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
