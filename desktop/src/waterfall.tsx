import { useEffect, useRef, useState, type ReactNode } from "react"
import {
  AlignStartVertical,
  ChevronRight,
  CircleCheck,
  CircleX,
  FilePenLine,
  List,
  MessageSquare,
  SquareTerminal,
  Timer,
  TriangleAlert,
  Wrench,
} from "lucide-react"
import { at, date, label, type Level, type Measurements, type Timing, type Usage } from "./api"
import "./waterfall.css"

export const number = (n: number) => n.toLocaleString("en-US")
export function money(n: number) {
  if (n > 0 && n < 0.000001) return "<$0.000001"
  return n.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  })
}
export function elapsed(seconds: number) {
  if (seconds === 0) return "0 s"
  if (seconds < 0.001) return "<1 ms"
  if (seconds < 1) return Math.round(seconds * 1000) + " ms"
  if (seconds < 60) return Number(seconds.toFixed(3)) + " s"
  if (seconds < 3600) return Math.floor(seconds / 60) + "m " + Math.floor(seconds % 60) + "s"
  return Math.floor(seconds / 3600) + "h " + Math.floor((seconds % 3600) / 60) + "m"
}

export function UsageLine({ value: u }: { value: Usage }) {
  const parts = []
  if (u.input_tokens != null) parts.push(number(u.input_tokens) + " input")
  if (u.output_tokens != null) parts.push(number(u.output_tokens) + " output")
  if (u.cache_read_tokens != null) parts.push(number(u.cache_read_tokens) + " cached")
  if (u.cache_write_tokens != null) parts.push(number(u.cache_write_tokens) + " written to cache")
  if (u.cost_usd != null)
    parts.push(
      money(u.cost_usd) + " · " + (u.cost_source === "unspecified" ? "source unknown" : u.cost_source),
    )
  if (u.partial?.length) parts.push("Partial figures")
  return parts.length ? (
    <span className="wf-usage">
      {u.scope === "total" ? "Session total" : "Usage"} · {parts.join(" · ")}
    </span>
  ) : null
}
export function ViewSwitch({
  waterfall,
  onChange,
}: {
  waterfall: boolean
  onChange: (on: boolean) => void
}) {
  return (
    <div className="wf-switch" role="group" aria-label="Event display">
      <button aria-pressed={!waterfall} onClick={() => onChange(false)}>
        <List size={14} />
        List
      </button>
      <button aria-pressed={waterfall} onClick={() => onChange(true)}>
        <AlignStartVertical size={14} />
        Waterfall
      </button>
    </div>
  )
}

type Step = Timing & {
  number: number
  event_id: string
  level: Level
  time: number | null
  role: string | null
  summary: string
  kind: string
  status: string
}
function title(row: Step) {
  if (row.kind === "run_start") return "Run started"
  if (row.kind === "run_end") return "Run ended"
  if (row.role === "final") return "Final answer"
  if (row.kind === "file_change") return row.summary
  if (row.kind === "check" || row.kind === "tool_result")
    return row.summary.split(" · ")[0].replace(/^./, (char) => char.toUpperCase()) || label(row.kind)
  if (row.kind === "output" && row.level === "warning")
    return row.summary.replace(/^WARN(ING)?[: ]+/, "").split(",")[0] || "Warning"
  if (row.usage && row.kind === "output") return "Usage report"
  return label(row.role || row.kind)
}
function glyph(row: Step) {
  if (row.level === "error") return CircleX
  if (row.level === "warning") return TriangleAlert
  if (row.level === "ok") return CircleCheck
  if (row.kind === "tool_result") return Wrench
  if (row.kind === "file_change") return FilePenLine
  if (row.kind === "message") return MessageSquare
  return SquareTerminal
}
type Props<T extends Step> = {
  rows: T[]
  bounds: Measurements["bounds"]
  initial?: number
  action: (row: T) => ReactNode
  onSelect?: (row: T) => void
  describe?: (row: T) => string
  heading?: "h2" | "h3"
}

