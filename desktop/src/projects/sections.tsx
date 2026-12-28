import { useState } from "react"
import {
  ArrowLeft,
  ArrowUpRight,
  BookOpenText,
  Braces,
  ChevronRight,
  Layers,
  Pin,
  X,
} from "lucide-react"
import { api, label } from "../api"
import { IconButton } from "../ui"
import { KindIcon, useProject } from "./context"
import { CardHeading, ExitChart, Narrative, NodeList } from "./overview"
import { collections, count, type Entity, type Kind, type Section, type Surface } from "./types"
import { Modal } from "../ui"

function Layout({ surface }: { surface: Surface }) {
  const { data } = useProject()
  const map = new Map(surface.createSurface.components.map((c) => [c.id, c]))
  function render(key: string): React.ReactNode {
    const item = map.get(key)
    if (!item) return null
    switch (item.component) {
      case "Column":
      case "Row":
        return (
          <div key={key} className={"pj-layout-" + item.component.toLowerCase()}>
            {item.children.map(render)}
          </div>
        )
      case "Text":
        return (
          <div key={key} className="pj-annotation">
            <small>View author’s note</small>
            <p>{item.text}</p>
          </div>
        )
      case "Metric":
        return (
          <div key={key} className="pj-card pj-live-metric">
            <span>{label(item.metric)}</span>
            <strong>{data.stats[item.metric].toLocaleString()}</strong>
          </div>
        )
      case "ProjectSummary":
        return (
          <section key={key} className="pj-card">
            <Narrative />
          </section>
        )
      case "OutcomeChart":
        return (
          <section key={key} className="pj-card">
            <ExitChart />
          </section>
        )
      case "EvidenceList":
        return (
          <section key={key} className="pj-card">
            <CardHeading title={collections[item.kind]} />
            <NodeList
              items={data.graph.nodes.filter((n) => n.kind === item.kind)}
              compact
              limit={item.limit}
            />
          </section>
        )
    }
  }
  return <div className="pj-layout">{render("root")}</div>
}

