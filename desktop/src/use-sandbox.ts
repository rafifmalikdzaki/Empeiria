import { useRef, useState } from "react"
import { api, message, native, useRequest, type Ref } from "./api"

type Exit = 0 | 1 | null
type Exercise = {
  id: string
  title: string
  brief: string
  language: "python" | "json"
  filename: string
  starter: string
  solution: string
  events: string[]
  targets: [number, string][]
  probes: [string, unknown[], number | boolean][]
}
type Catalog = { cases: Exercise[]; image: string }
export type Check = {
  name: string
  passed: boolean | null
  detail: string
  event_id?: string
  event: number | null
}
export type Attempt = Ref & {
  case: string
  time: number
  checks: Check[]
  duration_ms: number | null
  source_sha256: string
  exit_code: Exit
  worker_exit: Exit
  process_exit: number | null
  note: string
  outcome: "passed" | "failed" | "unknown"
  passed: number
  total: number
}
type Draft = { source: string; exit: Exit }
type Session = {
  draft?: Draft
  selected?: string
  error?: string
  snapshots?: Record<string, Draft>
}

// Draft text and undo snapshots live only in this window. The ledger provides
// the evidence, including after the application is reopened.
export function useSandbox(active: boolean, revision: number, refresh: () => void) {
  const [id, choose] = useState("misquote")
  const [sessions, setSessions] = useState<Record<string, Session>>({})
  const [running, setRunning] = useState("")
  const locked = useRef(false)
  const catalog = useRequest<Catalog>(
    active ? { op: "sandbox_cases", scope: "sandbox" } : null,
    revision,
  )
  const item = catalog.data?.cases.find((c) => c.id === id)
  const python = item?.language === "python"
  const previewOnly = python && !native
  const preview = useRequest<Check[]>(
    item && !python ? { op: "sandbox_preview", case: id, scope: "sandbox" } : null,
  )
  const history = useRequest<Attempt[]>(
    item ? { op: "sandbox_history", case: id, scope: "sandbox" } : null,
    revision,
  )
  const current = sessions[id] ?? {}
  const draft: Draft = current.draft ?? { source: item?.starter ?? "", exit: 0 }
  const rows = history.error ? [] : (history.data ?? [])
  const selected = rows.find((r) => r.run_id === current.selected)
  const previous = selected ? rows[rows.indexOf(selected) + 1] : undefined
  const captured = selected ? current.snapshots?.[selected.run_id] : undefined
  const changed = !!captured && (captured.source !== draft.source || captured.exit !== draft.exit)
  const byteLength = new TextEncoder().encode(draft.source).length
  const invalid =
    byteLength > 8192
      ? "Use at most 8,192 bytes."
      : draft.source.includes("\0")
        ? "Remove null characters."
        : ""
  const disabled = !!running || !!invalid || previewOnly || !item
  function update(fields: Partial<Session>) {
    setSessions((all) => ({ ...all, [id]: { ...all[id], ...fields } }))
  }
  function edit(fields: Partial<Draft>) {
    update({ draft: { ...draft, ...fields }, error: "" })
  }
  async function run() {
    if (disabled || locked.current) return
    locked.current = true
    setRunning(id)
    update({ error: "" })
    try {
      const result = await api<Attempt>({
        op: python ? "sandbox_python" : "sandbox_report",
        scope: "sandbox",
        case: id,
        source: draft.source,
        ...(python ? {} : { exit_code: draft.exit }),
      })
      const entries = Object.entries(current.snapshots ?? {}).slice(-24)
      update({
        selected: result.run_id,
        snapshots: { ...Object.fromEntries(entries), [result.run_id]: draft },
      })
      refresh()
    } catch (e) {
      update({ error: message(e) })
    } finally {
      locked.current = false
      setRunning("")
    }
  }
  return {
    id,
    choose,
    item,
    catalog,
    draft,
    edit,
    selected,
    changed,
    captured,
    previous,
    preview,
    rows,
    history,
    select: (entry?: Attempt) => update({ selected: entry?.run_id }),
    running: running === id,
    disabled,
    run,
    invalid,
    error: current.error,
    python,
    previewOnly,
  }
}
export type SandboxState = ReturnType<typeof useSandbox>
