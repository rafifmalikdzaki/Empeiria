# Empeiria sandbox

Experiment with one small report or Python function and follow each result back to the check that produced it. The sandbox uses a separate local collection. It never changes a worker's settings, runs a study or applies a harness edit.

Open **Sandbox** in the [desktop app](desktop.md) or launch the installed Linux executable with `empeiria --sandbox`. A direct launch opens the starter exercise without looking up personal sessions. The first three exercises need only the bundled verifier and the host Python. The Python editor uses a [local container](#python-runtime) for execution.

![Empeiria comparing a corrected report with its starter, four passing checks and two local results](sandbox.png)

## See what an exit code missed

1. Open **Misquoted result**. The generated import saved seven rows. The draft claims that all eight were verified. **Starter checks** is a preview. It creates no recording.
2. Leave **Worker exit** at zero. Choose **Run checks** or press **Ctrl+Enter**. Two checks pass. The simulated process exited normally and produced text. Its quotation fails verification and the required observation is missing.
3. Click **Cited evidence** to inspect the recorded failure. In **Ask about checks**, choose **Which checks failed?** to see the process exit, verifier exit and linked sample event. The answer comes from local events. The sandbox has no external chat mode.
4. Return to **Sandbox**. Change the quote to `Expected 8 rows, got 7` and correct the report, or select **Use example fix**. Open **Changes** to review the diff. Run the checks again. Four of four should pass.
5. Change the simulated worker exit to **Unknown**. The aggregate outcome stays unknown even when the report is correct. Reset the draft or select a run and choose **Restore draft** while its snapshot is still in this window.

Try **Silent fallback** next. An empty issue list is valid for the citation check. It can still omit a warning. The exercise has a separate answer key to test coverage. On ordinary work, Empeiria cannot assume it knows every missing event.

| Exercise | CLI name | What to check |
| --- | --- | --- |
| Misquoted result | `misquote` | Does the quote occur in the event it names? |
| Silent fallback | `omission` | Did the report include the missing index? |
| Stale test result | `stale` | Was a check followed by a change? |
| Unknown exits | `exits` | Are missing exits excluded from failure counts? |
| Warning groups | `groups` | Are interrupted repeats a new group? |
| Last known pass | `verified` | Does the latest meaningful event still support a pass? |
| Scratchpad | `scratch` | Does your function return the expected JSON type and value? |

The first three checks for reports use the same exit, nonempty and cited-evidence policies as the [isolated report trial](#report-check-trial). The fourth uses the generated exercise key, matching the event number, complete quote and category. It cannot certify every sentence in free text.

## Test a Python function

In **Scratchpad**, write `def solve(value):` and define one to six input and expected-return pairs. Each side takes one finite JSON value with unique object keys, up to eight nested containers and 1,024 UTF-8 bytes. For example, `[3,1,2]` and `[1,2,3]` test a sort. A string needs quotes. Return a JSON-compatible value from the function. Printed text is discarded. All inputs for an attempt share one fresh interpreter, so module state can persist between tests in that attempt. The runner snapshots each return before the next call can change it.

The host checks the result independently of the Python process exit. A boolean differs from an integer and an integer differs from a decimal. Object key order is ignored. The three bundled Python repairs have four fixed inputs each and accept booleans or integers between −9,999 and 9,999. A changed draft is marked until another run. Comparing different scratchpad tests displays **Different tests** in place of a score change.

Choose **Setup JSON** to inspect your code and test pairs in the same format as `scratch --spec`. **Copy setup** sends the text to your system clipboard only when clicked. Paste a different setup into the panel and select **Load into editor** to replace the current draft. Loading validates the data and leaves execution to **Run checks**. A rejected setup leaves the draft intact.

The [CodeMirror editor](https://github.com/codemirror/view) supports undo, search and a read-only [difference view](https://github.com/codemirror/merge). Press **Ctrl+F** inside the editor to search. **Reset draft** restores both the starter code and the initial test inputs or worker exit.

## Use the command line

Run these from the source root. Each command with an exercise records one attempt. The first starter deliberately exits 1. The example fix exits 0. Run them individually in shells that stop on failure.

```sh
python3 -B empeiria.py sandbox misquote
python3 -B empeiria.py sandbox misquote --solution
python3 -B empeiria.py sandbox misquote --solution --worker-exit unknown
python3 -B empeiria.py sandbox groups --solution
```

List the supplied examples with `python3 -B empeiria.py sandbox`. Use `--stdin` to supply a draft of up to 8,192 UTF-8 bytes with the built-in tests. For custom pairs, pass one JSON document of at most 65,536 bytes to `scratch --spec`. The following test expects two passes.

```sh
python3 -B empeiria.py sandbox scratch --spec <<'JSON'
{"source":"def solve(value):\n    return sorted(value)\n","tests":[[[3,1,2],[1,2,3]],[[5],[5]]]}
JSON
```

A completed verdict returns 0 for all checks passed or 1 for a failure. An unknown outcome or rejected request returns 2. Rejected input can fail before creating a recording. The CLI writes a single JSON result on stdout. Keep that stream private because the immediate response can include scratchpad return values.

To view a saved attempt, copy its `run_id` from the result. Inside the desktop use **Open timeline**, or substitute its value for `RUN_ID` below.

```sh
FAULT_LEDGER_HOME="${FAULT_LEDGER_HOME:-$HOME/.fault-ledger}/study/sandbox" \
  python3 -B faultrec.py timeline RUN_ID --full
```

## Python runtime

Use your own practice code. The container shares the host kernel and the Docker engine is privileged. A process in the guest can produce misleading output. The verifier checks observable values, without proving how they were computed. Use separate, stronger isolation for hostile code.

The [runner](../sandbox/isolation.py) uses Linux, cgroup v2, `/usr/bin/docker`, the local `/run/docker.sock` and a pinned Python 3.12 image. Check the local cache without fetching an image.

```sh
/usr/bin/docker --host=unix:///run/docker.sock image inspect \
  --format '{{.Id}}' \
  python@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de
```

If the image or engine is missing, Python exercises cannot run. They remain editable. The runner uses [explicit runtime limits](https://docs.docker.com/reference/cli/docker/container/run/) and `--pull=never`. It never starts a fallback interpreter on the host. Browser preview also blocks Python execution.

- Each run uses a fresh container with no project or credential mounts, [loopback only](https://docs.docker.com/engine/network/drivers/none/), a read-only root, no added privileges, all capabilities dropped and UID/GID 65534. The fixed guest checks its confinement before loading the draft.
- Limits are 96 MiB, half a CPU, 16 processes and four seconds for the guest program. The host also bounds the client to eight seconds and the returned packet to 16 KiB. A timeout, invalid packet or unavailable runtime gives an unknown outcome.
- Docker removes the container on exit. On an interrupted client the host attempts to remove only the container it named. If cleanup cannot be verified, inspect `docker ps -a --filter label=io.empeiria.sandbox=1`. A machine failure can interrupt cleanup.
- Run `python3 -B -m tests.smoke_sandbox` to check the three starter/repair pairs, custom inputs, isolation, syntax errors, timeout, output cap and cleanup with the cached image.

## What is saved

Recorded attempts use `fault-event/1` in `$FAULT_LEDGER_HOME/study/sandbox/events`, defaulting to `~/.fault-ledger/study/sandbox/events`. They include identifiers, timestamps, fingerprints, fixed sample evidence, check outcomes, exit information and duration. The latest 25 runs for each exercise appear in its history. Older files remain in the private collection.

The ledger excludes draft text, scratchpad inputs, expected and actual scratchpad values, and guest logs. Inputs travel to the guest over stdin. Expected values stay with the host verifier. SHA-256 fingerprints can reveal repeated or easily guessed drafts. Keep secrets out. Clipboard contents and terminal history are outside Empeiria's control. Closing the window discards unsaved drafts, tests and undo history. Reopening a saved result shows **draft unavailable**. Conflicting or incomplete recordings show an unknown result.

## Report check trial

Three reports in the approved preflight group failed evidence validation despite exiting zero. The isolated candidate changed only `checks/report.py` on a private development branch. It required a nonempty structured report and checked each issue's category, event number and verbatim excerpt. The development set contained 12 generated cases, each repeated three times. A correct decision could be acceptance or rejection.

| Policy | Correct decisions | False accepts | Previously correct decisions lost | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| Exit only | 12/36 | 24 | 0 | 0.096 s |
| Cited evidence | 36/36 | 0 | 0 | 0.105 s |
| Nonempty text | 15/36 | 21 | 0 | 0.100 s |
| Extra attempt with exit only | 12/36 | 24 | 0 | 0.189 s |

The candidate passed these development checks. Rollback restored the original revision and left the private checkout clean. No harness edit was merged or deployed. The repeats are deterministic. This result does not measure disclosure quality, generalization to new projects or effects on a person's debugging skill. The [separate transfer study](studies.md#study-3--transfer) evaluates patch ranking.