export function SectionDialog({
  section,
  pin,
  close,
}: {
  section?: Section
  pin?: string
  close: () => void
}) {
  const { data, nodes, shell, go } = useProject()
  const [title, name] = useState(section?.title ?? "")
  const [body, write] = useState(section?.body ?? "")
  const [filter, choose] = useState(section?.filter ?? "")
  const [pins, setPins] = useState((section?.pins ?? (pin ? [pin] : [])).filter((id) => nodes.has(id)))
  const [layout, mode] = useState(!!section?.surface)
  const [source, enter] = useState(section?.surface ? JSON.stringify(section.surface, null, 2) : "")
  const [preview, setPreview] = useState<Surface | undefined>(section?.surface ?? undefined)
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState("")
  const [confirm, archive] = useState(false)
  const [find, query] = useState("")
  const ready = title.trim() && (layout ? !!preview : !!body.trim() || !!filter || !!pins.length)
  const base = { project: data.project.id, section: section?.record_id, version: section?.version ?? 0 }
  function changeDocument(json: string) {
    enter(json)
    setPreview(undefined)
    fail("")
  }
  async function perform(task: "example" | "preview" | "save" | "archive") {
    if (busy) return
    setBusy(true)
    fail("")
    try {
      if (task === "example") {
        const { example } = await api<{ example: Surface }>({ op: "project_catalog" })
        changeDocument(JSON.stringify(example, null, 2))
      } else if (task === "preview") {
        const { surface } = await api<{ surface: Surface }>({ op: "project_preview", document: source })
        setPreview(surface)
      } else if (task === "archive") {
        await api({ op: "project_archive", ...base })
        close()
        go({ tab: "Sections" })
        shell.refresh()
        shell.notify("Section archived")
      } else {
        const metadata = layout ? { document: source } : { body, filter: filter || null, pins }
        const saved = await api<Section>({ op: "project_section", ...base, ...metadata, title })
        close()
        go({ tab: "Sections", section: saved.record_id })
        shell.refresh()
        shell.notify("Section saved")
      }
    } catch {
      fail(
        task === "preview"
          ? "Use one A2UI 1.0 createSurface with the Empeiria catalog. Check IDs, component fields and child links."
          : "Check the section name and contents. If someone else made an edit, reopen this section.",
      )
    } finally {
      setBusy(false)
    }
  }
  const results = data.graph.nodes
    .filter(
      (n) =>
        n.kind !== "project" &&
        !pins.includes(n.id) &&
        n.label.toLowerCase().includes(find.toLowerCase()),
    )
    .slice(0, 8)
  return (
    <Modal wide title={section ? "Edit section" : "New section"} onClose={close}>
      <div className="pj-form">
        <label>
          Section name
          <input
            value={title}
            onChange={(e) => name(e.target.value)}
            maxLength={60}
            placeholder="Import checks"
          />
        </label>
        <div className="pj-mode">
          <button
            aria-pressed={!layout}
            onClick={() => {
              mode(false)
              fail("")
            }}
          >
            <BookOpenText size={15} />
            Note and evidence
          </button>
          <button
            aria-pressed={layout}
            onClick={() => {
              mode(true)
              fail("")
            }}
          >
            <Braces size={15} />
            A2UI
          </button>
        </div>
        {layout ? (
          <div className="pj-form">
            <small>
              Use a single A2UI 1.0 surface. The app supplies the project data. Author notes are
              unverified.
            </small>
            <label>
              Surface JSON
              <textarea
                className="pj-json"
                readOnly={busy}
                value={source}
                spellCheck={false}
                placeholder='{"version":"1.0","createSurface":{…}}'
                onChange={(e) => changeDocument(e.target.value)}
              />
            </label>
            <div className="pj-edit-row">
              <button className="text-button" onClick={() => perform("example")} disabled={busy}>
                Load example
              </button>
              <button
                className="btn"
                disabled={busy || !source.trim()}
                onClick={() => perform("preview")}
              >
                Preview layout
              </button>
            </div>
            {preview && (
              <div className="pj-preview-layout" inert>
                <Layout surface={preview} />
              </div>
            )}
          </div>
        ) : (
          <>
            <label>
              Written note
              <textarea
                value={body}
                maxLength={3000}
                placeholder="What should we investigate next?"
                onChange={(e) => write(e.target.value)}
              />
            </label>
            <label>
              Live collection
              <select value={filter} onChange={(e) => choose(e.target.value)}>
                <option value="">None</option>
                {Object.entries(collections).map(([kind, title]) => (
                  <option key={kind} value={kind}>
                    {title}
                  </option>
                ))}
              </select>
            </label>
            <small>
              Collections update as new evidence arrives. Notes stay outside the project’s recorded
              facts.
            </small>
            <details className="pj-pins" open={!!pin || !!section?.pins.length}>
              <summary>
                <Pin size={14} /> Pin graph items · {pins.length}
              </summary>
              {pins.map((id) => (
                <div className="pj-edit-row" key={id}>
                  <span>{nodes.get(id)?.label}</span>
                  <IconButton
                    title="Remove pin"
                    icon={X}
                    onClick={() => setPins((p) => p.filter((i) => i !== id))}
                  />
                </div>
              ))}
              <input
                value={find}
                placeholder="Find evidence to pin"
                aria-label="Find evidence to pin"
                onChange={(e) => query(e.target.value)}
              />
              <div className="pj-pin-options">
                {results.map((n) => (
                  <button
                    key={n.id}
                    onClick={() => setPins((prev) => [...prev, n.id])}
                    disabled={pins.length >= 50}
                  >
                    <KindIcon entity={n} />
                    <span>{n.label}</span>
                  </button>
                ))}
              </div>
            </details>
          </>
        )}
        {error && <div role="alert">{error}</div>}
        {confirm ? (
          <div className="pj-edit-row">
            <span>Archive this section? Its sources stay in the project.</span>
            <button className="btn" onClick={() => archive(false)}>
              Cancel
            </button>
            <button className="btn" disabled={busy} onClick={() => perform("archive")}>
              Confirm archive
            </button>
          </div>
        ) : (
          <div className="modal-actions">
            {section && (
              <button className="text-button pj-archive" onClick={() => archive(true)}>
                Archive section
              </button>
            )}
            <button className="btn" onClick={close}>
              Cancel
            </button>
            <button className="btn primary" disabled={!ready || busy} onClick={() => perform("save")}>
              Save section
            </button>
          </div>
        )}
      </div>
    </Modal>
  )
}

