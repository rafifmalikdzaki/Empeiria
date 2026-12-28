import { useEffect, useMemo, useRef, useState, type PointerEvent as PointEvent } from "react"
import {
  ArrowLeft,
  ChevronRight,
  Expand,
  Focus,
  MessageCircleQuestion,
  Minus,
  Network,
  Pin,
  Plus,
  Search,
  Waypoints,
  X,
} from "lucide-react"
import { IconButton, Pages } from "../ui"
import { EventList, Sources, KindIcon, types, useProject } from "./context"
import { count, type Entity, type Graph } from "./types"
import "./graph.css"

type Neighbor = { node: Entity; relation: string; inward: boolean }
type Point = { x: number; y: number }
function connections(graph: Graph, nodes: Map<string, Entity>, focus: string): Neighbor[] {
  const seen = new Set<string>()
  const adjacent: Neighbor[] = []
  for (const edge of graph.edges) {
    if (edge.source !== focus && edge.target !== focus) continue
    const inward = edge.target === focus
    const id = inward ? edge.source : edge.target
    const node = nodes.get(id)
    if (!node || seen.has(id)) continue
    seen.add(id)
    adjacent.push({ node, relation: edge.relation, inward })
  }
  const rank = [
    "project",
    "agent",
    "diagnostic",
    "file",
    "check",
    "tool",
    "commit",
    "explanation",
    "report",
    "fault",
    "session",
  ]
  return adjacent.sort(
    (a, b) =>
      rank.indexOf(a.node.kind) - rank.indexOf(b.node.kind) || b.node.refs.length - a.node.refs.length,
  )
}
function previewName(node: Entity) {
  if (node.kind === "session") return "Session"
  if (node.kind === "report") return "Final answer"
  return node.label
}

function layout(entries: Neighbor[], preview: boolean) {
  const half = preview ? 3 : 4
  const groups = [entries.filter((n) => n.inward), entries.filter((n) => !n.inward)]
  if (groups[0].length > half || groups[1].length > half || !groups[0].length || !groups[1].length) {
    const i = Math.floor(entries.length / 2)
    groups[0] = entries.slice(0, i)
    groups[1] = entries.slice(i)
  }
  return groups.flatMap((group, j) =>
    group.map((item, i) => ({ ...item, x: j ? 82 : 18, y: ((i + 0.5) * 100) / group.length })),
  )
}

function NetworkMap({
  focus,
  items,
  select,
  preview = false,
}: {
  focus: Entity
  items: Neighbor[]
  select: (id: string) => void
  preview?: boolean
}) {
  const coords = layout(items, preview)
  const desc = (n: Entity) => types[n.kind].title + " · " + n.label
  function tile(n: Entity, pos: Point, center = false) {
    return (
      <button
        key={n.id}
        onClick={() => select(n.id)}
        className={`pj-node kind-${n.kind} lvl-${n.level}${center ? " is-center" : ""}`}
        title={desc(n)}
        aria-label={preview ? "Explore " + desc(n) : undefined}
        style={{ left: pos.x + "%", top: pos.y + "%" }}
      >
        <KindIcon entity={n} size={preview ? (center ? 19 : 14) : 17} />
        <span className="pj-node-copy">
          {!preview && (
            <small>
              <span className="sr-only">Graph node </span>
              {types[n.kind].title}
            </small>
          )}
          <strong>{preview ? previewName(n) : n.label}</strong>
        </span>
      </button>
    )
  }
  return (
    <>
      <svg viewBox="0 0 100 100" className="pj-branches" preserveAspectRatio="none" aria-hidden="true">
        {coords.map(({ node, x, y, inward }) => {
          const mid = (x + 50) / 2
          const path = `M 50 50 C ${mid} 50 ${mid} ${y} ${x} ${y}`
          return (
            <path
              key={node.id}
              d={path}
              vectorEffect="non-scaling-stroke"
              className={inward ? "inward" : ""}
            />
          )
        })}
      </svg>
      {coords.map((p) => tile(p.node, p))}
      {tile(focus, { x: 50, y: 50 }, true)}
    </>
  )
}

export function GraphPreview() {
  const { data, nodes, go } = useProject()
  const focus = nodes.get(data.runs[0]?.node ?? data.graph.root)!
  const items = connections(data.graph, nodes, focus.id).slice(0, 6)
  return (
    <div className="pj-map-preview">
      <NetworkMap
        preview
        items={items}
        focus={focus}
        select={(node) => go({ tab: "Knowledge graph", node })}
      />
    </div>
  )
}

