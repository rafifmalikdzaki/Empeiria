import { useState, type FormEvent } from "react"
import { ChevronRight, SquarePlay, Folder, FolderGit2, Inbox, Search } from "lucide-react"
import { api, date, shorten, useRequest, type Shell } from "../api"
import { CopyButton, IconButton, Modal, Pages, State } from "../ui"
import { count, origin, type Members, type Project } from "./types"
import type { ProjectsModel } from "./use-projects"

function ProjectIcon({ item }: { item: Project }) {
  const Icon = item.origin === "git" ? FolderGit2 : item.origin === "unassigned" ? Inbox : Folder
  return <Icon size={17} />
}

export function ProjectDirectory({ model, close }: { model: ProjectsModel; close: () => void }) {
  return (
    <div className="side-group pj-side">
      <div className="side-head">
        <span>My projects</span>
        <IconButton
          title="Find project"
          icon={Search}
          onClick={() => {
            close()
            model.show("choose")
          }}
        />
      </div>
      <div className="recent">
        {model.items.slice(0, 12).map((p) => (
          <button
            key={p.id}
            title={origin(p)}
            aria-current={model.current?.id === p.id ? "page" : undefined}
            className={"pj-folder " + (model.current?.id === p.id ? "is-active" : "")}
            onClick={() => {
              model.select(p.id)
              close()
            }}
          >
            <ProjectIcon item={p} />
            <strong>
              <span className="sr-only">Open project </span>
              {p.name}
            </strong>
            <small>
              {p.sessions}
              <span className="sr-only">{p.sessions === 1 ? " session" : " sessions"}</span>
            </small>
          </button>
        ))}
      </div>
      <button
        className={"side-all pj-example" + (model.preview ? " is-active" : "")}
        onClick={() => {
          model.example(true)
          close()
        }}
      >
        <SquarePlay size={15} /> Explore example
      </button>
      {model.items.length > 12 && (
        <button
          className="side-all"
          onClick={() => {
            close()
            model.show("choose")
          }}
        >
          All projects <ChevronRight size={15} />
        </button>
      )}
    </div>
  )
}
function Match({
  query,
  set,
  placeholder,
}: {
  query: string
  set: (value: string) => void
  placeholder: string
}) {
  return (
    <div className="field">
      <Search size={15} />
      <input
        data-initial-focus
        aria-label={placeholder}
        placeholder={placeholder}
        value={query}
        onChange={(e) => set(e.target.value)}
      />
    </div>
  )
}
function Choose({ model }: { model: ProjectsModel }) {
  const [query, set] = useState("")
  const results = model.items.filter((p) =>
    (p.name + " " + p.id).toLowerCase().includes(query.toLowerCase().trim()),
  )
  return (
    <Modal title="Switch project" onClose={() => model.show(null)}>
      <div className="pj-form">
        <Match query={query} set={set} placeholder="Search projects" />
        <div className="dialog-list">
          {results.map((p) => (
            <button key={p.id} className="pj-select-row" onClick={() => model.select(p.id)}>
              <ProjectIcon item={p} />
              <span>
                <strong>{p.name}</strong>
                <small>{origin(p)}</small>
              </span>
              <small>{count(p.sessions, "session")}</small>
            </button>
          ))}
          {!results.length && <p>No matching projects.</p>}
        </div>
        <button className="btn" onClick={() => model.show("create")}>
          Create a project
        </button>
      </div>
    </Modal>
  )
}

function NameForm({ model, shell }: { model: ProjectsModel; shell: Shell }) {
  const [editing] = useState(() => (model.dialog === "settings" ? model.current : null))
  const [name, setName] = useState(editing?.name ?? "")
  const [error, setError] = useState("")
  const [saving, setSaving] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!name.trim() || saving) return
    setSaving(true)
    try {
      const p = await api<Project>(
        editing
          ? { op: "project_rename", project: editing.id, version: editing.version, name }
          : { op: "project_create", name },
      )
      model.saved(p.id)
      shell.notify(editing ? "Project renamed" : "Project created")
    } catch {
      setError(
        "Use a distinct project name without paths or credentials. Reopen if the project changed elsewhere.",
      )
    } finally {
      setSaving(false)
    }
  }
  return (
    <Modal title={editing ? "Project settings" : "New project"} onClose={() => model.show(null)}>
      <form className="pj-form" onSubmit={submit}>
        <label>
          Project name
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
            placeholder="Inventory importer"
          />
        </label>
        {editing ? (
          <>
            <div className="pj-key">
              <code>{editing.id}</code>
              <CopyButton title="Copy project ID" value={editing.id} onError={shell.notify} />
            </div>
            <small>
              {origin(editing)}. Renaming changes the display name. The original recording identity stays
              the same.
              {editing.recording_label && (
                <>
                  {" "}
                  Record new sessions with the label <strong>{editing.recording_label}</strong>.
                </>
              )}
            </small>
          </>
        ) : (
          <small>
            Move existing sessions here or record new ones with this project label. Git checkouts appear
            automatically after their first recorded run.
          </small>
        )}
        {error && <div role="alert">{error}</div>}
        <div className="modal-actions">
          <button className="btn" type="button" onClick={() => model.show(null)}>
            Cancel
          </button>
          <button className="btn primary" disabled={!name.trim() || saving || name === editing?.name}>
            {editing ? "Save name" : "Create project"}
          </button>
        </div>
      </form>
    </Modal>
  )
}

