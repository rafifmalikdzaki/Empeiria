import { useEffect, useState } from "react"
import {
  ArrowLeft,
  CalendarClock,
  Check,
  ChevronRight,
  GraduationCap,
  Play,
  Terminal,
} from "lucide-react"
import { api, date, label, native, useRequest, type Shell } from "./api"
import { Empty, Heading, State, useAction } from "./ui"
import { Rates, type Rate } from "./tools"

type Case = {
  id: string
  title: string
  task: string
  step: "diagnose" | "test" | "reflect" | "complete"
  due_at: number | null
  review_of: string | null
}
type CaseDetail = Case & {
  fault_id: string
  event_id: string
  symptom: string
  code: string
  probes?: string[]
  answer?: { cause: string; evidence: string; next_test: string }
  solution?: {
    code: string
    cause: string
    alternative: { claim: string; reason: string }
    before: Rate
    after: Rate
    fixed: Rate
  }
  test?: { output: string; exit_code: number; index: number }
  reflection?: string
}
const steps = { diagnose: "Diagnose", test: "Run a test", reflect: "Reflect", complete: "Complete" }
function CaseList({
  list,
  title,
  choose,
}: {
  list: Case[]
  title: string
  choose: (id: string) => void
}) {
  if (!list.length) return null
  return (
    <section aria-label={title} className="paper table-paper">
      <div className="section-line table-title">
        <h2>{title}</h2>
        <span>
          {list.filter((c) => c.step === "complete").length} of {list.length} complete
        </span>
      </div>
      {list.map((c) => (
        <button key={c.id} className="case-row" onClick={() => choose(c.id)}>
          {c.review_of ? <CalendarClock size={17} /> : <Terminal size={17} />}
          <span>
            <strong>{c.title}</strong>
            <small>{c.task}</small>
          </span>
          <span>{c.review_of && c.step === "diagnose" ? "Due" : steps[c.step]}</span>
          <ChevronRight size={16} />
        </button>
      ))}
    </section>
  )
}

