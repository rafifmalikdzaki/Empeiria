import { useEffect, useMemo, useRef, useState } from "react"
import * as Tabs from "@radix-ui/react-tabs"
import {
  ArrowLeftRight,
  ChevronDown,
  FolderGit2,
  MessageCircleQuestion,
  Plus,
  Settings2,
  Search,
} from "lucide-react"
import { date, type Shell } from "../api"
import { Empty, IconButton, State } from "../ui"
import { DirectoryDialogs } from "./directory"
import { useCitations, SearchProject } from "./sources"
import { ProjectContext } from "./context"
import { count, origins, tabs, type Pane, type Section, type View, type Evidence } from "./types"
import type { ProjectsModel } from "./use-projects"
import { Overview } from "./overview"
import { KnowledgeGraph } from "./graph"
import { StudyView, Trajectories } from "./study"
import { Sections, SectionDialog } from "./sections"
import { UsageDashboard } from "./usage"
import { type TeacherUsage } from "./types"
import { Teacher } from "./teacher"

type Props = { model: ProjectsModel; shell: Shell }

const tabId = (tab: Pane) => tab.replaceAll(" ", "-")

export function Projects({ model, shell }: Props) {
  const { list, project, items, current, preview } = model
  const busy = list.busy || project.busy
  return (
    <div className="pj-space">
      <State error={list.error || project.error} busy={busy} onRetry={shell.refresh} />
      {list.data && !items.length && !preview && (
        <div className="pj-first">
          <Empty icon={FolderGit2} title="Your projects">
            <p>
              Record a worker in a Git checkout to start its overview, study and graph. You can also
              create a project now and move sessions into it.
            </p>
            <button className="btn primary" onClick={() => model.show("create")}>
              <Plus size={15} />
              Create a project
            </button>
            <button className="btn" onClick={() => model.example(true)}>
              Try the example project
            </button>
          </Empty>
          <CaptureHelp />
        </div>
      )}
      {project.data && project.data.project.id === (preview ? "example" : current?.id) && (
        <Workspace key={project.data.project.id} data={project.data} model={model} shell={shell} />
      )}
      <DirectoryDialogs model={model} shell={shell} />
    </div>
  )
}
function CaptureHelp({ name }: { name?: string | null }) {
  const option = name ? "--project='" + name.replaceAll("'", "'\\''") + "' " : ""
  return (
    <div className="pj-capture">
      <h3>Record from the terminal</h3>
      <p>
        Run the wrapper in the working directory. Replace WORKER and COMMAND with the worker name and the
        command you normally use.
      </p>
      <pre>python3 /path/to/faultrec.py run --agent WORKER {option}-- COMMAND</pre>
      <small>
        The wrapper observes the command you start. Work outside the recorder needs a hook or an imported
        session.
      </small>
    </div>
  )
}