export function Waterfall<T extends Step>({
  rows,
  bounds,
  initial,
  action,
  onSelect,
  describe,
  heading: Heading = "h3",
}: Props<T>) {
  const [open, set] = useState(initial)
  const active = useRef<HTMLButtonElement>(null)
  const [origin, end] = bounds ?? [0, 0]
  const width = end - origin
  const position = (time: number) =>
    width ? 100 * Math.max(0, Math.min(1, (time - origin) / width)) + "%" : "0%"
  useEffect(() => {
    set(initial)
    if (initial != null)
      requestAnimationFrame(() => active.current?.scrollIntoView({ block: "nearest" }))
  }, [initial])
  return (
    <section className="waterfall" aria-label="Execution waterfall">
      <div className="wf-heading">
        <Heading>
          <Timer size={15} /> Execution waterfall
        </Heading>
        <div className="wf-key">
          {bounds ? (
            <>
              <span>
                <i /> Timestamp
              </span>
              <span>
                <i /> Duration
              </span>
            </>
          ) : (
            "No recorded timestamps"
          )}
        </div>
      </div>
      <div className="wf-head wf-grid" aria-hidden="true">
        <span>Event</span>
        <div className="wf-axis">
          {bounds &&
            (width > 0 ? [0, 0.25, 0.5, 0.75, 1] : [0]).map((t) => (
              <span key={t}>{elapsed(width * t)}</span>
            ))}
        </div>
        <span>Duration</span>
      </div>
      {rows.map((row) => {
        const expanded = open === row.number
        const name = describe?.(row) ?? title(row)
        const Icon = glyph(row)
        const span = row.span
        const time = row.time
        const duration = span ? elapsed(span[1] - span[0]) : null
        const note = row.summary.replace(/^(stderr|stdout|final) \| /, "")
        return (
          <div
            key={row.event_id}
            className={"wf-item wf-" + row.level + (expanded ? " is-open" : "")}
            id={"line-" + row.number}
          >
            <button
              className="wf-grid wf-row"
              ref={initial === row.number ? active : undefined}
              aria-expanded={expanded}
              title={
                name +
                " · " +
                (time === null ? "Time unknown" : at(time) + " UTC") +
                " · " +
                (duration ?? "Duration unknown")
              }
              onClick={() => {
                set(expanded ? undefined : row.number)
                if (!expanded) onSelect?.(row)
              }}
            >
              <span className="wf-title">
                <ChevronRight size={13} />
                <span>
                  <span className="sr-only">Event </span>
                  {row.number}
                </span>
                <Icon size={15} />
                <b>{name}</b>
              </span>
              <span className="wf-track" aria-hidden="true">
                {span && bounds ? (
                  <i
                    className="wf-span"
                    style={{ left: position(span[0]), right: `calc(100% - ${position(span[1])})` }}
                  />
                ) : time != null && bounds ? (
                  <i className="wf-point" style={{ left: position(time) }} />
                ) : (
                  <span>Time unknown</span>
                )}
              </span>
              <span className="wf-duration">
                {duration ?? "—"}
                <span className="sr-only">
                  {" "}
                  {duration ? "" : "Duration unknown · "}
                  {row.level === "info" ? row.status : row.level}
                </span>
              </span>
            </button>
            {expanded && (
              <div className="wf-detail">
                <div>
                  <strong>{label(row.level === "info" ? row.status : row.level)}</strong>
                  <span>
                    {span
                      ? at(span[0]) + " – " + at(span[1]) + " UTC"
                      : time === null
                        ? "Time unknown"
                        : date(time) + " · " + at(time) + " UTC"}
                  </span>
                  <span>{duration ?? "Duration unknown"}</span>
                </div>
                <p>{note}</p>
                {row.usage && <UsageLine value={row.usage} />}
                <div className="wf-actions">{action(row)}</div>
              </div>
            )}
          </div>
        )
      })}
      <p className="wf-note">
        Times are relative to the earliest recorded timestamp. Only measured intervals have bars.
      </p>
    </section>
  )
}
