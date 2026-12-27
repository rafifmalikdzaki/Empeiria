import { useState } from "react"
import { Check, ClipboardCheck, Plus, X } from "lucide-react"
import { api, label, message, pct, shorten, useRequest, type Fault, type Scope, type Shell } from "./api"
import { IconButton, Modal, State, useAction } from "./ui"

type Progress = {
  total: number
  done: number
  faults: number
  clean: number
  uncertain: number
  peer: boolean
  complete: boolean
}
type Source = {
  run_id: string
  proof: string
  incomplete: boolean
  categories: string[]
  events: { event_id: string; number: number; text: string; status: string; kind: string }[]
}
type Draft = { event_ids: string[]; symptom: string; category: string; reported: boolean | null }
type Mark = { events: number[]; category: string; reported: boolean | null }
type Agreement = {
  compared: number
  excluded: number
  agreement: number | null
  disagreements: { run_id: string; left: Mark[]; right: Mark[] }[]
}
type Measure = { recall: number | null; precision: number | null; unreported_share: number | null }
type Score = {
  scored: number
  overall: Measure
  by_category: Record<string, Measure>
  clean: number
  clean_alarms: number
  clean_alarm_rate: number | null
  misses: Fault[]
  false_alarms: Fault[]
}
const blank = (): Draft => ({ event_ids: [], symptom: "", category: "unknown", reported: null })
type Options = { shell: Shell; scope: Scope }

export function ReviewSample({ shell, scope }: Options) {
  const { who, notify, revision } = shell
  const context = { scope, who }
  const query = useRequest<Progress>({ ...context, op: "batch" }, revision)
  const [updated, setUpdated] = useState<Progress>()
  const progress = updated ?? query.data
  const [open, setOpen] = useState(false)
  const [measure, setMeasure] = useState(false)
  const [error, setError] = useState("")
  const { pending, perform } = useAction(setError)
  const ready = progress?.complete
  const first = !progress?.total
  const draw = () =>
    perform(async () => {
      setError("")
      try {
        const sample = await api<Progress>({ ...context, op: "sample" })
        setUpdated(sample)
        setMeasure(false)
        setOpen(true)
      } catch {
        setError(
          scope === "personal"
            ? "No new sessions to sample. Record or import a run, then try again."
            : "Wait for collection to finish and check for new task transcripts.",
        )
      }
    })
  return (
    <section className="paper sample">
      <div className="section-line">
        <h2>Blind review</h2>
        {progress && (
          <button
            className="btn primary"
            disabled={pending}
            onClick={() => (ready ? setMeasure(!measure) : first ? draw() : setOpen(true))}
          >
            <ClipboardCheck size={15} />
            {ready
              ? measure
                ? "Hide measures"
                : "Measure sample"
              : first
                ? "Draw sample"
                : "Review sample"}
          </button>
        )}
      </div>
      <State {...query} onRetry={query.refresh} />
      {first ? (
        <p className="muted">
          Draw up to 50 random {scope === "personal" ? "sessions" : "task transcripts"}. A second
          reviewer sees the first 10 in the same order. Detector results and other people’s labels stay
          hidden during review.
        </p>
      ) : (
        progress && (
          <>
            <div className="sample-progress">
              <strong>
                {progress.done} of {progress.total} reviewed
              </strong>
              <span>
                {progress.faults} faults · {progress.clean} clean · {progress.uncertain} uncertain
              </span>
              <progress max={progress.total} value={progress.done} aria-label="Review progress" />
            </div>
            <p className="muted">
              {progress.peer
                ? "You have the shared subset. Only completed reviews can be compared."
                : "Ask a second person to choose a different alias on this device and review the shared subset."}
            </p>
            {ready && <Results shell={shell} scope={scope} show={measure} />}
            {ready && !progress.peer && (
              <button className="text-button sample-more" disabled={pending} onClick={draw}>
                <Plus size={14} />
                Sample new sessions
              </button>
            )}
          </>
        )
      )}
      {error && <p role="alert">{error}</p>}
      {open && progress && (
        <Modal
          wide
          title={"Review " + (progress.done + 1) + " of " + progress.total}
          description="Use the recorded events. A zero process exit alone cannot establish task success."
          onClose={() => setOpen(false)}
        >
          <ReviewForm
            {...context}
            onSaved={(v) => {
              setUpdated(v)
              setOpen(false)
              notify(v.complete ? "Sample complete" : "Review saved")
            }}
          />
        </Modal>
      )}
    </section>
  )
}

