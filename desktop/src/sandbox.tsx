import { lazy, Suspense, useEffect, useRef, useState } from "react"
import * as Tabs from "@radix-ui/react-tabs"
import {
  ArrowUpRight,
  Braces,
  Check,
  ChevronDown,
  CircleCheck,
  CircleDashed,
  CircleX,
  Clock3,
  CodeXml,
  FileCode2,
  GitCompareArrows,
  History,
  LoaderCircle,
  MessageSquare,
  Play,
  Plus,
  X,
  RotateCcw,
  ShieldCheck,
  Undo2,
} from "lucide-react"
import { api, at, date, native, type Shell } from "./api"
import { CopyButton, IconButton, Modal, State } from "./ui"
import { type Attempt, type Check as Finding, type SandboxState } from "./use-sandbox"
import "./sandbox.css"

const DraftEditor = lazy(() => import("./sandbox-editor"))
type Props = { model: SandboxState }

export function Directory({ model, pick }: Props & { pick: (id: string) => void }) {
  return (
    <div className="sb-directory">
      {(["json", "python"] as const).map((language) => (
        <section key={language} aria-label={language === "json" ? "Report checks" : "Python repairs"}>
          <h3>{language === "json" ? "Report checks" : "Python repairs"}</h3>
          {model.catalog.data?.cases
            .filter((c) => c.language === language)
            .map((c) => (
              <button
                key={c.id}
                aria-current={c.id === model.id ? "true" : undefined}
                onClick={() => pick(c.id)}
              >
                {language === "json" ? <Braces size={15} /> : <CodeXml size={15} />}
                <span>{c.title}</span>
                {c.id === model.id && <Check size={14} className="ml-auto" />}
              </button>
            ))}
        </section>
      ))}
    </div>
  )
}

export function SandboxPrivacy({ model }: Props) {
  const [show, setShow] = useState(false)
  const opener = useRef<HTMLButtonElement>(null)
  return (
    <>
      <button
        ref={opener}
        className="btn sb-privacy"
        aria-label="Sandbox privacy"
        onClick={() => setShow(true)}
      >
        <ShieldCheck size={16} /> <span>Local only</span>
      </button>
      {show && (
        <Modal
          title="Sandbox privacy"
          onClose={() => {
            setShow(false)
            requestAnimationFrame(() => opener.current?.focus())
          }}
        >
          <div className="sb-about">
            <h3>What stays here</h3>
            <p>
              Drafts stay in this window. Running a check saves the input fingerprint, test results and
              timing in a separate sandbox collection. Closing this window clears draft text. Keep
              secrets out of the editor.
            </p>
            <h3>Report checks</h3>
            <p>
              Three local checks compare an invented report with sample events. Case coverage uses the
              exercise answer key. No model receives your draft.
            </p>
            <h3>Python repairs</h3>
            <p>
              The desktop app sends the draft and test inputs to a disposable Docker container. The
              verifier compares answers outside the container. Each run gets 96 MiB, half a CPU and four
              seconds of program time. The project and network are disconnected.
            </p>
            <p>
              Use your own practice code. Containers share the host kernel. The local engine needs the
              following image and never downloads it.
            </p>
            {model.catalog.data && (
              <div className="sb-image">
                <code>{model.catalog.data.image}</code>
                <CopyButton title="Copy image reference" value={model.catalog.data.image} />
              </div>
            )}
            {!native && <p>This preview has a temporary workspace. Python execution is disabled.</p>}
          </div>
        </Modal>
      )}
    </>
  )
}

