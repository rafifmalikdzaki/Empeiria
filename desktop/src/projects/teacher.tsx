import { useEffect, useRef, useState } from "react"
import {
  ArrowUp,
  ArrowUpRight,
  BookOpenText,
  LoaderCircle,
  LockKeyhole,
  MessageCircleQuestion,
  RotateCcw,
  X,
} from "lucide-react"
import { api } from "../api"
import { IconButton } from "../ui"
import { Message } from "../components/prompt-kit/message"
import {
  PromptInput,
  PromptInputActions,
  PromptInputTextarea,
} from "../components/prompt-kit/prompt-input"
import { Sources, useProject } from "./context"
import { projectRef, count, type Reply, type TeacherUsage } from "./types"

type Turn = {
  fingerprint: string
  mode: string
  reused?: boolean
  question: string
  focus?: string
  reply?: Reply
  error?: string
}
function Lesson({ reply: r }: { reply: Reply }) {
  return (
    <div className="pj-reply">
      <strong>Recorded evidence</strong>
      <p>{r.text}</p>
      <Sources refs={r.refs} />
      {r.principle && <p>{r.principle}</p>}
      {r.source === "model" && <small>Local model · Unverified exercise</small>}
      {r.fallback && (
        <small>
          The local model was unavailable or its reply failed validation. Showing the evidence guide.
        </small>
      )}
      <p>{r.lesson}</p>
      {r.model_refs.length > 0 && <Sources refs={r.model_refs} />}
      <div className="pj-practice">
        <strong>
          <BookOpenText size={14} />
          Try this
        </strong>
        <p>{r.practice}</p>
      </div>
    </div>
  )
}
export function Teacher({
  focus,
  close,
  clearFocus,
  onMeter,
}: {
  onMeter: (m: TeacherUsage) => void
  focus: string | null
  close: () => void
  clearFocus: () => void
}) {
  const { data, nodes } = useProject()
  const [input, write] = useState("")
  const [turns, set] = useState<Turn[]>([])
  const [busy, pending] = useState(false)
  const [mode, choose] = useState(data.teacher.local_model ? "model" : "guide")
  const node = focus ? nodes.get(focus) : undefined
  const panel = useRef<HTMLElement>(null)
  const chat = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (focus === null) return
    const prior = document.activeElement
    const current = panel.current
    current?.querySelector("textarea")?.focus({ preventScroll: true })
    return () => {
      if (prior instanceof HTMLElement && prior.isConnected && !current?.contains(prior))
        prior.focus({ preventScroll: true })
    }
  }, [focus])
  useEffect(() => {
    if (focus === null) return
    function key(e: KeyboardEvent) {
      if (e.key === "Escape" && !e.defaultPrevented && !document.querySelector('[role="dialog"]'))
        close()
    }
    document.addEventListener("keydown", key)
    return () => document.removeEventListener("keydown", key)
  }, [focus, close])
  useEffect(() => {
    const log = chat.current
    const last = log?.querySelectorAll<HTMLElement>(".pj-turn")
    const latest = last?.[last.length - 1]
    if (log && latest)
      log.scrollTop += latest.getBoundingClientRect().top - log.getBoundingClientRect().top - 12
  }, [turns, focus])
  useEffect(() => {
    const metered = turns.flatMap((t) => (!t.reused && t.reply?.usage ? [t.reply.usage] : []))
    onMeter({
      questions: turns.length,
      reused: turns.filter((t) => t.reused).length,
      input: metered.reduce((n, u) => n + u.prompt_tokens, 0),
      output: metered.reduce((n, u) => n + u.completion_tokens, 0),
      reports: metered.length,
    })
  }, [turns, onMeter])
  if (focus === null) return null
  async function send(question: string) {
    if (!question.trim() || busy) return
    const turn: Turn = {
      question: question.trim(),
      focus: node?.id,
      mode: data.teacher.local_model ? mode : "guide",
      fingerprint: data.study.fingerprint,
    }
    // A one-turn cache is private to this project, selection, mode and evidence revision.
    const last = turns.at(-1)
    if (
      last?.reply &&
      !last.reply.fallback &&
      last.mode === turn.mode &&
      last.fingerprint === turn.fingerprint &&
      last.focus === turn.focus &&
      last.question === turn.question
    ) {
      set([...turns, { ...turn, reused: true, reply: last.reply }])
      write("")
      return
    }
    const previous = turns
      .filter(
        (t) => t.fingerprint === turn.fingerprint && t.focus === turn.focus && t.reply && !t.reused,
      )
      .slice(-2)
      .map((t) => t.question)
    set([...turns, turn])
    write("")
    pending(true)
    try {
      const reply = await api<Reply>({
        op: "project_ask",
        ...projectRef(data.project),
        mode: turn.mode,
        question: turn.question,
        history: previous,
        focus: turn.focus,
      })
      set([...turns, { ...turn, reply }])
    } catch {
      set([
        ...turns,
        { ...turn, error: "Could not find the requested evidence. Refresh this project and try again." },
      ])
    } finally {
      pending(false)
    }
  }
  const starters = node
    ? ["Teach me about this item", "How can I test this independently?"]
    : [
        "What should I learn from this project?",
        data.stats.warnings ? "Why did this warning repeat?" : "What do the check results show?",
        "What did the worker leave out?",
      ]
  return (
    <section className="pj-teacher" ref={panel} aria-label="Project teacher">
      <header>
        <MessageCircleQuestion size={18} />
        <h2>Project teacher</h2>
        <IconButton
          title="Clear chat"
          icon={RotateCcw}
          disabled={busy || !turns.length}
          onClick={() => {
            set([])
            write("")
          }}
        />
        <IconButton title="Close teacher" icon={X} onClick={close} />
      </header>
      <div className="pj-discussion" ref={chat} role="log" aria-live="polite">
        {!turns.length && (
          <div className="pj-starters">
            <BookOpenText size={27} />
            <h3>Learn from {data.project.name}</h3>
            <p>
              Ask about a decision, compare a warning with the final answer or practice checking a
              result.
            </p>
            {starters.map((q) => (
              <button key={q} onClick={() => send(q)}>
                {q}
                <ArrowUpRight size={15} />
              </button>
            ))}
          </div>
        )}
        {turns.map((t, i) => (
          <div className="pj-turn" key={i}>
            {t.focus && <small>{nodes.get(t.focus)?.label}</small>}
            <Message className="bubble">{t.question}</Message>
            {t.fingerprint !== data.study.fingerprint ? (
              <small>Evidence has changed. Ask again for current sources.</small>
            ) : (
              <>
                {t.reused && <small>Same question and evidence. Reusing the previous answer.</small>}
                {t.reply && <Lesson reply={t.reply} />}
                {t.reply?.usage && !t.reused && (
                  <small title="Token counts reported by the local runtime">
                    {count(t.reply.usage.prompt_tokens, "input token")} ·{" "}
                    {count(t.reply.usage.completion_tokens, "output token")}
                  </small>
                )}
              </>
            )}
            {t.error && <p role="alert">{t.error}</p>}
          </div>
        ))}
        {turns.length > 0 && !busy && (
          <div role="group" aria-label="Follow-up questions" className="pj-next">
            {(turns.at(-1)?.focus !== node?.id
              ? starters
              : [...starters, "Which check supports the result?", "How can I verify it?"]
            )
              .filter((q) => q !== turns.at(-1)?.question)
              .slice(-2)
              .map((q) => (
                <button key={q} onClick={() => send(q)}>
                  {q}
                  <ArrowUpRight size={14} />
                </button>
              ))}
          </div>
        )}
        {busy && (
          <small className="pj-thinking">
            <LoaderCircle size={15} className="spin" />
            Reading project evidence…
          </small>
        )}
      </div>
      <div className="pj-composer">
        {node && (
          <button className="pj-focus-chip" onClick={clearFocus} title="Remove focus">
            <span>{node.label}</span>
            <X size={13} />
          </button>
        )}
        <PromptInput
          value={input}
          className="prompt p-0 shadow-none"
          isLoading={busy}
          onValueChange={write}
          maxHeight={130}
          onSubmit={() => send(input)}
        >
          <PromptInputTextarea
            className="prompt-input"
            aria-label="Ask about this project"
            placeholder="Ask about this project…"
            maxLength={1200}
          />
          <PromptInputActions className="prompt-actions">
            <span className="pj-local">
              <LockKeyhole size={12} />
              On device
            </span>
            {data.teacher.local_model ? (
              <select
                className="model"
                aria-label="Teaching mode"
                disabled={busy}
                value={mode}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="model">Local teacher</option>
                <option value="guide">Evidence guide</option>
              </select>
            ) : (
              <small className="local">Evidence guide</small>
            )}
            <button
              className="send"
              aria-label="Send question"
              disabled={busy || !input.trim()}
              onClick={() => send(input)}
            >
              <ArrowUp size={17} />
            </button>
          </PromptInputActions>
        </PromptInput>
      </div>
    </section>
  )
}