function Workspace({ data, model, shell }: Props & { data: View }) {
  const { project, stats } = data
  const { panel, setPanel: go } = model
  const [meter, setMeter] = useState<TeacherUsage>({
    questions: 0,
    reused: 0,
    input: 0,
    output: 0,
    reports: 0,
  })
  const [teacher, setTeacher] = useState<string | null>(null)
  const [editor, setEditor] = useState<{ section?: Section; pin?: string } | null>(null)
  const { events, request } = useCitations(data, shell.notify)
  const [searching, showSearch] = useState(false)
  const maps = useMemo(
    () => ({
      runs: new Map(data.runs.map((r) => [r.id, r])),
      nodes: new Map(data.graph.nodes.map((n) => [n.id, n])),
    }),
    [data],
  )
  const unassigned = project.id === "unassigned"
  const readOnly = project.origin === "example"
  const ask = (id?: string) => setTeacher(id ?? "")
  const edit = (section?: Section, pin?: string) => setEditor({ section, pin })
  function open(event: Evidence) {
    const run = event && maps.runs.get(event.run)
    if (!run || !event) return
    model.setBack(true)
    shell.open(run, readOnly ? "example" : "personal", event.event_id)
  }
  const parent = useRef<HTMLDivElement>(null)
  useEffect(() => {
    parent.current?.scrollTo({ top: 0 })
  }, [panel.tab, panel.section])
  useEffect(() => {
    function openSearch(e: KeyboardEvent) {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "f" &&
        !document.querySelector('[role="dialog"]')
      ) {
        e.preventDefault()
        showSearch(true)
      }
    }
    window.addEventListener("keydown", openSearch)
    return () => window.removeEventListener("keydown", openSearch)
  }, [])
  const selected = panel.tab
  return (
    <ProjectContext.Provider value={{ ...maps, events, request, data, go, open, ask, edit, shell }}>
      <Tabs.Root
        className="pj-root"
        value={tabId(selected)}
        onValueChange={(id) => {
          const tab = tabs.find((label) => tabId(label) === id)
          if (tab) go({ tab })
        }}
      >
        <header className="pj-head">
          <div className="pj-heading">
            <div className="pj-name">
              <div>
                <h1 title={project.name}>{project.name}</h1>
                <IconButton
                  icon={ChevronDown}
                  title="Switch project"
                  onClick={() => model.show("choose")}
                />
                {!unassigned && !readOnly && (
                  <IconButton
                    icon={Settings2}
                    title="Project settings"
                    onClick={() => model.show("settings")}
                  />
                )}
              </div>
              <p>
                <span>{origins[project.origin]}</span>
                <span>{count(stats.sessions, "session")}</span>
                {project.modified !== null && <span>Updated {date(project.modified)}</span>}
              </p>
            </div>
            <div className="pj-actions">
              <IconButton
                title="Search project evidence"
                icon={Search}
                onClick={() => showSearch(true)}
              />
              {!readOnly && (
                <button
                  className="btn"
                  aria-label="Manage sessions"
                  title="Manage sessions"
                  onClick={() => model.show("sessions")}
                >
                  <ArrowLeftRight size={15} />
                  <span>Manage sessions</span>
                </button>
              )}
              <button
                className="btn primary"
                aria-label="Ask teacher"
                onClick={() => ask(panel.node)}
                aria-expanded={teacher !== null}
              >
                <MessageCircleQuestion size={16} />
                Ask teacher
              </button>
            </div>
          </div>
          <div className="pj-tabbar">
            <Tabs.List className="pj-tabs" aria-label="Project pages">
              {tabs.map((tab) => (
                <Tabs.Trigger value={tabId(tab)} key={tab}>
                  {tab}
                  {tab === "Sections" && !!data.sections.length && <small>{data.sections.length}</small>}
                </Tabs.Trigger>
              ))}
            </Tabs.List>
            {!unassigned && !readOnly && (
              <button
                className="text-button pj-new"
                aria-label="New section"
                title="New section"
                onClick={() => edit()}
              >
                <Plus size={15} />
                <span>New section</span>
              </button>
            )}
          </div>
        </header>
        <div className="pj-body">
          <Tabs.Content key={selected} className="pj-scroll" ref={parent} value={tabId(selected)}>
            <div className={`pj-content is-${selected.toLowerCase().split(" ")[0]}`}>
              {unassigned && (
                <div className="pj-notice">
                  These sessions have no project label. Use Manage sessions to group related work before
                  comparing it.
                </div>
              )}
              {!stats.sessions && selected === "Overview" ? (
                <section className="pj-card pj-no-runs">
                  <Empty icon={FolderGit2} title="Add a session">
                    <p>
                      Move a recording here or capture a new run. Once evidence arrives, the summary and
                      graph will update automatically.
                    </p>
                    <button className="btn" onClick={() => model.show("sessions")}>
                      Choose sessions
                    </button>
                  </Empty>
                  <CaptureHelp name={project.recording_label} />
                </section>
              ) : selected === "Overview" ? (
                <Overview />
              ) : selected === "Study" ? (
                <StudyView />
              ) : selected === "Knowledge graph" ? (
                <KnowledgeGraph selected={panel.node} />
              ) : selected === "Trajectories" ? (
                <Trajectories panel={panel} />
              ) : selected === "Usage" ? (
                <UsageDashboard teacher={meter} selected={panel.run} />
              ) : (
                <Sections selected={panel.section} />
              )}
            </div>
          </Tabs.Content>
          <Teacher
            onMeter={setMeter}
            focus={teacher}
            close={() => setTeacher(null)}
            clearFocus={() => setTeacher("")}
          />
        </div>
      </Tabs.Root>
      {searching && <SearchProject close={() => showSearch(false)} />}
      {editor && <SectionDialog {...editor} close={() => setEditor(null)} />}
    </ProjectContext.Provider>
  )
}
