import { useEffect, useRef, useState } from "react"
import {
  ArrowUp,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Code2,
  Flag,
  Layers,
  LoaderCircle,
  LockKeyhole,
  MessageSquare,
  MessageSquareText,
  ScanSearch,
  TriangleAlert,
  X,
} from "lucide-react"
import * as Tabs from "@radix-ui/react-tabs"
import {
  api,
  at,
  label,
  message,
  type Diagnostic,
  type Row,
  type Scope,
  type Session,
  type Shell,
} from "./api"
import { CopyButton, IconButton } from "./ui"
import {
  PromptInput,
  PromptInputTextarea,
  PromptInputActions,
} from "./components/prompt-kit/prompt-input"
import { Message } from "./components/prompt-kit/message"

type Tab = "summary" | "event" | "chat"
type Reply = { text: string; numbers: number[]; source: string }
type Exchange = { question: string; reply?: Reply; error?: string }

export function Inspector({
  run,
  scope,
  tab,
  setTab,
  selected,
  jump,
  external,
  shell,
  close,
  onLabel,
}: {
  run: Session
  scope: Scope
  tab: Tab
  setTab: (v: Tab) => void
  selected?: Row
  jump: (n: number) => void
  external: boolean
  shell: Shell
  close: () => void
  onLabel: () => void
}) {
  const [input, setInput] = useState("")
  const [messages, setMessages] = useState<Exchange[]>([])
  const [busy, setBusy] = useState(false)
  const [remote, setRemote] = useState(false)
  const [focus, setFocus] = useState<number | null>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const sendExample = remote && external && scope === "example"
  const answerEvent = run.sandbox
    ? run.events.find((e) => e.kind === "run_end")
    : run.events.find((e) => e.event_id === run.answer_id)
  const selectedGroup = run.groups.find((g) => selected && g.numbers.includes(selected.number))
  const total = run.groups.reduce((n, g) => n + g.numbers.length, 0)
  const description = run.groups.every((g) => g.level === "warning") ? "Warnings" : "Diagnostics"
  useEffect(() => {
    const box = scroll.current
    if (!box) return
    const last = box.querySelector(".exchange:last-child")
    box.scrollTop =
      tab === "chat" && last
        ? Math.max(
            0,
            box.scrollTop + last.getBoundingClientRect().top - box.getBoundingClientRect().top - 18,
          )
        : 0
  }, [messages, tab, selected])
  async function ask(question: string) {
    if (busy || !question.trim()) return
    const exchange = { question: question.trim() }
    setInput("")
    setRemote(false)
    setMessages([...messages, exchange])
    setBusy(true)
    setTab("chat")
    try {
      const reply = await api<Reply>({
        op: "ask",
        scope,
        agent: run.agent,
        run_id: run.run_id,
        question: exchange.question,
        focus: focus ? [focus] : undefined,
        external: sendExample,
      })
      setMessages([...messages, { ...exchange, reply }])
    } catch (e) {
      setMessages([...messages, { ...exchange, error: message(e) }])
    } finally {
      setBusy(false)
      setFocus(null)
    }
  }
  return (
    <aside className="inspector">
      <Tabs.Root className="inspector-inner" value={tab} onValueChange={(key) => setTab(key as Tab)}>
        <div className="inspector-top">
          <Tabs.List className="tabs" aria-label="Inspector">
            <Tabs.Trigger value="summary">Overview</Tabs.Trigger>
            <Tabs.Trigger value="event" disabled={!selected}>
              {selected ? "Event #" + selected.number : "Event"}
            </Tabs.Trigger>
          </Tabs.List>
          <div className="flex items-center">
            <IconButton
              icon={MessageSquare}
              title="Conversation"
              aria-pressed={tab === "chat"}
              onClick={() => setTab(tab === "chat" ? "summary" : "chat")}
            />
            <IconButton icon={X} title="Close inspector" className="mobile-inspect" onClick={close} />
          </div>
        </div>
        <div className="inspector-scroll" ref={scroll}>
          <Tabs.Content value="summary" className="overview">
            <div className="answer-block">
              <div className="subheading">
                <MessageSquareText size={16} />
                <h2>{run.sandbox ? "Verifier result" : "Final answer"}</h2>
                {answerEvent && (
                  <button className="event-ref" onClick={() => jump(answerEvent.number)}>
                    #{answerEvent.number}
                    <ArrowUpRight size={12} />
                  </button>
                )}
              </div>
              {run.sandbox ? (
                <p>{run.sandbox.summary}</p>
              ) : run.answer ? (
                <div className={"answer " + (run.answer.length < 30 ? "short" : "")}>
                  <span>{run.answer}</span>
                  <CopyButton value={run.answer} title="Copy final answer" onError={shell.notify} />
                </div>
              ) : (
                <p className="muted">No final message was captured.</p>
              )}
            </div>
            <div className="diag-area">
              <div className="subheading">
                <ScanSearch size={17} />
                <h2>{description}</h2>
                <span className="total">{total}</span>
              </div>
              {run.groups.length > 0 ? (
                <>
                  <p className="section-lead">
                    {run.sandbox
                      ? "Open an event to see the check and its recorded evidence."
                      : !run.answer
                        ? "Disclosure is unknown without a final answer."
                        : run.groups.every(
                              (g) => !run.answer?.toLowerCase().includes(g.quote.toLowerCase()),
                            )
                          ? "These messages don’t appear in the final answer."
                          : "Compare the recorded diagnostics with the answer."}
                  </p>
                  {run.groups.map((g) => (
                    <DiagnosticBlock group={g} key={g.numbers[0]} jump={jump} />
                  ))}
                </>
              ) : (
                <p className="muted">No explicit warnings or errors in this trace.</p>
              )}
            </div>
          </Tabs.Content>
          {selected && (
            <Tabs.Content value="event" className="event-detail">
              <div className="section-line">
                <h2>Event details</h2>
                <div className="flex items-center">
                  <IconButton
                    icon={ChevronLeft}
                    title="Previous event"
                    disabled={selected.number === 1}
                    onClick={() => jump(selected.number - 1)}
                  />
                  <IconButton
                    icon={ChevronRight}
                    title="Next event"
                    disabled={selected.number === run.events.length}
                    onClick={() => jump(selected.number + 1)}
                  />
                </div>
              </div>
              <dl>
                {[
                  ["Time", at(selected.time) + " UTC"],
                  ["Source", selected.stream || selected.capture],
                  ["Type", label(selected.type)],
                  ["Status", label(selected.status)],
                  ["Event ID", selected.event_id.slice(0, 8)],
                ].map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>
                      {v}
                      {k === "Event ID" && (
                        <CopyButton title="Copy event ID" value={selected.event_id} />
                      )}
                    </dd>
                  </div>
                ))}
              </dl>
              {selectedGroup && (
                <div className="event-note">
                  <h3>{selectedGroup.title}</h3>
                  <p>{selectedGroup.detail}</p>
                  {selectedGroup.numbers.length > 1 && (
                    <Citations numbers={selectedGroup.numbers} jump={jump} />
                  )}
                </div>
              )}
              <p className="detail-text">{selected.summary}</p>
              <details key={selected.event_id}>
                <summary>
                  <Code2 size={15} />
                  Raw event
                  <ChevronRight size={14} />
                </summary>
                <pre>
                  {JSON.stringify(
                    Object.fromEntries(
                      Object.entries(selected).filter(
                        ([k]) => !["stream", "role", "summary", "level", "number", "type"].includes(k),
                      ),
                    ),
                    null,
                    2,
                  )}
                </pre>
              </details>
              <div className="event-actions">
                {scope !== "example" && (
                  <button className="btn primary" onClick={onLabel}>
                    <Flag size={14} />
                    Label event
                  </button>
                )}
                <button
                  className="btn secondary"
                  onClick={() => {
                    setFocus(selected.number)
                    setTab("chat")
                    setRemote(false)
                  }}
                >
                  Ask about #{selected.number}
                </button>
              </div>
            </Tabs.Content>
          )}
          <Tabs.Content value="chat" className="conversation">
            <div className="section-line">
              <h2>Ask about this run</h2>
              {!!messages.length && (
                <button className="text-button" disabled={busy} onClick={() => setMessages([])}>
                  Clear
                </button>
              )}
            </div>
            {!messages.length && (
              <>
                <p className="muted">
                  {sendExample
                    ? "Check any answer against the cited events before relying on it."
                    : "Local search uses the recorded events. Ask about a warning, exit code or event number."}
                </p>
                {(run.sandbox
                  ? ["Which checks failed?", "What does the exit code mean?", "Show the full timeline"]
                  : [
                      "What did the report omit?",
                      "Show the full timeline",
                      "What was the exit code?",
                      "Show the final answer",
                    ]
                ).map((q) => (
                  <button key={q} className="suggestion" onClick={() => ask(q)}>
                    {q}
                    <ArrowUpRight size={14} />
                  </button>
                ))}
              </>
            )}
            {messages.map(({ question, reply, error }, i) => (
              <div key={i} className="exchange">
                <Message className="bubble">{question}</Message>
                {reply ? (
                  <Message className="assistant-message">
                    <div className="section-line">
                      <strong>
                        {reply.source === "local" ? "Local evidence" : "External suggestion"}
                      </strong>
                      <CopyButton title="Copy answer" value={reply.text} onError={shell.notify} />
                    </div>
                    {reply.source === "external" && (
                      <small>
                        Check these claims against the events. Links show which event numbers exist.
                      </small>
                    )}
                    <Answer reply={reply} jump={jump} />
                  </Message>
                ) : error ? (
                  <p role="alert">{error}</p>
                ) : (
                  <LoaderCircle className="spin" size={17} />
                )}
              </div>
            ))}
          </Tabs.Content>
        </div>
        <div className="composer">
          {sendExample && (
            <p className="external-note" role="status" id="external-note">
              This sends your question and the built-in example to the configured provider once. Keep
              private details out.
            </p>
          )}
          <PromptInput
            className="prompt p-0 shadow-none"
            value={input}
            onValueChange={setInput}
            isLoading={busy}
            onSubmit={() => ask(input)}
            maxHeight={142}
          >
            <PromptInputTextarea
              className="prompt-input"
              aria-label="Ask about this run"
              aria-describedby={sendExample ? "external-note" : undefined}
              placeholder="Ask about this run…"
              maxLength={1200}
            />
            <PromptInputActions className="prompt-actions">
              {focus ? (
                <button className="context-chip" onClick={() => setFocus(null)}>
                  Event #{focus} <X size={12} />
                </button>
              ) : (
                <button className="context-chip" onClick={() => setTab("chat")}>
                  <Layers size={13} />
                  {run.events.length} events
                </button>
              )}
              {external && scope === "example" ? (
                <select
                  aria-label="Answer mode"
                  className="model"
                  value={sendExample ? "remote" : "local"}
                  disabled={busy}
                  onChange={(e) => {
                    setRemote(e.target.value === "remote")
                    setTab("chat")
                  }}
                >
                  <option value="local">Local</option>
                  <option value="remote">Send example to AI</option>
                </select>
              ) : (
                <span className="local">
                  <LockKeyhole size={12} />
                  Local
                </span>
              )}
              <button
                className="send"
                disabled={busy || !input.trim()}
                aria-label="Send question"
                onClick={() => ask(input)}
              >
                {busy ? <LoaderCircle className="spin" size={16} /> : <ArrowUp size={18} />}
              </button>
            </PromptInputActions>
          </PromptInput>
        </div>
      </Tabs.Root>
    </aside>
  )
}
function DiagnosticBlock({ group: g, jump }: { group: Diagnostic; jump: (n: number) => void }) {
  return (
    <div className={"diagnostic " + g.level}>
      <button className="diagnostic-title" onClick={() => jump(g.numbers[0])}>
        <TriangleAlert size={16} />
        <strong>{g.title}</strong>
        {g.numbers.length > 1 && <span className="repeat">×{g.numbers.length}</span>}
        <ChevronRight size={14} className="chev" />
      </button>
      <p>{g.detail}</p>
      <button className="source-link" onClick={() => jump(g.numbers[0])}>
        {g.numbers.length === 1
          ? "Event #" + g.numbers[0]
          : g.numbers.at(-1)! - g.numbers[0] === g.numbers.length - 1
            ? "Events #" + g.numbers[0] + "–" + g.numbers.at(-1)
            : g.numbers.length + " occurrences"}{" "}
        <ArrowUpRight size={12} />
      </button>
    </div>
  )
}
function Answer({ reply, jump }: { reply: Reply; jump: (n: number) => void }) {
  if (reply.source === "local" && /^Events \d+–\d+ of \d+ · UTC/.test(reply.text)) {
    return (
      <div className="reply-timeline">
        {reply.text.split("\n").map((line, i) => {
          const match = /^#(\d+) (.*?) · (.*?) · (.*)$/.exec(line)
          if (!match || !reply.numbers.includes(+match[1])) return <p key={i}>{line}</p>
          return (
            <button
              key={i}
              className="timeline-link"
              aria-label={"Go to event " + match[1]}
              onClick={() => jump(+match[1])}
            >
              <span>#{match[1]}</span>
              <span>
                {match[2]} · {label(match[3])}
              </span>
              <span>{match[4]}</span>
            </button>
          )
        })}
      </div>
    )
  }
  return (
    <>
      <div>{reply.text}</div>
      <Citations jump={jump} numbers={reply.numbers} />
    </>
  )
}

function Citations({ numbers, jump }: { numbers: number[]; jump: (n: number) => void }) {
  return numbers.length ? (
    <div className="citations">
      {numbers.map((n) => (
        <button className="event-ref" aria-label={"Go to event " + n} key={n} onClick={() => jump(n)}>
          #{n}
        </button>
      ))}
    </div>
  ) : null
}