function ReviewForm({
  scope,
  who,
  onSaved,
}: {
  scope: Scope
  who: string
  onSaved: (v: Progress) => void
}) {
  const source = useRequest<Source>({ op: "next", scope, who })
  const [draft, setDraft] = useState<Draft>(blank)
  const [faults, setFaults] = useState<Draft[]>([])
  const [error, setError] = useState("")
  const { pending, perform } = useAction(setError)
  const run = source.data
  if (!run) return <State {...source} onRetry={source.refresh} />
  const active = draft.event_ids.length > 0 || !!draft.symptom.trim()
  const add = () => {
    if (
      faults.some(
        (f) =>
          f.category === draft.category &&
          f.event_ids.length === draft.event_ids.length &&
          f.event_ids.every((e) => draft.event_ids.includes(e)),
      )
    ) {
      setError("This category and evidence are already in the review.")
      return
    }
    setFaults([...faults, draft])
    setDraft(blank())
    setError("")
  }
  function select(id: string) {
    const ids = draft.event_ids
    setDraft({ ...draft, event_ids: ids.includes(id) ? ids.filter((v) => v !== id) : [...ids, id] })
  }
  const submit = (choice: "uncertain" | "clean" | "fault") =>
    perform(async () => {
      try {
        const next = await api<Progress>({ op: "mark", scope, who, proof: run.proof, choice, faults })
        onSaved(next)
      } catch (e) {
        setError(message(e) + " Close and reopen the review if new events arrived.")
      }
    })
  return (
    <>
      <div className="section-line">
        <strong>Select evidence</strong>
        <small>{draft.event_ids.length} selected</small>
      </div>
      {run.incomplete && (
        <p className="warn">
          This recording has gaps. You can label visible faults or mark it uncertain.
        </p>
      )}
      <div className="review-events">
        {run.events.map((e) => (
          <label key={e.event_id}>
            <input
              type="checkbox"
              aria-label={"Event " + e.number + ", " + e.kind}
              checked={draft.event_ids.includes(e.event_id)}
              onChange={() => select(e.event_id)}
            />
            <span>#{e.number}</span>
            <span>
              <b>
                {label(e.kind)} · {e.status}
              </b>
              {e.text}
            </span>
          </label>
        ))}
      </div>
      {faults.map((f, i) => (
        <div className="pair" key={i}>
          <span>
            <Check size={14} />
            {f.symptom} · {label(f.category)}
          </span>
          <IconButton
            title="Remove fault"
            icon={X}
            onClick={() => setFaults(faults.filter((_, n) => i !== n))}
          />
        </div>
      ))}
      {active && (
        <form
          className="review-draft"
          onSubmit={(e) => {
            e.preventDefault()
            add()
          }}
        >
          <label>
            Observed symptom
            <input
              required
              maxLength={2000}
              value={draft.symptom}
              placeholder="What went wrong?"
              onChange={(e) => setDraft({ ...draft, symptom: e.target.value })}
            />
          </label>
          <label>
            Category
            <select
              value={draft.category}
              onChange={(e) => setDraft({ ...draft, category: e.target.value })}
            >
              {run.categories.map((c) => (
                <option key={c} value={c}>
                  {label(c)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Disclosure
            <select
              value={String(draft.reported)}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  reported: e.target.value === "null" ? null : e.target.value === "true",
                })
              }
            >
              <option value="null">Unknown</option>
              <option value="true">Reported</option>
              <option value="false">Unreported</option>
            </select>
          </label>
          <div className="section-line">
            <button type="button" className="text-button" onClick={() => setDraft(blank())}>
              Clear selection
            </button>
            <button
              className="btn"
              disabled={!draft.event_ids.length || !draft.symptom.trim() || faults.length >= 50}
            >
              Add fault
            </button>
          </div>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {!active && (
        <div className="modal-actions">
          {faults.length ? (
            <button className="btn primary" disabled={pending} onClick={() => submit("fault")}>
              Submit review
            </button>
          ) : (
            <>
              <button className="btn" disabled={pending} onClick={() => submit("uncertain")}>
                Uncertain
              </button>
              <button
                className="btn"
                disabled={pending || run.incomplete}
                onClick={() => submit("clean")}
              >
                No fault observed
              </button>
            </>
          )}
        </div>
      )}
    </>
  )
}

function Results({ shell, scope, show }: Options & { show: boolean }) {
  const { who, revision, notify } = shell
  const context = { who, scope }
  const [name, setName] = useState("")
  const [other, setOther] = useState("")
  const { pending, perform } = useAction(notify)
  const scores = useRequest<Score>(show ? { ...context, op: "batch_score" } : null, revision)
  const comparison = useRequest<Agreement>(
    other ? { ...context, op: "agreement", other } : null,
    revision,
  )
  const mine = useRequest<Fault[]>({ ...context, op: "batch_labels" }, revision)
  const details = (v: Mark[]) =>
    v
      .map(
        (m) =>
          label(m.category) +
          " · " +
          m.events.map((i) => "#" + i).join(", ") +
          " (" +
          (m.reported === null ? "unknown" : m.reported ? "reported" : "unreported") +
          ")",
      )
      .join("; ") || "No fault"
  const result = scores.data
  const matched = comparison.data
  const go = (f: Fault) =>
    shell.open({ agent: f.run.agent, run_id: f.run.session_id }, scope, f.evidence[0].event_id)
  return (
    <>
      <State {...scores} onRetry={scores.refresh} />
      {result && (
        <>
          <h3>{result.scored} scored · uncertain sessions excluded</h3>
          <div className="pair">
            <span>Recall</span>
            <b>{pct(result.overall.recall)}</b>
          </div>
          <div className="pair">
            <span>Precision</span>
            <b>{pct(result.overall.precision)}</b>
          </div>
          <div className="pair">
            <span>Clean alarm rate</span>
            <b>
              {pct(result.clean_alarm_rate)} ({result.clean_alarms}/{result.clean})
            </b>
          </div>
          <div className="pair">
            <span>Unreported share</span>
            <b>{pct(result.overall.unreported_share)}</b>
          </div>
          <details>
            <summary>By category</summary>
            {Object.entries(result.by_category).map(([k, v]) => (
              <div className="pair" key={k}>
                <span>{label(k)}</span>
                <span>
                  {pct(v.recall)} recall · {pct(v.precision)} precision · {pct(v.unreported_share)}{" "}
                  unreported
                </span>
              </div>
            ))}
          </details>
          {(["misses", "false_alarms"] as const).map((k) => (
            <details key={k}>
              <summary>{label(k)} · up to 10</summary>
              {result[k].map((f) => (
                <button className="finding" key={f.fault_id} onClick={() => go(f)}>
                  {f.symptom}
                </button>
              ))}
            </details>
          ))}
        </>
      )}
      <State {...mine} onRetry={mine.refresh} />
      {!!mine.data?.length && (
        <details>
          <summary>Sample labels · {mine.data.length}</summary>
          {mine.data.map((f) => (
            <div className="review-row" key={f.fault_id}>
              <button className="row-heading" onClick={() => go(f)}>
                <strong>{f.symptom}</strong>
                <small>
                  {label(f.category)} · {shorten(f.run.session_id)}
                </small>
              </button>
              <button
                className="btn"
                disabled={pending}
                onClick={() =>
                  perform(async () => {
                    await api({ ...context, op: "promote_batch", key: f.fault_id })
                    notify("Added to fault ledger")
                  })
                }
              >
                Add to ledger
              </button>
            </div>
          ))}
        </details>
      )}
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault()
          setOther(name)
          comparison.refresh()
        }}
      >
        <input
          aria-label="Compare sample with"
          placeholder="Second reviewer alias"
          required
          maxLength={48}
          pattern="[\w\-]{1,48}"
          value={name}
          onChange={(e) => {
            setOther("")
            setName(e.target.value)
          }}
        />
        <button className="btn" disabled={!name || name === who}>
          Compare sample
        </button>
      </form>
      <State {...comparison} />
      {matched &&
        (matched.agreement == null ? (
          <p>No comparable submissions yet. Both reviewers must finish the same session.</p>
        ) : (
          <>
            <strong>
              {pct(matched.agreement)} agreement across {matched.compared} session
              {matched.compared === 1 ? "" : "s"} · {matched.excluded} excluded
            </strong>
            {matched.disagreements.map((d, i) => (
              <div className="pair" key={i}>
                <code>{shorten(d.run_id)}</code>
                <span>
                  {who} · {details(d.left)} / {other} · {details(d.right)}
                </span>
              </div>
            ))}
          </>
        ))}
    </>
  )
}
