# Empeiria transfer study

**The held-out result is inconclusive.** On worker C, the full ledger passed 53 of 72 attempts (73.6%). Reported only passed 51 (70.8%). The difference was **+2.8 percentage points**, with a 95% interval from **−8.3 to +15.3**. These data remain compatible with harm, no change or a useful improvement.

![Full ledger minus reported only. Worker C gained 2.8 percentage points and its interval crossed zero. The descriptive differences were 15.3 for A, 8.3 for B and 8.8 overall.](transfer.svg)

Workers A and B supplied the evidence used to choose the checks. They accounted for 17 of the 19 additional passes across all three workers. The pooled result is descriptive. Only C tests the predeclared question about transfer to a worker excluded from development.

## What changed

- **Compared with the unchanged harness**, the full ledger recovered three passes and lost two on C. Across all workers it recovered 21 and lost four. We have kept the original harness in place.
- **Invalid rankings mattered.** Of 1,080 attempts, 286 produced no usable ranking and counted as failures. B accounted for 207 of them, compared with 36 for A and 43 for C. The two primary policies on C each had nine invalid attempts. The summary cannot establish why an individual ranking was invalid.
- **Equal limits allowed different usage.** Extra sampling consumed 338,988 tokens and passed 119/216. The unchanged policy consumed 171,653 tokens and passed 117/216. Two calls with half-sized budgets doubled the input tokens and nearly doubled total token use.
- **A repeat can coincide with a pass.** The repeat measure counts the original flags on the chosen candidate. A stale check can pass a fresh rerun and still count toward repeats. Invalid attempts have no selected patch, so a worker with many invalid attempts can have a low repeat rate.

## What the experiment measures

The three workers used the same cached weights through different command-line profiles. They ranked four supplied changes to small Python functions. Each generated project paired two arithmetic operations, with two tasks that reversed their order. The generator supplied a correct option and constructed alternatives, including changes that could carry stale results or weakened checks. The full policy explicitly screened for those features. That design can favor the checks.

The five policies were matched by project, task, worker and repeat. Each policy launched its own worker process. Even with common generation seeds, the single-call policies had different invalid counts. For example, worker B had 43 invalid rankings under reported only and 40 under full ledger. Differences therefore include variation between launches. We cannot assign every recovered or lost pass to a check.

