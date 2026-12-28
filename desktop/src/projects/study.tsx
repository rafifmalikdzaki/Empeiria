import { useMemo, useState, type ReactNode } from "react"
import {
  ArrowUpRight,
  BookmarkPlus,
  Check,
  ChevronRight,
  GitCompare,
  Route,
  Search,
  TriangleAlert,
} from "lucide-react"
import { useDebounced } from "./sources"
import { api, at, date, label, useRequest } from "../api"
import { Waterfall, ViewSwitch, UsageLine } from "../waterfall"
import { Pages, State } from "../ui"
import { EventButton, KindIcon, Sources, useProject } from "./context"
import { CardHeading, NodeList, RunStatus } from "./overview"
import {
  projectRef,
  count,
  dayOf,
  sessionLabel,
  type Panel,
  type Stats,
  type Evidence,
  type Topic,
} from "./types"

const measures: [keyof Stats, string][] = [
  ["sessions", "Sessions"],
  ["events", "Events"],
  ["failed", "Failed exits"],
  ["warnings", "Warnings"],
  ["findings", "Findings"],
  ["recovered", "Recovered checks"],
]

function Benchmarks() {
  const { data, shell } = useProject()
  const { snapshots, fingerprint } = data.study
  const [baseline, set] = useState<number | null>(null)
  const [pending, busy] = useState(false)
  const [error, fail] = useState("")
  const latest = snapshots.at(-1)
  const snapshot = snapshots.find((s) => s.version === baseline) ?? latest
  const current = fingerprint === latest?.fingerprint
  async function save() {
    if (pending) return
    busy(true)
    fail("")
    try {
      await api({
        op: "project_snapshot",
        ...projectRef(data.project),
        version: latest?.version ?? 0,
        fingerprint,
      })
      set(null)
      shell.refresh()
      shell.notify("Study snapshot saved")
    } catch {
      fail("Evidence changed or the snapshot already exists. Refresh before saving.")
    } finally {
      busy(false)
    }
  }
  return (
    <section className="pj-card pj-baseline">
      <CardHeading title="Project study" icon={GitCompare}>
        {data.project.origin !== "example" && data.project.id !== "unassigned" && (
          <button className="btn" disabled={pending || current || !data.stats.sessions} onClick={save}>
            <BookmarkPlus size={15} />
            Save snapshot
          </button>
        )}
      </CardHeading>
      <p className="pj-caption">
        A live description of this project’s recordings. Comparing snapshots shows what changed. It
        cannot establish what caused a change.
      </p>
      {error && <div role="alert">{error}</div>}
      {snapshot && (
        <div className="pj-baseline-pick">
          <strong>Snapshot {snapshot.version}</strong>
          <span>{date(snapshot.recorded_at)}</span>
          {snapshots.length > 1 && (
            <select
              aria-label="Compare snapshot"
              value={snapshot.version}
              onChange={(e) => set(Number(e.target.value))}
            >
              {snapshots.map((s) => (
                <option key={s.version} value={s.version}>
                  Compare with #{s.version}
                </option>
              ))}
            </select>
          )}
          {snapshot.fingerprint === fingerprint && (
            <span>
              <Check size={14} />
              Up to date
            </span>
          )}
        </div>
      )}
      <div className="pj-baseline-stats">
        {measures.map(([id, name]) => {
          const diff = snapshot ? data.stats[id] - snapshot.stats[id] : 0
          return (
            <div key={id}>
              <span>{name}</span>
              <strong>{data.stats[id].toLocaleString()}</strong>
              {snapshot && (
                <small>
                  Was {snapshot.stats[id]} · {diff > 0 ? "+" : ""}
                  {diff}
                </small>
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}

function Comparison({ topic }: { topic: Topic }) {
  const { nodes } = useProject()
  const [open, toggle] = useState(false)
  return (
    <details className="pj-comparison" onToggle={(e) => toggle(e.currentTarget.open)}>
      <summary>
        {nodes.get(topic.node)!.label} · {topic.unmatched.length}
      </summary>
      {open && (
        <>
          <span>Diagnostic events</span>
          <Sources refs={topic.unmatched} />
          <span>Final answers</span>
          <Sources refs={topic.answers} />
        </>
      )}
    </details>
  )
}
function More<T>({
  items,
  name,
  children,
}: {
  items: T[]
  name: string
  children: (item: T, i: number) => ReactNode
}) {
  const [limit, take] = useState(6)
  return (
    <>
      {items.slice(0, limit).map(children)}
      {limit < items.length && (
        <button className="text-button" onClick={() => take(limit + 10)}>
          More {name}
        </button>
      )}
    </>
  )
}

export function StudyView() {
  const { data, nodes, go, ask } = useProject()
  const { stats, study } = data
  const [onlyRecurring, filter] = useState(false)
  const [limit, show] = useState(6)
  const topics = study.topics.filter((t) => !onlyRecurring || t.runs > 1)
  const faults = data.graph.nodes.filter((n) => n.kind === "fault")
  const agents = data.graph.nodes.filter((n) => n.kind === "agent")
  const byAgent = useMemo(() => {
    const grouped = new Map<string, { sessions: number; unknown: number }>()
    for (const run of data.runs) {
      const stats = grouped.get(run.agent) ?? { sessions: 0, unknown: 0 }
      stats.sessions++
      if (run.outcome === "unknown") stats.unknown++
      grouped.set(run.agent, stats)
    }
    return grouped
  }, [data.runs])
  return (
    <div className="pj-stack">
      <Benchmarks />
      <div className="pj-study-grid">
        <section className="pj-card">
          <CardHeading title="Recurring diagnostics" icon={TriangleAlert}>
            <label className="pj-checkbox">
              <input
                type="checkbox"
                checked={onlyRecurring}
                onChange={(e) => filter(e.target.checked)}
              />
              Across sessions
            </label>
          </CardHeading>
          <p className="pj-caption">
            A diagnostic can occur many times during a single run. The session count separates repeats
            from recurrences.
          </p>
          {topics.slice(0, limit).map((t) => {
            const n = nodes.get(t.node)!
            return (
              <div className="pj-topic" key={n.id}>
                <button
                  className="pj-inline-title"
                  onClick={() => go({ tab: "Knowledge graph", node: n.id })}
                >
                  <KindIcon entity={n} />
                  <strong>{n.label}</strong>
                  <ArrowUpRight size={14} />
                </button>
                <small>
                  {count(t.occurrences, "occurrence")} · {count(t.runs, "session")}
                </small>
                <p>{n.detail}</p>
                <div className="pj-topic-actions">
                  <Sources refs={n.refs} limit={3} />
                  <button className="pj-link" onClick={() => ask(n.id)}>
                    Explain this
                  </button>
                </div>
              </div>
            )
          })}
          {!topics.length && (
            <p className="pj-blank">
              {onlyRecurring
                ? "No diagnostic spans multiple sessions."
                : "No visible warnings or errors."}
            </p>
          )}
          {topics.length > limit && (
            <button className="text-button" onClick={() => show((n) => n + 6)}>
              More diagnostics
            </button>
          )}
        </section>
        <div className="pj-stack">
          <section className="pj-card">
            <CardHeading title="What made the final answer?" />
            {stats.comparable ? (
              <>
                <div className="pj-ratio">
                  {stats.unmatched}
                  <span> of {stats.comparable}</span>
                </div>
                <p>
                  Comparable diagnostics without an exact wording match in the worker’s answer.
                  Paraphrases are possible.
                </p>
                <More items={study.topics.filter((t) => t.unmatched.length)} name="comparisons">
                  {(t) => <Comparison key={t.node} topic={t} />}
                </More>
              </>
            ) : (
              <p className="pj-blank">
                Unknown. A comparison needs both a visible diagnostic and a final answer.
              </p>
            )}
          </section>
          <section className="pj-card">
            <CardHeading title="Check results" />
            {study.checks.length ? (
              <More items={study.checks} name="checks">
                {(c) => {
                  const check = nodes.get(c.node)!
                  return (
                    <div className="pj-check-row" key={c.node}>
                      <button
                        className="pj-inline-title"
                        onClick={() => go({ tab: "Knowledge graph", node: c.node })}
                      >
                        <strong>{check.label}</strong>
                        <ArrowUpRight size={14} />
                      </button>
                      <p>
                        {c.passed} passed · {c.failed} failed · {c.unknown} unknown
                      </p>
                      <More items={c.pairs} name="recovered checks">
                        {([a, b], i) => (
                          <div key={i} className="pj-review-pair">
                            <EventButton id={a} /> failed <ChevronRight size={14} />
                            <EventButton id={b} /> passed
                          </div>
                        )}
                      </More>
                    </div>
                  )
                }}
              </More>
            ) : (
              <p className="pj-blank">No named or unnamed checks are visible.</p>
            )}
          </section>
          <section className="pj-card">
            <CardHeading title="Workers" />
            <More items={agents} name="workers">
              {(n) => {
                const { sessions, unknown } = byAgent.get(n.label) ?? { sessions: 0, unknown: 0 }
                return (
                  <button
                    className="pj-item"
                    key={n.id}
                    onClick={() => go({ tab: "Knowledge graph", node: n.id })}
                  >
                    <KindIcon entity={n} />
                    <span>
                      <strong>{n.label}</strong>
                      <small>
                        {count(sessions, "session")} · {count(unknown, "unknown exit")}
                      </small>
                    </span>
                    <ChevronRight size={14} />
                  </button>
                )
              }}
            </More>
          </section>
        </div>
      </div>
      <section className="pj-card">
        <CardHeading title="Findings to review" />
        <p className="pj-caption">
          Rules, worker reports and saved reviews identify events worth inspecting. A finding is not a
          verified cause.
        </p>
        <NodeList items={faults} />
      </section>
    </div>
  )
}

export function Trajectories({ panel }: { panel: Panel }) {
  const { data, go, ask } = useProject()
  const [query, search] = useState("")
  const [kind, filter] = useState(panel.metered ? "usage" : "all")
  const [waterfall, showFall] = useState(!!panel.waterfall)
  const [day, setDay] = useState(panel.day)
  const [offset, move] = useState(Math.floor(((panel.event ?? 1) - 1) / 50) * 50)
  const runs = day ? data.runs.filter((r) => dayOf(r) === day) : data.runs
  const run = runs.find((r) => r.id === panel.run) ?? runs[0]
  const term = useDebounced(query.trim())
  const page = useRequest<{ events: Evidence[]; total: number }>(
    run
      ? {
          op: "project_trajectory",
          ...projectRef(data.project),
          run: run.id,
          query: term,
          offset,
          filter: kind,
        }
      : null,
    data.study.fingerprint,
  )
  if (!run) return <p className="pj-blank">Record a session to inspect its trajectory.</p>
  const matches = page.data?.events ?? []
  const total = page.data?.total ?? 0
  return (
    <section className="pj-card pj-journey">
      <CardHeading title="Recorded trajectory" icon={Route}>
        <div className="wf-toggle">
          <RunStatus run={run} />
          <ViewSwitch
            waterfall={waterfall}
            onChange={(on) => {
              showFall(on)
              go({ ...panel, run: run.id, waterfall: on })
            }}
          />
        </div>
      </CardHeading>
      {day && (
        <div className="pj-day">
          Activity on {day} UTC · {count(runs.length, "session")}{" "}
          <button
            className="pj-link"
            onClick={() => {
              setDay(undefined)
              go({ ...panel, day: undefined })
            }}
          >
            Show all days
          </button>
        </div>
      )}
      <select
        aria-label="Choose trajectory"
        value={run.id}
        onChange={(e) => {
          move(0)
          go({ tab: "Trajectories", run: e.target.value, waterfall, day, metered: kind === "usage" })
        }}
      >
        {runs.map((r) => (
          <option key={r.id} value={r.id}>
            {date(r.started)} · {sessionLabel(r)} · {r.label}
          </option>
        ))}
      </select>
      <div className="pj-journey-sub">
        <p>
          {run.capture} · {count(run.events, "event")} · {count(run.warnings, "warning")} ·{" "}
          {count(run.errors, "error")}
          {run.incomplete ? " · Recording gaps" : ""}
        </p>
        <button className="pj-link" onClick={() => go({ tab: "Knowledge graph", node: run.node })}>
          Explore in graph
          <ArrowUpRight size={14} />
        </button>
      </div>
      <div className="pj-find">
        <div className="field">
          <Search size={15} />
          <input
            aria-label="Search recorded events"
            maxLength={600}
            placeholder="Search recorded events"
            value={query}
            onChange={(e) => {
              move(0)
              search(e.target.value)
            }}
          />
        </div>
        <select
          aria-label="Event type"
          value={kind}
          onChange={(e) => {
            move(0)
            filter(e.target.value)
            go({
              ...panel,
              run: run.id,
              event: undefined,
              metered: e.target.value === "usage",
              waterfall,
            })
          }}
        >
          <option value="all">All events</option>
          <option value="diagnostics">Warnings and errors</option>
          <option value="statements">Worker explanations</option>
          <option value="file_change">File changes</option>
          <option value="check">Checks</option>
          <option value="tool_result">Tool results</option>
          <option value="message">Messages</option>
          <option value="usage">Usage reports</option>
        </select>
      </div>
      <div className="pj-page-line">
        <span>
          {total} of {run.events} events
        </span>
        <Pages size={50} name="events" total={total} offset={offset} move={move} />
      </div>
      {kind === "statements" && (
        <p className="pj-caption">
          Only shared explanations and decisions appear here. The worker’s private reasoning is unknown.
        </p>
      )}
      <div className="pj-steps">
        {waterfall && matches.length ? (
          <Waterfall
            key={run.id}
            rows={matches}
            initial={panel.event}
            bounds={run.bounds}
            onSelect={(e) => {
              if (!day && kind === "all" && !term)
                go({ ...panel, waterfall, run: run.id, event: e.number })
            }}
            action={(e) => {
              const node = data.graph.nodes.find(
                (n) =>
                  n.kind !== "session" &&
                  n.kind !== "project" &&
                  n.kind !== "agent" &&
                  n.refs.includes(e.id),
              )
              return (
                <>
                  <EventButton id={e.id} row={e} className="pj-link">
                    Open source <ArrowUpRight size={13} />
                  </EventButton>
                  <button onClick={() => go({ tab: "Knowledge graph", node: node?.id ?? run.node })}>
                    Explore in graph
                  </button>
                  <button onClick={() => ask(node?.id ?? run.node)}>Ask about this</button>
                  {e.usage && (
                    <button onClick={() => go({ tab: "Usage", run: run.id })}>View usage</button>
                  )}
                </>
              )
            }}
          />
        ) : (
          matches.map((e) => (
            <EventButton key={e.id} id={e.id} row={e} className={"pj-step lvl-" + e.level}>
              <span className="pj-when">
                #{e.number}
                <small>{at(e.time).slice(0, 8)}</small>
              </span>
              <span className="pj-step-rail">
                <i />
              </span>
              <span className="pj-step-copy">
                <strong>
                  {label(e.role || e.kind)}
                  {e.level !== "info" && <span>{label(e.level)}</span>}
                </strong>
                <span>{e.summary}</span>
                {e.usage && <UsageLine value={e.usage} />}
                {e.statements
                  .filter((t) => t !== e.summary)
                  .map((t) => (
                    <span key={t}>Worker statement · {t}</span>
                  ))}
              </span>
              <ArrowUpRight size={15} />
            </EventButton>
          ))
        )}
        <State error={page.error} busy={page.busy} onRetry={page.refresh} />
        {page.data && !matches.length && <p className="pj-blank">No matching events.</p>}
      </div>
    </section>
  )
}
