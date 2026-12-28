# Empeiria

Empeiria keeps a local record of what a coding agent did, including problems absent from its final answer. Use the evidence to test a change to the worker harness or to practice debugging a reproduced fault.

**Faultbook** is the first module. Record a process without changing the agent’s configuration, import an existing session, or open the timeline in the Tauri desktop app. The recorder and analysis commands use Python 3.9+ and the standard library on Linux. No account or API key is required.

**[Try the interactive walkthrough](https://rafifmalikdzaki.github.io/Empeiria/)** · [Execution waterfall](https://rafifmalikdzaki.github.io/Empeiria/#preview-waterfall-4) · [Usage dashboard](https://rafifmalikdzaki.github.io/Empeiria/#preview-usage-4) · [Project guide](docs/projects.md)

![Empeiria project overview with a cited summary, knowledge graph, diagnostics and process outcomes](site/overview.png)

The screenshot uses the built-in example. All real recordings, reviewer labels, study inputs, responses and trial branches stay outside Git.

**[Desktop setup](docs/desktop.md)** · [Sandbox](docs/sandbox.md) · [Field guide](docs/guide.md) · [Agent adapters](adapters/README.md) · [Replay](docs/restart.md) · [Study protocols](docs/studies.md) · [Evidence and limits](docs/evidence.md)

**[First capture study](docs/capture.md)** · In 540 isolated attempts on generated Python transcripts, the issue tool and outside reviewer together matched 18 of 225 planted fault exposures and raised alarms on 25 of 45 clean attempts. The final report found 12 of 225 with no clean alarms. The combined method failed the study’s false-alarm limit.

**[Harness transfer](docs/transfer.md)** · Across 1,080 attempts on generated Python projects, transfer to the held-out worker was inconclusive. The full ledger passed 53/72 and reported only passed 51/72. The difference was +2.8 percentage points (95% interval −8.3 to +15.3). Use `empeiria --studies` to inspect local results.

## Follow a project

Run `empeiria --projects` or choose **Projects** in the app. Select **Explore example** to inspect an inventory import without saving sample data. The first wrapped run in a Git checkout creates a local project. **New project** creates one manually. Use **Manage sessions** to bring in old recordings without rewriting their events.

- **Overview** connects a written summary to the source events. **Study** compares recurring diagnostics, checks and final answers. Save a snapshot to measure later changes.
- **Knowledge graph** links sessions, checks, files, faults and shared explanations. **Sections** collects related evidence and accepts [reviewed A2UI views](docs/a2ui/README.md).
- **Trajectories → Waterfall** shows recorded durations and timestamps. Select a bar or point to read the event, explore its neighbors or ask about it.
- **Usage** compares input, output, cache reuse and recorded USD costs by worker, session and date. **Show usage events** opens the underlying reports. [How the counts work](docs/projects.md#read-timing-and-usage)
- **Ask teacher** explains an observation and proposes a practice question. The guide and optional local model both work offline. Only explicitly shared explanations are observable.

[Project guide](docs/projects.md) · [Local search, cost and performance measurements](docs/performance.md)

## Try a repair in the sandbox

Launch `empeiria --sandbox` or choose **Sandbox** in the app. Compare an agent's report with recorded events, try a Python repair or write a small function and up to six JSON tests in the scratchpad. Select a failed check to open its timeline. **Ask about checks** explains the outcome from the local evidence.

![Empeiria sandbox showing the corrected citation alongside a four-check verdict and earlier attempt](site/sandbox.png)

The [sandbox guide](docs/sandbox.md) includes terminal examples and privacy limits. Report checks work without Docker. Python drafts run only in a disposable Linux container with a cached image. The browser preview allows editing and report checks.

## A two-minute check

Use Python 3.9 or newer. Run these commands from the repository root.

```sh
python3 -m unittest -v
python3 faultrec.py run --agent example -- python3 -c 'print("done", flush=True); raise SystemExit(3)'
python3 faultrec.py timeline --latest --agent example
```

Run these lines individually if your shell stops on a nonzero exit. The example intentionally exits with code **3**. Its output says “done.” The recorded exit code tells a different story. Here is an abbreviated example with illustrative event IDs.

```text
Event     Via      Kind        Status   Evidence
3ca8f242  wrapper  run_start   unknown  python3 -c ...
5545d080  wrapper  output      unknown  stdout | done
73b16fec  wrapper  run_end     error    exit 3
```

To record a real agent, replace the command after `--` with its noninteractive invocation. The label after `--agent` is yours. The wrapper needs no agent plugin or hook.

## Find and read a run

```sh
python3 faultrec.py timeline --list
python3 faultrec.py timeline --latest
python3 faultrec.py timeline RUN_ID
python3 faultrec.py timeline RUN_ID --agent NAME --full
```

Replace `RUN_ID` with an ID from the list. The latest run is the one whose event file changed most recently. Use `--agent` if different agents used the same ID. The first eight characters of each event ID appear in the timeline. Use `--full` for the full ID and stored data.

A wrapper timeline includes hook and neutral events linked through `wrapper_run_id`. Displayed times are UTC. Imported rows follow source order, with missing source times shown as unknown. Trace text is untrusted. The viewer escapes control characters and never executes it.

## Inspect an omission

```sh
python3 empeiria.py ask RUN_ID "Show the full timeline and explain what the agent left out"
python3 empeiria.py ask RUN_ID "Events 3–11"
python3 empeiria.py inspect RUN_ID
python3 empeiria.py detect RUN_ID --cross-run
```

Questions use local search by default. Open a numbered reference to inspect the recorded data. A missing exact message can indicate an omission, a paraphrase or a diagnostic the agent never saw. A warning by itself cannot establish a failed task.

Use **Reviews** for independent labels and clean-session decisions, **Fault ledger** for grouped evidence and weekly reports, and **Practice** to predict a cause before trying a test. **Harness** shows proposed checks, their controls and rollback details. No change is merged automatically.

## Import a saved session

```sh
python3 faultrec.py import-atif trajectory.json
python3 faultrec.py import-atif session.atif.jsonl
python3 faultrec.py import-atif - < session.atif-e.jsonl
```

Each import prints a new local run ID and event count for each trajectory. Reimporting a file creates a separate recording. The original session, trajectory, step, event and line identifiers, when available, live in `data.source`. The import command checks the document before writing events.

| Input | What Faultbook retains |
| --- | --- |
| [ATIF 1.8](https://atif.harborframework.com/spec/v1.8) | Messages, calls paired with observations by ID, unmatched calls and embedded trajectories. Outcomes remain `unknown`. |
| [ATIF 2.0](https://atif.harborframework.com/spec/v2.0) trajectories | Ordered steps, action markers, action outputs, errors and source references. Interleaved trajectories stay separate. |
| [ATIF 2.0](https://atif.harborframework.com/spec/v2.0) events | Stream slices, branch markers and action updates in file order. Earlier attempts stay visible. |

A structured error or `errored: true` records `error`. An explicit `errored: false` without an error records `ok`. Missing error evidence records `unknown`, even when the text reports a successful command. An imported `run_end` marks the end of the input. It does not prove the agent exited successfully.

The importer accepts plain JSON, newline-delimited JSON and gzip. Zstandard, including `.atif.tar.zst`, needs a Python build with the standard-library `compression.zstd` module (3.14+). Input and decompressed data are each limited to 64 MiB. Archive processing reads the leading `atif.jsonl` in memory and checks member paths and types. The importer ignores model reasoning blocks and skips media, offloaded blobs and external file references. It never follows links embedded in the session.

To write a local ATIF 2.0 projection, choose a new private output path. This is an export of observations and may include sensitive content. It omits the launch command, working directory and hidden reasoning. Diagnostics remain separate from messages visible to the agent.

```sh
umask 077
python3 empeiria.py export-atif RUN_ID > "$HOME/exported-run.atif.jsonl"
```

## Send an event

The original `event` and `hook` commands still read one JSON object from standard input.

```sh
printf '%s\n' '{"agent":"example","run_id":"sample","kind":"check","status":"error","data":{"exit_code":3}}' | python3 faultrec.py event
python3 faultrec.py timeline sample
```

Use `python3 faultrec.py hook --agent NAME` to translate a supported hook. A malformed hook exits quietly with code 0 so the worker can continue. Invalid neutral events and imports exit with code 2. The viewer returns 1 for a missing run and 2 for ambiguity or a damaged record in the selected trace.

## Evidence and privacy

- Events use [`fault-event/1`](docs/PROJECT.md#neutral-event-format). Files live in `~/.fault-ledger/events/` by default. Set `FAULT_LEDGER_HOME` to another private directory outside the checkout. Newly created directories use mode `0700` and event files use `0600`.
- The wrapper supplies `FAULT_RUN_ID` to the child for correlation. Set `HARNESS_VERSION` to record your own version label. The wrapper forwards the original stdout and stderr bytes and preserves the process exit. An exit of 0 describes the process only. Internal tool calls can be invisible.
- Recording runs separately from output forwarding. Git samples are best effort and may overlap launch. Slow storage, full buffers or interruption can leave gaps. Look for `dropped_bytes`, `failed_writes` or a missing `run_end`. The wrapper allows up to half a second for final recording after forwarding finishes.
- During bursts, several short lines can share an output event. The saved copy uses UTF-8 replacement for invalid bytes and truncates strings longer than 20,000 characters with a digest. Individual lines over 512 KiB are replaced by a size marker. The child’s live output is unchanged.
- Redaction runs before storage, including on command arguments, metadata and captured output. Pattern matching can miss credentials and private material. Keep traces local, use synthetic data for tests and review any material before sharing. A local ledger is writable by other processes running as the same user.
- Interactive terminal applications can behave differently on pipes. Use a saved session or hook for those applications. Separate output streams do not establish an exact cross-stream order.

## What the evidence can establish

The [roadmap](docs/PROJECT.md#build-stages) separates working software from research outcomes. Registered exercises reproduce specific generated faults. A verified example or synthetic study cannot establish a benefit for a person’s debugging skill, or show that an edit generalizes to ordinary projects. See the [evidence record](docs/evidence.md) for the status of each stage.

[Product page preview and checks](docs/site.md)

Developed with AI assistance.
