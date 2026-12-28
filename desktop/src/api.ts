import { invoke, isTauri } from "@tauri-apps/api/core"
import { useCallback, useEffect, useState } from "react"

export type Scope = "personal" | "lab" | "pilot" | "capture" | "example" | "sandbox"
export const locations: Record<Scope, string> = {
  personal: "My sessions",
  example: "Example",
  pilot: "Study pilot",
  capture: "Capture study",
  lab: "Practice lab",
  sandbox: "Sandbox",
}
export type Ref = { agent: string; run_id: string }
export type Entry = Ref & { capture: string; modified: number }
export type List = { runs: Entry[]; categories: string[]; external: boolean }
export type Level = "info" | "warning" | "error" | "ok"
export type Usage = {
  input_tokens?: number
  output_tokens?: number
  cache_read_tokens?: number
  cache_write_tokens?: number
  cost_usd?: number
  cost_source?: "unspecified" | "estimated" | "reported" | "mixed"
  scope?: "observed" | "total"
  partial?: string[]
  reports?: number
}
export type Timing = { span?: [number, number]; usage?: Usage }
export type Measurements = { bounds: [number, number] | null; usage: Usage }
export type Row = Timing & {
  number: number
  event_id: string
  time: number | null
  summary: string
  type: string
  kind: string
  role: string | null
  level: Level
  status: string
  stream: string | null
  data: Record<string, unknown>
  capture: string
}
export type Diagnostic = {
  title: string
  detail: string
  level: Level
  quote: string
  numbers: number[]
}
export type Fault = {
  fault_id: string
  category: string
  version: number
  symptom: string
  run: { agent: string; session_id: string; project: string }
  group_id: string
  evidence: { event: number; event_id: string; quote: string }[]
  agent_reported: boolean | null
  found_by: string[]
  status: string
  cause: { hypothesis: string | null; tested_by_replay: boolean }
  retest_after: string
}
export type Session = Ref &
  Measurements & {
    sandbox?: { title: string; language: string; summary: string } | null
    answer: string | null
    answer_id: string | null
    outcome: string
    exit_code: number | null
    incomplete: boolean
    capture: string
    events: Row[]
    groups: Diagnostic[]
    analysis: { coverage: Record<string, string>; findings: Fault[] }
    example: boolean
    visibility: Record<string, boolean>
  }
export type Request = { op: string; scope?: Scope; [key: string]: unknown }
export const native = isTauri()
export async function api<T>(payload: Request): Promise<T> {
  if (native) return invoke<T>("request", { payload })
  if (import.meta.env.DEV) {
    const response = await fetch("/__example", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
    if (!response.ok) throw new Error("Could not process this request in the example workspace.")
    return response.json()
  }
  throw new Error("Open Empeiria on your desktop to read local sessions.")
}
export const message = (error: unknown) => (error instanceof Error ? error.message : String(error))
export function useRequest<T>(payload: Request | null, revision: number | string = 0) {
  const [value, setValue] = useState<{ key: string; data: T } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [retry, setRetry] = useState(0)
  const key = JSON.stringify(payload)
  const refresh = useCallback(() => setRetry((i) => i + 1), [])
  useEffect(() => {
    let active = true
    setError(null)
    if (key !== "null")
      api<T>(JSON.parse(key))
        .then((data) => {
          if (active) setValue({ key, data })
        })
        .catch((err) => {
          if (active) setError(message(err))
        })
    return () => {
      active = false
    }
  }, [key, retry, revision])
  const data = value?.key === key ? value.data : undefined
  return { data, error, refresh, busy: !error && !data && !!payload }
}
export const at = (time: number | null) =>
  time === null ? "—" : new Date(Math.floor(time * 1000)).toISOString().slice(11, 23)
export const date = (time: number | null) =>
  time === null
    ? "Date unknown"
    : new Date(time * 1000).toLocaleDateString("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      })
export const label = (v: string) => v.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase())
export const pct = (v: number | null) =>
  v == null ? "—" : (100 * v).toFixed(1).replace(/\.0$/, "") + "%"
export const shorten = (id: string) => (id.length > 12 ? id.slice(0, 8) : id)
export type Page =
  "Projects" | "Sessions" | "Reviews" | "Fault ledger" | "Practice" | "Studies" | "Harness" | "Sandbox"
export type Destination = string | { panel: "chat" }
export type Anchor = { target: Destination; seq: number }
export type Shell = {
  scope: Scope
  who: string
  revision: number
  navigate: (page: Page) => void
  open: (entry: Ref, scope: Scope, target?: Destination) => void
  notify: (value: string) => void
  refresh: () => void
}