function Setup({ model, close, apply }: { model: SandboxState; close: () => void; apply: () => void }) {
  // Preserve numeric literals. Parsing them here could silently round large integers.
  const [initial] = useState(() => {
    if (model.problem || model.invalid) return ""
    const pairs = model.draft.tests.map((t) => "    [" + t.input.trim() + ", " + t.expected.trim() + "]")
    return (
      '{\n  "source": ' +
      JSON.stringify(model.draft.source) +
      ',\n  "tests": [\n' +
      pairs.join(",\n") +
      "\n  ]\n}"
    )
  })
  const [text, setText] = useState(initial)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const size = new TextEncoder().encode(text).length
  const active = useRef(true)
  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
    }
  }, [])
  async function load() {
    if (pending) return
    setPending(true)
    try {
      const data = await api<Pick<SandboxState["draft"], "source" | "tests">>({
        op: "sandbox_load",
        scope: "sandbox",
        spec: text,
      })
      if (!active.current) return
      model.edit(data)
      apply()
    } catch {
      if (active.current) {
        setError(
          "Check the source and supply one to six [input, expected] pairs. Your draft is unchanged.",
        )
        setPending(false)
      }
    }
  }
  return (
    <Modal wide title="Scratchpad setup" onClose={close}>
      <p>
        Copy your code and tests for <code>scratch --spec</code>, or paste a setup to replace the current
        draft. Loading never runs code. Keep private values off the clipboard.
      </p>
      <div className="sb-setup">
        <div className="sb-label">
          <label htmlFor="sb-spec">Source and test pairs</label>
          <div>
            {size.toLocaleString("en-US")} / 65,536 bytes
            {!!text && <CopyButton value={text} title="Copy setup" onError={setError} />}
          </div>
        </div>
        <textarea
          id="sb-spec"
          aria-label="Scratchpad setup"
          spellCheck={false}
          autoComplete="off"
          autoCorrect="off"
          autoCapitalize="none"
          value={text}
          readOnly={pending}
          placeholder="Paste a setup with source and tests"
          onChange={(e) => {
            setError("")
            setText(e.target.value)
          }}
        />
        {!initial && !text && <p>Fix the draft before copying a setup, or paste valid JSON here.</p>}
        {(error || size > 65536) && (
          <p role="alert">{size > 65536 ? "Use at most 65,536 bytes." : error}</p>
        )}
      </div>
      <div className="modal-actions">
        <button className="btn" onClick={close}>
          Cancel
        </button>
        <button
          className="btn primary"
          onClick={() => void load()}
          disabled={pending || size > 65536 || !text.trim() || initial === text}
        >
          {pending ? "Checking…" : "Load into editor"}
        </button>
      </div>
    </Modal>
  )
}

function Editor({ model, shell }: Props & { shell: Shell }) {
  const item = model.item!
  const [tab, setTab] = useState("draft")
  const [setup, setSetup] = useState(false)
  const setupButton = useRef<HTMLButtonElement>(null)
  function closeSetup() {
    setSetup(false)
    requestAnimationFrame(() => setupButton.current?.focus())
  }
  const diff = tab === "changes"
  function replace(source: string, reset = false) {
    setTab("draft")
    model.edit(reset ? model.starter : { source })
  }
  const FileIcon = model.python ? FileCode2 : Braces
  return (
    <section aria-label="Draft workspace" className="sb-editor-area">
      <Tabs.Root value={tab} onValueChange={setTab} className="sb-editor">
        <div className="sb-editor-head">
          <Tabs.List aria-label="Draft views">
            <Tabs.Trigger value="draft">
              <FileIcon size={16} />
              {item.filename}
            </Tabs.Trigger>
            <Tabs.Trigger value="changes">
              <GitCompareArrows size={16} />
              Changes
            </Tabs.Trigger>
          </Tabs.List>
          <div className="sb-editor-tools">
            <CopyButton title="Copy draft" value={model.draft.source} onError={shell.notify} />
            <IconButton
              title="Reset draft"
              icon={RotateCcw}
              disabled={model.running || model.pristine}
              onClick={() => replace(item.starter, true)}
            />
          </div>
        </div>
        <Tabs.Content value={tab} forceMount className="sb-editor-body" tabIndex={-1}>
          <Suspense fallback={<div className="sb-loading">Opening editor…</div>}>
            <DraftEditor
              source={model.draft.source}
              starter={item.starter}
              language={item.language}
              diff={diff}
              change={(source) => model.edit({ source })}
            />
          </Suspense>
          <div className="sb-editor-foot">
            <span>{model.python ? "Python 3.12" : "JSON"}</span>
            {model.scratch ? (
              <button ref={setupButton} disabled={model.running} onClick={() => setSetup(true)}>
                <Braces size={14} /> Setup JSON
              </button>
            ) : (
              <button
                onClick={() => replace(item.solution)}
                disabled={model.draft.source === item.solution || model.running}
              >
                {model.draft.source === item.solution ? (
                  <>
                    <Check size={15} />
                    Example fix in use
                  </>
                ) : (
                  <>Use example fix</>
                )}
              </button>
            )}
          </div>
        </Tabs.Content>
      </Tabs.Root>
      {setup && (
        <Setup
          model={model}
          close={closeSetup}
          apply={() => {
            setTab("draft")
            closeSetup()
          }}
        />
      )}
      {model.invalid && (
        <p role="alert" className="sb-warning">
          {model.invalid}
        </p>
      )}
      {model.previewOnly && (
        <p className="sb-notice">
          Open the desktop app to run Python. You can still edit and compare drafts here.
        </p>
      )}
      {model.error && (
        <p role="alert" className="sb-warning">
          {model.error}
        </p>
      )}
    </section>
  )
}

