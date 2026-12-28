import React, { useEffect, useRef, useState } from "react"
import { createRoot } from "react-dom/client"
import {
  Activity,
  ArrowLeft,
  BookOpen,
  BookmarkCheck,
  Box,
  ChevronDown,
  ChevronRight,
  Database,
  FileJson,
  FlaskConical,
  FolderOpen,
  Folders,
  GraduationCap,
  HardDrive,
  Import,
  Layers3,
  LockKeyhole,
  Menu,
  PanelLeft,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Terminal,
  X,
} from "lucide-react"

import {
  api,
  at,
  date,
  locations,
  native,
  shorten,
  useRequest,
  type Anchor,
  type Destination,
  type Entry,
  type List,
  type Page,
  type Ref,
  type Scope,
  type Session,
  type Shell,
} from "./api"
import { CopyButton, Empty, IconButton, Modal, Pages, State, useAction } from "./ui"
import { Timeline } from "./timeline"
import { Directory, Sandbox, SandboxPrivacy } from "./sandbox"
import { useSandbox } from "./use-sandbox"
import { useProjects } from "./projects/use-projects"
import { ProjectDirectory } from "./projects/directory"
import logo from "../app-icon.svg"
import "./fonts/font.css"
import "./style.css"
import "./workspace.css"
import "./projects/projects.css"

const Projects = React.lazy(async () => ({ default: (await import("./projects/workspace")).Projects }))
const Tools = React.lazy(async () => ({ default: (await import("./tools")).Tools }))

const links: { name: Page; icon: typeof Activity }[] = [
  { name: "Projects", icon: Folders },
  { name: "Sessions", icon: Layers3 },
  { name: "Fault ledger", icon: BookOpen },
  { name: "Reviews", icon: BookmarkCheck },
  { name: "Sandbox", icon: Box },
  { name: "Practice", icon: GraduationCap },
  { name: "Studies", icon: FlaskConical },
  { name: "Harness", icon: Settings2 },
]
const demo: Ref = { agent: "example", run_id: "example" }
function Navigation({ page, navigate }: { page: Page; navigate: (page: Page) => void }) {
  const [folded, fold] = useState(() =>
    [0, 1].map((index) => localStorage.getItem("empeiria.group." + index) === "closed"),
  )
  return (
    <nav aria-label="Workspace">
      {["Workspace", "Learning and tools"].map((group, index) => (
        <div key={group} className="nav-group">
          <button
            className="nav-disclosure"
            aria-expanded={!folded[index]}
            onClick={() => {
              localStorage.setItem("empeiria.group." + index, folded[index] ? "open" : "closed")
              fold(folded.map((v, i) => (index === i ? !v : v)))
            }}
          >
            {group}
            <ChevronDown size={13} />
          </button>
          {!folded[index] &&
            links.slice(index * 4, index * 4 + 4).map(({ name, icon: Icon }) => (
              <button
                key={name}
                aria-current={page === name ? "page" : undefined}
                className="nav-item"
                onClick={() => navigate(name)}
              >
                <Icon size={16} />
                {name}
              </button>
            ))}
        </div>
      ))}
    </nav>
  )
}

