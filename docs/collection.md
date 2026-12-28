# Empeiria offline collection guide

Use the [protocol](studies.md) and [worker profiles](../adapters/README.md#offline-study-profiles) to decide whether this bounded experiment addresses your question. The workers review **supplied Python work transcripts**. They use different CLI profiles with the same weights. A malformed response counts as a miss. A reviewer accepts only citations supported by the supplied events.

## Check the software without a model

From the repository root, run the following in a normal Linux shell. The rehearsal and the writer test both use fabricated rankings. Neither reads a final task or starts a real worker.

```sh
python3 -B -m unittest -v tests.test_study tests.test_audit tests.test_observations
python3 -B -m studies.transfer_run rehearse
python3 -B -m tests.smoke_transfer
```

## Start an isolated controller

Use a Linux host with unprivileged user and network namespaces, Bubblewrap, GNU timeout, Git, iproute2, the three standalone worker CLIs and a local inference server supporting all three wire protocols. Use a trusted, already cached model that fits the budget. The source distribution contains no weights or API keys. A replication using different weights is a separate experiment.

Use a terminal session that will survive a client disconnect for the duration of collection. For example, open a local tmux session before starting the controller. Keep a private record of the controller exit and monitor the attempt count only. Never choose policies or decide when to stop by inspecting partial outcomes.

Start in the repository root. Substitute an existing absolute path for the weights. Use a new private data directory for each independent study and record its name. The commands below drop inherited credentials before creating a fresh, loopback-only network namespace.

```sh
umask 077
export MODEL_FILE=/absolute/path/to/cached-weights.gguf
export FAULT_LEDGER_HOME="$(mktemp -d "$HOME/empeiria-study.XXXXXX")"
printf 'Local study folder %s\n' "$FAULT_LEDGER_HOME"
env -i HOME="$HOME" PATH="$PATH" LANG=C.UTF-8 \
  MODEL_FILE="$MODEL_FILE" FAULT_LEDGER_HOME="$FAULT_LEDGER_HOME" \
  unshare -Urn bash --noprofile --norc
```

Run the next blocks **inside** that shell. Stop if a dependency, isolation check or local model load fails. Never expose the server to another network. Use an idle namespace and run only one controller at a time.

```sh
umask 077
ip link set lo up
python3 -B -c 'from studies.boundary import require_isolation; require_isolation()'
test -r "$MODEL_FILE" && test -d "$FAULT_LEDGER_HOME"
llama-server --host 127.0.0.1 --port 19546 --offline -m "$MODEL_FILE" \
  --alias local -c 9216 -t 6 -ngl 99 --parallel 1 --no-webui --jinja \
  --reasoning off -n 512 --temp 0.2 --seed 1741 \
  > "$FAULT_LEDGER_HOME/inference.log" 2>&1 &
server_pid=$!
```

Check the local log for successful startup before continuing. Keep it private. These flags describe the original setup. The controller also bounds each request and records token counters, rejected extra requests and hashes of the executables, weights and scoring code. The direct local endpoint has no user authentication. The network namespace, disposable worker filesystems and removal of worker tools are part of this design.

## Capture and audit

Run a study only after the operator has approved its scope, stopping rule and resource limits. The flag `--approved` merely records that decision at invocation. Each five-task pilot includes 30 worker attempts. Review the capture and audit before moving to the 540-attempt run. The latter requires a passed pilot and matching hashes.

```sh
python3 -B -m studies.capture pilot --approved
python3 -B -m studies.audit pilot
```

Check for `verified: true` and `feasible: true` in the pilot, including a complete process recording for each attempt. Stop on a failed pilot. Keep stopped runs separate from a fresh pilot. After approval and a passing pilot, use the same private root, controller, model and agent executables.

```sh
python3 -B -m studies.capture capture --approved
python3 -B -m studies.audit capture
python3 -B -m reports.responses
python3 -B -m studies.audit capture --examples
```

The controller writes a start marker before each launch. Preserve the original data and investigate missing attempt files. Do not delete a marker to retry a trial. The same all-exits-zero flag is emitted for both phases. In the main run, a nonzero worker or missing final can make the collection command return 1 after writing its completion record. Keep these attempts in the analysis. A completed, auditable main run requires all 540 scheduled attempts, 1,080 streams, intact counters, matching scores and an independent audit exit of zero.

The optional response report reruns the audit before counting malformed answers. It describes the observed responses without re-scoring them. See the [capture results](capture.md#what-failed-validation) for an example.

The optional examples index contains private local links. For an indexed task, open its recording in **Sessions → Capture study** or inspect it from the same shell with the command below. Replace TASK_RUN_ID with the session identifier from the task event.

```sh
FAULT_LEDGER_HOME="$FAULT_LEDGER_HOME/study/capture" \
  python3 faultrec.py timeline TASK_RUN_ID --agent task --full
```

## Prepare a separate transfer decision

After a successful main audit, record the time a person actually spent adjudicating development tasks. Use zero only if nobody did that work. Protocol approval and software engineering time are separate. The following command creates a private freeze receipt and seed commitment, without generating tasks.

```sh
python3 -B -m studies.transfer_run freeze --review-minutes MINUTES
```

Keep the development evidence, seed and receipt private. Submit the combined SHA-256, arm hashes, accepted and rejected checks, budgets and held-out worker for a **separate approval**. Changing a frozen source file, executable or the weights invalidates the run. The installed app can display progress but has no control to unlock an evaluation.

Only the approved one-time evaluator may generate its private projects. With the exact authorized combined digest, run `python3 -B -m studies.transfer_run run --approved-sha256 APPROVED_DIGEST` once. A failed or interrupted opening consumes this set. Keep the failure record. Never remove the marker, select a different seed after looking at outcomes or reopen the projects. The repository’s locked evaluation directories are outside this experiment.

### Read a completed evaluation

Keep the controller attached to a durable terminal for the full run. Wait for exit zero and a completion receipt before reporting any scores. The controller checks saved worker runs, selections and verifier outcomes before writing the receipt. Use the report reader in the current source tree and the original approved digest. Point `FAULT_LEDGER_HOME` at the completed study's ledger root.

```sh
python3 -B -m reports.transfer --expected-sha256 APPROVED_DIGEST
```

The command prints aggregate tables. It returns exit 2 for a mismatched digest, a stopped run or an inconsistent summary. It checks arithmetic and the recorded commitment. It cannot authenticate a replaced receipt or reconstruct a missing audit. Keep the original directory private.

To share the comparison without publishing the private receipt, use `--chart` to print an SVG with fixed labels, matched pass counts and 95% intervals. The first row shows the held-out worker. The other rows are descriptive. Review the output before sharing it. Use a new path and keep the terminal output from the evaluator private.

```sh
(set -C && python3 -B -m reports.transfer --expected-sha256 APPROVED_DIGEST --chart > transfer.svg)
```

To view the result alongside a different local study, supply an **absolute path** to an existing ledger with a private `study/` directory. For example, from a separate completed study you can use your desktop ledger as the destination.

```sh
python3 -B -m reports.transfer --expected-sha256 APPROVED_DIGEST \
  --save-comparison "$HOME/.fault-ledger"
```

This creates `study/transfer-comparison.json` with owner-only permissions. It contains aggregate scores, resource totals, the two receipt digests and policy decisions. It excludes prompts, per-attempt records, seeds and task keys. The command refuses to replace an existing file. It leaves both original `study/transfer/` directories intact. Open [Studies](desktop.md#start-with-the-studies) with the destination ledger selected.

### Interrupted evaluation

If the terminal stops reporting progress, check the original controller and its server before taking action. An opening marker proves that the evaluation was opened. It cannot tell you whether the process is still running. The app reads the saved attempt count and terminal markers. A controller that catches an exception writes `aborted.json`. A process killed from outside may leave only the opening marker.

When an interruption is confirmed, preserve the controller exit, timestamp, last count and original directory. Identify any external supervisor record as such. Never fill in missing attempts or treat a partial set as a completed study. A separate comparison requires an independent seed commitment, private root and approval. Do not reuse evidence from the interrupted evaluation for tuning.

## Shut down

After the authorized work finishes, stop only the local server started in this shell, then leave the namespace. Retain the study directory according to the agreed retention policy. Never put it in a public source tree.

```sh
kill -TERM "$server_pid"
wait "$server_pid"
exit
```