function PersonalTests({ model }: Props) {
  const { tests } = model.draft
  const inputs = useRef<(HTMLInputElement | null)[]>([])
  function update(index: number, key: "input" | "expected", text: string) {
    model.edit({ tests: tests.map((row, i) => (i === index ? { ...row, [key]: text } : row)) })
  }
  function add() {
    model.edit({ tests: [...tests, { input: "", expected: "" }] })
    requestAnimationFrame(() => inputs.current[tests.length]?.focus())
  }
  function remove(index: number) {
    model.edit({ tests: tests.filter((_, i) => i !== index) })
    requestAnimationFrame(() => inputs.current[Math.min(tests.length - 2, index)]?.focus())
  }
  return (
    <section className="sb-private-tests" aria-label="Custom tests">
      <div className="sb-label">
        <h2>JSON tests</h2>
        <button className="sb-restore" disabled={tests.length >= 6} onClick={add}>
          <Plus size={15} />
          Add test
        </button>
      </div>
      <div className="sb-test-row sb-test-head">
        <span>Input</span>
        <span>Expected return</span>
      </div>
      {tests.map((row, i) => (
        <div key={i} className="sb-test-row">
          <span className="sb-num">{i + 1}</span>
          {(["input", "expected"] as const).map((k) => {
            const invalid = model.problem?.index === i && model.problem.key === k
            return (
              <input
                key={k}
                value={row[k]}
                onChange={(e) => update(i, k, e.target.value)}
                spellCheck={false}
                autoComplete="off"
                autoCapitalize="off"
                autoCorrect="off"
                data-1p-ignore
                aria-label={(k === "input" ? "Input " : "Expected return ") + (i + 1)}
                aria-invalid={invalid}
                aria-describedby={invalid ? "bad-test" : undefined}
                ref={
                  k === "input"
                    ? (el) => {
                        inputs.current[i] = el
                      }
                    : undefined
                }
              />
            )
          })}
          <IconButton
            title={"Remove test " + (i + 1)}
            disabled={tests.length === 1}
            icon={X}
            onClick={() => remove(i)}
          />
          {model.returns?.[i] != null && (
            <div className="sb-return">
              <span>Returned</span>
              <code>{model.returns[i]}</code>
            </div>
          )}
        </div>
      ))}
      {model.problem && (
        <p className="sb-warning" id="bad-test" role="alert">
          {model.problem.message}
        </p>
      )}
    </section>
  )
}

