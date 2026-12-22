import { useEffect, useMemo, useRef, useState } from 'react'

export type FlowNode = {
  id: string
  label: string
  path: string
  group: string
  language: string
  kind: 'frontend' | 'backend' | 'service' | 'schema' | 'test' | 'config' | 'external' | 'other'
  description: string
}

export type FlowEdge = {
  source: string
  target: string
  label: string
  kind: 'import' | 'api' | 'schema' | 'tests' | 'deploy' | 'external'
}

export type FlowGroup = { id: string; label: string; kind: FlowNode['kind'] }

type Mode = 'both' | 'structure' | 'dependencies'

const KIND_COLORS: Record<FlowNode['kind'], string> = {
  frontend: '#7db8f0',
  backend: '#a8e6c1',
  service: '#f0b27d',
  schema: '#c6b5f0',
  external: '#f0dc7d',
  test: '#7dd8d0',
  config: '#9aa0a0',
  other: '#b8bcbc',
}

// Left-to-right columns: input/config/tests -> frontend -> backend ->
// services -> schemas -> external services.
const KIND_RANK: Record<FlowNode['kind'], number> = {
  external: 0,
  config: 0,
  test: 0,
  other: 0,
  frontend: 1,
  backend: 2,
  service: 3,
  schema: 4,
}

const NODE_W = 232
const NODE_H = 52
const NODE_GAP = 12
const GROUP_PAD = 12
const GROUP_HEADER = 28
const COLUMN_W = 308
const GROUP_GAP = 22

type PlacedNode = FlowNode & { x: number; y: number }
type PlacedGroup = FlowGroup & { x: number; y: number; w: number; h: number }

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

function layout(nodes: FlowNode[], groups: FlowGroup[]) {
  const groupById = new Map(groups.map((group) => [group.id, group]))
  const members = new Map<string, FlowNode[]>()
  for (const node of nodes) {
    const list = members.get(node.group) ?? []
    list.push(node)
    members.set(node.group, list)
  }

  const rankOfGroup = (groupId: string): number => {
    if (groupId === 'external-services') return 5
    if (groupId === 'external-input') return 0
    const group = groupById.get(groupId)
    if (group) return KIND_RANK[group.kind]
    const first = members.get(groupId)?.[0]
    return first ? KIND_RANK[first.kind] : 0
  }

  const columns = new Map<number, string[]>()
  for (const groupId of members.keys()) {
    const rank = rankOfGroup(groupId)
    const list = columns.get(rank) ?? []
    list.push(groupId)
    columns.set(rank, list)
  }

  const placedNodes: PlacedNode[] = []
  const placedGroups: PlacedGroup[] = []
  let canvasH = 0
  const maxRank = Math.max(0, ...columns.keys())

  for (const [rank, groupIds] of [...columns.entries()].sort((a, b) => a[0] - b[0])) {
    let y = 16
    const x = 16 + rank * COLUMN_W
    for (const groupId of groupIds.sort((a, b) => a.localeCompare(b))) {
      const groupMembers = (members.get(groupId) ?? []).sort((a, b) =>
        a.label.localeCompare(b.label),
      )
      const groupH =
        GROUP_HEADER + groupMembers.length * (NODE_H + NODE_GAP) - NODE_GAP + GROUP_PAD
      placedGroups.push({
        id: groupId,
        label: groupById.get(groupId)?.label ?? groupId,
        kind: groupById.get(groupId)?.kind ?? 'other',
        x,
        y,
        w: NODE_W + GROUP_PAD * 2,
        h: groupH,
      })
      groupMembers.forEach((node, index) => {
        placedNodes.push({
          ...node,
          x: x + GROUP_PAD,
          y: y + GROUP_HEADER + index * (NODE_H + NODE_GAP),
        })
      })
      y += groupH + GROUP_GAP
    }
    canvasH = Math.max(canvasH, y)
  }

  return {
    placedNodes,
    placedGroups,
    canvasW: 32 + (maxRank + 1) * COLUMN_W,
    canvasH: canvasH + 16,
  }
}

