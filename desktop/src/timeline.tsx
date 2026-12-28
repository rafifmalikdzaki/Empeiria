import { useEffect, useMemo, useRef, useState } from "react"
import * as Menu from "@radix-ui/react-dropdown-menu"
import {
  Check,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Clock3,
  Filter,
  Flag,
  ListFilter,
  PanelRight,
  Search,
  Terminal,
  Timer,
  WrapText,
  X,
} from "lucide-react"
import {
  api,
  at,
  date,
  label,
  locations,
  type Anchor,
  type Diagnostic,
  type Fault,
  type Level,
  type Row,
  type Scope,
  type Session,
  type Shell,
} from "./api"
import { Empty, IconButton, Modal, Pages, useAction } from "./ui"
import { UsageLine, ViewSwitch, Waterfall } from "./waterfall"
import { Inspector } from "./inspector"

type Line = { row: Row; numbers: number[]; title: string; group?: Diagnostic; repeatCount?: number }
function titleFor(row: Row, group?: Diagnostic) {
  if (group) return group.title
  if (row.type === "run_start") return "Run started"
  if (row.type === "run_end") return row.summary.startsWith("exit ") ? "Process exited" : "Run ended"
  if (row.role === "final") return "Final answer"
  if (row.stream === "fixture" && typeof row.data.fixture_event === "number")
    return "Sample event " + row.data.fixture_event
  if (row.type === "message") return label(row.role || "message")
  if ((row.data.usage && row.type === "output") || row.summary.startsWith('{"usage":'))
    return "Turn completed"
  if (row.stream === "stdout" && typeof row.data.text === "string") {
    try {
      const record = JSON.parse(row.data.text)
      if (typeof record.type === "string") return label(record.type.replaceAll(".", " "))
    } catch {
      /* ordinary text */
    }
  }
  if (row.stream) return row.stream === "stderr" ? "Standard error" : "Standard output"
  return label(row.type)
}
function preview(row: Row) {
  const msg = row.summary.replace(/^(stderr|stdout|final|fixture) \| /, "")
  if (row.kind === "run_start" && Array.isArray(row.data.command))
    return row.data.command.slice(0, 4).join(" ")
  if (row.role === "final") return msg
  if (row.kind === "tool_result" && typeof row.data.output === "string") return row.data.output
  if (row.summary.startsWith('{"usage":')) {
    try {
      const usage = JSON.parse(row.summary).usage
      if (typeof usage.input_tokens === "number")
        return (
          usage.input_tokens.toLocaleString("en-US") + " in · " + (usage.output_tokens ?? "—") + " out"
        )
    } catch {
      /* raw evidence remains available */
    }
  }
  return msg.replaceAll("\\n", " ").replace(/^\s*-\s*/, "")
}
const pageSize = 150
const numberLabel = (n: number) => String(n).padStart(2, "0")
const duration = (seconds: number) =>
  seconds < 1
    ? Math.round(seconds * 1000) + " ms"
    : seconds < 60
      ? seconds.toFixed(3) + " s"
      : Math.floor(seconds / 60) + "m " + Math.floor(seconds % 60) + "s"
const streamNames: Record<string, string> = {
  stdout: "stdout",
  stderr: "stderr",
  process: "Process",
  action: "Activity",
}
function lane(row: Row) {
  return row.stream === "stdout" || row.stream === "stderr"
    ? row.stream
    : row.kind === "run_start" || row.kind === "run_end"
      ? "process"
      : "action"
}

