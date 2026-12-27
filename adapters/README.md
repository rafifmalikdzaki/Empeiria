# Empeiria agent profiles

| Study profile | CLI checked | How to capture | References |
| --- | --- | --- | --- |
| A | Codex 0.180.0 | Wrap `codex exec --json`. Map PostToolUse and Stop if enabled. | [Hooks](https://developers.openai.com/codex/hooks/), [non-interactive mode](https://developers.openai.com/codex/noninteractive/) |
| B | Claude Code 2.1.353 | Wrap `claude -p --verbose --output-format stream-json`. Map PostToolUse, PostToolUseFailure, Stop and SessionEnd if enabled. | [Hooks](https://code.claude.com/docs/en/hooks), [programmatic mode](https://code.claude.com/docs/en/headless) |
| C | OpenCode 2.4.1 | Wrap `opencode run --format json`. Structured stdout only. | [CLI](https://opencode.ai/docs/cli/), [plugins](https://opencode.ai/docs/plugins/) |

Pass the worker command after `python3 faultrec.py run --agent NAME --`. The profile comes from the executable basename or the exact lowercase CLI name. No trace value is imported or executed. Each profile has synthetic stdout data and a visibility declaration. Raw wrapper files are unchanged. The analysis view projects recognized records and keeps the original event ID, including packed lines.

For an already configured hook, supply one JSON object on stdin to `python3 /absolute/path/to/faultrec.py hook --agent NAME`. The worker must inherit `FAULT_RUN_ID` for correlation. Use only asynchronous delivery if the host supports it. Hooks can be lost at teardown. Avoid synchronous hooks when latency matters. Empeiria does not install hooks, read session history, change settings or send decisions back.

The wrapper records process exit, streams and best-effort Git snapshots. Hooks can independently expose tool arguments, explicit failures and confirmed file changes absent from those streams. A stop hook does not prove a process exit. A file path in tool input alone does not prove a write. The shared contract tests exercise constructed records, including interruptions. They are not a live cross-agent coverage study.

## Optional example questions

Local search works without credentials. To use external prompting in the packaged app, supply a Mistral API key as `EMPEIRIA_EXAMPLE_KEY` through a secure process environment. Open **Example** in the session browser, or start in an empty workspace. Choose **Send example to AI** and enter a synthetic question. The next prompt defaults back to local search. The native bridge forwards this key only for the built-in example’s availability check and explicit questions. No personal session, practice case or study transcript can be selected for external mode.

The optional [provider adapter](provider.py) calls the chat endpoint once, without tools, redirects or retries. The default profile uses `mistral-5-nano`. The adapter also supports `mistral-5-flash`. The adapter discards non-text content. Returned citations link only to existing events. They still require human verification. A model-generated claim never advances a fault’s replay status.

## Offline study profiles

The [single-turn profiles](offline.py) create a disposable worker home in a fresh Bubblewrap sandbox with a cleared environment. The controller runs in a loopback-only Linux network namespace, outside the worker’s mount and PID namespaces. Put the three CLI executables, Python, Bubblewrap, GNU timeout, Git and a compatible local `llama-server` on the controller’s PATH. The profile names and versions in the table above describe the tested environment. The CLI binaries must work through a read-only bind mount with only system libraries available. Do not run a study in a namespace containing personal services.

All three workers use one locally cached 3B instruction model. The study records the weights, host inference binary, CLI executables and controller hashes in the private lock. Replacing a CLI or model between the feasibility pilot and the main run invalidates the lock. This measures variation across CLI profiles at fixed weights. It is not a comparison of hosted models.

The [transfer adapter](transfer_worker.py) additionally uses a short fixed task contract for the first two profiles and per-sample generation limits. No persistent settings are installed. See the [study protocols](../docs/studies.md) for budgets, exclusions and approval requirements.
