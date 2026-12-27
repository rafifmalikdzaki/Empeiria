# Empeiria transfer study

**No transfer estimate is available.** The first approved evaluation stopped after 672 of the planned 1,080 attempts. The incomplete set is closed. The [report-check trial](sandbox.md#report-check-trial) used different tasks and cannot answer the transfer question.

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

## Interrupted collection

On 27 December 2026 UTC the supervisor received exit 143. This is consistent with a termination signal. The source of the signal is unknown. The last progress record and the number of saved attempt files both indicated 672. The controller and local inference server stopped without a completion receipt. An external observation recorded the interruption separately from the controller's own output.

The opening marker and original files were retained. No partial outcomes were inspected, scored or used to choose checks. A replacement would require separate approval, an independent seed commitment and a new private directory. The [collection guide](collection.md#interrupted-evaluation) describes how to handle a stopped run.

## What can be verified

Run the following from the source root to rehearse the schedule, recording and verification with fabricated rankings. No model or private project is used.

```sh
python3 -B -m tests.smoke_transfer
```

The desktop shows a count for an incomplete evaluation and hides policy scores. The report command exits 2 without a matching, complete receipt. A successful rehearsal cannot supply the missing result.