export function Practice({ shell }: { shell: Shell }) {
  const { who, revision, notify } = shell
  const scope = "lab"
  const cases = useRequest<Case[]>({ op: "cases", who, scope }, revision)
  const [key, setKey] = useState("")
  const [index, setIndex] = useState(0)
  const { pending, perform } = useAction(notify)
  const query = useRequest<CaseDetail>(key ? { op: "start_case", who, scope, key } : null, revision)
  const [updated, setUpdated] = useState<CaseDetail | null>(null)
  const [loading, setLoading] = useState(0)
  const view = updated ?? query.data
  function choose(id: string) {
    setKey(id)
    setUpdated(null)
    setIndex(0)
  }
  function act(op: string, params: Record<string, unknown>) {
    perform(async () => {
      const result = await api<CaseDetail>({ op, who, scope, key, ...params })
      setUpdated(result)
      cases.refresh()
    })
  }
  const list = cases.data ?? []
  const originals = list.filter((c) => !c.review_of)
  const reviews = list.filter((c) => c.review_of)
  const { data, refresh } = cases
  useEffect(() => {
    const now = Date.now()
    const next = Math.min(...(data ?? []).map((c) => (c.due_at ?? 0) * 1000).filter((t) => t > now))
    if (!Number.isFinite(next)) return
    const timer = window.setTimeout(refresh, next - now + 1000)
    return () => window.clearTimeout(timer)
  }, [data, refresh])

  function prepare() {
    perform(async () => {
      const ids = await api<string[]>({ op: "case_ids", scope })
      for (let i = 0; i < ids.length; i++) {
        setLoading(10 - ids.length + i + 1)
        const record = await api<{ supported: boolean }>({ op: "prepare_case", scope, case: ids[i] })
        if (!record.supported)
          throw new Error("Start Docker and provide the local Python 3.12 slim image to run this lab.")
        cases.refresh()
      }
      setLoading(0)
      notify("Practice cases verified")
    })
  }
  if (!key)
    return (
      <>
        <Heading
          title="Diagnosis practice"
          sub={
            "Work from evidence, test your prediction and compare it with the replay. Answers stay local to " +
            who +
            "."
          }
        />
        <State {...cases} onRetry={cases.refresh} />
        {cases.data && originals.length < 10 && (
          <div className="paper">
            <Empty
              icon={GraduationCap}
              title={list.length ? "Prepare remaining cases" : "Prepare the practice lab"}
            >
              <p>
                Each case uses three fresh runs at each checkpoint. Requires Docker and a cached Python
                3.12 slim image. No image is downloaded.
              </p>
              {native ? (
                <button className="btn primary" disabled={pending} onClick={prepare}>
                  {pending ? "Verifying case " + loading + " of 10" : "Verify cases locally"}
                </button>
              ) : (
                <p>Open the desktop app to run containers.</p>
              )}
            </Empty>
          </div>
        )}
        <CaseList list={reviews} title="Weekly follow-ups" choose={choose} />
        <CaseList list={originals} title="Replay-supported cases" choose={choose} />
        {!!list.length && (
          <p className="hint">
            A week after each reflection, a related case opens with a blank diagnosis. Earlier answers
            stay in the original cases.
          </p>
        )}
      </>
    )
  return (
    <div className="exercise">
      <button className="text-button" disabled={pending} onClick={() => choose("")}>
        <ArrowLeft size={15} /> All cases
      </button>
      <State {...query} onRetry={query.refresh} />
      {view && (
        <>
          <Heading title={view.title} sub={view.task} />
          <div className="exercise-steps">
            {(Object.keys(steps) as (keyof typeof steps)[]).map((k) => (
              <span key={k} aria-current={view.step === k ? "step" : undefined}>
                {steps[k]}
              </span>
            ))}
          </div>
          <div className="paper">
            <h2>Code at the first symptom</h2>
            <pre>{view.code}</pre>
            <div className="test-output">
              <code>{view.symptom}</code>
              <small>Event {view.event_id.slice(0, 8)}</small>
            </div>
          </div>
          {view.step === "diagnose" ? (
            <form
              className="paper"
              onSubmit={(e) => {
                e.preventDefault()
                act("submit", Object.fromEntries(new FormData(e.currentTarget)))
              }}
            >
              <h2>Make a prediction</h2>
              {(["cause", "evidence", "next_test"] as const).map((n, i) => (
                <label className="stack" key={n}>
                  {
                    [
                      "What caused the mismatch?",
                      "Which observation supports that?",
                      "What would you test next?",
                    ][i]
                  }
                  <textarea name={n} required maxLength={1600} rows={2} />
                </label>
              ))}
              <div className="modal-actions">
                <button type="submit" className="btn primary" disabled={pending}>
                  Submit diagnosis
                </button>
              </div>
            </form>
          ) : (
            view.answer && (
              <div className="paper">
                <h2>Your prediction</h2>
                {Object.entries(view.answer).map(([k, v]) => (
                  <div className="pair" key={k}>
                    <span>{label(k)}</span>
                    <span>{v}</span>
                  </div>
                ))}
              </div>
            )
          )}
          {view.step === "test" && (
            <div className="paper">
              <h2>Choose a probe</h2>
              <p className="muted">
                Test one input against the original code in a fresh offline container.
              </p>
              {view.probes?.map((p, i) => (
                <label className="probe" key={i}>
                  <input type="radio" name="probe" checked={index === i} onChange={() => setIndex(i)} />
                  <code>{p}</code>
                </label>
              ))}
              <div className="modal-actions">
                <button
                  className="btn primary"
                  disabled={pending}
                  onClick={() => act("probe", { index })}
                >
                  <Play size={15} />
                  {pending ? "Running check…" : "Run test"}
                </button>
              </div>
            </div>
          )}
          {view.solution && (
            <div className="paper">
              <h2>Replay result</h2>
              <pre>{view.test?.output}</pre>
              <p>{view.solution.cause}</p>
              <h3>Verified fix</h3>
              <pre>{view.solution.code}</pre>
              <Rates data={view.solution} />
              <h3>Another possible explanation</h3>
              <p>“{view.solution.alternative.claim}”</p>
              <p>{view.solution.alternative.reason}</p>
            </div>
          )}
          {view.step === "reflect" && (
            <form
              className="paper"
              onSubmit={(e) => {
                e.preventDefault()
                act("reflect", Object.fromEntries(new FormData(e.currentTarget)))
              }}
            >
              <label className="stack">
                How did the result compare with your diagnosis?
                <textarea name="reflection" required rows={3} maxLength={1600} />
              </label>
              <div className="modal-actions">
                <button className="btn primary" disabled={pending}>
                  Save reflection
                </button>
              </div>
            </form>
          )}
          {view.step === "complete" && (
            <div className="paper">
              <div className="subheading">
                <Check size={16} />
                <h2>Reflection saved</h2>
              </div>
              <p>{view.reflection}</p>
              {view.due_at && (
                <div className="notice-row">
                  <CalendarClock size={16} />
                  Repeat with a similar fault on {date(view.due_at)} UTC.
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}
