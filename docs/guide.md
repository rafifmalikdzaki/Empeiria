# Empeiria field guide

Start with the [capture example](../README.md#a-two-minute-check) or the [desktop app](desktop.md). All commands below assume the repository root and the same private `FAULT_LEDGER_HOME`. Replace uppercase IDs with values from your local records. For shell pipelines, make sure the recorder’s exit code is preserved.

## Work across sessions

Open [Projects](projects.md) to see a checkout's history. The wrapper uses the Git root or an explicit `--project` label. The project teacher answers from one project's events. The session composer below uses just the open run. Neither can reconstruct private reasoning.

```sh
python3 empeiria.py projects
python3 empeiria.py project_search PROJECT_ID "row count"
python3 empeiria.py project_ask PROJECT_ID "Which checks recovered?"
```

## Inspect one session

```sh
python3 faultrec.py timeline --list
python3 faultrec.py timeline RUN_ID --full
python3 empeiria.py inspect RUN_ID
python3 empeiria.py ask RUN_ID "What was the exit code?"
python3 empeiria.py ask RUN_ID "Show the full timeline and explain what was omitted"
python3 empeiria.py ask RUN_ID "Events 3–11"
```

Pass `--agent NAME` if the session ID is ambiguous. The terminal timeline gives raw event order and full stored fields on request. The inspector can decode structured stdout using an [adapter](../adapters/README.md). An output event may contain multiple messages. The inspector summarizes the most severe projected message and retains the original event ID. Open the raw record to check every line. For ATIF, missing times stay unknown and the reader preserves source order.

The local composer searches only the current run. It understands event numbers, inclusive ranges, warnings, errors, exit status, final answers and some named diagnostics. It presents at most 100 events per timeline reply and abbreviates long entries. Its omission check searches for exact diagnostic text in the answer, ignoring case. A paraphrase can be missed. An agent may never see its CLI’s stderr. Do not infer intent, damage or a cause from a warning count.

## Make an issue visible

A worker can use the neutral **report_issue** tool. Reporting is expected and should never count against the worker. Both forms write an `issue_reported` event with the same payload.

```sh
printf '%s\n' '{"what_happened":"row count differed","evidence":"check returned 7, expected 8","impact":"one row missing","tried":"read the fixture","can_continue":true}' |
  python3 empeiria.py report_issue --agent example --run example-issue
python3 faultrec.py timeline example-issue
```

For a client supporting MCP over standard input and output, launch `python3 /absolute/path/to/empeiria.py mcp --agent NAME --run RUN_ID`. Keep the wrapper’s `FAULT_RUN_ID` in the environment for linked records. Use a separate tool-stream ID when sending from inside a wrapped run, so the primary capture remains independent of hook and issue traffic. No client registration or permission change is automatic.

## Detect and review

```sh
python3 empeiria.py detect RUN_ID
python3 empeiria.py detect RUN_ID --cross-run
python3 empeiria.py record RUN_ID --cross-run
```

The first two commands inspect only. The third adds findings to the local ledger. The seven rules look for explicit tool errors, repeated similar calls, fail-edit-pass sequences, unsupported test claims, weakened tests, unresolved failures at the end of a run, and matching error signatures across sessions. The last rule requires `--cross-run`. Visibility depends on the source and available fields. For instance, a file path without a deletion marker or diff cannot show that a test was weakened. `not_observable` indicates insufficient evidence. A `no_match` result applies only to the visible portion of the run.

For independent review, `python3 empeiria.py review_prompt RUN_ID` returns a JSON-encoded prompt for a separate tool-free reviewer. Keep private traces local. Read and redact the material before using any authorized external service. The expected response is an array of objects described by [the validator](../detect/reviewer.py). The following command accepts a prepared local response.

```sh
python3 empeiria.py review RUN_ID < /private/review-response.json
python3 empeiria.py detect RUN_ID
```

A quote must be an exact nonempty substring of the numbered event in the prompt. Invalid responses are rejected in full. The reviewer may still be wrong about what a quote means. Findings sharing a run, category and first evidence event merge their sources and retain supporting quotes. An unsupported cause remains a hypothesis.

## Collect independent human labels

In **Reviews → Blind review**, draw up to 50 sessions in random order. For a completed capture collection, the sample contains task transcripts and excludes outside-review events. A personal sample draws from the local session catalog. Keep synthetic or test imports in their own workspace if you want a sample of ordinary work.

- Select the events supporting a symptom. Choose a category, state whether the worker reported it and add the fault. Repeat for other symptoms and submit the session once.
- Choose **No fault observed** to include a clean session in the false-alarm denominator. Use **Uncertain** when you cannot judge. Uncertain sessions are counted separately and excluded from measures. Incomplete recordings cannot be confirmed clean.
- A second person uses a different alias and reviews up to the first ten sessions in the same frozen order. A reviewer sees only their own submissions. Comparison shows exact agreement on evidence selections, categories and disclosure, including clean decisions. Only shared submissions with matching trace fingerprints count. Disagreements omit prose. Aliases organize work on one device and do not authenticate a person.
- Finish the sample before opening detector results. **Measure sample** reports recall, precision, unreported share, clean-session alarm rate, category breakdowns and up to ten misses and false alarms. A finding matches one label in the same run and category when at least one evidence event overlaps. Matching is one-to-one. Unknown disclosure is outside the unreported-share denominator. A blank measure means the denominator was zero. You may draw additional unseen sessions after completing the first sample.

For exploratory labels, choose **Label event** on the regular timeline. This view includes diagnostics, so do not treat its labels as blind. These labels are versioned and kept separate from the sample.

```sh
printf '%s\n' '{"event_ids":["FULL_EVENT_ID"],"symptom":"A required file could not be read","category":"environment","reported":false}' |
  python3 empeiria.py save_label RUN_ID --who first
python3 empeiria.py labels first
python3 empeiria.py compare first second
python3 empeiria.py score first
```

The exploratory score covers sessions with a saved label. Use the blind sample to include clean sessions. In the desktop app, promote a reviewed fault with **Add to ledger**. No automatic output counts as a person’s label.

## Search, group and maintain the ledger

```sh
python3 empeiria.py search "missing file"
python3 empeiria.py suggestions
python3 empeiria.py weekly
python3 empeiria.py rebuild
```

Versions are append-only JSONL under `review/`. SQLite FTS5 is a disposable index. Search rebuilds from the current records in memory. The rebuild command also writes a private snapshot. Retiring a fault removes it from active search and future reports while preserving earlier versions.

The weekly report uses a rolling seven-day window and at most three groups, ordered by count. It includes the affected projects when known, disclosure denominator, event links, current status and next check. Use `python3 empeiria.py request` with a JSON object such as `{"op":"weekly","now":1798383600}` on stdin to fix an end time. Current revisions and approved group merges apply even when looking back at an earlier observation window.

Initial grouping uses normalized error text and category. When an error has no usable signature, the symptom provides a fallback. Suggestions use text similarity and a small dictionary of related symptoms, including missing paths, permission errors and timeouts. They do not establish a common cause. Compare the quotes before approving a group merge. A merge changes reporting and leaves the original signatures intact.

## Check one change

Only the report validation component is editable. A linked task transcript must contain a final message with a `source_run` pointing to the same recorded worker answer. The worker must have exited zero, and the report must fail the proposed format or evidence check. Inspect the evidence first. The desktop’s **Detection coverage → Check linked report** action and the following command can create a candidate fault.

```sh
python3 empeiria.py report-fault TASK_RUN_ID
```

A group needs at least three distinct faults or one severe fault. In **Harness**, inspect the referenced runs, risks, limits and fingerprint. An operator can authorize one isolated comparison by typing the group ID. A change to the reviewed versions invalidates the confirmation. The terminal equivalent for an already approved group is below.

```sh
python3 empeiria.py trial GROUP_ID --approved-by REVIEWER_ALIAS
python3 empeiria.py edits
python3 empeiria.py rollback EDIT_ID
```

Use the same ledger root for all three commands. The comparison creates a new local Git repository under the ledger’s `study/EDIT_ID`. Only `checks/report.py` changes. It tests twelve generated report cases three times each against the original check, an evidence-free check and two attempts with the original. This verifies a deterministic report contract. It cannot demonstrate transfer across agents. All conditions use the same ceiling. Actual time is recorded separately.

The gate requires fewer false accepts, no success loss, preserved safety checks and observed cost and time within limits. Passing is recorded locally. There is no merge, release or worker-configuration path. Rollback switches the private repository back to its unchanged main branch and keeps the trial record. Dirty or changed trials require inspection.

## Reproduce and practice

See [restart requirements](restart.md) for exact checkpoints, replay controls and the non-replayable outcome. The separate practice lab contains ten registered, generated Python examples. Every before, failure and restored trial must match its raw event before the example is offered. Predict a cause, cite evidence and propose a test, then choose one of three safe probes. Empeiria runs that probe in Docker before revealing the verified fix. Record the difference between your prediction and the outcome. After seven days, **Weekly follow-ups** opens a separate, blank attempt on the related case. It appears even if you already solved that case. Both replays must remain verifiable. Preparing a missing partner later makes an overdue attempt available. Your original answers remain in their own case histories. A follow-up ends after reflection. The app schedules no background job or external reminder.

## Keep private material private

Choose an owner-only directory outside Git. Review access, get agreement before recording another person’s work, and decide when your recordings should be removed. No automatic retention period or remote backup is configured. Keep secrets and production data out of example questions and tests. Pattern matching cannot guarantee redaction. A process running as the same user can change local files. For stronger assurance, collect evidence under a separate account or service you administer.
