import { shorten, type Entry, type Level, type Timing, type Measurements } from "../api"

export type Project = {
  id: string
  name: string
  recording_label: string | null
  origin: "git" | "tag" | "manual" | "unassigned" | "example"
  sessions: number
  modified: number | null
  version: number
}
export type Index = { projects: (Project & { revision: string })[]; revision: string }
export type Member = Entry & { id: string; automatic: string; project: string; manual: boolean }
export type Members = { version: number; sessions: Member[] }
export type Run = Member &
  Measurements & {
    node: string
    label: string
    events: number
    changes: { node: string; ref: string; time: number | null }[]
    started: number | null
    ended: number | null
    exit_code: number | null
    incomplete: boolean
    outcome: "passed" | "failed" | "unknown"
    warnings: number
    errors: number
    answer: string | null
    end: string
    coverage: Record<string, string>
  }
export type Evidence = Timing & {
  id: string
  run: string
  number: number
  event_id: string
  kind: string
  time: number | null
  level: Level
  role: string | null
  status: string
  summary: string
  statements: string[]
}
export type Kind =
  | "agent"
  | "session"
  | "diagnostic"
  | "fault"
  | "file"
  | "tool"
  | "check"
  | "commit"
  | "explanation"
  | "report"
export type Entity = {
  id: string
  kind: Kind | "project"
  label: string
  detail: string
  refs: string[]
  level: Level
  sources?: string[]
  reported?: boolean
}
export type Edge = { source: string; target: string; relation: string; refs: string[] }
export type Graph = { root: string; nodes: Entity[]; edges: Edge[] }
export type Summary = {
  kind: "request" | "answer" | "files" | "checks" | "outcome" | "diagnostic" | "gaps" | "disclosure"
  text: string
  refs: string[]
  node?: string
}
export type Stats = {
  sessions: number
  agents: number
  events: number
  passed: number
  failed: number
  unknown: number
  incomplete: number
  warnings: number
  errors: number
  files: number
  tools: number
  findings: number
  checks: number
  failed_checks: number
  unknown_checks: number
  recovered: number
  statements: number
  reports: number
  repeated: number
  unmatched: number
  comparable: number
}
export type Topic = {
  node: string
  occurrences: number
  runs: number
  unmatched: string[]
  answers: string[]
  comparable: number
}
export type Snapshot = { version: number; recorded_at: number; fingerprint: string; stats: Stats }
type Check = {
  node: string
  passed: number
  failed: number
  unknown: number
  recovered: number
  pairs: string[][]
}
export type Study = { fingerprint: string; topics: Topic[]; checks: Check[]; snapshots: Snapshot[] }
export type Collection = { filter: Kind; title: string; items: number }
export type Component = { id: string } & (
  | { component: "Row" | "Column"; children: string[] }
  | { component: "Text"; text: string }
  | { component: "Metric"; metric: keyof Stats }
  | { component: "EvidenceList"; kind: Kind; limit: number }
  | { component: "OutcomeChart" | "ProjectSummary" }
)
export type Surface = {
  version: "1.0"
  createSurface: { surfaceId: string; catalogId: string; components: Component[] }
}
export type Section = {
  record_id: string
  version: number
  title: string
  body: string
  pins: string[]
  filter: Kind | null
  surface: Surface | null
}
export type View = {
  project: Project
  stats: Stats
  runs: Run[]
  evidence: Evidence[]
  graph: Graph
  summary: Summary[]
  study: Study
  collections: Collection[]
  sections: Section[]
  teacher: { local_model: boolean }
}
export type Reply = {
  source: "guide" | "model"
  text: string
  lesson: string
  practice: string
  refs: string[]
  fallback: boolean
  model_refs: string[]
  principle?: string
  usage?: { prompt_tokens: number; completion_tokens: number }
}
export const tabs = [
  "Overview",
  "Study",
  "Knowledge graph",
  "Trajectories",
  "Usage",
  "Sections",
] as const
export type Pane = (typeof tabs)[number]
export const collections: Record<Kind, string> = {
  fault: "Findings",
  diagnostic: "Diagnostics",
  check: "Checks",
  file: "Files",
  tool: "Tools",
  explanation: "Worker explanations",
  report: "Final answers",
  commit: "Commits",
  agent: "Workers",
  session: "Sessions",
}
export const origins = {
  git: "Git checkout",
  tag: "Project label",
  manual: "Local project",
  unassigned: "No project label",
  example: "Read-only example",
}
export type Panel = {
  tab: Pane
  node?: string
  section?: string
  run?: string
  waterfall?: boolean
  metered?: boolean
  event?: number
  day?: string
}
export const count = (n: number, word: string) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`
export const sessionLabel = (run: Entry) =>
  run.agent === run.run_id ? run.agent : run.agent + " · " + shorten(run.run_id)
export const origin = (p: Project) =>
  p.origin === "git" ? `Git checkout · ${p.id.slice(-6)}` : origins[p.origin]
export type TeacherUsage = {
  questions: number
  reused: number
  input: number
  output: number
  reports: number
}
export const dayOf = (run: Run) => {
  const t = run.started ?? run.bounds?.[0]
  return t == null ? undefined : new Date(1000 * t).toISOString().slice(0, 10)
}
export function projectRef(project: Project) {
  return { project: project.id, scope: project.origin === "example" ? ("example" as const) : undefined }
}
