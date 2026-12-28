import * as Dialog from "@radix-ui/react-dialog"
import { useEffect, useState, type ReactNode } from "react"
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  LoaderCircle,
  X,
  AlertCircle,
  type LucideIcon,
} from "lucide-react"
import { message } from "./api"

export function IconButton({
  title,
  icon: Icon,
  className = "",
  ...props
}: { title: string; icon: LucideIcon } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={"icon-button " + className}
      title={title}
      aria-label={title}
      {...props}
    >
      <Icon size={17} />
    </button>
  )
}

export function Pages({
  name,
  offset,
  total,
  size,
  move,
}: {
  name: string
  offset: number
  total: number
  size: number
  move: (offset: number) => void
}) {
  if (total <= size) return null
  return (
    <span className="page-controls">
      <IconButton
        title={"Previous " + name}
        icon={ChevronLeft}
        disabled={offset <= 0}
        onClick={() => move(offset - size)}
      />
      <span aria-live="polite">
        {offset + 1}–{Math.min(total, offset + size)}
      </span>
      <IconButton
        title={"Next " + name}
        icon={ChevronRight}
        disabled={offset + size >= total}
        onClick={() => move(offset + size)}
      />
    </span>
  )
}

export function CopyButton({
  value,
  title = "Copy",
  onError,
}: {
  value: string
  title?: string
  onError?: (s: string) => void
}) {
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (done) {
      const id = setTimeout(() => setDone(false), 1500)
      return () => clearTimeout(id)
    }
  }, [done])
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setDone(true)
    } catch {
      const box = document.createElement("textarea")
      box.value = value
      box.setAttribute("readonly", "")
      box.style.position = "fixed"
      box.style.left = "-9999px"
      document.body.appendChild(box)
      box.select()
      try {
        if (document.execCommand("copy")) setDone(true)
        else onError?.("Select the text to copy it.")
      } finally {
        box.remove()
      }
    }
  }
  return (
    <IconButton
      title={done ? "Copied" : title}
      className={"copy " + (done ? "copied" : "")}
      icon={done ? Check : Copy}
      onClick={copy}
    />
  )
}

export function Modal({
  title,
  description,
  children,
  onClose,
  wide = false,
}: {
  title: string
  description?: string
  children: ReactNode
  onClose: () => void
  wide?: boolean
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(v) => {
        if (!v) onClose()
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="veil" />
        <Dialog.Content
          className={"modal " + (wide ? "wide" : "")}
          aria-describedby={undefined}
          onOpenAutoFocus={(e) => {
            const input =
              e.target instanceof HTMLElement
                ? e.target.querySelector<HTMLElement>("[data-initial-focus]")
                : null
            if (input) {
              e.preventDefault()
              input.focus()
            }
          }}
        >
          <div className="flexline">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close className="icon-button" aria-label="Close">
              <X size={18} />
            </Dialog.Close>
          </div>
          {description && <Dialog.Description>{description}</Dialog.Description>}
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
export function State({
  error,
  busy,
  onRetry,
}: {
  error?: string | null
  busy?: boolean
  onRetry?: () => void
}) {
  if (error)
    return (
      <div role="alert" className="state">
        <AlertCircle size={21} />
        {error}
        {onRetry && (
          <button className="btn" onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    )
  return busy ? (
    <div className="state" role="status">
      <LoaderCircle className="spin" size={19} />
      Reading local evidence…
    </div>
  ) : null
}

export function useAction(notify: (s: string) => void) {
  const [pending, setPending] = useState(false)
  async function perform(task: () => Promise<void>) {
    if (pending) return
    setPending(true)
    try {
      await task()
    } catch (e) {
      notify(message(e))
    } finally {
      setPending(false)
    }
  }
  return { pending, perform }
}
export function Heading({ title, sub, action }: { title: string; sub: string; action?: ReactNode }) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        <p className="muted">{sub}</p>
      </div>
      {action}
    </div>
  )
}
export function Empty({
  icon: Icon,
  title,
  children,
}: {
  icon: LucideIcon
  title: string
  children?: ReactNode
}) {
  return (
    <div className="empty">
      <Icon size={28} strokeWidth={1.5} />
      <h3>{title}</h3>
      {children}
    </div>
  )
}
