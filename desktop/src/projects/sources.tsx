import { useEffect, useMemo, useRef, useState } from "react"
import { Search } from "lucide-react"
import { api, useRequest } from "../api"
import { Modal, State } from "../ui"
import { EventButton, useProject } from "./context"
import { projectRef, sessionLabel, type Evidence, type View } from "./types"

export function useDebounced(value: string) {
  const [query, set] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => set(value), 220)
    return () => clearTimeout(t)
  }, [value])
  return query
}

// Batch the citations visible in one render into a bounded number of IPC calls.
export function useCitations(data: View, notify: (message: string) => void) {
  const [extra, add] = useState<{ view: View; events: Evidence[] } | null>(null)
  const latest = useRef(data)
  latest.current = data
  const events = useMemo(
    () =>
      new Map([...data.evidence, ...(extra?.view === data ? extra.events : [])].map((e) => [e.id, e])),
    [extra, data],
  )
  const request = useMemo(() => {
    const sent = new Set(data.evidence.map((e) => e.id))
    const pending: string[] = []
    return (ref: string) => {
      if (sent.has(ref)) return
      sent.add(ref)
      pending.push(ref)
      if (pending.length !== 1) return
      queueMicrotask(async () => {
        while (pending.length && latest.current === data) {
          const refs = pending.splice(0, 100)
          try {
            const result = await api<{ events: Evidence[] }>({
              op: "project_sources",
              ...projectRef(data.project),
              refs,
            })
            if (latest.current === data)
              add((old) => ({
                view: data,
                events: [...(old?.view === data ? old.events : []), ...result.events],
              }))
          } catch {
            if (latest.current === data) notify("A source has changed. Refresh this project.")
          }
        }
      })
    }
  }, [data, notify])
  return { events, request }
}

type Hit = Evidence & { excerpt: string }
export function SearchProject({ close }: { close: () => void }) {
  const { data, runs } = useProject()
  const [input, set] = useState("")
  const [limit, expand] = useState(12)
  const query = useDebounced(input.trim())
  const valid = /[\p{L}\p{N}]/u.test(query)
  const hits = useRequest<{ matches: Hit[] }>(
    valid ? { op: "project_search", ...projectRef(data.project), query, limit } : null,
    data.study.fingerprint,
  )
  return (
    <Modal
      title="Search project evidence"
      wide
      description="Search the visible event text in this project. Matches open the original timeline."
      onClose={close}
    >
      <div className="field">
        <Search size={16} />
        <input
          data-initial-focus
          aria-label="Search this project"
          value={input}
          maxLength={600}
          onChange={(e) => {
            set(e.target.value)
            expand(12)
          }}
          placeholder="File, warning, check or phrase…"
        />
      </div>
      <State error={hits.error} busy={hits.busy} onRetry={hits.refresh} />
      {hits.data && query === input.trim() && (
        <div className="pj-source-list pj-search-results">
          {hits.data.matches.map((e) => {
            const run = runs.get(e.run)
            return (
              run && (
                <EventButton key={e.id} id={e.id} row={e} className="pj-source">
                  <span className={`pj-num lvl-${e.level}`}>#{e.number}</span>
                  <span className="pj-source-copy">
                    <small>
                      {sessionLabel(run)} · {e.kind.replaceAll("_", " ")}
                    </small>
                    <span>{e.excerpt}</span>
                  </span>
                </EventButton>
              )
            )
          })}
          {!hits.data.matches.length && <p>No matching source events.</p>}
          {hits.data.matches.length === limit &&
            (limit < 40 ? (
              <button className="text-button" onClick={() => expand(40)}>
                Show more matches
              </button>
            ) : (
              <small>Showing the first 40 matches. Add a word to narrow the search.</small>
            ))}
        </div>
      )}
    </Modal>
  )
}
