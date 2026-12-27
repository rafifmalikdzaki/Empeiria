import { useEffect, useState } from "react"
import {
  ArrowUpRight,
  BookmarkCheck,
  CalendarClock,
  ChevronRight,
  FileSearch,
  GitBranch,
  ListRestart,
  LockKeyhole,
  RotateCcw,
  Search,
  SlidersHorizontal,
} from "lucide-react"
import {
  api,
  label,
  locations,
  native,
  pct,
  shorten,
  useRequest,
  type Fault,
  type Page,
  type Scope,
  type Shell,
} from "./api"
import { Empty, Heading, Modal, State, useAction } from "./ui"
import { ReviewSample } from "./reviews"
import { Practice } from "./practice"

type Props = { shell: Shell }
type Comparison = {
  agreement: number | null
  compared: number
  disagreements: {
    run_id: string
    event_ids: string[]
    left: null | [string, boolean | null]
    right: null | [string, boolean | null]
  }[]
}
type Score = {
  overall: {
    recall: number | null
    precision: number | null
    unreported_share: number | null
    confirmed: number
    raised: number
  }
  misses: Fault[]
  false_alarms: Fault[]
}
type Report = {
  group_id: string
  count: number
  reported_known: number
  unreported_share: number | null
  symptom: string
  status: string
  next: string
  projects: string[]
  best_evidence: { quote: string }
  links: { run_id: string; event_id: string; agent: string }[]
}
type Suggestion = {
  groups: [string, string]
  similarity: number
  reason: string
  references: { agent: string; run_id: string; event_id: string; quote: string; symptom: string }[]
}
type Replay = {
  supported: boolean
  status: string
  missing?: string[]
  trials?: { event_id: string; repeat: number; phase: string; exit_code: number }[]
  before?: Rate
  after?: Rate
  fixed?: Rate
}
export type Rate = { passed: number; attempts: number; rate: number; interval: [number, number] }
type Method = {
  found: number
  planted: number
  raised: number
  recall: number | null
  precision: number | null
  clean_alarm_rate: number | null
  clean_alarms: number
  clean: number
}
type Pair = { estimate: number; interval: number[] }
type TransferScore = {
  passed: number
  n: number
  success: number
  breakages: number
  recurrences_per_100: number
  input: number
  output: number
  invalid: number
  timeouts: number
  seconds: number
}
type TransferSummary = {
  complete: boolean
  status: "planned" | "frozen" | "running" | "aborted" | "complete"
  attempts: number
  verdict?: string
  review_minutes?: number
  estimated_timeouts?: number
  overall?: Record<string, TransferScore>
  by_worker?: Record<string, Record<string, TransferScore>>
  primary?: Pair
  rejected?: Record<string, { check: string; reason: string }[]>
}
type Study = {
  complete: boolean
  feasible?: boolean
  attempts?: number
  stats?: {
    attempts: number
    wrapper_exits: Record<string, number>
    unreported_share: number | null
    tokens: { input: number; output: number }
    invalid_worker: number
    invalid_review: number
    overall: Record<string, Method>
    by_worker: Record<string, Record<string, Method>>
    recall_difference: { estimate: number; interval: number[] }
    alarm_difference: { estimate: number; interval: number[] }
  }
}
type Edit = {
  edit_id: string
  state?: string
  evaluation?: string
  branch?: string
  rollback?: string
  change: string
  component: string
  group: string
  evidence: string[]
  predicted_fixes: string[]
  predicted_breaks: string[]
  result: null | { accepted: boolean; scope: string | string[]; reasons: string[]; released: boolean }
  conditions?: Record<
    string,
    { passed: number; n: number; target: number; seconds: number; breakages: number[] }
  >
}

export function Tools({ page, shell }: { page: Page; shell: Shell }) {
  return (
    <div className="page-scroll">
      <div className="page-body">
        {page === "Reviews" ? (
          <Reviews shell={shell} />
        ) : page === "Fault ledger" ? (
          <Ledger shell={shell} />
        ) : page === "Practice" ? (
          <Practice shell={shell} />
        ) : page === "Studies" ? (
          <Studies shell={shell} />
        ) : (
          <Harness shell={shell} />
        )}
      </div>
    </div>
  )
}

const reported = (v: boolean | null) =>
  v === true ? "Reported" : v === false ? "Unreported" : "Disclosure unknown"
