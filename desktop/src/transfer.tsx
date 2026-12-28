import { useState } from "react"
import { pct } from "./api"
import "./transfer.css"

const names = {
  baseline: "Unchanged",
  reported: "Reported only",
  full: "Full ledger",
  evidence_free: "Syntax only",
  extra_sampling: "Extra sampling",
}
const rules: Record<string, string> = {
  failed: "failed checks",
  stale: "stale passes",
  weakened: "weakened tests",
}
type Arm = keyof typeof names
const arms = Object.keys(names) as Arm[]
type Pair = { estimate: number; interval: [number, number] }
type Score = {
  n: number
  passed: number
  success: number
  breakages: number
  recurrences_per_100: number
  input: number
  output: number
  invalid: number
  timeouts: number
  seconds: number
  cost: number
  safety_failures: number
  vs_baseline: Pair
}
type Scores = Record<Arm, Score> & { full_vs_reported: Pair }
type Completed = {
  complete: true
  status: "complete"
  attempts: number
  verified_sample_count: number
  projects: number
  overall: Scores
  by_worker: Record<string, Scores>
  review_minutes: number
  estimated_timeouts: number
  rejected: Record<Arm, { check: string; reason: string }[]>
}
export type TransferSummary =
  | Completed
  | {
      complete: false
      status: "planned" | "frozen" | "running" | "aborted" | "inconsistent"
      attempts: number
    }
const titles = {
  planned: "Not run · No final results",
  frozen: "Frozen · Awaiting approval",
  running: "Opened · Awaiting results",
  aborted: "Stopped · Incomplete",
  inconsistent: "Result unavailable",
  complete: "Complete",
}
const count = (v: number) => v.toLocaleString("en-US")
const points = (v: number) => {
  const mag = (Math.abs(v) * 100).toFixed(1)
  return (mag === "0.0" ? "" : v > 0 ? "+" : "−") + mag
}
const limits = ([low, high]: number[]) => points(low) + " to " + points(high) + " pp"

function Comparison({ rows, worker }: { rows: Scores; worker: string }) {
  const { estimate, interval } = rows.full_vs_reported
  const direction =
    interval[0] <= 0 && interval[1] >= 0
      ? "The interval includes zero."
      : estimate > 0
        ? "The interval favors the full ledger."
        : "The interval favors reported only."
  return (
    <div role="status" className="tr-effect" aria-atomic>
      <div>
        <span>
          {worker === "C"
            ? "Primary · Held-out worker C"
            : worker === "Overall"
              ? "All workers"
              : "Worker " + worker + " · Development"}
        </span>
        <h3>Full ledger vs reported only</h3>
      </div>
      <div>
        <strong>{points(estimate)} pp</strong>
        <span>95% interval · {limits(interval)}</span>
      </div>
      <p>
        {rows.full.passed}/{rows.full.n} vs {rows.reported.passed}/{rows.reported.n} passed. {direction}
      </p>
    </div>
  )
}

function Effects({ rows }: { rows: Scores }) {
  const effects = arms.slice(1).map((arm) => ({ name: names[arm], ...rows[arm].vs_baseline }))
  const farthest = Math.max(...effects.flatMap((e) => [e.estimate, ...e.interval]).map(Math.abs))
  const span = Math.max(1, Math.ceil(farthest * 10)) * 10
  const position = (x: number) => 50 + (x * 5000) / span + "%"
  return (
    <figure className="tr-chart" aria-label="Success difference from unchanged">
      <figcaption>
        Success difference from unchanged <span>Percentage points · 95% intervals</span>
      </figcaption>
      <ol>
        {effects.map(({ name, estimate, interval }) => {
          const [low, high] = interval
          return (
            <li key={name}>
              <span>{name}</span>
              <span aria-hidden className="tr-track">
                <i style={{ left: position(low), right: position(-high) }} />
                <b style={{ left: position(estimate) }} />
              </span>
              <strong>{points(estimate)} pp</strong>
              <span>{limits(interval)}</span>
            </li>
          )
        })}
      </ol>
      <div className="tr-axis" aria-hidden>
        <div>
          <span>−{span}</span>
          <span>0</span>
          <span>+{span}</span>
        </div>
      </div>
    </figure>
  )
}

