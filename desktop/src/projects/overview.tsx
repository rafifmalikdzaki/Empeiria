import { useState, type ReactNode } from "react"
import {
  Activity,
  FilePenLine,
  ArrowRight,
  ArrowUpRight,
  BookOpenText,
  ChartNoAxesGantt,
  ChevronRight,
  CircleCheck,
  FileStack,
  Network,
  Route,
  SearchCheck,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react"
import { date } from "../api"
import { EventButton, KindIcon, Sources, useProject } from "./context"
import { GraphPreview } from "./graph"
import { count, dayOf, sessionLabel, type Entity, type Run } from "./types"

export function CardHeading({
  title,
  icon: Icon,
  children,
}: {
  title: string
  icon?: LucideIcon
  children?: ReactNode
}) {
  return (
    <div className="pj-card-heading">
      <h2>
        {Icon && <Icon size={17} />}
        {title}
      </h2>
      {children}
    </div>
  )
}

export function Narrative() {
  const { data } = useProject()
  const [all, toggle] = useState(false)
  const entries = data.summary
  // Keep outcomes and gaps in the short account even when the worker's text is long.
  const priority = [
    "gaps",
    "outcome",
    "diagnostic",
    "request",
    "answer",
    "files",
    "checks",
    "disclosure",
  ]
  const featured = [...entries]
    .sort((a, b) => priority.indexOf(a.kind) - priority.indexOf(b.kind))
    .slice(0, 4)
  const visible = all ? entries : entries.filter((entry) => featured.includes(entry))
  const expandable = entries.length > 4 || entries.some((entry) => entry.refs.length > 1)
  return (
    <>
      <CardHeading title="Project summary" icon={BookOpenText}>
        <span className="pj-micro">From {count(data.stats.events, "event")}</span>
      </CardHeading>
      {!!entries.length ? (
        <div className="pj-prose">
          <p>
            {visible.map((p, i) => (
              <span key={i}>
                {p.text}{" "}
                <EventButton className="pj-cite" id={p.refs[0]}>
                  {entries.indexOf(p) + 1}
                </EventButton>{" "}
              </span>
            ))}
          </p>
          {expandable && (
            <button className="text-button" onClick={() => toggle(!all)}>
              {all ? "Show less" : entries.length > 4 ? "Read full summary" : "View sources"}
            </button>
          )}
          {all && (
            <div className="pj-footnotes" aria-label="Summary sources">
              {entries.map((p, i) => (
                <div key={i}>
                  <span>
                    {i + 1} · {p.kind}
                  </span>
                  <Sources refs={p.refs} />
                </div>
              ))}
            </div>
          )}
        </div>
      ) : (
        <p className="muted">Record a session to see a written summary.</p>
      )}
    </>
  )
}

export function ExitChart() {
  const {
    data: { stats: s },
    go,
  } = useProject()
  const outcomes = [
    { title: "Exit 0", value: s.passed, color: "#287864" },
    { title: "Non-zero exit", value: s.failed, color: "#c86548" },
    { title: "Unknown", value: s.unknown, color: "#b6c1bf" },
  ]
  let start = 0
  return (
    <>
      <CardHeading title="Process outcomes">
        <button className="pj-link" onClick={() => go({ tab: "Trajectories" })}>
          Sessions <ArrowUpRight size={14} />
        </button>
      </CardHeading>
      <div className="pj-exits">
        <div className="pj-donut">
          <svg
            viewBox="0 0 100 100"
            role="img"
            aria-label={outcomes.map((o) => o.title + " " + o.value).join(", ")}
          >
            <circle cx="50" cy="50" r="43" fill="none" stroke="#edf1ef" style={{ strokeWidth: 9 }} />
            {outcomes
              .filter((o) => o.value)
              .map((o) => {
                const len = (o.value * 100) / s.sessions
                const offset = start
                start += len
                return (
                  <circle
                    key={o.title}
                    cx="50"
                    cy="50"
                    r="43"
                    pathLength={100}
                    fill="none"
                    transform="rotate(-90 50 50)"
                    stroke={o.color}
                    style={{ strokeWidth: 9 }}
                    strokeDasharray={`${len === 100 ? len : Math.max(0.5, len - 0.8)} 100`}
                    strokeDashoffset={-offset}
                  />
                )
              })}
          </svg>
          <div>
            <strong>{s.sessions.toLocaleString()}</strong>
            <span>{s.sessions === 1 ? "Session" : "Sessions"}</span>
          </div>
        </div>
        <div className="pj-exit-key">
          {outcomes.map((o) => (
            <div key={o.title}>
              <i style={{ background: o.color }} />
              <span>{o.title}</span>
              <b>{o.value}</b>
            </div>
          ))}
        </div>
      </div>
      {s.incomplete > 0 && <small>Recording gaps affect {count(s.incomplete, "session")}.</small>}
    </>
  )
}

export function NodeList({
  items,
  limit = 8,
  compact = false,
}: {
  items: Entity[]
  limit?: number
  compact?: boolean
}) {
  const { go } = useProject()
  const [take, more] = useState(limit)
  if (!items.length) return <p className="pj-blank">No matching evidence yet.</p>
  return (
    <div className="pj-items">
      {items.slice(0, compact ? limit : take).map((n) => (
        <button
          key={n.id}
          className="pj-item"
          onClick={() => go({ tab: "Knowledge graph", node: n.id })}
        >
          <KindIcon entity={n} />
          <span>
            <strong>{n.label}</strong>
            {n.kind === "fault" && <small>{n.sources?.join(", ")}</small>}
          </span>
          <small>{count(n.refs.length, "event")}</small>
          <ChevronRight size={14} />
        </button>
      ))}
      {!compact && items.length > take && (
        <button className="text-button" onClick={() => more((t) => t + limit)}>
          Show more
        </button>
      )}
    </div>
  )
}

export function RunStatus({ run }: { run: Run }) {
  return (
    <span className={`pj-status is-${run.outcome}`}>
      {run.exit_code === null ? "Exit unknown" : "Exit " + run.exit_code}
    </span>
  )
}

export function Recent() {
  const { data, go } = useProject()
  return (
    <section className="pj-card pj-recents">
      <CardHeading title="Recent trajectories" icon={Route}>
        <button className="pj-link" onClick={() => go({ tab: "Trajectories" })}>
          All sessions <ArrowRight size={14} />
        </button>
      </CardHeading>
      {data.runs.slice(0, 4).map((run) => (
        <button
          className="pj-run-row"
          key={run.id}
          onClick={() => go({ tab: "Trajectories", run: run.id, waterfall: true })}
        >
          <span className="pj-run-title">
            <strong>{run.label}</strong>
            <small>
              {sessionLabel(run)} · {date(run.started)}
            </small>
          </span>
          <small>{count(run.events, "event")}</small>
          <span className="pj-sequence" aria-hidden="true">
            {data.evidence
              .filter((e) => e.run === run.id)
              .slice(0, 36)
              .map((e) => (
                <i className={"lvl-" + e.level} key={e.id} />
              ))}
          </span>
          <RunStatus run={run} />
          <ChevronRight size={15} />
        </button>
      ))}
    </section>
  )
}

function Diagnostics() {
  const { data, go, nodes } = useProject()
  const topics = data.study.topics
  const max = Math.max(1, ...topics.slice(0, 4).map((t) => t.occurrences))
  return (
    <section className="pj-card pj-diagnostics">
      <CardHeading icon={TriangleAlert} title="Diagnostics">
        <button className="pj-link" onClick={() => go({ tab: "Study" })}>
          Open study <ArrowUpRight size={14} />
        </button>
      </CardHeading>
      {topics.length ? (
        <div className="pj-bars">
          {topics.slice(0, 4).map((topic) => {
            const n = nodes.get(topic.node)!
            return (
              <button
                key={n.id}
                className={`pj-bar lvl-${n.level}`}
                onClick={() => go({ tab: "Knowledge graph", node: n.id })}
              >
                <span>
                  <span className="pj-point" />
                  <span title={n.label}>{n.label}</span>
                </span>
                <div>
                  <span style={{ width: Math.max(2, (100 * topic.occurrences) / max) + "%" }} />
                </div>
                <strong>{topic.occurrences}</strong>
                <ChevronRight size={14} />
              </button>
            )
          })}
        </div>
      ) : (
        <p className="pj-blank">No warnings or errors are visible in these traces.</p>
      )}
      {topics.length > 0 && (
        <p className="pj-caption">
          {data.stats.repeated
            ? count(data.stats.repeated, "diagnostic group") + " across multiple sessions."
            : "No diagnostic has repeated across different sessions."}
        </p>
      )}
    </section>
  )
}

const dayLength = 86400000
function ActivityChart() {
  const { data, go } = useProject()
  const [hover, focus] = useState<string>()
  const days = new Map<string, number>()
  for (const run of data.runs) {
    const day = dayOf(run)
    if (day) days.set(day, (days.get(day) ?? 0) + 1)
  }
  const latest = Array.from(days.keys()).sort().at(-1)
  const end = latest ? Date.parse(latest) : 0
  const shown = hover ?? latest
  const lastSunday = end + ((7 - new Date(end).getUTCDay()) % 7) * dayLength
  const start = lastSunday - (16 * 7 - 1) * dayLength
  const cells = Array.from({ length: 112 }, (_, i) => {
    const time = start + i * dayLength
    const day = new Date(time).toISOString().slice(0, 10)
    const n = days.get(day) ?? 0
    return { time, day, n, caption: date(time / 1000) + " · " + count(n, "session") }
  })
  const total = cells.reduce((n, c) => n + c.n, 0)
  const max = Math.max(1, ...cells.map((c) => c.n))
  const months = cells.filter((c, i) => c.time <= end && (i === 0 || c.day.endsWith("-01")))
  const week = (time: number) => Math.floor((time - start) / (7 * dayLength))
  if (months.length > 1 && week(months[1].time) < 3) months.shift()
  return (
    <section className="pj-card activity-card">
      <CardHeading title="Activity" icon={Activity}>
        <button className="pj-link" onClick={() => go({ tab: "Usage" })}>
          Usage
          <ArrowUpRight size={14} />
        </button>
      </CardHeading>
      {!latest ? (
        <p className="pj-blank">No recorded dates for these sessions.</p>
      ) : (
        <>
          <div className="activity-months" aria-hidden="true">
            {months.map(({ time, day }) => (
              <span key={day} style={{ gridColumn: Math.min(week(time) + 1, 15) }}>
                {new Date(time).toLocaleString("en-GB", { month: "short", timeZone: "UTC" })}
              </span>
            ))}
          </div>
          <div className="activity-main">
            <div className="activity-labels" aria-hidden="true">
              <span>Mon</span>
              <span>Wed</span>
              <span>Fri</span>
              <span>Sun</span>
            </div>
            <div
              className="activity-weeks"
              role="group"
              aria-label="Recorded sessions by day in UTC"
              onMouseLeave={() => focus(undefined)}
              onBlur={() => focus(undefined)}
            >
              {cells.map(({ time, day, n, caption }) =>
                n ? (
                  <button
                    key={day}
                    data-tone={Math.max(1, Math.ceil((n / max) * 4))}
                    aria-label={"View activity " + caption}
                    title={caption}
                    onMouseEnter={() => focus(day)}
                    onFocus={() => focus(day)}
                    onClick={() => go({ tab: "Trajectories", day, waterfall: true })}
                  />
                ) : (
                  <span
                    key={day}
                    aria-hidden="true"
                    data-future={time > end || undefined}
                    onMouseEnter={() => focus(time <= end ? day : undefined)}
                  />
                ),
              )}
            </div>
          </div>
          <div className="activity-note">
            <span>{cells.find((c) => c.day === shown)?.caption}</span>
            <span>{count(total, "session")} · 16 weeks UTC</span>
          </div>
        </>
      )}
    </section>
  )
}

function RecentChanges() {
  const { data, nodes, go, events, runs } = useProject()
  const changes = data.runs
    .flatMap((r) => r.changes ?? [])
    .sort((a, b) => (b.time ?? -Infinity) - (a.time ?? -Infinity))
  const files = Array.from(new Set(changes.map((c) => c.node))).slice(0, 4)
  const edit = files.length === 1 ? events.get(changes[0].ref) : undefined
  const run = edit && runs.get(edit.run)
  return (
    <section className="pj-card change-card">
      <CardHeading icon={FilePenLine} title="Recent changes">
        {files.length > 0 && (
          <button className="pj-link" onClick={() => go({ tab: "Sections", section: "file" })}>
            All files <ArrowRight size={14} />
          </button>
        )}
      </CardHeading>
      {!files.length && <p className="pj-blank">No file edits recorded.</p>}
      {files.map((id) => {
        const file = nodes.get(id)!
        const edit = changes.find((c) => c.node === id)!
        return (
          <div key={id} className="change-row">
            <button title={file.label} onClick={() => go({ tab: "Knowledge graph", node: id })}>
              <KindIcon entity={file} />
              <span>
                <span className="sr-only">Explore changes to </span>
                {file.label}
              </span>
              <small>{date(edit.time)}</small>
            </button>
            <EventButton id={edit.ref} />
          </div>
        )
      })}
      {edit && run && (
        <div className="change-context">
          <div>
            <span>Session with this edit</span>
            <RunStatus run={run} />
          </div>
          <p>
            {count(run.events, "event")} · {count(run.warnings, "warning")} ·{" "}
            {count(run.errors, "error")}
          </p>
          <button
            className="pj-link"
            onClick={() => go({ tab: "Trajectories", run: run.id, event: edit.number, waterfall: true })}
          >
            <ChartNoAxesGantt size={15} /> View edit in waterfall
          </button>
        </div>
      )}
    </section>
  )
}

export function Overview() {
  const { data, go } = useProject()
  const s = data.stats
  const metrics = [
    { title: "Warnings", value: s.warnings, icon: TriangleAlert, visit: () => go({ tab: "Study" }) },
    {
      title: "Findings",
      value: s.findings,
      icon: SearchCheck,
      visit: () => go({ tab: "Sections", section: "fault" }),
    },
    {
      title: "Checks",
      value: s.checks,
      icon: CircleCheck,
      visit: () => go({ tab: "Sections", section: "check" }),
    },
    {
      title: "Files",
      value: s.files,
      icon: FileStack,
      visit: () => go({ tab: "Sections", section: "file" }),
    },
  ]
  return (
    <div className="pj-overview">
      <section className="pj-card pj-summary">
        <Narrative />
        <div className="pj-metrics">
          {metrics.map(({ title, value, icon: Icon, visit }) => (
            <button key={title} onClick={visit}>
              <strong>{value.toLocaleString()}</strong>
              <span>
                <Icon size={14} />
                {title}
              </span>
            </button>
          ))}
        </div>
      </section>
      <section className="pj-card pj-preview">
        <CardHeading icon={Network} title="Knowledge graph">
          <button className="pj-link" onClick={() => go({ tab: "Knowledge graph" })}>
            Explore <ArrowUpRight size={14} />
          </button>
        </CardHeading>
        <GraphPreview />
        <div className="pj-graph-caption">
          <span>
            {count(data.graph.nodes.length, "node")} · {count(data.graph.edges.length, "connection")}
          </span>
          <span>Linked to evidence</span>
        </div>
      </section>
      <ActivityChart />
      <RecentChanges />
      <Diagnostics />
      <section className="pj-card pj-outcomes">
        <ExitChart />
      </section>
      <Recent />
      <section className="pj-card pj-collect">
        <CardHeading title="Project sections">
          <button className="pj-link" onClick={() => go({ tab: "Sections" })}>
            View all <ArrowRight size={14} />
          </button>
        </CardHeading>
        <div className="pj-collection-grid">
          {data.collections.slice(0, 6).map((c) => {
            const first = data.graph.nodes.find((n) => n.kind === c.filter)!
            return (
              <button key={c.filter} onClick={() => go({ tab: "Sections", section: c.filter })}>
                <KindIcon entity={first} />
                <span>{c.title}</span>
                <small>{c.items}</small>
              </button>
            )
          })}
          {data.sections.map((s) => (
            <button key={s.record_id} onClick={() => go({ tab: "Sections", section: s.record_id })}>
              <BookOpenText size={16} />
              {s.title}
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}