export function Sections({ selected }: { selected?: string }) {
  const { data, nodes, go, edit } = useProject()
  const section = data.sections.find((s) => s.record_id === selected)
  const kind =
    section?.filter ?? (selected && Object.hasOwn(collections, selected) ? (selected as Kind) : null)
  const pinned = section?.pins.map((id) => nodes.get(id)).filter((n): n is Entity => !!n) ?? []
  if (section || kind) {
    return (
      <div className="pj-stack">
        <div className="pj-edit-row">
          <button className="pj-link" onClick={() => go({ tab: "Sections" })}>
            <ArrowLeft size={14} />
            All sections
          </button>
          {section && (
            <button className="btn" onClick={() => edit(section)}>
              Edit section
            </button>
          )}
        </div>
        <div className="pj-section-heading">
          <h2>{section?.title ?? collections[kind!]}</h2>
          <small>
            {section?.surface ? "Custom A2UI view" : section ? "Saved section" : "Automatic collection"}
          </small>
        </div>
        {section?.body && (
          <div className="pj-card pj-note">
            <small>Written note</small>
            <p>{section.body}</p>
          </div>
        )}
        {section?.surface && <Layout surface={section.surface} />}
        {!!section?.pins.length && (
          <section className="pj-card">
            <CardHeading title="Pinned items" />
            <NodeList items={pinned} />
            {pinned.length !== section.pins.length && (
              <small>Some pinned evidence is no longer in this project.</small>
            )}
          </section>
        )}
        {kind && (
          <section className="pj-card">
            {section && <CardHeading title={collections[kind]} />}
            {kind === "explanation" && (
              <p className="pj-caption">
                Worker statements and explicit explanations from the trace. Their accuracy needs
                independent verification.
              </p>
            )}
            <NodeList items={data.graph.nodes.filter((n) => n.kind === kind)} limit={25} />
          </section>
        )}
      </div>
    )
  }
  return (
    <div className="pj-stack">
      <section className="pj-card">
        <CardHeading title="Saved sections" icon={BookOpenText} />
        {!data.sections.length && (
          <p className="pj-blank">
            Keep notes, pin related events or use an A2UI layout for a custom view of this project.
          </p>
        )}
        {data.sections.map((s) => (
          <button
            key={s.record_id}
            className="pj-item"
            onClick={() => go({ tab: "Sections", section: s.record_id })}
          >
            {s.surface ? <Braces size={18} /> : <BookOpenText size={18} />}
            <span>
              <strong>
                <span className="sr-only">Open section </span>
                {s.title}
              </strong>
              <small>
                {s.surface
                  ? "Custom A2UI layout"
                  : (s.filter ? collections[s.filter] + " · " : "") + count(s.pins.length, "pin")}
              </small>
            </span>
            <ChevronRight size={15} />
          </button>
        ))}
      </section>
      <section className="pj-card">
        <CardHeading title="Automatic collections" icon={Layers} />
        <p className="pj-caption">A collection appears when its first piece of evidence is recorded.</p>
        {data.collections.map((c) => (
          <button
            className="pj-item"
            key={c.filter}
            onClick={() => go({ tab: "Sections", section: c.filter })}
          >
            <KindIcon entity={data.graph.nodes.find((n) => n.kind === c.filter)!} />
            <span>
              <strong>{c.title}</strong>
            </span>
            <small>{count(c.items, "item")}</small>
            <ArrowUpRight size={14} />
          </button>
        ))}
      </section>
    </div>
  )
}
