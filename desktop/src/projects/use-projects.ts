import { useEffect, useState } from "react"
import { useRequest } from "../api"
import type { Index, Panel, View } from "./types"

type Dialog = "create" | "choose" | "sessions" | "settings" | null
const preference = "empeiria.lastProject"
export function useProjects(active: boolean, revision: number) {
  const [preview, showPreview] = useState(false)
  const [tick, setTick] = useState(0)
  const [picked, setPicked] = useState(() => localStorage.getItem(preference))
  const [panel, setPanel] = useState<Panel>({ tab: "Overview" })
  const [dialog, show] = useState<Dialog>(null)
  const [back, setBack] = useState(false)
  const list = useRequest<Index>(active ? { op: "projects" } : null, `${tick}.${revision}`)
  const items = list.data?.projects ?? []
  const current = preview ? undefined : (items.find((p) => p.id === picked) ?? items[0])
  // An incoming session can reorder the directory while a study or lesson is open.
  const initial = current?.id
  useEffect(() => {
    if (active && picked === null && initial) setPicked(initial)
  }, [active, picked, initial])
  const project = useRequest<View>(
    active && preview
      ? { op: "project", project: "example", scope: "example", outline: true }
      : active && current
        ? { op: "project", project: current.id, outline: true }
        : null,
    `${revision}.${current?.revision ?? list.data?.revision}`,
  )
  const refresh = () => setTick((t) => t + 1)
  useEffect(() => {
    if (!active) return
    setBack(false)
    if (preview) return
    function poll() {
      if (document.visibilityState === "visible") setTick((t) => t + 1)
    }
    const timer = setInterval(poll, 15000)
    document.addEventListener("visibilitychange", poll)
    window.addEventListener("focus", poll)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", poll)
      window.removeEventListener("focus", poll)
    }
  }, [active, preview])
  function example(enabled: boolean) {
    showPreview(enabled)
    setPanel({ tab: "Overview" })
    show(null)
  }
  function select(id: string) {
    showPreview(false)
    setPicked(id)
    localStorage.setItem(preference, id)
    setPanel({ tab: "Overview" })
    show(null)
  }
  function saved(id?: string) {
    if (id) select(id)
    show(null)
    refresh()
  }
  return {
    preview,
    example,
    list,
    items,
    project,
    current,
    panel,
    setPanel,
    select,
    show,
    dialog,
    saved,
    refresh,
    back,
    setBack,
  }
}
export type ProjectsModel = ReturnType<typeof useProjects>
