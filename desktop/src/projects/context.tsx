import { createContext, useContext, useEffect, useState, type ReactNode } from "react"
import {
  AlertTriangle,
  BookOpenText,
  Bot,
  CheckSquare2,
  FileText,
  FolderGit2,
  GitCommitHorizontal,
  MessageSquareText,
  SearchCheck,
  SquareTerminal,
  Waypoints,
  Wrench,
} from "lucide-react"
import { shorten, type Shell } from "../api"
import {
  sessionLabel,
  type Entity,
  type Evidence,
  type Panel,
  type Run,
  type Section,
  type View,
} from "./types"

type Workspace = {
  data: View
  nodes: Map<string, Entity>
  events: Map<string, Evidence>
  runs: Map<string, Run>
  go: (panel: Panel) => void
  open: (event: Evidence) => void
  request: (id: string) => void
  ask: (id?: string) => void
  edit: (section?: Section, pin?: string) => void
  shell: Shell
}

export const ProjectContext = createContext<Workspace | null>(null)
export function useProject() {
  const ctx = useContext(ProjectContext)
  if (!ctx) throw new Error("Select a project")
  return ctx
}

export const types = {
  project: { icon: FolderGit2, title: "Project" },
  agent: { icon: Bot, title: "Worker" },
  session: { icon: SquareTerminal, title: "Session" },
  diagnostic: { icon: AlertTriangle, title: "Diagnostic" },
  fault: { icon: SearchCheck, title: "Finding" },
  file: { icon: FileText, title: "File" },
  tool: { icon: Wrench, title: "Tool" },
  check: { icon: CheckSquare2, title: "Check" },
  commit: { icon: GitCommitHorizontal, title: "Commit" },
  explanation: { icon: BookOpenText, title: "Statement" },
  report: { icon: MessageSquareText, title: "Final answer" },
}
export function KindIcon({ entity, size = 16 }: { entity: Entity; size?: number }) {
  const Icon = types[entity.kind]?.icon ?? Waypoints
  return (
    <span className={`pj-symbol kind-${entity.kind} lvl-${entity.level}`}>
      <Icon size={size} />
    </span>
  )
}

export function EventButton({
  id,
  row,
  children,
  className,
}: {
  id: string
  row?: Evidence
  children?: ReactNode
  className?: string
}) {
  const { events, runs, open, request } = useProject()
  const ev = row ?? events.get(id)
  useEffect(() => {
    if (!ev) request(id)
  }, [request, id, ev])
  const run = ev && runs.get(ev.run)
  if (!ev || !run) return null
  const name = `Open event ${ev.number} in ${sessionLabel(run)}`
  return (
    <button
      className={className ?? "pj-ref"}
      title={name + " — " + ev.summary.slice(0, 132)}
      onClick={() => open(ev)}
    >
      {children ?? "#" + ev.number}
      <span className="sr-only"> {name}</span>
    </button>
  )
}
export function Sources({ refs, limit = 4 }: { refs: string[]; limit?: number }) {
  const { events, runs } = useProject()
  const [first, ...rest] = refs
  if (!first) return null
  const many = new Set(refs.map((id) => events.get(id)?.run)).size > 1
  const selected = rest.length >= limit ? refs.slice(0, limit) : refs
  return (
    <span className="pj-citations">
      {selected.map((id) => {
        const ev = events.get(id)
        if (!ev) return <EventButton id={id} key={id} />
        const run = runs.get(ev.run)
        return (
          <EventButton id={id} key={id}>
            {many && run ? shorten(run.run_id).slice(0, 5) + " · " : ""}#{ev.number}
          </EventButton>
        )
      })}
      {refs.length > limit && <SourceMore refs={refs} />}
    </span>
  )
}

import { Modal } from "../ui"
function SourceMore({ refs }: { refs: string[] }) {
  const [show, set] = useState(false)
  return (
    <>
      <button className="pj-ref" onClick={() => set(true)}>
        All {refs.length}
      </button>
      {show && (
        <Modal wide title="Source events" onClose={() => set(false)}>
          <EventList refs={refs} />
        </Modal>
      )}
    </>
  )
}
export function EventList({ refs, waterfall }: { refs: string[]; waterfall?: boolean }) {
  const { events, runs, request, go } = useProject()
  const [limit, more] = useState(20)
  useEffect(() => {
    refs.slice(0, limit).forEach(request)
  }, [request, limit, refs])
  return (
    <div className="pj-source-list">
      {refs.slice(0, limit).map((id) => {
        const e = events.get(id)
        if (!e) return null
        const run = runs.get(e.run)!
        const button = (
          <EventButton id={id} className="pj-source" key={id}>
            <span className={`pj-num lvl-${e.level}`}>#{e.number}</span>
            <span className="pj-source-copy">
              <small>{sessionLabel(run)}</small>
              <span>{e.summary}</span>
            </span>
          </EventButton>
        )
        return waterfall ? (
          <div className="pj-context-source" key={id}>
            {button}
            <button
              className="pj-link"
              onClick={() => go({ tab: "Trajectories", run: run.id, event: e.number, waterfall: true })}
            >
              Open waterfall at event {e.number}
            </button>
          </div>
        ) : (
          button
        )
      })}
      {refs.length > limit && (
        <button className="text-button" onClick={() => more((n) => n + 20)}>
          More sources
        </button>
      )}
    </div>
  )
}