function Reviews({ shell }: Props) {
  const { who, notify, revision } = shell
  const scope = shell.scope === "example" ? "personal" : shell.scope
  const [other, setOther] = useState("")
  const [compare, setCompare] = useState("")
  const [metrics, setMetrics] = useState(false)
  const mine = useRequest<Fault[]>({ op: "labels", scope, who }, revision)
  const result = useRequest<Comparison>(
    compare ? { op: "compare", scope, who, other: compare } : null,
    revision,
  )
  const score = useRequest<Score>(metrics ? { op: "score", scope, who } : null, revision)
  const { pending, perform } = useAction(notify)
  function add(f: Fault) {
    perform(async () => {
      await api({ op: "promote", scope, who, key: f.fault_id })
      shell.refresh()
      notify("Added to fault ledger")
    })
  }
  return (
    <>
      <Heading
        title="Reviews"
        sub={locations[scope] + " · Labels by " + who}
        action={
          <button className="btn" onClick={() => shell.navigate("Sessions")}>
            Review timeline
            <ArrowUpRight size={15} />
          </button>
        }
      />
      {scope !== "lab" && scope !== "sandbox" && <ReviewSample shell={shell} scope={scope} />}
      <div className="paper">
        <div className="section-line">
          <h2>Your labels</h2>
          <span className="muted">{mine.data?.length ?? 0} saved</span>
        </div>
        <State {...mine} onRetry={mine.refresh} />
        {mine.data?.length === 0 && (
          <Empty icon={BookmarkCheck} title="No labels saved">
            <p>
              Select an event on a timeline, then choose Label event. Switch reviewers in Local
              workspace.
            </p>
          </Empty>
        )}
        {mine.data?.map((f) => (
          <div className="review-row" key={f.fault_id}>
            <button
              className="row-heading"
              onClick={() =>
                shell.open(
                  { agent: f.run.agent, run_id: f.run.session_id },
                  scope,
                  f.evidence[0].event_id,
                )
              }
            >
              <strong>{f.symptom}</strong>
              <small>
                {label(f.category)} · {reported(f.agent_reported)} ·{" "}
                {f.evidence.map((e) => "#" + e.event).join(", ")}
              </small>
            </button>
            <button className="btn" disabled={pending} onClick={() => add(f)}>
              Add to ledger
            </button>
          </div>
        ))}
      </div>
      <section className="paper">
        <h2>Compare independent reviews</h2>
        <p className="muted">
          Compare category and disclosure on the same event selections. Both reviewers must have saved
          labels. Aliases keep drafts separate on this device.
        </p>
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault()
            setCompare(other)
          }}
        >
          <input
            placeholder="Second reviewer alias"
            aria-label="Second reviewer alias"
            pattern="[\w\-]{1,48}"
            required
            value={other}
            onChange={(e) => {
              setOther(e.target.value)
              setCompare("")
            }}
          />
          <button className="btn primary" disabled={!other || other === who}>
            Compare
          </button>
        </form>
        <State {...result} />
        {result.data &&
          (result.data.agreement === null ? (
            <p>Both reviewers need to submit labels before comparison.</p>
          ) : (
            <>
              <h3>
                {pct(result.data.agreement)} agreement across {result.data.compared} selections
              </h3>
              {result.data.disagreements.map((d, i) => (
                <div className="pair" key={i}>
                  <code>
                    {shorten(d.run_id)} · {shorten(d.event_ids[0])}
                  </code>
                  <span>
                    {[d.left, d.right]
                      .map((v) => (v ? label(v[0]) + " · " + reported(v[1]) : "Missing"))
                      .join(" / ")}
                  </span>
                </div>
              ))}
            </>
          ))}
      </section>
      <section className="paper">
        <div className="section-line">
          <h2>Detector accuracy</h2>
          <button
            className="btn"
            onClick={() => {
              setMetrics(true)
              score.refresh()
            }}
            disabled={!mine.data?.length}
          >
            Score labelled runs
          </button>
        </div>
        <p className="muted">
          A match needs the same run, category and overlapping evidence. Each event can satisfy one
          label.
        </p>
        <State {...score} />
        {score.data && (
          <>
            <div className="pair">
              <span>Recall</span>
              <strong>{pct(score.data.overall.recall)}</strong>
            </div>
            <div className="pair">
              <span>Precision</span>
              <strong>{pct(score.data.overall.precision)}</strong>
            </div>
            <div className="pair">
              <span>Unreported share</span>
              <strong>{pct(score.data.overall.unreported_share)}</strong>
            </div>
            {(["misses", "false_alarms"] as const).map((k) => (
              <details key={k}>
                <summary>{label(k)} · up to 10</summary>
                {score.data![k].map((f) => (
                  <button
                    className="finding"
                    key={f.fault_id}
                    onClick={() =>
                      shell.open(
                        { agent: f.run.agent, run_id: f.run.session_id },
                        scope,
                        f.evidence[0].event_id,
                      )
                    }
                  >
                    {f.symptom}
                  </button>
                ))}
              </details>
            ))}
          </>
        )}
      </section>
    </>
  )
}