function Evidence({ model, shell, highlight }: Props & { shell: Shell; highlight?: number | null }) {
  const item = model.item!
  if (model.scratch) return <PersonalTests model={model} />
  return (
    <section className="sb-evidence">
      <div className="sb-label">
        <h2>{model.python ? "Test inputs" : "Sample events"}</h2>
        <span>{model.python ? "Expected return" : "Generated example"}</span>
      </div>
      {model.python ? (
        <ol>
          {item.probes.map(([name, args, expected], i) => (
            <li key={name} title={name}>
              <span className="sb-num">{i + 1}</span>
              <code>{JSON.stringify(args).replaceAll("null", "None").replaceAll(",", ", ")}</code>
              <code className="sb-expected">
                {typeof expected === "boolean" ? (expected ? "True" : "False") : String(expected)}
              </code>
            </li>
          ))}
        </ol>
      ) : (
        <ol>
          {item.events.map((event, i) => (
            <li key={i} className={highlight === i + 1 ? "flagged" : ""}>
              <span className="sb-num">{i + 1}</span>
              <code>{event}</code>
              <CopyButton title={"Copy event " + (i + 1)} value={event} onError={shell.notify} />
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function CheckItem({ item, open }: { item: Finding; open: (id: string) => void }) {
  const Icon = item.passed === null ? CircleDashed : item.passed ? CircleCheck : CircleX
  const state = item.passed === null ? "Unknown" : item.passed ? "Passed" : "Failed"
  const inside = (
    <>
      <Icon size={18} aria-label={state} className={"sb-" + state.toLowerCase()} />
      <span>
        <strong>{item.name}</strong>
        <small>{item.detail}</small>
      </span>
      {item.event_id && <ArrowUpRight size={15} aria-hidden />}
    </>
  )
  return (
    <li>
      {item.event_id ? (
        <button
          className="sb-check"
          title={state + " · Show recorded event"}
          aria-label={"Open " + item.name + " in timeline"}
          onClick={() => open(item.event_id!)}
        >
          {inside}
        </button>
      ) : (
        <div className="sb-check">{inside}</div>
      )}
    </li>
  )
}

function Results({ model, shell }: Props & { shell: Shell }) {
  const { selected, previous, preview, item } = model
  const checks = selected?.checks ?? preview.data ?? []
  const passed = checks.filter((c) => c.passed).length
  const comparable = selected && previous && selected.tests_sha256 === previous.tests_sha256
  const delta =
    comparable && selected.outcome !== "unknown" && previous.outcome !== "unknown"
      ? selected.passed - previous.passed
      : null
  const deltaNote =
    selected && previous && !comparable
      ? "Different tests"
      : delta === null
        ? ""
        : delta > 0
          ? delta + " more passed"
          : delta < 0
            ? -delta + " fewer passed"
            : "Same pass count"
  const highlight = checks.find((c) => c.event && !c.passed)?.event
  const stale = selected ? model.changed : model.draft.source !== item?.starter || model.draft.exit !== 0
  function timeline(id?: string) {
    if (selected) shell.open(selected, "sandbox", id)
  }
  return (
    <div className="sb-observations">
      <Evidence model={model} shell={shell} highlight={highlight} />
      <section className="sb-results" aria-label="Results" aria-live="polite" aria-busy={model.running}>
        <div className="sb-label">
          <h2>{selected ? "Check results" : model.python ? "Checks" : "Starter checks"}</h2>
          {stale && (!model.python || selected) && <span className="sb-changed">Draft changed</span>}
        </div>
        {(selected || checks.length > 0) && (
          <div className="sb-score">
            <div className="sb-meter" aria-hidden>
              {checks.map((c) => (
                <i
                  key={c.name}
                  data-result={c.passed === null ? "unknown" : c.passed ? "pass" : "fail"}
                />
              ))}
            </div>
            <span>
              {selected?.outcome === "unknown"
                ? "Outcome unknown"
                : passed + " of " + checks.length + " passed"}
            </span>
            {deltaNote && (
              <span title="Compared with the preceding run" className="sb-delta">
                {deltaNote}
              </span>
            )}
          </div>
        )}
        {!selected && (
          <State
            busy={preview.busy || model.history.busy}
            error={preview.error}
            onRetry={preview.refresh}
          />
        )}
        {selected && !model.captured && (
          <div className="sb-prior">
            <span>Saved result · draft unavailable</span>
            <button className="sb-restore" onClick={() => model.select()}>
              {model.python ? "Back to exercise" : "Back to starter checks"}
            </button>
          </div>
        )}
        {selected?.note && <p className="sb-warning">{selected.note}</p>}
        <ul className="sb-checklist">
          {checks.map((c) => (
            <CheckItem key={c.name} item={c} open={timeline} />
          ))}
        </ul>
        {selected ? (
          <div className="sb-result-foot">
            <span>
              {model.python
                ? "Python exit " + (selected.process_exit ?? "unknown")
                : "Worker exit " + (selected.worker_exit ?? "unknown")}
            </span>
            <button
              aria-label="Ask about checks"
              onClick={() => shell.open(selected, "sandbox", { panel: "chat" })}
            >
              <MessageSquare size={14} /> Ask <span>about checks</span>
            </button>
            <button onClick={() => timeline()}>
              Open timeline <ArrowUpRight size={15} />
            </button>
          </div>
        ) : model.python ? (
          <p className="sb-hint">
            Define <code>solve</code> with one argument. The verifier compares the type and value of each
            return.
          </p>
        ) : (
          <p className="sb-hint">Case coverage checks for omissions using the exercise answer key.</p>
        )}
      </section>
    </div>
  )
}

function RunHistory({ model }: Props) {
  function row(attempt: Attempt) {
    const selected = attempt.run_id === model.selected?.run_id
    const score = attempt.passed + " of " + attempt.total
    const time = at(attempt.time).slice(0, 8)
    return (
      <li key={attempt.run_id}>
        <button
          aria-pressed={selected}
          onClick={() => model.select(attempt)}
          aria-label={
            "Inspect run " + time + " UTC, " + (attempt.outcome === "unknown" ? "unknown" : score)
          }
        >
          <span className={"sb-history-status sb-" + attempt.outcome}>
            {attempt.outcome === "passed" ? (
              <CircleCheck size={16} />
            ) : attempt.outcome === "failed" ? (
              <CircleX size={16} />
            ) : (
              <CircleDashed size={16} />
            )}
            {attempt.outcome === "unknown" ? "Unknown" : score}
          </span>
          <time title={date(attempt.time) + " · " + at(attempt.time) + " UTC"}>{time} UTC</time>
          <span className="sb-duration">
            {attempt.duration_ms === null ? "—" : attempt.duration_ms + " ms"}
          </span>
          <code title="Draft fingerprint">{attempt.source_sha256?.slice(0, 8)}</code>
          <Check size={15} className="sb-selected" aria-hidden />
        </button>
      </li>
    )
  }
  return (
    <section className="sb-history">
      <div className="sb-label">
        <h2>
          <History size={17} />
          Run history
        </h2>
        {model.changed && model.captured ? (
          <button className="sb-restore" onClick={() => model.edit(model.captured!)}>
            <Undo2 size={14} /> Restore draft
          </button>
        ) : (
          <span>
            {model.rows.length === 25
              ? "Latest 25"
              : model.rows.length
                ? model.rows.length + (model.rows.length === 1 ? " run" : " runs")
                : "This exercise"}
          </span>
        )}
      </div>
      <State
        busy={model.history.busy && !model.rows.length}
        error={model.history.error}
        onRetry={model.history.refresh}
      />
      {model.rows.length ? (
        <ol>{model.rows.map(row)}</ol>
      ) : (
        !model.history.busy &&
        !model.history.error && (
          <div className="sb-no-runs">
            <Clock3 size={17} />
            <span>No recorded checks yet.</span>
            <span>Run checks to save a result.</span>
          </div>
        )
      )}
    </section>
  )
}

export function Sandbox({ model, shell }: Props & { shell: Shell }) {
  const [switching, setSwitching] = useState(false)
  const chooser = useRef<HTMLButtonElement>(null)
  const surface = useRef<HTMLDivElement>(null)
  const { item, python } = model
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (
        e.key === "Enter" &&
        (e.ctrlKey || e.metaKey) &&
        !e.isComposing &&
        !document.querySelector('[role="dialog"]')
      ) {
        e.preventDefault()
        e.stopPropagation()
        if (!e.repeat) void model.run()
      }
    }
    window.addEventListener("keydown", shortcut, true)
    return () => window.removeEventListener("keydown", shortcut, true)
  }, [model])
  useEffect(() => {
    if (surface.current) surface.current.scrollTop = 0
  }, [model.id])
  function close() {
    setSwitching(false)
    requestAnimationFrame(() => chooser.current?.focus())
  }
  if (!item)
    return (
      <State busy={model.catalog.busy} error={model.catalog.error} onRetry={model.catalog.refresh} />
    )
  return (
    <div ref={surface} className="sandbox">
      <div className="sb-layout">
        <header className="sb-header">
          <div>
            <div className="sb-title">
              <h1>{item.title}</h1>
              <button
                aria-label="Switch exercise"
                title="Switch exercise"
                ref={chooser}
                onClick={() => setSwitching(true)}
              >
                <ChevronDown size={18} />
              </button>
            </div>
            <p>{item.brief}</p>
          </div>
          <div className="sb-controls">
            {python ? (
              <span className="sb-runtime">
                <ShieldCheck size={16} />
                Docker · Offline
              </span>
            ) : (
              <label>
                Worker exit
                <select
                  aria-label="Worker exit"
                  value={model.draft.exit ?? "unknown"}
                  onChange={(e) =>
                    model.edit({
                      exit: e.target.value === "unknown" ? null : e.target.value === "0" ? 0 : 1,
                    })
                  }
                >
                  <option value="0">0</option>
                  <option value="1">1</option>
                  <option value="unknown">Unknown</option>
                </select>
              </label>
            )}
            <button
              className="btn primary sb-run ts-button"
              disabled={model.disabled}
              aria-keyshortcuts="Control+Enter Meta+Enter"
              aria-label={model.running ? "Running checks" : "Run checks"}
              onClick={() => void model.run()}
            >
              {model.running ? (
                <LoaderCircle className="spin" size={16} />
              ) : (
                <Play size={15} fill="currentColor" />
              )}
              {model.running ? "Running…" : "Run checks"}
              <kbd>Ctrl ↵</kbd>
            </button>
          </div>
        </header>
        <Editor key={item.id} model={model} shell={shell} />
        <Results model={model} shell={shell} />
        <RunHistory model={model} />
      </div>
      {switching && (
        <Modal title="Switch exercise" onClose={close}>
          <Directory
            model={model}
            pick={(id) => {
              model.choose(id)
              close()
            }}
          />
        </Modal>
      )}
    </div>
  )
}
