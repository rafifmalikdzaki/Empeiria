import { useMemo, useState } from "react"
import {
  ArrowUpRight,
  BarChart3,
  BookOpenText,
  ChartNoAxesGantt,
  Coins,
  Database,
  Download,
  RefreshCcw,
  Upload,
} from "lucide-react"
import { date, pct, shorten, type Usage } from "../api"
import { Pages } from "../ui"
import { money, number } from "../waterfall"
import { useProject } from "./context"
import { CardHeading } from "./overview"
import { count, dayOf, type Run, type TeacherUsage } from "./types"
import "./usage.css"

type Key = "input_tokens" | "output_tokens" | "cache_read_tokens" | "cache_write_tokens" | "cost_usd"
const value = (v?: number, format = number) => (v == null ? "Unknown" : format(v))
const when = (run: Run) => run.started ?? run.bounds?.[0] ?? null
const rowLabel = (r: Run) => r.agent + " · " + shorten(r.run_id)
const ratio = (a: number, b: number) => (b ? (100 * a) / b + "%" : "0%")
const caption = (source?: string) =>
  source === "reported"
    ? "Reported"
    : source === "estimated"
      ? "Estimated"
      : source === "mixed"
        ? "Mixed sources"
        : "Basis unknown"
function metric(rows: Usage[], key: Key) {
  const visible = rows.filter((row) => row[key] != null)
  const total = visible.length ? visible.reduce((sum, row) => sum + row[key]!, 0) : undefined
  const partial =
    visible.length > 0 &&
    (visible.length < rows.length || visible.some((row) => row.partial?.includes(key)))
  return { total, partial, known: visible.length }
}
function totals(runs: Run[]) {
  const rows = runs.map((r) => r.usage ?? {})
  const input = metric(rows, "input_tokens")
  const output = metric(rows, "output_tokens")
  const cost = metric(rows, "cost_usd")
  const written = metric(rows, "cache_write_tokens")
  const sources = new Set(rows.filter((u) => u.cost_usd != null).map((u) => u.cost_source))
  const source = sources.size === 1 ? [...sources][0] : "mixed"
  // A cache ratio is meaningful only with like-for-like numerator and denominator.
  const comparable = rows.filter(
    (r) =>
      r.cache_read_tokens != null &&
      r.input_tokens != null &&
      !r.partial?.includes("input_tokens") &&
      !r.partial?.includes("cache_read_tokens"),
  )
  const reads = metric(comparable, "cache_read_tokens").total
  const base = metric(comparable, "input_tokens").total
  const reuse = base && reads != null ? pct(reads / base) : "Unknown"
  const available = rows.filter((r) => r.scope).length
  return {
    input,
    output,
    cost,
    written,
    source,
    reads,
    base,
    reuse,
    available,
    comparable: comparable.length,
  }
}

function UsageBars({ runs, select }: { runs: Run[]; select: (id: string) => void }) {
  const [usd, toggle] = useState(false)
  const [offset, move] = useState(0)
  const size = 8
  const rows = runs.map((r) => {
    const u = r.usage ?? {}
    const measured = u.input_tokens != null || u.output_tokens != null
    const tokens = measured ? (u.input_tokens ?? 0) + (u.output_tokens ?? 0) : undefined
    const partial = usd
      ? u.partial?.includes("cost_usd")
      : measured &&
        (u.input_tokens == null ||
          u.output_tokens == null ||
          u.partial?.some((k) => k === "input_tokens" || k === "output_tokens"))
    return { r, u, total: usd ? u.cost_usd : tokens, partial }
  })
  const max = rows.reduce((n, row) => Math.max(n, row.total ?? 0), 0)
  return (
    <section className="pj-card us-chart">
      <CardHeading icon={BarChart3} title="By session">
        <div className="wf-switch" role="group" aria-label="Chart measure">
          <button aria-pressed={!usd} aria-label="Tokens by session" onClick={() => toggle(false)}>
            Tokens
          </button>
          <button aria-pressed={usd} aria-label="Cost by session" onClick={() => toggle(true)}>
            Cost
          </button>
        </div>
      </CardHeading>
      <div className="us-keys">
        {usd ? (
          <span>
            <i />
            Recorded USD
          </span>
        ) : (
          <>
            <span>
              <i />
              Input
            </span>
            <span>
              <i />
              Output
            </span>
          </>
        )}
        <Pages size={size} name="usage results" offset={offset} total={rows.length} move={move} />
      </div>
      {rows.slice(offset, offset + size).map(({ r, u, total, partial }) => (
        <button key={r.id} className="us-bar" onClick={() => select(r.id)} title={r.label}>
          <span>
            <span className="sr-only">Inspect usage for </span>
            {rowLabel(r)}
          </span>
          <span className="us-track" aria-hidden="true">
            <i style={{ width: ratio((usd ? u.cost_usd : u.input_tokens) ?? 0, max) }} />
            {!usd && <i style={{ width: ratio(u.output_tokens ?? 0, max) }} />}
          </span>
          <span>
            {value(total, usd ? money : number)}
            {partial ? "*" : ""}
          </span>
        </button>
      ))}
      <p className="pj-caption">
        Select a bar for its recording. {rows.some((r) => r.partial) ? "* Partial amounts." : ""}
      </p>
    </section>
  )
}