function App() {
  const [page, setPage] = useState<Page>(() => {
    if ("__EMPEIRIA_SANDBOX__" in window && window.__EMPEIRIA_SANDBOX__ === true) return "Sandbox"
    if ("__EMPEIRIA_STUDIES__" in window && window.__EMPEIRIA_STUDIES__ === true) return "Studies"
    if (
      ("__EMPEIRIA_PROJECTS__" in window && window.__EMPEIRIA_PROJECTS__ === true) ||
      (import.meta.env.DEV && new URLSearchParams(window.location.search).has("projects"))
    )
      return "Projects"
    return "Sessions"
  })
  const [scope, setScope] = useState<Scope>("personal")
  const [target, setTarget] = useState<Ref | null>(null)
  const [revision, setRevision] = useState(0)
  const [anchor, setAnchor] = useState<Anchor | null>(null)
  const [modal, setModal] = useState<"sessions" | "import" | "profile" | "capture" | null>(null)
  const [search, setSearch] = useState("")
  const [offset, setOffset] = useState(0)
  const [expanded, setExpanded] = useState(false)
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("empeiria.sidebar") === "closed")
  const [notice, setNotice] = useState("")
  const [who, setWho] = useState(() => localStorage.getItem("reviewer") || "reader")
  const [alias, setAlias] = useState(who)
  const onProjects = page === "Projects"
  const showRecent = page !== "Sandbox" && page !== "Studies" && !onProjects
  const list = useRequest<List>(
    showRecent || modal === "sessions" ? { op: "list", scope } : null,
    revision,
  )
  const personalEmpty = scope === "personal" && list.data?.runs.length === 0
  const exampleList = useRequest<List>(personalEmpty ? { op: "list", scope: "example" } : null, revision)
  const effective = personalEmpty ? "example" : scope
  const selected = target ?? list.data?.runs[0] ?? (personalEmpty ? demo : null)
  const ref = selected ? { agent: selected.agent, run_id: selected.run_id } : null
  const view = useRequest<Session>(
    ref && page === "Sessions" ? { op: "inspect", scope: effective, ...ref } : null,
    revision,
  )
  const onSessions = page === "Sessions"
  const sandbox = useSandbox(page === "Sandbox", revision, refresh)
  const projects = useProjects(onProjects, revision)
  const { pending, perform } = useAction(setNotice)
  const input = useRef<HTMLInputElement>(null)

  function navigate(next: Page) {
    setPage(next)
    setExpanded(false)
  }
  function refresh() {
    setRevision((r) => r + 1)
  }
  function open(entry: Ref, name: Scope, target?: Destination) {
    setScope(name)
    setTarget({ run_id: entry.run_id, agent: entry.agent })
    setModal(null)
    navigate("Sessions")
    setAnchor(target ? { target, seq: Date.now() } : null)
  }
  function changeScope(name: Scope) {
    setTarget(null)
    setAnchor(null)
    setScope(name)
    setOffset(0)
    setSearch("")
    navigate("Sessions")
  }
  function showSessions() {
    setOffset(0)
    setSearch("")
    setModal("sessions")
  }
  const shell: Shell = { scope, who, revision, navigate, open, refresh, notify: setNotice }

  useEffect(() => {
    if (!notice) return
    const id = setTimeout(() => setNotice(""), 4200)
    return () => clearTimeout(id)
  }, [notice])
  useEffect(() => {
    function handle(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault()
        if (document.querySelector('[role="dialog"]')) return
        if (onProjects) projects.show("choose")
        else showSessions()
      }
      if (e.key === "Escape") setExpanded(false)
    }
    addEventListener("keydown", handle)
    return () => removeEventListener("keydown", handle)
  }, [onProjects, projects.show])

  async function importFile(file: File) {
    if (file.size > 8 * 1024 * 1024)
      throw new Error("Use faultrec.py import-atif for files larger than 8 MiB.")
    const result = await api<Ref[]>({ op: "import", text: await file.text() })
    if (!result.length) throw new Error("No session found in this file.")
    refresh()
    open(result[0], "personal")
    setNotice("Imported " + result.length + (result.length === 1 ? " session" : " sessions"))
  }

  const matches = (list.data?.runs ?? []).filter((e) =>
    (e.agent + " " + e.run_id).toLowerCase().includes(search.trim().toLowerCase()),
  )
  const start = offset >= matches.length ? 0 : offset
  const nav = (
    <>
      <div className="brand">
        <img src={logo} alt="" width="28" height="28" />
        Empeiria
        <IconButton
          title="Close menu"
          className="phone ml-auto"
          icon={X}
          onClick={() => setExpanded(false)}
        />
      </div>
      <Navigation page={page} navigate={navigate} />
      {onProjects ? (
        <ProjectDirectory model={projects} close={() => setExpanded(false)} />
      ) : page === "Sandbox" ? (
        <Directory
          model={sandbox}
          pick={(id) => {
            sandbox.choose(id)
            setExpanded(false)
          }}
        />
      ) : (
        showRecent && (
          <div className="side-group">
            <div className="side-head">
              <span>Recent sessions</span>
              <IconButton icon={Search} title="Find session (Ctrl+K)" onClick={showSessions} />
            </div>
            <div className="recent">
              {(list.data?.runs ?? []).slice(0, 5).map((entry) => (
                <button
                  key={entry.agent + entry.run_id}
                  className={
                    "recent-entry " +
                    (onSessions && ref?.run_id === entry.run_id && ref.agent === entry.agent
                      ? "active"
                      : "")
                  }
                  onClick={() => open(entry, scope)}
                >
                  <Terminal size={15} />
                  <span>
                    <strong>{entry.agent}</strong>
                    <small>{shorten(entry.run_id)}</small>
                  </span>
                  <ChevronRight className="point" size={14} />
                </button>
              ))}
              {personalEmpty && (
                <button className="recent-entry active" onClick={() => navigate("Sessions")}>
                  <Terminal size={16} />
                  <span>Example session</span>
                </button>
              )}
            </div>
            <button className="side-all" onClick={showSessions}>
              Browse sessions <span>Ctrl K</span>
            </button>
          </div>
        )
      )}
      <div className="side-end">
        <button className="side-link" onClick={() => setModal("capture")}>
          <Plus size={17} />
          Record a run
        </button>
        <button
          className="profile"
          onClick={() => {
            setAlias(who)
            setModal("profile")
          }}
        >
          <HardDrive size={17} />
          <span>
            <strong>{native ? "Local workspace" : "Example workspace"}</strong>
            <small>{who}</small>
          </span>
          <ChevronDown size={15} />
        </button>
      </div>
    </>
  )
  return (
    <div className={"app " + (collapsed ? "collapsed " : "") + (expanded ? "expanded " : "")}>
      {expanded && (
        <button
          className="drawer-overlay"
          aria-label="Close navigation"
          onClick={() => setExpanded(false)}
        />
      )}
      <aside className="sidebar" aria-label="Workspace navigation">
        {nav}
      </aside>
      <main>
        <header className="topbar">
          <IconButton
            icon={Menu}
            title="Navigation"
            className="phone"
            onClick={() => setExpanded(true)}
          />
          <IconButton
            icon={PanelLeft}
            title={collapsed ? "Show sidebar" : "Hide sidebar"}
            className="desk"
            onClick={() => {
              localStorage.setItem("empeiria.sidebar", collapsed ? "open" : "closed")
              setCollapsed(!collapsed)
            }}
          />
          <div className={"crumbs" + (onProjects ? " pj-crumbs" : "")}>
            <button
              onClick={
                onProjects
                  ? () => projects.show("choose")
                  : onSessions
                    ? showSessions
                    : () => navigate("Sessions")
              }
            >
              {onProjects ? "Projects" : onSessions ? "Sessions" : "Faultbook"}
            </button>
            <ChevronRight size={14} />
            <span className="strong">
              {onProjects
                ? projects.panel.tab
                : onSessions
                  ? effective === "example"
                    ? "Inventory import"
                    : (ref?.agent ?? locations[scope])
                  : page}
            </span>
            {onSessions && ref && effective !== "example" && (
              <>
                <span className="run-id">{shorten(ref.run_id)}</span>
                <CopyButton title="Copy run ID" value={ref.run_id} onError={setNotice} />
              </>
            )}
          </div>
          <div className="top-actions">
            {page === "Studies" ? (
              <button className="btn" onClick={refresh}>
                <RefreshCw size={14} />
                Update
              </button>
            ) : (
              <IconButton
                icon={RefreshCw}
                title="Refresh data"
                className={list.busy ? "spin" : ""}
                onClick={() => {
                  refresh()
                  setNotice("Refreshing local evidence")
                }}
              />
            )}
            {onProjects && projects.preview ? (
              <button
                className="btn"
                onClick={() => {
                  projects.example(false)
                  if (scope === "example") {
                    setScope("personal")
                    setTarget(null)
                    setAnchor(null)
                  }
                }}
              >
                <ArrowLeft size={15} />
                Exit example
              </button>
            ) : onProjects ? (
              <button className="btn" aria-label="New project" onClick={() => projects.show("create")}>
                <Plus size={15} />
                New project
              </button>
            ) : onSessions && projects.back ? (
              <button className="btn" aria-label="Back to project" onClick={() => navigate("Projects")}>
                <ArrowLeft size={14} />
                Back to project
              </button>
            ) : page === "Sandbox" ? (
              <SandboxPrivacy model={sandbox} />
            ) : (
              showRecent && (
                <button className="btn secondary import" onClick={() => setModal("import")}>
                  <Import size={15} /> Import<span> ATIF</span>
                </button>
              )
            )}
          </div>
        </header>
        {onSessions ? (
          <div className="work">
            <State busy={list.busy || view.busy} error={list.error || view.error} onRetry={refresh} />
            {view.data && (
              <Timeline
                key={effective + view.data.agent + view.data.run_id}
                run={view.data}
                scope={effective}
                categories={list.data?.categories ?? []}
                shell={shell}
                anchor={anchor}
                external={
                  effective === "example" && Boolean((personalEmpty ? exampleList : list).data?.external)
                }
              />
            )}
            {!ref && list.data && (
              <Empty icon={FolderOpen} title={"No runs in " + locations[scope]}>
                <button className="btn" onClick={showSessions}>
                  Choose collection
                </button>
              </Empty>
            )}
          </div>
        ) : onProjects ? (
          <React.Suspense fallback={<State busy={true} />}>
            <Projects model={projects} shell={shell} />
          </React.Suspense>
        ) : page === "Sandbox" ? (
          <Sandbox model={sandbox} shell={shell} />
        ) : (
          <React.Suspense fallback={<State busy={true} />}>
            <Tools key={page + ":" + who + ":" + scope} page={page} shell={shell} />
          </React.Suspense>
        )}
      </main>
      {modal === "sessions" && (
        <Modal title="Browse sessions" wide onClose={() => setModal(null)}>
          <div className="selector-bar">
            <select
              aria-label="Session collection"
              value={scope}
              onChange={(e) => changeScope(e.target.value as Scope)}
            >
              {Object.entries(locations).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <label className="field">
              <Search size={16} />
              <input
                type="search"
                autoFocus
                placeholder="Agent or run ID"
                aria-label="Search sessions"
                value={search}
                onChange={(e) => {
                  setOffset(0)
                  setSearch(e.target.value)
                }}
              />
            </label>
          </div>
          <div className="dialog-list" key={start}>
            <State busy={list.busy} error={list.error} />
            {list.data && !matches.length && <p>No matching sessions in this collection.</p>}
            {matches.slice(start, start + 100).map((entry: Entry) => (
              <button
                className="browse-row"
                key={entry.agent + entry.run_id}
                onClick={() => open(entry, scope)}
              >
                <Terminal size={16} />
                <strong>{entry.agent}</strong>
                <code>{shorten(entry.run_id)}</code>
                <span>{entry.capture}</span>
                <time>
                  {date(entry.modified)} · {at(entry.modified).slice(0, 8)}
                </time>
              </button>
            ))}
          </div>
          {list.data && (
            <div className="section-line session-pages">
              <span className="hint">
                {matches.length} matching {matches.length === 1 ? "run" : "runs"} · UTC
              </span>
              <Pages name="sessions" offset={start} total={matches.length} size={100} move={setOffset} />
            </div>
          )}
        </Modal>
      )}
      {modal === "profile" && (
        <Modal title="Local workspace" onClose={() => setModal(null)}>
          <p className="notice-row">
            <LockKeyhole size={17} />
            Session files and labels stay on this device. Reviewer aliases separate work but do not
            secure it from other users of this account.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (!/^[\w-]{1,48}$/.test(alias))
                return setNotice("Use 1–48 letters, digits, hyphens or underscores.")
              setWho(alias)
              localStorage.setItem("reviewer", alias)
              setModal(null)
              setNotice("Reviewer updated")
            }}
          >
            <label className="stack">
              Reviewer alias
              <input required value={alias} onChange={(e) => setAlias(e.target.value)} maxLength={48} />
            </label>
            <div className="modal-actions">
              <button className="btn primary" type="submit">
                Save reviewer
              </button>
            </div>
          </form>
        </Modal>
      )}
      {modal === "import" && (
        <Modal
          title="Import an ATIF session"
          description="Choose an uncompressed ATIF 1.8 or 2.0 file. Empeiria reads the supplied session locally and ignores external references."
          onClose={() => setModal(null)}
        >
          <input
            ref={input}
            hidden
            type="file"
            accept=".json,.jsonl,.ndjson,.atif"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) perform(() => importFile(f))
              e.target.value = ""
            }}
          />
          <button className="file-zone" disabled={pending} onClick={() => input.current?.click()}>
            <FileJson size={29} />
            <strong>{pending ? "Importing…" : "Select a file"}</strong>
            <span>JSON or JSONL up to 8 MiB</span>
          </button>
          <p className="notice-row">
            <ShieldCheck size={16} />
            Only import traces you have permission to use. Automatic redaction can miss private data.
          </p>
        </Modal>
      )}
      {modal === "capture" && (
        <Modal
          title="Record a run"
          description="Run this in your Empeiria checkout. Replace NAME and COMMAND with your agent label and non-interactive command."
          onClose={() => setModal(null)}
        >
          <div className="copy-line">
            <code>python3 faultrec.py run --agent NAME -- COMMAND</code>
            <CopyButton value="python3 faultrec.py run --agent NAME -- COMMAND" onError={setNotice} />
          </div>
          <p className="notice-row">
            <Database size={16} />
            The wrapper stores redacted output and the process exit under ~/.fault-ledger. Reload the
            session list afterward.
          </p>
          <h3>Try the recorder here</h3>
          <p>
            Record a local Python check with seven rows instead of eight. It deliberately exits with code
            3. No agent or API key is needed.
          </p>
          <div className="modal-actions">
            <button
              className="btn secondary"
              disabled={pending}
              onClick={() => {
                changeScope("personal")
                setModal(null)
                refresh()
              }}
            >
              Refresh sessions
            </button>
            <button
              className="btn primary"
              disabled={pending}
              onClick={() =>
                perform(async () => {
                  const entry = await api<Ref>({ op: "sample_capture", scope: "personal" })
                  refresh()
                  open(entry, "personal")
                  setNotice("Sample recorded. The check exited with code 3.")
                })
              }
            >
              {pending ? "Recording…" : "Record sample check"}
            </button>
          </div>
        </Modal>
      )}
      {notice && (
        <div role="status" className="toast">
          <span>{notice}</span>
          <IconButton title="Dismiss" icon={X} onClick={() => setNotice("")} />
        </div>
      )}
    </div>
  )
}
createRoot(document.getElementById("root")!).render(<App />)
