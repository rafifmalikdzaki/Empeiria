# Empeiria

Empeiria records what happens while a coding agent works, including evidence the agent leaves out of its final answer. The longer-term goals are to improve worker harnesses and help people practice debugging.

**Faultbook** is the first module. It records a noninteractive command or imports a saved session, then shows the evidence as a local timeline. It works with the Python standard library on Linux. No account, API key or package installation is needed to try it.

## A two-minute check

Use Python 3.9 or newer. Run these commands from the repository root.

```sh
python3 -m unittest -v
python3 faultrec.py run --agent example -- python3 -c 'print("done", flush=True); raise SystemExit(3)'
python3 faultrec.py timeline --latest --agent example
```

The example intentionally exits with code **3**. Its output says “done.” The recorded exit code tells a different story. Here is an abbreviated example with illustrative event IDs.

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

## Scope

This release covers the [Stage 1 recorder milestone](docs/PROJECT.md#1-recorder). The broader [research roadmap](docs/PROJECT.md#build-stages) also calls for two adapters and a 20-session study. Fault detection, diagnosis, memory, harness changes and teaching exercises remain future work.

Developed with AI assistance.