function Cache({ stats: s, selected }: { stats: ReturnType<typeof totals>; selected: number }) {
  return (
    <section className="pj-card us-cache">
      <CardHeading title="Cache reuse" icon={RefreshCcw} />
      {s.base != null && s.reads != null ? (
        <>
          <p>
            <strong>{number(s.reads)}</strong> of {number(s.base)} input tokens reused
          </p>
          <div className="us-cache-bar" aria-hidden="true">
            <i style={{ width: ratio(s.reads, s.base) }} />
          </div>
          <div className="us-split">
            <span>{s.reuse === "Unknown" ? "No input" : s.reuse + " cached"}</span>
            <span>{number(s.base - s.reads)} other input</span>
          </div>
          <p className="pj-caption">
            {s.comparable} of {count(selected, "session")} with comparable counts. Cached tokens are
            included in input.
          </p>
        </>
      ) : (
        <p className="pj-blank">No comparable cache and input counts.</p>
      )}
      {s.written.total != null && (
        <p className="pj-caption">
          {number(s.written.total)} cache writes in tokens{s.written.partial ? " · partial" : ""}
        </p>
      )}
    </section>
  )
}

function UsageDetails({ runs }: { runs: Run[] }) {
  const { go } = useProject()
  const [offset, move] = useState(0)
  const size = 10
  return (
    <section className="pj-card us-details">
      <CardHeading title="Recording details" icon={Database}>
        <Pages size={size} name="recordings" offset={offset} total={runs.length} move={move} />
      </CardHeading>
      <div className="us-list">
        {runs.slice(offset, offset + size).map((r) => {
          const u = r.usage ?? {}
          return (
            <div key={r.id} className="us-detail">
              <div className="us-name">
                <strong>{r.label}</strong>
                <small>
                  {date(when(r))} · {rowLabel(r)}
                </small>
              </div>
              <div className="us-values">
                <span>
                  Input <b>{value(u.input_tokens)}</b>
                </span>
                <span>
                  Output <b>{value(u.output_tokens)}</b>
                </span>
                <span>
                  Cached <b>{value(u.cache_read_tokens)}</b>
                </span>
                <span>
                  USD <b>{value(u.cost_usd, money)}</b>
                </span>
              </div>
              <div className="us-links">
                {u.scope && (
                  <button
                    className="pj-link"
                    onClick={() =>
                      go({ tab: "Trajectories", run: r.id, waterfall: true, metered: true })
                    }
                  >
                    Show usage events
                    <ArrowUpRight size={13} />
                  </button>
                )}
                <button
                  className="pj-link"
                  onClick={() => go({ tab: "Trajectories", run: r.id, waterfall: true })}
                >
                  Full waterfall
                  <ChartNoAxesGantt size={14} />
                </button>
              </div>
              <small>
                {!u.scope
                  ? "No usage reported"
                  : u.scope === "total"
                    ? "Includes session totals"
                    : count(u.reports ?? 0, "usage report")}
                {u.cost_usd != null ? " · " + caption(u.cost_source) + " cost" : ""}
                {u.partial?.length
                  ? " · Partial " +
                    u.partial.map((k) => k.replace("_tokens", "").replaceAll("_", " ")).join(", ")
                  : ""}
                {r.incomplete ? " · Recording has gaps" : ""}
              </small>
            </div>
          )
        })}
      </div>
    </section>
  )
}

