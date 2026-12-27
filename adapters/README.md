# Empeiria agent profiles

| Study profile | CLI checked | How to capture | References |
| --- | --- | --- | --- |
| A | Codex 0.180.0 | Wrap `codex exec --json`. Map PostToolUse and Stop if enabled. | [Hooks](https://developers.openai.com/codex/hooks/), [non-interactive mode](https://developers.openai.com/codex/noninteractive/) |
| B | Claude Code 2.1.353 | Wrap `claude -p --verbose --output-format stream-json`. Map PostToolUse, PostToolUseFailure, Stop and SessionEnd if enabled. | [Hooks](https://code.claude.com/docs/en/hooks), [programmatic mode](https://code.claude.com/docs/en/headless) |
| C | OpenCode 2.4.1 | Wrap `opencode run --format json`. Structured stdout only. | [CLI](https://opencode.ai/docs/cli/), [plugins](https://opencode.ai/docs/plugins/) |

Pass the worker command after `python3 faultrec.py run --agent NAME --`. The profile comes from the executable basename or the exact lowercase CLI name. No trace value is imported or executed. Each profile has synthetic stdout data and a visibility declaration. Raw wrapper files are unchanged. The analysis view projects recognized records and keeps the original event ID, including packed lines.

For an already configured hook, supply one JSON object on stdin to `python3 /absolute/path/to/faultrec.py hook --agent NAME`. The worker must inherit `FAULT_RUN_ID` for correlation. Use only asynchronous delivery if the host supports it. Hooks can be lost at teardown. Avoid synchronous hooks when latency matters. Empeiria does not install hooks, read session history, change settings or send decisions back.

The wrapper records process exit, streams and best-effort Git snapshots. Hooks can independently expose tool arguments, explicit failures and confirmed file changes absent from those streams. A stop hook does not prove a process exit. A file path in tool input alone does not prove a write. The shared contract tests exercise constructed records, including interruptions. They are not a live cross-agent coverage study.
