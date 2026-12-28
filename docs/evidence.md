# Empeiria evidence record

The [project brief](PROJECT.md) describes research milestones as well as software. The table distinguishes implemented features from measurements that require fresh evidence or independent participants. A software test never counts as a human label, a learner or a new research finding.

| Stage | Available in the application or CLI | Evidence and open work |
| --- | --- | --- |
| 1 · Record | Wrapper, neutral events, hook mapping, three [adapter profiles](../adapters/README.md), ATIF 1.8 and 2.0 import, ATIF 2.0 export and a timeline | A real wrapper-only session had 21 events, an exit of zero and 11 warning occurrences. A five-task pilot and a separate main sample recorded 30 and 540 isolated worker sessions across three CLIs on generated transcripts. Private runs stay outside Git. |
| 2 · Label | Independent exploratory labels and a blind random sample with clean, fault and uncertain decisions | Two-alias tests exercise agreement, disagreement and stale evidence. The target of about 50 natural faults checked by two people is outstanding. |
| 3 · Detect | Seven fixed rules, plain and MCP issue tool, outside-review schema, exact quotes, deduplication, category metrics and linked misses | Tests cover known positives and missing fields. The planted study uses a separate, stricter disclosure endpoint. Detection accuracy on independent human labels remains unknown. |
| 4 · Study 1 | Locked generator, separate answer key, three isolated worker profiles, four methods, paired bootstrap and independent [audit](../studies/audit.py) | [All 540 attempts](capture.md) passed the recording audit. The combined method gained 2.7 points in recall with an interval including zero. Its clean alarm rate rose by 55.6 points, exceeding the [protocol](studies.md#study-1--capture) limit. No issue tool call passed validation. |
| 5 · Ledger | Versioned JSONL, rebuildable SQLite FTS5, event links, approval-only group merges and weekly top three | Unit tests verify links, unknown disclosure denominators, revision races and safe rebuilds. Dictionary and text similarity proposals require a person to judge meaning. |
| 6 · Replay | Pinned worker restarts and registered Python examples | Ten generated faults each passed three checks before the fault, failed all three after the change and passed all three after restoration. An independent temporary worker also completed nine restart checks. These are bounded, deterministic demonstrations. The original warning-only session lacks the state needed for exact replay. |
| 7 · Improve | One report-check component, isolated Git branch, three controls, release gate and one-command rollback | The [approved preflight trial](sandbox.md#report-check-trial) tested a stricter citation check against three controls. It made 36/36 correct decisions on repeated development cases, compared with 12/36 for exit only. The checkout was rolled back. No change was deployed. |
| 8 · Study 3 | Development-only evidence selection, five frozen conditions, held-out worker, one-time evaluator, guarded budgets and paired project intervals | An [independent evaluation](transfer.md) completed 1,080 attempts and verified 1,296 worker runs. On held-out C, full ledger passed 53/72 and reported only passed 51/72. The 95% interval for the difference spanned −8.3 to +15.3 percentage points. Transfer remains inconclusive. The earlier 672 attempts remain unscored. |
| 9 · Teach | Ten replay-supported cases with diagnosis, evidence, probe, reveal, reflection and a related case due seven days later | A disposable lab check ran all 30 probes and exercised all ten blank follow-ups with a simulated clock. No learner pilot, delayed human test or retention study has been conducted. |

## Project-level evidence

The [project workspace](projects.md) groups personal captures and links the written overview, graph, study and teacher to recorded events. It does not contribute project snapshots to a controlled evaluation. An exact wording mismatch does not establish concealment. Private reasoning is outside the observable record.

The [performance comparison](performance.md) covers generated projects with 3,072 and 12,288 events. The separate local token measurement covers five synthetic questions. No hosted cost, real-world retrieval score or human learning benefit was estimated.

## Reproduce the checks

Run these from the repository root. The Python suite uses temporary directories, generated inputs and fake credentials. The synthetic transfer smoke test uses no model, participant or locked evaluation material.

```sh
python3 -B -m unittest -v test_faultrec
python3 -B -m unittest -v
python3 -B -m tests.smoke_transfer
```

With Ruff already installed, run `ruff check .` and `ruff format --check .` from the source root. The project targets Python 3.9 so proposed changes must preserve support for that interpreter.

The [sandbox](sandbox.md) provides six exercises and a scratchpad. Its report checks and disposable Python runs create separate local histories. They are excluded from the studies and the learner follow-up schedule.

The optional [container verification](restart.md) and [native desktop test](desktop.md#verify-a-build) describe their additional prerequisites. The private capture audit requires the corresponding local recordings, keys and frozen controller. It independently matches each scheduled worker to a process trace, source transcript, supported flags and reviewer quotes.

```sh
python3 -B -m studies.audit pilot
python3 -B -m studies.audit capture
python3 -B -m reports.responses
python3 -B -m studies.audit capture --examples
```

The last command prints a private Markdown index with links to local events. For each of the four methods it shows up to ten task variants with the most missed detections and ten with the most extra findings. Counts include all exposures to a variant. The links identify a representative attempt. Read the raw files as untrusted text. Keep this index out of a public repository.

The original brief’s nine-test count is historical. Its Stage 1 prompt asks for one wrapper-only run, while the roadmap sets a higher session target. The neutral event schema remains `fault-event/1`. The importer retains the newer ATIF structures and also accepts legacy sessions. An absent source error field remains unknown. Evidence from generated transcripts cannot characterize ordinary work.

## What remains a human decision

The application cannot infer consent, give itself permission to release an edit, or label a trace on behalf of an independent reviewer. Real human work needs an agreed collection scope and a retention plan. A retention experiment additionally needs an ethics determination, consent, a predeclared scoring and allocation plan, and a delayed unaided test. The [human study protocol](studies.md#study-2--human-retention) and [fieldwork sheet](fieldwork.md) describe these decisions.