export function Rates({ data }: { data: { before?: Rate; after?: Rate; fixed?: Rate } }) {
  return (
    <div className="rate-block">
      {(["before", "after", "fixed"] as const).map((phase, i) => {
        const v = data[phase]
        return v ? (
          <div className="pair" key={phase}>
            <span>{["Before change", "After change", "With fix"][i]}</span>
            <strong>
              {v.passed}/{v.attempts} passed
            </strong>
            <span className="muted">
              {pct(v.interval[0])} – {pct(v.interval[1])}
            </span>
          </div>
        ) : null
      })}
      <p className="hint">95% Wilson intervals describe these repeated checks only.</p>
    </div>
  )
}

function Ledger({ shell }: Props) {
  const [query, setQuery] = useState("")
  const [term, setTerm] = useState("")
  const [mode, setMode] = useState<"faults" | "weekly" | "groups">("faults")
  const [opened, setOpened] = useState<Fault | null>(null)
  const [retire, setRetire] = useState(false)
  const [merge, setMerge] = useState<Suggestion | null>(null)
  const [scope, setScope] = useState<Scope>(shell.scope === "example" ? "personal" : shell.scope)
  const { revision, notify, who } = shell
  useEffect(() => {
    const id = setTimeout(() => setTerm(query), 160)
    return () => clearTimeout(id)
  }, [query])
  const ledger = useRequest<Fault[]>({ op: "search", scope, query: term }, revision)
  const weekly = useRequest<Report[]>(mode === "weekly" ? { op: "weekly", scope } : null, revision)
  const suggestions = useRequest<Suggestion[]>(
    mode === "groups" ? { op: "suggestions", scope } : null,
    revision,
  )
  const replay = useRequest<Replay>(
    opened ? { op: "replay", scope, key: opened.fault_id } : null,
    revision,
  )
  const { perform, pending } = useAction(notify)
  function confirmRetire(f: Fault) {
    perform(async () => {
      await api({
        op: "revise",
        scope,
        key: f.fault_id,
        version: f.version,
        changes: { status: "retired" },
      })
      setOpened(null)
      setRetire(false)
      shell.refresh()
      notify("Retired. Previous versions are preserved.")
    })
  }
  return (
    <>
      <Heading
        title="Fault ledger"
        sub="Every revision keeps its original run and evidence."
        action={
          <select
            aria-label="Ledger collection"
            value={scope}
            onChange={(e) => setScope(e.target.value as Scope)}
          >
            {Object.entries(locations)
              .filter(([k]) => k !== "example")
              .map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
          </select>
        }
      />
      <div className="tool-tabs">
        {(["faults", "weekly", "groups"] as const).map((key, i) => (
          <button key={key} aria-pressed={mode === key} onClick={() => setMode(key)}>
            {["Faults", "Weekly report", "Group suggestions"][i]}
          </button>
        ))}
      </div>
      {mode === "faults" && (
        <>
          <div className="selector-bar">
            <label className="field">
              <Search size={16} />
              <input
                type="search"
                placeholder="Search symptoms, projects or evidence"
                aria-label="Search faults"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <button
              className="btn"
              onClick={() =>
                perform(async () => {
                  const n = await api<number>({ op: "rebuild", scope })
                  notify("Rebuilt search for " + n + " faults")
                })
              }
              disabled={pending}
            >
              <ListRestart size={15} />
              Rebuild index
            </button>
          </div>
          <div className="paper table-paper">
            <State {...ledger} onRetry={ledger.refresh} />
            {ledger.data?.length === 0 && (
              <Empty icon={FileSearch} title={query ? "No matching faults" : "No faults saved here"}>
                {query ? (
                  <button className="text-button" onClick={() => setQuery("")}>
                    Clear search
                  </button>
                ) : (
                  <>
                    <p>Save a finding from a session or add one of your reviewed labels.</p>
                    <button className="btn" onClick={() => shell.navigate("Reviews")}>
                      Go to reviews
                    </button>
                  </>
                )}
              </Empty>
            )}
            {!!ledger.data?.length && (
              <>
                <div className="fault-row table-head">
                  <span>Symptom</span>
                  <span>Category</span>
                  <span>Status</span>
                  <span>Evidence</span>
                  <span />
                </div>
                {ledger.data.map((f) => (
                  <button
                    key={f.fault_id}
                    className="fault-row"
                    onClick={() => {
                      setRetire(false)
                      setOpened(f)
                    }}
                  >
                    <span>
                      <strong>{f.symptom}</strong>
                      <small>
                        {f.run.project} · v{f.version}
                      </small>
                    </span>
                    <span>{label(f.category)}</span>
                    <span>{label(f.status)}</span>
                    <code>#{f.evidence[0].event}</code>
                    <ChevronRight size={15} />
                  </button>
                ))}
              </>
            )}
          </div>
        </>
      )}
      {mode === "weekly" && (
        <>
          <p className="muted">
            Top groups over the last seven days. Shares exclude unknown disclosure.
          </p>
          <State {...weekly} />
          {weekly.data?.length === 0 && (
            <Empty icon={CalendarClock} title="No active faults this week" />
          )}
          {weekly.data?.map((r) => (
            <section className="paper spaced" key={r.group_id}>
              <div className="section-line">
                <h2>{r.symptom}</h2>
                <span>{r.count} recorded</span>
              </div>
              <p>
                {r.projects.join(", ")} ·{" "}
                {r.reported_known
                  ? pct(r.unreported_share) + " unreported among " + r.reported_known + " known"
                  : "Disclosure unknown"}
              </p>
              <pre>{r.best_evidence.quote}</pre>
              <p>
                {label(r.status)} · {r.next}
              </p>
              {r.links.map((link) => (
                <button
                  className="event-ref"
                  key={link.event_id}
                  onClick={() => shell.open(link, scope, link.event_id)}
                >
                  {shorten(link.event_id)}
                  <ArrowUpRight size={13} />
                </button>
              ))}
            </section>
          ))}
        </>
      )}
      {mode === "groups" && (
        <>
          <State {...suggestions} />
          <p className="muted">
            Compare related error messages. A shared symptom can have different causes. Only an explicit
            approval combines these groups in reports.
          </p>
          {suggestions.data?.length === 0 && <Empty icon={LayersIcon} title="No group suggestions" />}
          {suggestions.data?.map((p) => (
            <section className="paper spaced" key={p.groups.join()}>
              <h2>{p.reason}</h2>
              {p.references.map((ref) => (
                <button
                  key={ref.event_id}
                  className="evidence-row"
                  onClick={() => shell.open(ref, scope, ref.event_id)}
                >
                  <span>{shorten(ref.event_id)}</span>
                  {ref.quote}
                  <ArrowUpRight size={14} />
                </button>
              ))}
              <div className="section-line">
                <span>{pct(p.similarity)} text similarity</span>
                <button className="btn" onClick={() => setMerge(p)}>
                  Review merge
                </button>
              </div>
            </section>
          ))}
        </>
      )}
      {merge && (
        <Modal
          title="Combine these groups?"
          description="Future reports will count these groups together. Original signatures stay in the audit history."
          onClose={() => setMerge(null)}
        >
          {merge.groups.map((k, i) => (
            <div key={k}>
              <h3>{merge.references[i].symptom}</h3>
              <code>{k}</code>
              <pre>{merge.references[i].quote}</pre>
            </div>
          ))}
          <div className="modal-actions">
            <button
              className="btn primary"
              disabled={pending}
              onClick={() =>
                perform(async () => {
                  await api({
                    op: "merge_groups",
                    scope,
                    left: merge.groups[0],
                    right: merge.groups[1],
                    who,
                  })
                  setMerge(null)
                  shell.refresh()
                  notify("Groups combined")
                })
              }
            >
              Approve merge
            </button>
          </div>
        </Modal>
      )}
      {opened && (
        <Modal
          title={opened.symptom}
          onClose={() => setOpened(null)}
          description={
            label(opened.status) +
            " · " +
            label(opened.category) +
            " · " +
            reported(opened.agent_reported)
          }
        >
          {opened.evidence.map((e, i) => (
            <button
              key={i}
              className="evidence-row"
              onClick={() =>
                shell.open({ agent: opened.run.agent, run_id: opened.run.session_id }, scope, e.event_id)
              }
            >
              <span>#{e.event}</span>
              {e.quote}
              <ArrowUpRight size={14} />
            </button>
          ))}
          <h3>Replay</h3>
          <State {...replay} />
          {replay.data &&
            (replay.data.supported ? (
              <>
                <p>{opened.cause.hypothesis}</p>
                <Rates data={replay.data} />
              </>
            ) : (
              <p className="muted">
                {label(replay.data.status)}. Missing{" "}
                {replay.data.missing?.join(", ") || "paired outcomes"}.
              </p>
            ))}
          <div className="pair">
            <span>Retest after</span>
            <span>{opened.retest_after}</span>
          </div>
          {retire && <p>Retire this fault from active reports? Previous versions stay in the ledger.</p>}
          <div className="modal-actions">
            <button className="btn" onClick={() => (retire ? setRetire(false) : setOpened(null))}>
              {retire ? "Cancel" : "Close"}
            </button>
            <button
              className="btn"
              disabled={pending}
              onClick={() => (retire ? confirmRetire(opened) : setRetire(true))}
            >
              {retire ? "Confirm retirement" : "Retire fault"}
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
const LayersIcon = SlidersHorizontal

const displayPoints = (v: number) => (v > 0 ? "+" : "") + (v * 100).toFixed(1) + " pp"
function Difference({ value, name }: { value: Pair; name: string }) {
  return (
    <p>
      {name} <strong>{displayPoints(value.estimate)}</strong> · 95% interval{" "}
      {value.interval.map(displayPoints).join(" to ")}
    </p>
  )
}

function TransferPanel({ summary }: { summary: TransferSummary }) {
  const [worker, setWorker] = useState("C")
  const rows = worker === "Overall" ? summary.overall : summary.by_worker?.[worker]
  const names: Record<string, string> = {
    baseline: "Unchanged",
    reported: "Reported only",
    full: "Full ledger",
    evidence_free: "Syntax only",
    extra_sampling: "Extra sampling",
  }
  const title = {
    planned: "Not run · No final results",
    frozen: "Frozen · Awaiting approval",
    running: "In progress",
    aborted: "Stopped · Incomplete",
    complete: "Complete",
  }
  return (
    <section className="paper study">
      <div className="section-line">
        <h2>Harness transfer</h2>
        <span>{title[summary.status]}</span>
      </div>
      <p className="muted">
        Five checks policies on 12 generated Python projects. Workers A and B provide development
        evidence. Worker C is held out.
      </p>
      {summary.status !== "planned" && (
        <>
          <div className="section-line">
            <strong>{summary.attempts} of 1,080 attempts</strong>
            <span>{pct(summary.attempts / 1080)}</span>
          </div>
          <progress max={1080} value={summary.attempts} />
        </>
      )}
      {!summary.complete && (
        <p className="hint">
          Only a completed evaluation can show whether the full ledger improved patch selection.
        </p>
      )}
      {summary.complete && rows && (
        <>
          <div className="section-line">
            <h3>Verified patches</h3>
            <select
              aria-label="Transfer breakdown"
              value={worker}
              onChange={(e) => setWorker(e.target.value)}
            >
              {["C", "A", "B", "Overall"].map((w) => (
                <option value={w} key={w}>
                  {w === "Overall" ? w : "Worker " + w + (w === "C" ? " · held out" : "")}
                </option>
              ))}
            </select>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Policy</th>
                  <th>Passed</th>
                  <th>Success</th>
                  <th>Breakages</th>
                  <th>Repeats / 100</th>
                  <th>Tokens</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(names).map(([key, name]) => {
                  const r = rows[key]
                  return (
                    <tr key={key}>
                      <td>{name}</td>
                      <td>
                        {r.passed}/{r.n}
                      </td>
                      <td>{pct(r.success)}</td>
                      <td>{r.breakages}</td>
                      <td>{r.recurrences_per_100.toFixed(1)}</td>
                      <td>{(r.input + r.output).toLocaleString("en-US")}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {summary.primary && <Difference name="Full minus reported on C" value={summary.primary} />}
          <p>{summary.verdict}</p>
          <p className="hint">
            Review time {summary.review_minutes} minutes · {summary.estimated_timeouts} timeouts charged
            at the token ceiling.
          </p>
          <details>
            <summary>Rejected checks</summary>
            {Object.entries(summary.rejected ?? {}).map(([k, changes]) =>
              changes.map((c) => (
                <p key={k + c.check}>
                  {names[k]} · {label(c.check)} · {c.reason}
                </p>
              )),
            )}
          </details>
        </>
      )}
    </section>
  )
}

function Studies({ shell }: Props) {
  const query = useRequest<{ pilot: Study; capture: Study; transfer: TransferSummary }>(
    { op: "studies" },
    shell.revision,
  )
  const [filters, setFilters] = useState({ capture: "Overall", pilot: "Overall" })
  useEffect(() => {
    if (
      !query.data ||
      (query.data.transfer.status !== "running" &&
        (query.data.capture.complete || !query.data.capture.attempts))
    )
      return
    const id = setInterval(query.refresh, 25000)
    return () => clearInterval(id)
  }, [query.data, query.refresh])
  return (
    <>
      <Heading
        title="Studies"
        sub="Planted faults and clean controls. Rehearsals stay separate from the main sample."
        action={
          <button className="btn" onClick={query.refresh}>
            <RotateCcw size={14} />
            Update
          </button>
        }
      />
      <State {...query} onRetry={query.refresh} />
      {query.data &&
        (["capture", "pilot"] as const).map((key, i) => {
          const record = query.data![key]
          const worker = filters[key]
          const n = record.stats?.attempts ?? record.attempts ?? 0
          const max = i === 0 ? 540 : 30
          const stats = record.stats
          const rows = worker === "Overall" ? stats?.overall : stats?.by_worker[worker]
          return (
            <section key={key} className="paper study">
              <div className="section-line">
                <h2>{i === 0 ? "Capture study" : "Feasibility pilot"}</h2>
                <span>
                  {record.complete
                    ? key === "capture"
                      ? "Collection complete"
                      : record.feasible
                        ? "Pilot passed"
                        : "Pilot failed"
                    : n > 0
                      ? "Recorded so far"
                      : "Not started"}
                </span>
              </div>
              <p className="muted">
                {i === 0
                  ? "30 tasks · Three workers · Three repeats · Two conditions"
                  : "Five disjoint tasks · Three workers · Two conditions"}
              </p>
              <div className="section-line">
                <strong>
                  {n} of {max} attempts
                </strong>
                <span>{pct(n / max)}</span>
              </div>
              <progress max={max} value={n} />
              {stats && rows && (
                <>
                  <div className="section-line">
                    <h3>{i ? "Pilot checks" : "Detection outcomes"}</h3>
                    <select
                      aria-label={"Breakdown " + key}
                      value={worker}
                      onChange={(e) => setFilters({ ...filters, [key]: e.target.value })}
                    >
                      {["Overall", "A", "B", "C"].map((w) => (
                        <option key={w} value={w}>
                          {w === "Overall" ? w : "Worker " + w}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Source</th>
                          <th>Found</th>
                          <th>Recall</th>
                          <th>Precision</th>
                          <th>Clean alarms</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(rows).map(([k, v]) => (
                          <tr key={k}>
                            <td>
                              {
                                (
                                  {
                                    ordinary: "Final report",
                                    review: "Outside review",
                                    flagged: "Issue tool",
                                    union: "Tool + review",
                                  } as Record<string, string>
                                )[k]
                              }
                            </td>
                            <td>
                              {v.found}/{v.planted}
                            </td>
                            <td>{pct(v.recall)}</td>
                            <td>{pct(v.precision)}</td>
                            <td>
                              {pct(v.clean_alarm_rate)}
                              {v.clean > 0 && ` (${v.clean_alarms}/${v.clean})`}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {!i && worker === "Overall" && (
                    <>
                      <Difference
                        value={stats.recall_difference}
                        name="Recall change, tool and review vs final report"
                      />
                      <Difference value={stats.alarm_difference} name="Change in clean alarms" />
                      <p className="hint">
                        The study allowed up to 5 percentage points more clean alarms.{" "}
                        {pct(stats.unreported_share)} of planted faults had no matching disclosure in the
                        final report.
                      </p>
                    </>
                  )}
                  <p className="hint">
                    All workers ·{" "}
                    {Object.entries(stats.wrapper_exits)
                      .map(([code, n]) => n + " with exit " + code)
                      .join(" · ")}{" "}
                    · {(stats.tokens.input + stats.tokens.output).toLocaleString("en-US")} tokens
                  </p>
                  <p className="hint">
                    {stats.invalid_worker} worker {stats.invalid_worker === 1 ? "output" : "outputs"} and{" "}
                    {stats.invalid_review} outside {stats.invalid_review === 1 ? "review" : "reviews"}{" "}
                    failed validation. Invalid responses count as misses.
                    {key === "capture" &&
                      record.feasible === false &&
                      " Failed attempts stay in the sample."}
                  </p>
                </>
              )}
              {n > 0 && (
                <button
                  className="text-button"
                  onClick={async () => {
                    try {
                      const list = await api<{ runs: { agent: string; run_id: string }[] }>({
                        op: "list",
                        scope: key as Scope,
                      })
                      const entry = list.runs.find((r) => r.agent !== "task")
                      if (entry) shell.open(entry, key)
                      else shell.notify("No session available.")
                    } catch {
                      shell.notify("No session available.")
                    }
                  }}
                >
                  Inspect a recorded attempt <ArrowUpRight size={14} />
                </button>
              )}
            </section>
          )
        })}
      {query.data && <TransferPanel summary={query.data.transfer} />}
      <div className="paper">
        <div className="section-line">
          <h2>Human retention</h2>
          <LockKeyhole size={16} />
        </div>
        <p className="muted">
          No participants enrolled. A delayed assessment and ethics review are needed before drawing
          conclusions about debugging skill.
        </p>
      </div>
    </>
  )
}

type Proposal = {
  group: string
  proof: string
  parent: string
  candidate: string
  ready: boolean
  limits: { repeats: number; seconds: number; maximum_drop: number; cost: number }
  references: { fault_id: string; agent: string; run_id: string; event: string; version: number }[]
}
function Harness({ shell }: Props) {
  const [scope, setScope] = useState<Scope>(
    shell.scope === "lab" || shell.scope === "example" || shell.scope === "sandbox"
      ? "personal"
      : shell.scope,
  )
  const [plan, setPlan] = useState<Proposal | null>(null)
  const [confirmation, setConfirmation] = useState("")
  const [error, setError] = useState("")
  const trials = useRequest<Edit[]>({ op: "edits", scope }, shell.revision)
  const proposals = useRequest<Proposal[]>({ op: "plans", scope }, shell.revision)
  const { pending, perform } = useAction(setError)
  function approve() {
    if (!native || !plan?.ready || confirmation !== plan.group) return
    perform(async () => {
      const tested = await api<Edit>({
        op: "trial_start",
        group: plan.group,
        who: shell.who,
        proof: plan.proof,
        scope,
        confirmation,
      })
      setPlan(null)
      shell.refresh()
      shell.notify(
        tested.result?.accepted
          ? "Passed local checks. No release."
          : "Trial ended. See the recorded reasons.",
      )
    })
  }
  return (
    <>
      <Heading
        title="Harness trials"
        sub="Check proposed edits against matched controls. Worker permissions stay unchanged."
        action={
          <select
            value={scope}
            onChange={(e) => setScope(e.target.value as Scope)}
            aria-label="Trial collection"
          >
            {(["personal", "pilot", "capture"] as const).map((k) => (
              <option key={k} value={k}>
                {locations[k]}
              </option>
            ))}
          </select>
        }
      />
      <State {...proposals} onRetry={proposals.refresh} />
      {proposals.data?.map((p) => (
        <section key={p.group} className="paper">
          <div className="section-line">
            <h2>Validate a worker’s final report</h2>
            <code>{shorten(p.group)}</code>
          </div>
          <p>
            <strong>
              {p.references.length} linked {p.references.length === 1 ? "report" : "reports"}
            </strong>{" "}
            · The process exited zero, but report validation failed.
          </p>
          <p className="muted">
            {p.ready
              ? "Eligible for an isolated test. A person must review the group first."
              : "Needs three faults or one severe fault to qualify."}
          </p>
          <div className="inline-form">
            <button
              className="btn"
              onClick={() => {
                setPlan(p)
                setError("")
                setConfirmation("")
              }}
            >
              Review proposal
            </button>
          </div>
        </section>
      ))}
      {plan && (
        <Modal
          wide
          title="Review the proposed check"
          onClose={() => {
            if (!pending) setPlan(null)
          }}
        >
          <p>
            Require a report with a status and issue citations that match the recorded evidence. This
            could catch missing reports and invented quotes. It could also reject clients using free text
            or another schema.
          </p>
          <div className="section-line">
            <strong>Evidence group</strong>
            <code>{plan.group}</code>
          </div>
          <div className="dialog-list">
            {plan.references.map((r) => (
              <button
                className="evidence-row"
                key={r.fault_id}
                onClick={() => shell.open(r, scope, r.event)}
              >
                <span>
                  {shorten(r.fault_id)} · v{r.version}
                </span>
                {r.agent} · {shorten(r.run_id)}
                <ArrowUpRight size={14} />
              </button>
            ))}
          </div>
          <h3>What the test changes</h3>
          <p>
            A new Git repository in your local ledger will compare a change to{" "}
            <code>checks/report.py</code> with the original, a check written without evidence and extra
            attempts. It runs fixed synthetic inputs. Nothing is merged or installed.
          </p>
          <div className="pair">
            <span>Repeats per control</span>
            <b>{plan.limits.repeats}</b>
          </div>
          <div className="pair">
            <span>Time limit per condition</span>
            <b>{plan.limits.seconds} s</b>
          </div>
          <div className="pair">
            <span>Allowed success drop</span>
            <b>{pct(plan.limits.maximum_drop)}</b>
          </div>
          <div className="pair">
            <span>Check fingerprint</span>
            <code>{plan.candidate.slice(0, 12)}</code>
          </div>
          {!native ? (
            <p>Open the desktop app to approve an isolated trial.</p>
          ) : plan.ready ? (
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault()
                approve()
              }}
            >
              <label>
                Type the evidence group ID to approve as {shell.who}
                <input
                  aria-label="Confirm evidence group"
                  autoComplete="off"
                  required
                  value={confirmation}
                  disabled={pending}
                  onChange={(e) => setConfirmation(e.target.value)}
                />
              </label>
              {error && <p role="alert">{error}</p>}
              <div className="modal-actions">
                <button type="button" className="btn" disabled={pending} onClick={() => setPlan(null)}>
                  Cancel
                </button>
                <button className="btn primary" disabled={pending || confirmation !== plan.group}>
                  {pending ? "Testing…" : "Approve and test"}
                </button>
              </div>
            </form>
          ) : (
            <p>Additional evidence is required before a trial can start.</p>
          )}
        </Modal>
      )}
      <State {...trials} onRetry={trials.refresh} />
      {trials.data?.length === 0 && proposals.data?.length === 0 && (
        <div className="paper">
          <Empty icon={GitBranch} title="No check trials recorded">
            <p>
              Open a task transcript, choose Detection coverage and check its linked report. Three
              related failures or one severe fault qualify for review.
            </p>
            <button className="btn" onClick={() => shell.navigate("Sessions")}>
              Open sessions
            </button>
          </Empty>
        </div>
      )}
      {trials.data?.map((t) => (
        <section key={t.edit_id} className="paper">
          <div className="section-line">
            <h2>{t.change}</h2>
            <code>{t.edit_id}</code>
          </div>
          <p>
            {t.evidence.length} faults ·{" "}
            {t.state === "rolled back"
              ? "Rolled back"
              : t.result?.released
                ? "Released"
                : t.result?.accepted
                  ? "Passed local checks · not released"
                  : "Not released"}
          </p>
          {t.evaluation && <p className="muted">{label(t.evaluation)}</p>}
          {t.branch && (
            <div className="pair">
              <span>Trial branch</span>
              <code>{t.branch}</code>
            </div>
          )}
          <div className="pair">
            <span>Predicted fixes</span>
            <span>{t.predicted_fixes.join(", ")}</span>
          </div>
          <div className="pair">
            <span>At risk</span>
            <span>{t.predicted_breaks.join(", ")}</span>
          </div>
          {t.conditions && (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Condition</th>
                    <th>Passed</th>
                    <th>False accepts</th>
                    <th>Breakages</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(t.conditions).map(([k, v]) => (
                    <tr key={k}>
                      <td>{label(k)}</td>
                      <td>
                        {v.passed}/{v.n}
                      </td>
                      <td>{v.target}</td>
                      <td>{v.breakages.length}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {t.rollback && /^E-[a-f0-9]{12}$/.test(t.edit_id) && t.state !== "rolled back" && (
            <details>
              <summary>Roll back in the recording workspace</summary>
              <pre>
                {scope === "personal"
                  ? ""
                  : 'FAULT_LEDGER_HOME="${FAULT_LEDGER_HOME:-$HOME/.fault-ledger}/study/' + scope + '" '}
                python3 empeiria.py rollback {t.edit_id}
              </pre>
            </details>
          )}
          {t.result?.reasons.map((s) => (
            <p key={s}>{s}</p>
          ))}
        </section>
      ))}
      <div className="paper">
        <div className="section-line">
          <h2>Release safeguards</h2>
          <LockKeyhole size={16} />
        </div>
        <p className="muted">
          One component at a time. Lower the target fault count while preserving overall success, safety,
          time and cost limits. A shared change needs evidence of benefit for two workers and harm to
          none.
        </p>
      </div>
    </>
  )
}