function Canvas({
  focus,
  items,
  select,
}: {
  focus: Entity
  items: Neighbor[]
  select: (id: string) => void
}) {
  const [offset, setOffset] = useState(0)
  const [zoom, scale] = useState(1)
  const [pan, move] = useState({ x: 0, y: 0 })
  const anchor = useRef<(Point & { id: number }) | null>(null)
  const start = offset >= items.length ? 0 : offset
  const visible = items.slice(start, start + 8)
  function reset() {
    scale(1)
    move({ x: 0, y: 0 })
  }
  function drag(e: PointEvent<HTMLDivElement>) {
    if (e.button !== 0 || (e.target as Element).closest("button")) return
    anchor.current = { id: e.pointerId, x: e.clientX - pan.x, y: e.clientY - pan.y }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function panTo(x: number, y: number) {
    const cap = (n: number) => Math.min(720, Math.max(-720, n))
    move({ x: cap(x), y: cap(y) })
  }
  const bump = (n: number) => scale((v) => Math.max(0.6, Math.min(2, Math.round((v + n) * 10) / 10)))
  return (
    <div className="pj-canvas-column">
      <div
        className="pj-canvas"
        role="region"
        aria-label="Graph canvas"
        tabIndex={0}
        onPointerDown={drag}
        onLostPointerCapture={() => {
          anchor.current = null
        }}
        onPointerMove={(e) => {
          const a = anchor.current
          if (a && e.pointerId === a.id) panTo(e.clientX - a.x, e.clientY - a.y)
        }}
        onKeyDown={(e) => {
          if (e.target !== e.currentTarget) return
          const directions: Record<string, number[]> = {
            ArrowLeft: [-36, 0],
            ArrowRight: [36, 0],
            ArrowDown: [0, 36],
            ArrowUp: [0, -36],
          }
          if (e.key in directions) {
            e.preventDefault()
            const [x, y] = directions[e.key]
            panTo(pan.x + x, pan.y + y)
          } else if (e.key === "+" || e.key === "=") bump(0.2)
          else if (e.key === "-") bump(-0.2)
          else if (e.key === "0") reset()
        }}
      >
        <div
          className="pj-graph-plane"
          style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
        >
          <NetworkMap focus={focus} items={visible} select={select} />
        </div>
        <div className="pj-zoom">
          <IconButton title="Zoom out" icon={Minus} disabled={zoom <= 0.6} onClick={() => bump(-0.2)} />
          <span>{Math.round(zoom * 100)}%</span>
          <IconButton title="Zoom in" icon={Plus} disabled={zoom >= 2} onClick={() => bump(0.2)} />
          <IconButton title="Fit graph" icon={Expand} onClick={reset} />
        </div>
      </div>
      <div className="pj-map-foot">
        <span>
          <Waypoints size={15} />
          {count(items.length, "neighbor")}
        </span>
        {items.length <= 8 && <span>Select a node to explore its links</span>}
        <Pages
          name="neighbors"
          total={items.length}
          offset={start}
          size={8}
          move={(n) => {
            setOffset(n)
            reset()
          }}
        />
      </div>
    </div>
  )
}

function Details({
  focus,
  items,
  select,
}: {
  focus: Entity
  items: Neighbor[]
  select: (id: string) => void
}) {
  const { data, ask, go, edit } = useProject()
  const run = data.runs.find((r) => r.node === focus.id)
  const [limit, set] = useState(10)
  const [expanded, expand] = useState(false)
  return (
    <aside className="pj-inspect" aria-label="Node details">
      <div className="pj-node-kind">
        <KindIcon entity={focus} />
        {types[focus.kind].title}
      </div>
      <h2>{focus.label}</h2>
      {focus.detail !== focus.label && <p>{focus.detail}</p>}
      {!!focus.sources?.length && (
        <small>
          Reported by{" "}
          {focus.sources.map((s) => s.replace("rule:", "rule · ").replaceAll("_", " ")).join(", ")}
        </small>
      )}
      {focus.kind === "fault" && (
        <p>
          Worker disclosure{" "}
          {focus.reported === undefined ? "unknown" : focus.reported ? "reported" : "marked as missing"}.
        </p>
      )}
      <div className="pj-node-actions">
        <button className="btn" onClick={() => ask(focus.id)}>
          <MessageCircleQuestion size={15} />
          Explain this
        </button>
        {data.project.origin !== "example" && data.project.id !== "unassigned" && (
          <IconButton title="Pin in new section" icon={Pin} onClick={() => edit(undefined, focus.id)} />
        )}
        {run && (
          <button className="text-button" onClick={() => go({ tab: "Trajectories", run: run.id })}>
            View trajectory
          </button>
        )}
      </div>
      {focus.refs.length > 0 && (
        <div className="pj-records">
          <div>
            <button aria-expanded={expanded} onClick={() => expand(!expanded)}>
              {expanded ? "Hide" : "Show"} recorded evidence
              <ChevronRight size={13} />
            </button>
          </div>
          {expanded ? (
            <EventList refs={focus.refs} waterfall />
          ) : (
            <Sources refs={focus.refs} limit={3} />
          )}
        </div>
      )}
      <h3>
        Connections <small>{items.length}</small>
      </h3>
      <div className="pj-neighbors">
        {items.slice(0, limit).map(({ node, relation, inward }) => (
          <button key={node.id} onClick={() => select(node.id)}>
            <KindIcon entity={node} />
            <span>
              {inward ? (
                <>
                  <strong>{node.label}</strong>
                  <small>{relation}</small>
                </>
              ) : (
                <>
                  <small>{relation}</small>
                  <strong>{node.label}</strong>
                </>
              )}
            </span>
            <ChevronRight size={14} />
          </button>
        ))}
      </div>
      {items.length > limit && (
        <button className="text-button" onClick={() => set((n) => n + 10)}>
          More connections
        </button>
      )}
    </aside>
  )
}

export function KnowledgeGraph({ selected }: { selected?: string }) {
  const {
    data: { graph, runs },
    nodes,
    go,
  } = useProject()
  const [history, setHistory] = useState<string[]>([])
  const [search, query] = useState("")
  const [filter, choose] = useState("")
  const [open, show] = useState(false)
  const [limit, more] = useState(25)
  const parent = useRef<HTMLDivElement>(null)
  const focus = nodes.get(selected ?? "") ?? nodes.get(runs[0]?.node ?? graph.root)!
  const items = useMemo(() => connections(graph, nodes, focus.id), [nodes, graph, focus.id])
  const options = graph.nodes.filter(
    (n) =>
      (!filter || n.kind === filter) &&
      [n.label, n.detail, types[n.kind].title]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  )
  const kinds = [...new Set(graph.nodes.map((n) => n.kind))]
  useEffect(() => {
    function outside(event: PointerEvent) {
      if (!parent.current?.contains(event.target as Node)) show(false)
    }
    document.addEventListener("pointerdown", outside)
    return () => document.removeEventListener("pointerdown", outside)
  }, [])
  function select(id: string, back = false) {
    if (id !== focus.id)
      setHistory((prev) => (back ? prev.slice(0, -1) : [...prev.slice(-49), focus.id]))
    query("")
    choose("")
    show(false)
    go({ tab: "Knowledge graph", node: id })
  }
  return (
    <section className="pj-board" aria-label="Knowledge graph">
      <div className="pj-board-tools">
        <IconButton
          title="Previous node"
          icon={ArrowLeft}
          disabled={!history.length}
          onClick={() => select(history[history.length - 1], true)}
        />
        <IconButton title="Focus project" icon={Focus} onClick={() => select(graph.root)} />
        <div
          className="pj-picker"
          ref={parent}
          onKeyDown={(e) => {
            if (e.key === "Escape") show(false)
          }}
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) show(false)
          }}
        >
          <div className="field">
            <Search size={15} />
            <input
              value={search}
              aria-label="Find a node"
              placeholder={`Search ${graph.nodes.length} nodes${graph.nodes.length ? "…" : ""}`}
              onFocus={() => show(true)}
              onClick={() => show(true)}
              onChange={(e) => {
                query(e.target.value)
                show(true)
                more(25)
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && options.length) select(options[0].id)
              }}
            />
            {open && (
              <IconButton
                title="Close search"
                icon={X}
                onClick={() => {
                  show(false)
                  query("")
                  choose("")
                }}
              />
            )}
          </div>
          <select
            aria-label="Node type"
            value={filter}
            onChange={(e) => {
              choose(e.target.value)
              show(true)
              more(25)
            }}
          >
            <option value="">All types</option>
            {kinds.map((k) => (
              <option key={k} value={k}>
                {types[k].title}
              </option>
            ))}
          </select>
          {open && (
            <div className="pj-picker-list">
              {options.slice(0, limit).map((n) => (
                <button key={n.id} onClick={() => select(n.id)}>
                  <KindIcon entity={n} />
                  <span>
                    <span className="sr-only">Focus </span>
                    {n.label}
                  </span>
                  <small>{types[n.kind].title}</small>
                </button>
              ))}
              {!options.length && <p>No matching nodes</p>}
              {limit < options.length && (
                <button onClick={() => more(limit + 25)}>Show more results</button>
              )}
            </div>
          )}
        </div>
        <span className="pj-network-count">
          <Network size={15} />
          {count(graph.edges.length, "connection")}
        </span>
      </div>
      <div className="pj-graph-area" key={focus.id}>
        <Canvas focus={focus} items={items} select={select} />
        <Details focus={focus} items={items} select={select} />
      </div>
    </section>
  )
}