function Results({ rows }: { rows: Scores }) {
  const [usage, setUsage] = useState(false)
  const headers = usage
    ? ["Policy", "Invalid", "Timeouts", "Input tokens", "Output tokens", "Seconds"]
    : ["Policy", "Passed", "Success", "Recovered", "Lost", "Repeats / 100"]
  const total = (key: "safety_failures" | "cost") => arms.reduce((n, k) => n + rows[k][key], 0)
  return (
    <>
      <div className="tool-tabs" role="group" aria-label="Policy metrics">
        <button aria-pressed={!usage} onClick={() => setUsage(false)}>
          Outcomes
        </button>
        <button aria-pressed={usage} onClick={() => setUsage(true)}>
          Resources
        </button>
      </div>
      <div className="table-scroll" role="region" aria-label="Policy results" tabIndex={0}>
        <table aria-label={usage ? "Resources" : "Outcomes"}>
          <thead>
            <tr>
              {headers.map((h) => (
                <th key={h} scope="col">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {arms.map((arm) => {
              const r = rows[arm]
              const gained = r.passed - rows.baseline.passed + r.breakages
              return (
                <tr key={arm}>
                  <th scope="row">{names[arm]}</th>
                  {usage ? (
                    <>
                      <td>{r.invalid}</td>
                      <td>{r.timeouts}</td>
                      <td>{count(r.input)}</td>
                      <td>{count(r.output)}</td>
                      <td>{count(Math.round(r.seconds))}</td>
                    </>
                  ) : (
                    <>
                      <td>
                        {r.passed}/{r.n}
                      </td>
                      <td>{pct(r.success)}</td>
                      <td>{arm === "baseline" ? "—" : gained}</td>
                      <td>{arm === "baseline" ? "—" : r.breakages}</td>
                      <td>{r.recurrences_per_100.toFixed(1)}</td>
                    </>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="hint">
        {usage ? (
          <>
            {total("safety_failures")} safety failures · ${total("cost").toFixed(2)} in remote charges.
            Invalid attempts include timeouts. Seconds sum all attempts.
          </>
        ) : (
          "Recovered and lost passes compare matched attempts with the unchanged policy. Repeats count recurring faults per 100 attempts."
        )}
      </p>
    </>
  )
}

function Finished({ summary, excluded }: { summary: Completed; excluded?: number }) {
  const [worker, setWorker] = useState("C")
  const rows = worker === "Overall" ? summary.overall : summary.by_worker[worker]
  return (
    <>
      <div className="tr-selector">
        <div>
          <p>
            {summary.projects} generated projects · {count(summary.attempts)} attempts ·{" "}
            {count(summary.verified_sample_count)} verified worker runs
          </p>
          {excluded !== undefined && (
            <p className="tr-excluded">
              Stopped workspace evaluation · {count(excluded)} attempts excluded
            </p>
          )}
        </div>
        <select
          id="tr-worker"
          aria-label="Transfer breakdown"
          value={worker}
          onChange={(e) => setWorker(e.target.value)}
        >
          <option value="C">Worker C · held out</option>
          <option value="A">Worker A</option>
          <option value="B">Worker B</option>
          <option value="Overall">All workers</option>
        </select>
      </div>
      <Comparison worker={worker} rows={rows} />
      <Effects rows={rows} />
      <Results rows={rows} />
      <details>
        <summary>Study details</summary>
        <p>
          Each worker ranked four predefined patches for two tasks per project, three times. The host
          verified the selected patch. These results describe generated tasks only.
        </p>
        <p>
          The unchanged policy accepts the first choice. Syntax only skips invalid Python. Reported only
          uses failures cited by workers. Full ledger also uses observations missing from their reports.
        </p>
        {(["reported", "full"] as const).map((arm) => {
          const active = Object.keys(rules).filter(
            (k) => !summary.rejected[arm]?.some((c) => c.check === k),
          )
          return (
            <p key={arm}>
              {names[arm]} screened for{" "}
              {active.length ? active.map((k) => rules[k]).join(", ") : "no additional faults"}.
            </p>
          )
        })}
        <p>
          Only worker C was held out. The main comparison pairs full ledger and reported only on C. Other
          comparisons are descriptive. Each interval uses 10,000 draws of whole projects with
          replacement.
        </p>
        <p>
          Each attempt allowed 8,192 input tokens, 512 output tokens and 90 seconds. Extra sampling split
          these limits over two runs. The study charged the full token ceiling for{" "}
          {summary.estimated_timeouts} timed-out {summary.estimated_timeouts === 1 ? "run" : "runs"}{" "}
          across all workers. Recorded adjudication time was {summary.review_minutes}{" "}
          {summary.review_minutes === 1 ? "minute" : "minutes"}.
        </p>
        {arms.flatMap((arm) =>
          summary.rejected[arm]?.map((c) => (
            <p key={arm + c.check}>
              {names[arm]} excluded {rules[c.check]} because {c.reason} supported the check.
            </p>
          )),
        )}
      </details>
    </>
  )
}

export function TransferPanel({
  summary: workspace,
  comparison,
}: {
  summary: TransferSummary
  comparison?: TransferSummary
}) {
  const [choice, setChoice] = useState<"workspace" | "saved" | null>(null)
  const showSaved = Boolean(
    comparison &&
    (choice === "saved" || (choice === null && !workspace.complete && comparison.complete)),
  )
  const summary = showSaved && comparison ? comparison : workspace
  return (
    <section className="paper study transfer">
      <div className="tr-heading">
        <div className="section-line">
          <h2>Harness transfer</h2>
          <span>{titles[summary.status]}</span>
        </div>
        {comparison && (
          <div className="tr-sources" role="group" aria-label="Evaluation source">
            <button aria-pressed={!showSaved} onClick={() => setChoice("workspace")}>
              This workspace
            </button>
            <button aria-pressed={showSaved} onClick={() => setChoice("saved")}>
              Saved comparison
            </button>
          </div>
        )}
      </div>
      {summary.complete ? (
        <Finished
          key={showSaved ? "saved" : "workspace"}
          summary={summary}
          excluded={showSaved && workspace.status === "aborted" ? workspace.attempts : undefined}
        />
      ) : summary.status === "inconsistent" ? (
        <p role="alert">
          The completion record could not be reconciled. Scores remain hidden. Keep the original files
          for review.
        </p>
      ) : (
        <>
          <p className="muted">
            Five policies on 12 generated Python projects. Workers A and B provided development evidence.
            Worker C is held out.
          </p>
          {summary.status !== "planned" && (
            <>
              <div className="section-line">
                <strong>{count(summary.attempts)} of 1,080 attempts</strong>
                <span>{pct(summary.attempts / 1080)}</span>
              </div>
              <progress aria-label="Transfer study progress" max={1080} value={summary.attempts} />
            </>
          )}
          <p className="hint">
            {summary.status === "aborted"
              ? "Keep the opening record and all partial data. Do not resume or score this set. A new comparison requires a fresh seed and separate approval."
              : summary.status === "running"
                ? "The count comes from saved attempts. Empeiria cannot confirm that the controller is still running. Update to check for a completed evaluation."
                : "Only a completed evaluation can show whether the full ledger improved patch selection."}
          </p>
        </>
      )}
    </section>
  )
}