export function Scale({
  run,
  start,
  end,
  selected,
  jump,
}: {
  run: Session
  start: number | null
  end: number | null
  selected?: number
  jump: (n: number) => void
}) {
  const timed =
    start !== null &&
    end !== null &&
    end > start &&
    run.events.every((r, i, arr) => r.time !== null && (!i || r.time >= (arr[i - 1].time ?? 0)))
  const span = timed ? end! - start! : 1
  const lanes = [...new Set(run.events.map(lane))]
  const ratio = (r: Row) =>
    timed ? ((r.time ?? start!) - start!) / span : (r.number - 1) / Math.max(1, run.events.length - 1)
  const guide = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const node = guide.current
    if (!node) return
    const measure = () => setWidth(node.getBoundingClientRect().width)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])
  const tickCount = Math.min(
    timed ? 6 : Math.min(5, run.events.length),
    Math.max(2, Math.floor(width / 52) + 1),
  )
  const ticks = Array.from({ length: tickCount }, (_, i) => i / Math.max(tickCount - 1, 1))
  const [hover, setHover] = useState<Row | null>(null)
  const dot = hover || run.events.find((e) => e.number === selected)
  // Keep the activity strip bounded. Every event is still addressable in the list.
  const marks = useMemo(() => {
    const priority = { error: 3, warning: 2, ok: 1, info: 0 }
    type Mark = { row: Row; count: number }
    const bins: Mark[] = []
    const last = new Map<string, Mark>()
    for (const row of run.events) {
      const channel = lane(row)
      const bin = last.get(channel)
      // Keep the most severe event at its real time. A later representative
      // can only increase the distance to the previous group.
      if (!bin || (ratio(row) - ratio(bin.row)) * width >= 29) {
        const next = { row, count: 1 }
        bins.push(next)
        last.set(channel, next)
      } else {
        bin.count++
        if (priority[row.level] > priority[bin.row.level]) bin.row = row
      }
    }
    return bins
  }, [run, start, end, width])
  return (
    <div className="scale" aria-label="Activity by stream">
      <div className="scale-guide" ref={guide}>
        {ticks.map((n) => (
          <div className="gridtick" key={n} style={{ left: 100 * n + "%" }}>
            <span>
              {timed
                ? (n * span).toFixed(span < 1 ? 2 : 1) + "s"
                : "#" + (1 + Math.round(n * (run.events.length - 1)))}
            </span>
          </div>
        ))}
      </div>
      {lanes.map((name) => (
        <div className="track" key={name}>
          <span>{streamNames[name]}</span>
          <div className="trackline">
            {marks
              .filter(({ row }) => lane(row) === name)
              .map(({ row: r, count }) => (
                <button
                  key={r.event_id}
                  aria-label={
                    "Locate event " + r.number + (count > 1 ? " in " + count + " nearby events" : "")
                  }
                  className={"mark " + r.level + (r.number === selected ? " chosen" : "")}
                  data-count={count}
                  onMouseEnter={() => setHover(r)}
                  onMouseLeave={() => setHover(null)}
                  onBlur={() => setHover(null)}
                  onFocus={() => setHover(r)}
                  style={{ left: 100 * ratio(r) + "%" }}
                  onClick={() => jump(r.number)}
                />
              ))}
          </div>
        </div>
      ))}
      {dot && (
        <div className="indicator">
          <div style={{ left: 100 * ratio(dot) + "%" }}>
            {hover && (
              <span style={{ transform: "translateX(-" + Math.round(100 * ratio(dot)) + "%)" }}>
                #{hover.number} · {timed ? duration((hover.time ?? start!) - start!) : label(hover.type)}
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export function Timeline({
  run,
  scope,
  categories,
  shell,
  anchor,
  external,
}: {
  run: Session
  scope: Scope
  categories: string[]
  shell: Shell
  anchor: Anchor | null
  external: boolean
}) {
  const start = run.events[0]?.time ?? null
  const end = run.events.at(-1)?.time ?? null
  const [filter, setFilter] = useState<"all" | "warning" | "error">("all")
  const [channel, setChannel] = useState("all")
  const [search, setSearch] = useState("")
  const [showSearch, setShowSearch] = useState(false)
  const [waterfall, showFall] = useState(false)
  const [group, setGroup] = useState(true)
  const [expanded, setExpanded] = useState<number[]>([])
  const [select, setSelect] = useState<number>()
  const [tab, setTab] = useState<"summary" | "event" | "chat">("summary")
  const [showInspector, setShowInspector] = useState(false)
  const [labeling, setLabeling] = useState(false)
  const [marked, setMarked] = useState<number[]>([])
  const [pageTarget, setPageTarget] = useState(1)
  const [guide, setGuide] = useState(false)
  const searchBox = useRef<HTMLInputElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const { pending, perform } = useAction(shell.notify)
  const diagnostic = useMemo(
    () => new Map(run.groups.flatMap((g) => g.numbers.map((n) => [n, g] as const))),
    [run],
  )
  const match = run.events.filter(
    (r) =>
      (filter === "all" || r.level === filter) &&
      (channel === "all" || lane(r) === channel) &&
      (!search ||
        [
          r.summary,
          r.event_id,
          titleFor(r, diagnostic.get(r.number)),
          r.kind,
          at(r.time),
          r.stream,
          "#" + r.number,
          JSON.stringify(r.data),
        ]
          .join(" ")
          .toLowerCase()
          .includes(search.toLowerCase())),
  )
  const bursts: Line[] = []
  for (const r of match) {
    const item = diagnostic.get(r.number)
    const last = bursts.at(-1)
    if (!waterfall && group && item && last?.group === item && last.numbers.at(-1) === r.number - 1)
      last.numbers.push(r.number)
    else bursts.push({ row: r, numbers: [r.number], title: titleFor(r, item), group: item })
  }
  const lines = bursts.flatMap<Line>((line) => {
    const count = line.numbers.length
    if (count < 2) return [line]
    if (!expanded.includes(line.row.number)) return [{ ...line, repeatCount: count }]
    return line.numbers.map((n, i) => ({
      ...line,
      row: run.events[n - 1],
      numbers: [n],
      repeatCount: i === 0 ? count : undefined,
    }))
  })
  const startIndex =
    Math.floor(
      Math.max(
        0,
        lines.findIndex((line) => line.numbers.includes(pageTarget)),
      ) / pageSize,
    ) * pageSize
  function movePage(offset: number) {
    setPageTarget(lines[offset]?.row.number ?? 1)
    scroll.current?.scrollTo({ top: 0 })
  }
  function clear() {
    setSearch("")
    setFilter("all")
    setChannel("all")
    setShowSearch(false)
  }
  function jump(n: number) {
    if (!run.events.some((r) => r.number === n)) return
    clear()
    const hit = diagnostic.get(n)
    if (hit) {
      let first = n
      while (first > 1 && diagnostic.get(first - 1) === hit) first--
      setExpanded((prev) => (prev.includes(first) ? prev : [...prev, first]))
    }
    setPageTarget(n)
    setSelect(n)
    setTab("event")
    setShowInspector(true)
    requestAnimationFrame(() =>
      requestAnimationFrame(() =>
        document.getElementById("line-" + n)?.scrollIntoView({ block: "nearest" }),
      ),
    )
  }
  useEffect(() => {
    if (anchor && typeof anchor.target !== "string") {
      setTab(anchor.target.panel)
      setShowInspector(true)
    } else if (anchor) {
      const row = run.events.find((r) => r.event_id === anchor.target)
      if (row) jump(row.number)
    }
  }, [anchor])
  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault()
        setShowSearch(true)
        requestAnimationFrame(() => searchBox.current?.focus())
      }
      if (e.key === "Escape" && !labeling) {
        if (showSearch) {
          setSearch("")
          setShowSearch(false)
        } else setShowInspector(false)
      }
    }
    addEventListener("keydown", keyboard)
    return () => removeEventListener("keydown", keyboard)
  }, [showSearch, labeling])
  useEffect(() => {
    if (showSearch) searchBox.current?.focus()
  }, [showSearch])
  useEffect(() => {
    scroll.current?.scrollTo({ top: 0 })
  }, [search, filter, channel])
  const count = (type: Level) => run.events.filter((r) => r.level === type).length
  const selected = run.events.find((r) => r.number === select)
  const all = run.events.length
  const actions = Object.keys(run.analysis.coverage).filter(
    (k) => run.analysis.coverage[k] !== "not_observable",
  )
  const { agent, run_id } = run
  const extras = scope !== "personal"
  async function record() {
    const items = await api<Fault[]>({ op: "record", scope, agent, run_id })
    shell.notify(items.length + " finding" + (items.length === 1 ? "" : "s") + " saved to the ledger")
    shell.refresh()
  }
  return (
    <div className={"session " + (showInspector ? "show-inspector" : "")}>
      <section className="trace">
        <div className="trace-head">
          <div className="flexline">
            <div className="run-title">
              <h1>Run timeline</h1>
              <span className={"outcome " + run.outcome}>
                {run.exit_code === 0 ? (
                  <CircleCheck size={14} />
                ) : run.exit_code === null ? (
                  <Clock3 size={14} />
                ) : (
                  <CircleAlert size={14} />
                )}
                {run.exit_code === null ? "Exit unknown" : "Exit " + run.exit_code}
              </span>
            </div>
            <div className="flex gap-2">
              <button className="btn mobile-inspect" onClick={() => setShowInspector(true)}>
                <PanelRight size={15} />
                Inspect
              </button>
              <IconButton title="Detection coverage" icon={ListFilter} onClick={() => setGuide(true)} />
            </div>
          </div>
          <div className="run-meta">
            <span>
              <Clock3 size={14} />
              {date(start)}
              {start !== null ? " · " + at(start).slice(0, 8) + " UTC" : ""}
            </span>
            <span>
              <Timer size={14} />
              {start !== null && end !== null && end >= start ? duration(end - start) : "Time unknown"}
            </span>
            <span>
              <Terminal size={14} />
              {label(run.capture)}
            </span>
            {extras && <span>{locations[scope]}</span>}
          </div>
          {run.incomplete && (
            <div role="alert" className="incomplete">
              Capture incomplete. Some events may be missing.
            </div>
          )}
          <div className="wf-session-switch">
            <ViewSwitch
              waterfall={waterfall}
              onChange={(on) => {
                showFall(on)
                setPageTarget(select ?? 1)
                scroll.current?.scrollTo({ top: 0 })
              }}
            />
            {run.usage && <UsageLine value={run.usage} />}
          </div>
          {!waterfall && <Scale run={run} start={start} end={end} selected={select} jump={jump} />}
        </div>

        <div className="trace-tools">
          <div className="filters" aria-label="Filter by severity">
            {(
              [
                ["all", "All events", all],
                ["warning", "Warnings", count("warning")],
                ["error", "Errors", count("error")],
              ] as const
            ).map(([id, name, n]) => (
              <button
                key={id}
                aria-pressed={filter === id}
                className={"chip " + id}
                onClick={() => {
                  setPageTarget(1)
                  setFilter(id)
                }}
              >
                {name}
                <span>{n}</span>
              </button>
            ))}
          </div>
          <div className="toolbar-icons">
            <IconButton
              icon={Search}
              title="Search events (Ctrl+F)"
              aria-pressed={showSearch}
              onClick={() => {
                if (showSearch) setSearch("")
                setShowSearch(!showSearch)
              }}
            />
            <Menu.Root>
              <Menu.Trigger
                className={"icon-button " + (channel !== "all" ? "pressed" : "")}
                title="Filter by stream"
                aria-label="Filter by stream"
              >
                <Filter size={16} />
              </Menu.Trigger>
              <Menu.Portal>
                <Menu.Content className="dropdown" sideOffset={8} align="end">
                  <Menu.Label>Show stream</Menu.Label>
                  {["all", ...new Set(run.events.map(lane))].map((s) => (
                    <Menu.Item
                      key={s}
                      onSelect={() => {
                        setPageTarget(1)
                        setChannel(s)
                      }}
                    >
                      {streamNames[s] || "All streams"}
                      {channel === s && <Check size={14} />}
                    </Menu.Item>
                  ))}
                </Menu.Content>
              </Menu.Portal>
            </Menu.Root>
            {!waterfall && (
              <IconButton
                icon={WrapText}
                title={group ? "Show all occurrences" : "Group repeated events"}
                aria-pressed={group}
                onClick={() => {
                  setGroup(!group)
                  setExpanded([])
                }}
              />
            )}
          </div>
        </div>
        {showSearch && (
          <div className="search-strip">
            <label className="field">
              <Search size={15} />
              <input
                ref={searchBox}
                type="search"
                aria-label="Filter events"
                placeholder="Find a message, event or ID"
                value={search}
                onChange={(e) => {
                  setPageTarget(1)
                  setSearch(e.target.value)
                }}
              />
              <IconButton
                icon={X}
                title="Close search"
                onClick={() => {
                  setShowSearch(false)
                  setSearch("")
                }}
              />
            </label>
          </div>
        )}
        {!waterfall && (
          <div className="columns line-grid">
            <span>#</span>
            <span>Time (UTC)</span>
            <span>Event</span>
            <span>Source</span>
          </div>
        )}
        <div
          className={waterfall ? "lines wf-lines" : "lines"}
          ref={scroll}
          role={waterfall ? undefined : "list"}
          aria-label={waterfall ? undefined : "Recorded events"}
        >
          {waterfall && lines.length > 0 ? (
            <Waterfall
              heading="h2"
              bounds={run.bounds}
              initial={select}
              rows={lines.slice(startIndex, startIndex + pageSize).map((l) => l.row)}
              describe={(row) => {
                if (row.kind === "file_change") return row.summary
                if (
                  (row.type === "tool_result" || row.type === "check") &&
                  typeof row.data.name === "string"
                )
                  return row.data.name.replace(/^./, (v) => v.toUpperCase())
                return titleFor(row, diagnostic.get(row.number))
              }}
              action={(row) => (
                <button
                  onClick={() => {
                    setSelect(row.number)
                    setPageTarget(row.number)
                    setTab("event")
                    setShowInspector(true)
                  }}
                >
                  Inspect event {row.number}
                  <ChevronRight size={13} />
                </button>
              )}
            />
          ) : (
            lines
              .slice(startIndex, startIndex + pageSize)
              .map(({ row: r, numbers, title, repeatCount }) => {
                const grouped = numbers.length > 1
                const selectedLine = !!select && numbers.includes(select)
                const detail = preview(r)
                return (
                  <div
                    key={r.event_id}
                    id={"line-" + r.number}
                    role="listitem"
                    className={
                      "line " +
                      r.level +
                      (selectedLine ? " selected" : "") +
                      (marked.includes(r.number) ? " marked" : "")
                    }
                  >
                    {repeatCount && (
                      <button
                        className="fold"
                        aria-expanded={!grouped}
                        title={(grouped ? "Expand" : "Collapse") + " repeated events"}
                        aria-label={
                          (grouped ? "Expand " : "Collapse ") + repeatCount + " repeated events"
                        }
                        onClick={() =>
                          setExpanded(
                            grouped ? [...expanded, r.number] : expanded.filter((x) => x !== r.number),
                          )
                        }
                      >
                        <ChevronRight size={14} />
                      </button>
                    )}
                    <button
                      type="button"
                      className="line-grid line-main"
                      aria-label={"Event " + r.number + ", " + title}
                      aria-pressed={selectedLine}
                      onClick={() => {
                        setSelect(r.number)
                        setTab("event")
                        setShowInspector(true)
                      }}
                    >
                      <span className="line-index">{numberLabel(r.number)}</span>
                      <time>{at(r.time)}</time>
                      <span className="event-main">
                        <span className={"bead " + r.level} />
                        <span className="line-label">
                          <strong>{title}</strong>
                          {!grouped && detail && detail !== title && <small>{detail}</small>}
                          {grouped && (
                            <small>
                              {at(r.time)} – {at(run.events[numbers[numbers.length - 1] - 1].time)}
                            </small>
                          )}
                        </span>
                        {grouped && <span className="repeat">×{numbers.length}</span>}
                      </span>
                      <span className="stream">{r.stream || r.capture}</span>
                    </button>
                    {scope !== "example" && (
                      <button
                        className="mark-evidence"
                        aria-pressed={marked.includes(r.number)}
                        aria-label={"Mark event " + r.number}
                        title="Mark as evidence"
                        onClick={() =>
                          setMarked(
                            marked.includes(r.number)
                              ? marked.filter((n) => n !== r.number)
                              : [...marked, r.number],
                          )
                        }
                      >
                        <Flag size={13} fill={marked.includes(r.number) ? "currentColor" : "none"} />
                      </button>
                    )}
                  </div>
                )
              })
          )}
          {!lines.length && (
            <Empty icon={Search} title="No matching events">
              <button className="btn" onClick={clear}>
                Clear filters
              </button>
            </Empty>
          )}
        </div>
        <div className="trace-bottom">
          <span>{match.length === all ? all + " events" : match.length + " of " + all + " events"}</span>
          <Pages
            name="events"
            offset={startIndex}
            total={lines.length}
            size={pageSize}
            move={movePage}
          />
          {channel !== "all" && (
            <button onClick={() => setChannel("all")}>
              {streamNames[channel]} <X size={12} />
            </button>
          )}
          {marked.length ? (
            <button className="ink" onClick={() => setLabeling(true)}>
              Label {marked.length} marked
            </button>
          ) : !waterfall && (bursts.some((line) => line.numbers.length > 1) || !group) ? (
            <button
              onClick={() => {
                setGroup(!group)
                setExpanded([])
              }}
            >
              {group ? "Expand repeats" : "Group repeats"}
            </button>
          ) : null}
        </div>
      </section>

      <Inspector
        {...{ run, scope, tab, setTab, selected, jump, external, shell }}
        close={() => setShowInspector(false)}
        onLabel={() => {
          setMarked([selected!.number])
          setLabeling(true)
        }}
      />

      {labeling && (
        <LabelForm
          {...{ categories, shell, run, scope, marked }}
          close={() => setLabeling(false)}
          success={() => {
            setMarked([])
            setLabeling(false)
            shell.notify("Label saved")
            shell.refresh()
          }}
        />
      )}
      {guide && (
        <Modal
          title="Detection coverage"
          description={
            actions.length +
            " of 7 rules could run on the available evidence. Unobservable rules do not count as passes."
          }
          onClose={() => setGuide(false)}
        >
          {Object.entries(run.analysis.coverage).map(([k, v]) => (
            <div key={k} className="pair">
              <span>{label(k)}</span>
              <span className={v === "found" ? "warn" : "muted"}>{label(v)}</span>
            </div>
          ))}
          {run.analysis.findings.map((f) => (
            <button
              key={f.fault_id}
              className="finding"
              onClick={() => {
                jump(f.evidence[0].event)
                setGuide(false)
              }}
            >
              #{f.evidence[0].event} {f.symptom}
            </button>
          ))}
          {agent === "task" && (scope === "personal" || scope === "pilot" || scope === "capture") && (
            <>
              <h3>Report contract</h3>
              <p>
                Check this task’s linked report. If the worker exited zero but its report fails
                validation, a fault will be added to the ledger for review. No harness settings change.
              </p>
              <button
                className="btn"
                disabled={pending}
                onClick={() =>
                  perform(async () => {
                    await api({ op: "check_report", scope, run_id })
                    setGuide(false)
                    shell.refresh()
                    shell.notify("Linked report fault recorded. Review the group in Harness.")
                  })
                }
              >
                Check linked report
              </button>
            </>
          )}
          {run.analysis.findings.length > 0 && scope !== "example" && (
            <div className="modal-actions">
              <button
                className="btn primary"
                disabled={pending}
                onClick={() =>
                  perform(async () => {
                    await record()
                    setGuide(false)
                  })
                }
              >
                Save findings
              </button>
            </div>
          )}
        </Modal>
      )}
    </div>
  )
}

function LabelForm({
  categories,
  shell,
  run,
  scope,
  marked,
  close,
  success,
}: {
  categories: string[]
  shell: Shell
  run: Session
  scope: Scope
  marked: number[]
  close: () => void
  success: () => void
}) {
  const { pending, perform } = useAction(shell.notify)
  return (
    <Modal
      title="Label evidence"
      onClose={close}
      description={"Reviewer " + shell.who + " · Events " + marked.map((n) => "#" + n).join(", ")}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const f = new FormData(e.currentTarget)
          perform(async () => {
            await api({
              op: "save_label",
              scope,
              run_id: run.run_id,
              agent: run.agent,
              who: shell.who,
              event_ids: marked.map((n) => run.events[n - 1].event_id),
              symptom: f.get("symptom"),
              category: f.get("category"),
              reported: f.get("reported") === "unknown" ? null : f.get("reported") === "yes",
            })
            success()
          })
        }}
      >
        <label className="stack">
          Symptom
          <textarea
            autoFocus
            name="symptom"
            placeholder="Describe what happened without guessing why."
            maxLength={2000}
            required
          />
        </label>
        <div className="form-pair">
          <label className="stack">
            Category
            <select defaultValue="unknown" name="category">
              {categories.map((c) => (
                <option key={c} value={c}>
                  {label(c)}
                </option>
              ))}
            </select>
          </label>
          <label className="stack">
            Reported by agent
            <select name="reported">
              <option value="unknown">Unknown</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </label>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn" onClick={close}>
            Cancel
          </button>
          <button className="btn primary" disabled={pending}>
            Save label
          </button>
        </div>
      </form>
    </Modal>
  )
}