export default function FlowMap({
  nodes,
  edges,
  groups,
}: {
  nodes: FlowNode[]
  edges: FlowEdge[]
  groups: FlowGroup[]
}) {
  const [mode, setMode] = useState<Mode>('both')
  const [selectedId, setSelectedId] = useState<string>('')
  const [query, setQuery] = useState('')
  const [view, setView] = useState({ x: 0, y: 0, k: 0.8 })
  const containerRef = useRef<HTMLDivElement>(null)
  const dragRef = useRef<{ startX: number; startY: number; viewX: number; viewY: number; moved: boolean } | null>(null)
  const fittedRef = useRef(false)

  const { placedNodes, placedGroups, canvasW } = useMemo(
    () => layout(nodes, groups),
    [nodes, groups],
  )
  const nodeById = useMemo(
    () => new Map(placedNodes.map((node) => [node.id, node])),
    [placedNodes],
  )

  // Fit the whole flowchart into the container on first render.
  useEffect(() => {
    if (fittedRef.current || !containerRef.current) return
    fittedRef.current = true
    const width = containerRef.current.clientWidth || 900
    const k = Math.min(1, Math.max(0.3, (width - 24) / canvasW))
    setView({ x: 8, y: 8, k })
  }, [canvasW])

  // Wheel zoom (non-passive so the page does not scroll).
  useEffect(() => {
    const element = containerRef.current
    if (!element) return
    const onWheel = (event: WheelEvent) => {
      event.preventDefault()
      setView((current) => {
        const factor = event.deltaY < 0 ? 1.1 : 0.9
        const k = Math.min(2.2, Math.max(0.2, current.k * factor))
        const rect = element.getBoundingClientRect()
        const px = event.clientX - rect.left
        const py = event.clientY - rect.top
        return {
          k,
          x: px - ((px - current.x) / current.k) * k,
          y: py - ((py - current.y) / current.k) * k,
        }
      })
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => element.removeEventListener('wheel', onWheel)
  }, [])

  const connected = useMemo(() => {
    if (!selectedId) return null
    const ids = new Set<string>([selectedId])
    for (const edge of edges) {
      if (edge.source === selectedId) ids.add(edge.target)
      if (edge.target === selectedId) ids.add(edge.source)
    }
    return ids
  }, [selectedId, edges])

  const matches = useMemo(() => {
    const needle = query.trim().toLowerCase()
    if (!needle) return null
    return new Set(
      placedNodes
        .filter(
          (node) =>
            node.label.toLowerCase().includes(needle) ||
            node.path.toLowerCase().includes(needle) ||
            node.description.toLowerCase().includes(needle),
        )
        .map((node) => node.id),
    )
  }, [query, placedNodes])

  const selected = selectedId ? nodeById.get(selectedId) : undefined
  const dependsOn = selected
    ? edges.filter((edge) => edge.source === selected.id)
    : []
  const usedBy = selected
    ? edges.filter((edge) => edge.target === selected.id)
    : []

  const nodeOpacity = (node: PlacedNode): number => {
    if (matches && !matches.has(node.id)) return 0.18
    if (connected && !connected.has(node.id)) return 0.25
    return 1
  }

  const zoomBy = (factor: number) =>
    setView((current) => ({
      ...current,
      k: Math.min(2.2, Math.max(0.2, current.k * factor)),
    }))

  const resetView = () => {
    const width = containerRef.current?.clientWidth || 900
    const k = Math.min(1, Math.max(0.3, (width - 24) / canvasW))
    setView({ x: 8, y: 8, k })
  }

  return (
    <div className="flowmap">
      <div className="flowmap-toolbar">
        <div className="flowmap-toggle" role="group" aria-label="Map mode">
          {(
            [
              ['both', 'Both'],
              ['structure', 'Structure'],
              ['dependencies', 'Dependencies'],
            ] as [Mode, string][]
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={mode === value ? 'active' : ''}
              onClick={() => setMode(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <input
          className="flowmap-search"
          type="search"
          placeholder="Search files…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Search files in flowchart"
        />
        <div className="flowmap-zoom">
          <button type="button" onClick={() => zoomBy(0.85)} aria-label="Zoom out">−</button>
          <button type="button" onClick={() => zoomBy(1.18)} aria-label="Zoom in">+</button>
          <button type="button" onClick={resetView}>Fit</button>
        </div>
      </div>

      <div
        className="flowmap-canvas"
        ref={containerRef}
        onPointerDown={(event) => {
          dragRef.current = {
            startX: event.clientX,
            startY: event.clientY,
            viewX: view.x,
            viewY: view.y,
            moved: false,
          }
        }}
        onPointerMove={(event) => {
          const drag = dragRef.current
          if (!drag) return
          const dx = event.clientX - drag.startX
          const dy = event.clientY - drag.startY
          if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true
          if (drag.moved) {
            setView((current) => ({ ...current, x: drag.viewX + dx, y: drag.viewY + dy }))
          }
        }}
        onPointerUp={() => {
          const wasDrag = dragRef.current?.moved
          dragRef.current = null
          if (!wasDrag) setSelectedId('')
        }}
        onPointerLeave={() => {
          dragRef.current = null
        }}
      >
        <svg width="100%" height="100%" role="img" aria-label="Codebase flowchart">
          <defs>
            <marker
              id="flow-arrow"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="7"
              markerHeight="7"
              orient="auto-start-reverse"
            >
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#8fa89a" />
            </marker>
            <marker
              id="flow-arrow-active"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="7"
              markerHeight="7"
              orient="auto-start-reverse"
            >
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#a8e6c1" />
            </marker>
          </defs>
          <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
            {mode !== 'dependencies' &&
              placedGroups.map((group) => (
                <g key={group.id} className="flow-group">
                  <rect
                    x={group.x}
                    y={group.y}
                    width={group.w}
                    height={group.h}
                    rx={14}
                  />
                  <text x={group.x + GROUP_PAD} y={group.y + 19}>
                    {truncate(group.label, 34)}
                  </text>
                </g>
              ))}

            {mode !== 'structure' &&
              edges.map((edge, index) => {
                const source = nodeById.get(edge.source)
                const target = nodeById.get(edge.target)
                if (!source || !target) return null
                const x1 = source.x + NODE_W
                const y1 = source.y + NODE_H / 2
                const x2 = target.x
                const y2 = target.y + NODE_H / 2
                const bend = Math.max(40, Math.abs(x2 - x1) / 2)
                const path = `M ${x1} ${y1} C ${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2 - 4} ${y2}`
                const isActive =
                  selectedId !== '' &&
                  (edge.source === selectedId || edge.target === selectedId)
                const dimmed =
                  (connected !== null && !isActive) ||
                  (matches !== null &&
                    !(matches.has(edge.source) && matches.has(edge.target)))
                return (
                  <g
                    key={`${edge.source}->${edge.target}-${edge.kind}-${index}`}
                    className={`flow-edge${isActive ? ' active' : ''}`}
                    opacity={dimmed ? 0.12 : 1}
                  >
                    <path
                      d={path}
                      fill="none"
                      strokeDasharray={
                        edge.kind === 'tests' || edge.kind === 'deploy'
                          ? '6 5'
                          : undefined
                      }
                      markerEnd={`url(#${isActive ? 'flow-arrow-active' : 'flow-arrow'})`}
                    />
                    {edge.label && (
                      <text
                        x={(x1 + x2) / 2}
                        y={(y1 + y2) / 2 - 5}
                        textAnchor="middle"
                      >
                        {edge.label}
                      </text>
                    )}
                  </g>
                )
              })}

            {placedNodes.map((node) => {
              const color = KIND_COLORS[node.kind]
              const isSelected = node.id === selectedId
              return (
                <g
                  key={node.id}
                  className={`flow-node${isSelected ? ' selected' : ''}`}
                  opacity={nodeOpacity(node)}
                  transform={`translate(${node.x},${node.y})`}
                  onPointerDown={(event) => event.stopPropagation()}
                  onClick={(event) => {
                    event.stopPropagation()
                    setSelectedId(isSelected ? '' : node.id)
                  }}
                >
                  <title>{node.path || node.label}</title>
                  <rect
                    width={NODE_W}
                    height={NODE_H}
                    rx={10}
                    style={{ stroke: color, fill: `${color}1f` }}
                  />
                  <circle cx={15} cy={NODE_H / 2} r={4.5} style={{ fill: color }} />
                  <text className="flow-node-label" x={28} y={22}>
                    {truncate(node.label, 30)}
                  </text>
                  <text className="flow-node-desc" x={28} y={39}>
                    {truncate(node.description || node.language, 38)}
                  </text>
                </g>
              )
            })}
          </g>
        </svg>
        <div className="flowmap-hint">Drag to pan · Scroll to zoom · Click a file</div>
      </div>

      <div className="flowmap-legend">
        {(
          [
            ['frontend', 'Frontend'],
            ['backend', 'Backend / API'],
            ['service', 'Services / core'],
            ['schema', 'Schemas'],
            ['external', 'External'],
            ['test', 'Tests'],
            ['config', 'Config / deploy'],
          ] as [FlowNode['kind'], string][]
        ).map(([kind, label]) => (
          <span key={kind}>
            <i style={{ background: KIND_COLORS[kind] }} />
            {label}
          </span>
        ))}
        <span className="flowmap-legend-note">- - dashed = tests / deploy</span>
      </div>

      {selected && (
        <section className="flowmap-detail" aria-label="Selected file details">
          <div className="flowmap-detail-head">
            <div>
              <strong>{selected.label}</strong>
              <small>{selected.path || selected.description}</small>
            </div>
            <button
              type="button"
              className="secondary-button"
              onClick={() => setSelectedId('')}
            >
              Close
            </button>
          </div>
          <p>
            {selected.description}
            {selected.language ? ` · ${selected.language}` : ''}
            {` · ${selected.kind}`}
          </p>
          <div className="flowmap-detail-cols">
            <div>
              <h4>Depends on</h4>
              {dependsOn.length === 0 && <span className="flowmap-none">Nothing in this repo</span>}
              {dependsOn.map((edge) => (
                <button
                  key={`out-${edge.target}-${edge.kind}`}
                  type="button"
                  onClick={() => setSelectedId(edge.target)}
                >
                  {nodeById.get(edge.target)?.label ?? edge.target}
                  <small>{edge.label}</small>
                </button>
              ))}
            </div>
            <div>
              <h4>Used by</h4>
              {usedBy.length === 0 && <span className="flowmap-none">Nothing in this repo</span>}
              {usedBy.map((edge) => (
                <button
                  key={`in-${edge.source}-${edge.kind}`}
                  type="button"
                  onClick={() => setSelectedId(edge.source)}
                >
                  {nodeById.get(edge.source)?.label ?? edge.source}
                  <small>{edge.label}</small>
                </button>
              ))}
            </div>
          </div>
        </section>
      )}
    </div>
  )
}