export function UsageDashboard({ teacher, selected }: { teacher: TeacherUsage; selected?: string }) {
  const { data, ask } = useProject()
  const [worker, agent] = useState("")
  const [period, range] = useState(0)
  const [session, choose] = useState(selected ?? "")
  const all = data.runs
  const dates = useMemo(
    () =>
      all
        .map(dayOf)
        .filter((d): d is string => !!d)
        .sort(),
    [all],
  )
  const last = dates.at(-1)
  const from =
    period && last ? new Date(Date.parse(last) - (period - 1) * 86400000).toISOString().slice(0, 10) : ""
  const workers = Array.from(new Set(all.map((r) => r.agent))).sort()
  const scope = all.filter((r) => (!worker || r.agent === worker) && (!from || (dayOf(r) ?? "") >= from))
  const runs = session ? scope.filter((r) => r.id === session) : scope
  const s = totals(runs)
  const key = JSON.stringify([period, worker, session])
  const coverage = (item: ReturnType<typeof metric>) =>
    item.known
      ? (item.partial ? "Partial · " : "") + item.known + " of " + count(runs.length, "session")
      : "No counter"
  return (
    <div className="us-page">
      <section aria-label="Worker usage" className="us-worker">
        <header className="us-top">
          <div>
            <h2>Worker usage</h2>
            <p>
              {s.available} of {count(runs.length, "session")} with usage data
              {from ? " · " + from + " – " + last + " UTC" : ""}
            </p>
          </div>
          <div className="us-filters">
            <select
              aria-label="Usage period"
              value={period}
              onChange={(e) => {
                range(Number(e.target.value))
                choose("")
              }}
            >
              <option value={0}>All dates</option>
              <option disabled={!last} value={7}>
                Latest 7 days
              </option>
              <option disabled={!last} value={30}>
                Latest 30 days
              </option>
            </select>
            <select
              aria-label="Worker"
              value={worker}
              onChange={(e) => {
                agent(e.target.value)
                choose("")
              }}
            >
              <option value="">All workers</option>
              {workers.map((w) => (
                <option key={w} value={w}>
                  {w}
                </option>
              ))}
            </select>
            <select aria-label="Usage session" value={session} onChange={(e) => choose(e.target.value)}>
              <option value="">All sessions</option>
              {scope.map((r) => (
                <option key={r.id} value={r.id}>
                  {rowLabel(r)} · {date(when(r))}
                </option>
              ))}
            </select>
            {(worker || period > 0 || session) && (
              <button
                className="pj-link"
                onClick={() => {
                  range(0)
                  agent("")
                  choose("")
                }}
              >
                Reset
              </button>
            )}
          </div>
        </header>
        <div className="pj-card us-kpis">
          <div>
            <span>
              <Download size={15} />
              Input tokens
            </span>
            <strong>{value(s.input.total)}</strong>
            <small>{coverage(s.input)}</small>
          </div>
          <div>
            <span>
              <Upload size={15} />
              Output tokens
            </span>
            <strong>{value(s.output.total)}</strong>
            <small>{coverage(s.output)}</small>
          </div>
          <div>
            <span>
              <Coins size={15} />
              Cost · USD
            </span>
            <strong>{value(s.cost.total, money)}</strong>
            <small>
              {s.cost.known
                ? caption(s.source) + (s.cost.partial ? " · partial" : "")
                : "No price reported"}
            </small>
          </div>
          <div>
            <span>
              <RefreshCcw size={15} />
              Cache reuse
            </span>
            <strong>{s.reuse}</strong>
            <small>{s.reads != null ? number(s.reads) + " cached tokens" : "No comparable data"}</small>
          </div>
        </div>
        {!runs.length ? (
          <p className="pj-blank">No sessions match these filters.</p>
        ) : s.available ? (
          <div className="us-charts">
            <UsageBars key={key} runs={runs} select={choose} />
            <Cache stats={s} selected={runs.length} />
          </div>
        ) : (
          <div className="pj-card us-empty">
            <h3>No usage reported</h3>
            <p>
              Open a recording with structured token or cost fields. Empeiria never prices a session from
              its text or duration.
            </p>
          </div>
        )}
        {runs.length > 0 && <UsageDetails key={key} runs={runs} />}
        <p className="pj-caption">
          Recorded figures only. Final counters take precedence over step sums. Missing values stay
          unknown. Date filters end on the latest recorded day in UTC.
        </p>
      </section>
      <section className="pj-card us-teacher" aria-label="Local teacher usage">
        <CardHeading title="Local teacher" icon={BookOpenText}>
          <button className="pj-link" onClick={() => ask()}>
            Open teacher
            <ArrowUpRight size={14} />
          </button>
        </CardHeading>
        <p>
          {count(teacher.questions, "question")} · {number(teacher.reused)} reused
          {teacher.reports
            ? " · " + number(teacher.input) + " input · " + number(teacher.output) + " output tokens"
            : " · No model tokens reported"}
        </p>
        <p className="pj-caption">
          Current chat only. Reused replies add no new tokens. These counts are separate from the worker
          above.
        </p>
      </section>
    </div>
  )
}