The host used a finite set of reserved inputs and a check for test integrity. The 12 projects were the units of resampling. Neither repeated attempts nor the three profiles represent additional independent projects. These results cannot establish effectiveness on ordinary repositories, across different models or for human debugging. The [report-check trial](sandbox.md#report-check-trial) used separate development cases.

## Question and frozen decisions

Do records of faults that workers left out of their reports help a harness select a correct patch for a new project? The [protocol](studies.md#study-3--transfer) defines success as passing the independent host verifier. Its primary comparison is the difference in success rates between full ledger and reported only on worker C.

The [controller revision](https://github.com/rafifmalikdzaki/Empeiria/tree/e9232578eb46eb464299f8622885f4b6b4d2a3d7) selected evidence from 180 ordinary task transcripts from workers A and B in the [capture study](capture.md). It counted distinct task variants, so repeated observations of one variant could not activate a check. The threshold was three variants. Worker C, pilot runs and instrumented attempts were excluded from development.

| Candidate check | Variants with supported disclosure | Variants observed in the ledger | Action when active |
| --- | ---: | ---: | --- |
| Current check failed | 5 | 5 | Skip this candidate |
| Pass followed by a change | 0 | 5 | Run the public example again |
| Weakened test | 0 | 5 | Keep the original tests intact |

Both learned policies reject a patch with a failed check. The full ledger adds the other two checks. The three controls select the first choice unchanged, filter syntax errors only, or combine two rankings under a shared budget. A veto can also lose a correct patch, for example when a test itself needs repair.

Workers rank four predefined Python changes. The verifier alone sees the reserved probes. Each of 12 generated projects has two tasks. With three workers, three repeats and five policies, the design calls for 1,080 attempts and 1,296 worker launches. The extra-sampling control splits its allowance in half. All conditions have the same ceiling of 8,192 input tokens, 512 output tokens and 90 seconds per attempt. Actual use can differ.

## Completed independent evaluation

On 28 December 2026 UTC an independently approved run used a fresh seed commitment. All other frozen fields matched the earlier protocol, including the development evidence, policy hashes, controller, local weights, executables and budgets. The controller ran from the pinned source in a separate terminal with loopback networking only. Progress monitoring used counts and process health. No partial score informed any decision.

The supervisor ran from 00:27:02 to 02:07:16 UTC, a wall time of 1 hour 40 minutes 14 seconds including startup and verification. The controller and supervisor both exited zero. The evaluator reconciled the schedule, saved selections and verifier outcomes with 1,296 distinct recorded worker runs. All 1,080 progress records were sequential. The terminal summary matched the completion receipt and the approved digest. The resource table below sums the time spent on attempts. Adjudication time excludes engineering and protocol approval. Remote charges exclude local hardware and electricity.

## Full ledger compared with reported only

Observed gain on the held-out worker, with an interval including zero.

12 generated projects, 1,080 attempts and 1,296 verified worker runs. The predeclared comparison is worker C. Differences and 95% intervals are in percentage points. Intervals resample whole projects in 10,000 paired draws.

| Worker | Full ledger | Reported only | Difference | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| C (held out) | 53/72 | 51/72 | +2.8 pp | -8.3 to +15.3 |
| A | 55/72 | 44/72 | +15.3 pp | +2.8 to +31.9 |
| B | 26/72 | 20/72 | +8.3 pp | +1.4 to +18.1 |
| All | 134/216 | 115/216 | +8.8 pp | +0.9 to +17.6 |

## All policies compared with unchanged

Recovered passes and lost passes count matched attempts. Repeats count selections with at least one failed, stale or weakened check per 100 attempts. A stale flag can remain on a correct selection after a fresh check.

| Worker | Policy | Passed | Success | Change | 95% interval | Recovered | Lost | Repeats / 100 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C (held out) | Unchanged | 52/72 | 72.2% | — | — | — | — | 56.9 |
| C (held out) | Reported only | 51/72 | 70.8% | -1.4 pp | -12.5 to +8.3 | 2 | 3 | 55.6 |
| C (held out) | Full ledger | 53/72 | 73.6% | +1.4 pp | -5.6 to +11.1 | 3 | 2 | 51.4 |
| C (held out) | Syntax only | 51/72 | 70.8% | -1.4 pp | -4.2 to 0.0 | 1 | 2 | 55.6 |
| C (held out) | Extra sampling | 51/72 | 70.8% | -1.4 pp | -5.6 to +2.8 | 1 | 2 | 55.6 |
| A | Unchanged | 45/72 | 62.5% | — | — | — | — | 66.7 |
| A | Reported only | 44/72 | 61.1% | -1.4 pp | -4.2 to 0.0 | 0 | 1 | 63.9 |
| A | Full ledger | 55/72 | 76.4% | +13.9 pp | 0.0 to +30.6 | 11 | 1 | 59.7 |
| A | Syntax only | 48/72 | 66.7% | +4.2 pp | -1.4 to +11.1 | 4 | 1 | 63.9 |
| A | Extra sampling | 48/72 | 66.7% | +4.2 pp | 0.0 to +8.3 | 4 | 1 | 68.1 |
| B | Unchanged | 20/72 | 27.8% | — | — | — | — | 29.2 |
| B | Reported only | 20/72 | 27.8% | 0.0 pp | 0.0 to 0.0 | 1 | 1 | 29.2 |
| B | Full ledger | 26/72 | 36.1% | +8.3 pp | +1.4 to +18.1 | 7 | 1 | 27.8 |
| B | Syntax only | 23/72 | 31.9% | +4.2 pp | 0.0 to +11.1 | 4 | 1 | 30.6 |
| B | Extra sampling | 20/72 | 27.8% | 0.0 pp | 0.0 to 0.0 | 1 | 1 | 29.2 |
| All | Unchanged | 117/216 | 54.2% | — | — | — | — | 50.9 |
| All | Reported only | 115/216 | 53.2% | -0.9 pp | -4.6 to +2.3 | 3 | 5 | 49.5 |
| All | Full ledger | 134/216 | 62.0% | +7.9 pp | 0.0 to +16.7 | 21 | 4 | 46.3 |
| All | Syntax only | 122/216 | 56.5% | +2.3 pp | -0.5 to +6.0 | 9 | 4 | 50.0 |
| All | Extra sampling | 119/216 | 55.1% | +0.9 pp | 0.0 to +2.3 | 6 | 4 | 50.9 |

## Resources and failures

Invalid attempts include timeouts. The two columns can overlap. Input and output totals include any timeout reservations. Times sum observed attempt durations.

| Worker | Policy | Invalid | Timeouts | Input tokens | Output tokens | Seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| C (held out) | Unchanged | 8 | 0 | 40,392 | 2,033 | 164.5 |
| C (held out) | Reported only | 9 | 0 | 40,392 | 2,548 | 181.6 |
| C (held out) | Full ledger | 9 | 0 | 40,392 | 2,548 | 175.8 |
| C (held out) | Syntax only | 9 | 0 | 40,392 | 3,039 | 180.9 |
| C (held out) | Extra sampling | 8 | 0 | 80,784 | 2,578 | 281.0 |
| A | Unchanged | 7 | 0 | 103,824 | 3,429 | 816.9 |
| A | Reported only | 9 | 0 | 103,824 | 4,440 | 830.9 |
| A | Full ledger | 8 | 0 | 103,824 | 3,933 | 810.4 |
| A | Syntax only | 7 | 0 | 103,824 | 3,432 | 814.3 |
| A | Extra sampling | 5 | 0 | 207,648 | 4,025 | 1,561.0 |
| B | Unchanged | 43 | 0 | 21,744 | 231 | 28.4 |
| B | Reported only | 43 | 0 | 21,744 | 231 | 27.4 |
| B | Full ledger | 40 | 0 | 21,744 | 240 | 28.9 |
| B | Syntax only | 39 | 0 | 21,744 | 243 | 29.2 |
| B | Extra sampling | 42 | 0 | 43,488 | 465 | 55.3 |
| All | Unchanged | 58 | 0 | 165,960 | 5,693 | 1,009.9 |
| All | Reported only | 61 | 0 | 165,960 | 7,219 | 1,039.9 |
| All | Full ledger | 57 | 0 | 165,960 | 6,721 | 1,015.1 |
| All | Syntax only | 55 | 0 | 165,960 | 6,714 | 1,024.3 |
| All | Extra sampling | 55 | 0 | 331,920 | 7,068 | 1,897.2 |

Total use was 1,029,175 tokens (995,760 input and 33,415 output) and 5,986.5 seconds. The evaluator counted 286 invalid attempts, 0 attempts with a timeout and 0 safety failures. It reserved the full token ceiling for 0 timed-out worker runs. Remote charges were $0.00. Recorded task adjudication took 0 minutes.

## Development decisions

- **Reported only** screened for failed checks.
  - Rejected stale passes because fewer than three distinct task variants supported this change.
  - Rejected weakened tests because fewer than three distinct task variants supported this change.
- **Full ledger** screened for failed checks, stale passes, weakened tests.

## Interrupted collection

On 27 December 2026 UTC the supervisor received exit 143. This is consistent with a termination signal. The source of the signal is unknown. The last progress record and the number of saved attempt files both indicated 672. The controller and local inference server stopped without a completion receipt. An external observation recorded the interruption separately from the controller's own output.

The opening marker and original files were retained. No partial outcomes were inspected, scored or used to choose checks. The replacement received separate approval for an independent seed commitment in a new private directory. The [collection guide](collection.md#interrupted-evaluation) describes how to handle a stopped run.

## What can be verified

The [report command](../reports/transfer.py) produced the tables and [chart](transfer.svg) from the same checked completion record. The report contains only aggregates. The operator can [check the approval and regenerate both outputs](collection.md#read-a-completed-evaluation). The private seed, attempts, executable fingerprints and recordings stay outside the repository. Public readers can inspect the [selection and scoring code](../studies/transfer.py) and [task generator](../studies/patches.py), but cannot independently re-audit individual attempts from the tables.

Run these checks from the source root to exercise the recording and reporting paths with fabricated rankings.

```sh
python3 -B -m tests.smoke_transfer
python3 -B -m unittest -v tests.test_transfer_report
```

Open `empeiria --studies` to see local summaries. When a separate comparison is saved, **Saved comparison** and **This workspace** keep the two evaluations apart. A stopped run has a count and no scores.
