import { useLayoutEffect, useRef, useState } from "react"
import { closeBrackets, closeBracketsKeymap } from "@codemirror/autocomplete"
import { defaultKeymap, history, historyKeymap, isolateHistory } from "@codemirror/commands"
import { json } from "@codemirror/lang-json"
import { python } from "@codemirror/lang-python"
import { bracketMatching, HighlightStyle, indentOnInput, syntaxHighlighting } from "@codemirror/language"
import { unifiedMergeView } from "@codemirror/merge"
import { searchKeymap } from "@codemirror/search"
import { Compartment, EditorState } from "@codemirror/state"
import {
  drawSelection,
  EditorView,
  highlightActiveLine,
  highlightActiveLineGutter,
  highlightSpecialChars,
  keymap,
  lineNumbers,
  rectangularSelection,
} from "@codemirror/view"
import { tags as t } from "@lezer/highlight"

const syntax = HighlightStyle.define([
  { tag: t.propertyName, color: "#96d6c9" },
  { tag: t.string, color: "#f0c28a" },
  { tag: [t.number, t.bool, t.null, t.atom], color: "#b6ceff" },
  { tag: [t.keyword, t.operatorKeyword], color: "#dfa6c4" },
  { tag: [t.function(t.variableName), t.function(t.propertyName)], color: "#9ae0cf" },
  { tag: [t.punctuation, t.brace, t.squareBracket, t.operator], color: "#b8c7c4" },
  { tag: t.comment, color: "#9dafaa", fontStyle: "italic" },
])
const options = new Compartment()
function mode(diff: boolean, original: string) {
  return diff
    ? [
        EditorState.readOnly.of(true),
        EditorView.editable.of(false),
        unifiedMergeView({ original, mergeControls: false, allowInlineDiffs: false, gutter: true }),
        EditorView.contentAttributes.of({
          "aria-label": "Changes from starter",
          tabindex: "0",
          role: "document",
        }),
      ]
    : [
        highlightActiveLine(),
        highlightActiveLineGutter(),
        closeBrackets(),
        indentOnInput(),
        EditorView.contentAttributes.of({
          "aria-label": "Draft editor",
          spellcheck: "false",
          autocorrect: "off",
          autocapitalize: "off",
        }),
      ]
}
type Props = {
  source: string
  starter: string
  diff: boolean
  language: "python" | "json"
  change: (source: string) => void
}
export default function DraftEditor({ source, starter, diff, language, change }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const editor = useRef<EditorView | null>(null)
  const current = useRef({ source, diff, change })
  current.current = { source, diff, change }
  const [cursor, setCursor] = useState([1, 1])
  useLayoutEffect(() => {
    const view = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: current.current.source,
        extensions: [
          EditorView.darkTheme.of(true),
          EditorView.lineWrapping,
          language === "json" ? json() : python(),
          syntaxHighlighting(syntax),
          lineNumbers(),
          history(),
          highlightSpecialChars(),
          drawSelection(),
          rectangularSelection(),
          bracketMatching(),
          keymap.of([...closeBracketsKeymap, ...defaultKeymap, ...historyKeymap, ...searchKeymap]),
          options.of(mode(current.current.diff, starter)),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              const next = update.state.doc.toString()
              if (next !== current.current.source) current.current.change(next)
            }
            if (update.docChanged || update.selectionSet) {
              const pos = update.state.selection.main.head
              const line = update.state.doc.lineAt(pos)
              setCursor([line.number, pos - line.from + 1])
            }
          }),
        ],
      }),
    })
    editor.current = view
    return () => {
      view.destroy()
      editor.current = null
    }
  }, [language, starter])
  useLayoutEffect(() => {
    const v = editor.current!
    v.dispatch({ effects: options.reconfigure(mode(diff, starter)) })
  }, [diff, starter])
  useLayoutEffect(() => {
    const v = editor.current!
    if (v.state.doc.toString() !== source) {
      v.dispatch({
        changes: { from: 0, to: v.state.doc.length, insert: source },
        selection: { anchor: 0 },
        scrollIntoView: true,
        annotations: isolateHistory.of("full"),
      })
    }
  }, [source])
  return (
    <>
      <div ref={host} className="sb-code" />
      <span className="sb-cursor">
        {diff ? "Compared with starter" : "Ln " + cursor[0] + ", Col " + cursor[1]}
      </span>
    </>
  )
}