function Move({ model, shell }: { model: ProjectsModel; shell: Shell }) {
  const members = useRequest<Members>({ op: "project_members" })
  const [query, setQuery] = useState("")
  const [selected, select] = useState<string[]>([])
  const [dest, choose] = useState(() =>
    model.current?.id === "unassigned"
      ? (model.items.find((p) => p.id !== "unassigned")?.id ?? "")
      : model.current?.id,
  )
  const [offset, move] = useState(0)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState("")
  const items = members.data?.sessions ?? []
  const projects = new Map(model.items.map((p) => [p.id, p]))
  const filtered = items.filter((m) =>
    [m.agent, m.run_id, m.capture, projects.get(m.project)?.name]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  )
  const slice = filtered.slice(offset, offset + 30)
  async function save() {
    if (!members.data || !dest || saving || !selected.length) return
    setSaving(true)
    try {
      await api({ op: "project_move", project: dest, sessions: selected, version: members.data.version })
      model.saved(dest === "auto" ? undefined : dest)
      shell.notify(
        dest === "auto" ? "Automatic grouping restored" : count(selected.length, "session") + " moved",
      )
    } catch {
      setError("Assignments changed or a session is unavailable. Reopen this list and try again.")
    } finally {
      setSaving(false)
    }
  }
  return (
    <Modal
      wide
      title="Manage sessions"
      description="Select recordings from any local project. Moving a session leaves its trace unchanged."
      onClose={() => model.show(null)}
    >
      <div className="pj-form">
        <Match
          query={query}
          set={(s) => {
            setQuery(s)
            move(0)
          }}
          placeholder="Search by worker, session or project"
        />
        <State error={members.error} busy={members.busy} onRetry={members.refresh} />
        <div className="dialog-list pj-assignment">
          {slice.map((m) => (
            <label key={m.id} className="pj-select-row">
              <input
                type="checkbox"
                checked={selected.includes(m.id)}
                onChange={() =>
                  select((prev) =>
                    prev.includes(m.id) ? prev.filter((i) => i !== m.id) : [...prev, m.id],
                  )
                }
              />
              <span>
                <strong>
                  {m.agent} · {shorten(m.run_id)}
                </strong>
                <small>
                  {m.capture} · {date(m.modified)}
                </small>
              </span>
              <span>
                <strong>{projects.get(m.project)?.name ?? "Unassigned"}</strong>
                <small>{m.manual ? "Manual" : "Automatic"}</small>
              </span>
            </label>
          ))}
          {!filtered.length && !members.busy && <p>No matching recordings.</p>}
        </div>
        <Pages name="sessions" offset={offset} total={filtered.length} size={30} move={move} />
        <label>
          Destination project
          <select value={dest ?? ""} onChange={(e) => choose(e.target.value)}>
            {!dest && (
              <option value="" disabled>
                Choose a project
              </option>
            )}
            {model.items
              .filter((p) => p.id !== "unassigned")
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.origin === "git" ? " · " + p.id.slice(-6) : ""}
                </option>
              ))}
            <option value="auto">Restore automatic grouping</option>
          </select>
        </label>
        {error && <div role="alert">{error}</div>}
        <div className="modal-actions">
          <button className="btn" onClick={() => model.show("create")}>
            Create a project
          </button>
          <button className="btn primary" onClick={save} disabled={!selected.length || !dest || saving}>
            {dest === "auto" ? "Restore grouping" : "Move " + count(selected.length, "session")}
          </button>
        </div>
      </div>
    </Modal>
  )
}

export function DirectoryDialogs({ model, shell }: { model: ProjectsModel; shell: Shell }) {
  if (model.dialog === "choose") return <Choose model={model} />
  if (model.dialog === "sessions") return <Move model={model} shell={shell} />
  if (model.dialog === "settings" || model.dialog === "create")
    return <NameForm key={model.dialog} model={model} shell={shell} />
  return null
}
