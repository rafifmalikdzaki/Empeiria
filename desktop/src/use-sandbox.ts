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
  probes: [string, unknown, unknown][]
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
  tests_sha256?: string | null
  returns?: (string | null)[]
  exit_code: Exit
  worker_exit: Exit
  process_exit: number | null
  note: string
  outcome: "passed" | "failed" | "unknown"
  passed: number
  total: number
}
type Example = { input: string; expected: string }
type Draft = { source: string; exit: Exit; tests: Example[] }
type Snapshot = { draft: Draft; returns?: Attempt["returns"] }
function same(a: Draft, b: Draft) {
  return (
    a.source === b.source && a.exit === b.exit && JSON.stringify(a.tests) === JSON.stringify(b.tests)
  )
}
// Run after JSON.parse accepts the grammar. Read the original tokens because
// parsing merges duplicate keys and can round integers before we check them.
function fieldIssue(text: string) {
  const levels: Set<string>[] = []
  const tokens = /"(?:\\.|[^"\\])*"(?:\s*:)?|[{}\[\]]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/gu
  for (const [token] of text.matchAll(tokens)) {
    if (token === "{" || token === "[") {
      if (levels.length === 8) return "Use at most eight nested containers"
      levels.push(new Set())
    } else if (token === "}" || token === "]") {
      levels.pop()
    } else if (token.startsWith('"')) {
      const key = token.endsWith(":")
      const value = JSON.parse(key ? token.slice(0, -1) : token)
      if (/[\uD800-\uDFFF]/u.test(value)) return "Use valid Unicode"
      if (key) {
        const keys = levels.at(-1)!
        if (keys.has(value)) return "Use unique object keys"
        keys.add(value)
      }
    } else if (/[.eE]/.test(token) && !Number.isFinite(Number(token))) {
      return "Use finite numbers"
    }
  }
}

function checkFields(tests: Example[]) {
  for (const [index, row] of tests.entries()) {
    for (const key of ["input", "expected"] as const) {
      const text = row[key]
      const name = (key === "input" ? "input " : "expected return ") + (index + 1)
      if (new TextEncoder().encode(text).length > 1024)
        return { index, key, message: "Use at most 1,024 bytes for " + name + "." }
      try {
        JSON.parse(text)
        const issue = fieldIssue(text)
        if (issue) return { index, key, message: issue + " for " + name + "." }
      } catch {
        return { index, key, message: "Enter a JSON value for " + name + "." }
      }
    }
  }
}

type Session = {
  draft?: Draft
  selected?: string
  error?: string
  snapshots?: Record<string, Snapshot>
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
  const scratch = id === "scratch"
  const starter: Draft = {
    source: item?.starter ?? "",
    exit: 0,
    tests:
      scratch && item
        ? item.probes.map(([, arg, expected]) => ({
            input: JSON.stringify(arg),
            expected: JSON.stringify(expected),
          }))
        : [],
  }
  const draft: Draft = current.draft ?? starter
  const pristine = same(starter, draft)
  const problem = checkFields(draft.tests)
  const rows = history.error ? [] : (history.data ?? [])
  const selected = rows.find((r) => r.run_id === current.selected)
  const previous = selected ? rows[rows.indexOf(selected) + 1] : undefined
  const snapshot = selected ? current.snapshots?.[selected.run_id] : undefined
  const captured = snapshot?.draft
  const changed = !!captured && !same(captured, draft)
  const returns = changed ? undefined : snapshot?.returns
  const byteLength = new TextEncoder().encode(draft.source).length
  const invalid =
    byteLength > 8192
      ? "Use at most 8,192 bytes."
      : draft.source.includes("\0")
        ? "Remove null characters."
        : ""
  const disabled = !!running || !!invalid || !!problem || previewOnly || !item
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
        ...(scratch ? { tests: draft.tests } : python ? {} : { exit_code: draft.exit }),
      })
      const entries = Object.entries(current.snapshots ?? {}).slice(-24)
      update({
        selected: result.run_id,
        snapshots: {
          ...Object.fromEntries(entries),
          [result.run_id]: { draft, returns: result.returns },
        },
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
    starter,
    pristine,
    problem,
    scratch,
    returns,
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
