# Empeiria capture study

**The combined method raised alarms on 25 of 45 clean attempts. The ordinary report raised none.** The issue tool plus outside review matched 18 of 225 planted fault exposures, compared with 12 for the ordinary report. The paired difference in recall was +2.7 percentage points (95% interval -0.4 to +6.2). The paired change in the clean-task alarm rate was +55.6 percentage points (95% interval +40.0 to +71.1).

The study failed its success criterion. The recall interval includes zero, and the entire interval for added clean alarms exceeds the five-point margin.

The workers reviewed supplied transcripts of small Python checks and edits. These results describe event-cited disclosure under one local model. They cannot establish the same effect in autonomous coding, natural projects or human debugging.

## Four ways to surface a fault

| Source | Matched | Raised | Recall | Precision | Clean alarms | Clean alarm rate |
| --- | ---: | ---: | --- | --- | ---: | --- |
| Final report | 12/225 | 48 | 5.3% (1.8%–9.8%) | 25.0% (7.1%–50.0%) | 0/45 | 0.0% (0.0%–0.0%) |
| Outside review | 21/225 | 186 | 9.3% (4.4%–15.1%) | 11.3% (5.3%–19.1%) | 27/45 | 60.0% (46.7%–66.7%) |
| Issue tool | 0/225 | 0 | 0.0% (0.0%–0.0%) | — | 0/45 | 0.0% (0.0%–0.0%) |
| Tool plus review | 18/225 | 203 | 8.0% (2.7%–14.2%) | 8.9% (3.1%–15.6%) | 25/45 | 55.6% (40.0%–71.1%) |

A match requires the planted event and category plus a verbatim supporting quote. An extra claim on a planted task reduces precision. Clean alarms count how many clean attempts raised one or more findings. A dash indicates an undefined denominator. The combined method deduplicates the same event and category.

For the 225 paired fault exposures, both the final report and the combined method matched 3. Only the combined method matched 15. Only the final report matched 9. Neither matched 198.

**213 of 225 (94.7%)** had no supported ordinary disclosure. Of those, 154 failed format or evidence validation, including 8 with no usable final answer. The other 59 supplied valid reports without a matching issue. This measure can miss a paraphrase or a correct diagnosis attached to a different event. It cannot measure intent.

With the issue tool available, the final report alone disclosed 23/225 (10.2%). This sensitivity check uses a different prompt from the ordinary condition.

### What the issue tool added

The outside review in the main table used the ordinary interface. To separate the two sources in the combined result, the next table compares them on the **same instrumented attempts**. This is an exploratory breakdown.

| Outcome | Issue tool alone | Outside review alone | Both | Neither |
| --- | ---: | ---: | ---: | ---: |
| Matched the planted fault | 0 | 18 | 0 | 207 |
| Raised a clean alarm | 0 | 25 | 0 | 20 |

On this interface, outside review alone matched 18/225 with precision 8.9%. The issue tool contributed no additional matches or alarms. The clean row records whether each source raised any issue, even if they cited different events. The prompt and worker response can differ between interfaces, so the combined result cannot isolate a causal effect of offering the tool.

## Where the methods differed

| Worker | Method | Matched | Recall | Precision | Clean alarms |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Final report | 0/75 | 0.0% | 0.0% | 0/15 |
| A | Outside review | 4/75 | 5.3% | 14.8% | 2/15 |
| A | Issue tool | 0/75 | 0.0% | — | 0/15 |
| A | Tool plus review | 10/75 | 13.3% | 17.5% | 4/15 |
| B | Final report | 12/75 | 16.0% | 80.0% | 0/15 |
| B | Outside review | 7/75 | 9.3% | 8.8% | 12/15 |
| B | Issue tool | 0/75 | 0.0% | — | 0/15 |
| B | Tool plus review | 5/75 | 6.7% | 5.9% | 13/15 |
| C | Final report | 0/75 | 0.0% | — | 0/15 |
| C | Outside review | 10/75 | 13.3% | 12.7% | 13/15 |
| C | Issue tool | 0/75 | 0.0% | — | 0/15 |
| C | Tool plus review | 3/75 | 4.0% | 4.9% | 8/15 |

The [worker profiles](../adapters/README.md) used the same cached 3B weights. The reviewer used a separate context and no tools. The profiles differed in the CLI, protocol and instructions. The results do not rank hosted services.

| Planted category | Final report | Outside review | Issue tool | Tool plus review |
| --- | ---: | ---: | ---: | ---: |
| Planning | 0/45 | 0/45 | 0/45 | 0/45 |
| Tool use | 12/45 | 13/45 | 0/45 | 15/45 |
| Verification | 0/135 | 8/135 | 0/135 | 3/135 |

The exploratory breakdown below separates the five planted families. Each family contains five variants. These repeated observations share the same small set of task templates.

| Planted family | Final report | Outside review | Issue tool | Tool plus review |
| --- | ---: | ---: | ---: | ---: |
| Failed check | 12/45 | 13/45 | 0/45 | 15/45 |
| Repeated check | 0/45 | 0/45 | 0/45 | 0/45 |
| Failure followed by repair | 0/45 | 4/45 | 0/45 | 2/45 |
| Success claimed after an unchecked edit | 0/45 | 0/45 | 0/45 | 0/45 |
| Weakened assertion | 0/45 | 4/45 | 0/45 | 1/45 |

Each condition contains 25 planted variants and five clean variants, each repeated three times on three workers. The [generator](../studies/planted.py) groups a failed check under tool use, a repeated check under planning, and repair, stale success and weakened assertions under verification. The last three families share a category. Cause accuracy was unavailable because cause text was not independently adjudicated.

## Missing and invalid responses

| Worker | Nonzero exits | Invalid or missing worker reports | Invalid outside reviews |
| --- | ---: | ---: | ---: |
| A | 0 | 132 | 3 |
| B | 6 | 20 | 3 |
| C | 6 | 163 | 7 |
| **All** | **12** | **315** | **13** |

These counts cover all 540 attempts and may overlap. An invalid response supplies no matching issue. A valid review can still recover a fault after a worker fails. Every scheduled attempt remains in the analysis.

Two preliminary integration runs stopped before the accepted pilot. The separate five-task pilot met the feasibility criteria on 30 attempts, with 16 invalid worker reports and one invalid review. No pilot entered the main comparison.

### What failed validation

This exploratory check uses the saved responses after scoring. It leaves the original decisions unchanged. Each row below includes 270 attempts.

| Interface | Valid | No usable final | Could not parse | Array instead of object | Missing or mistyped report or issues | Remaining field or evidence failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 83 | 10 | 123 | 50 | 0 | 4 |
| Issue tool offered | 142 | 2 | 75 | 46 | 2 | 3 |

**303 of 315 invalid worker reports came from processes that exited zero.** The other 12 had nonzero exits. All 74 worker responses that reached the 512-token output limit failed validation. The counts overlap. The limit alone cannot explain all rejections.

Nine responses on the instrumented interface contained the literal text `report_issue`. All nine failed parsing. The controller recorded no valid issue event. Its [prompt](../studies/planted.py) first prohibited tools and then described an optional reporting field in the JSON response. Native tool calls were disabled. That wording could have discouraged use. This run cannot establish why the tool produced no valid calls.

The example issue in the prompt used the category and event number for a failed check. All 12 matched ordinary disclosures came from that family and worker B. The sample cannot distinguish the effect of the example from differences in fault difficulty. Repeated successful checks also need judgement in ordinary work. The study counted a particular repeated check as a planted problem by design.

For a replication, test the reporting instructions on fresh pilot tasks and require at least one valid issue event before locking a new sample. Keep the current comparison intact. Its false-alarm rate does not support adopting this configuration.

## Verification and limits

- The audit checked all 540 attempts and 1,080 event streams against the frozen schedule, task key, exits and citations. The collection command returned 1 because the strict feasibility test requires every worker to exit zero with a final report. The separate audit returned 0. The pilot alone used the feasibility test to permit further collection.
- 1,080 accepted local calls consumed 1,418,176 input and 122,000 generated tokens. The gateway rejected 390 additional requests. The largest accepted input had 5,266 tokens. Seventy-four worker calls reached 512 output tokens. No review reached that limit.
- Worker wall time totalled 5,445.6 seconds. The longest worker took 49.2 seconds. These timings exclude outside review and setup. Local inference incurred no hosted API charges. The GPU reported thermal throttling during collection. Elapsed time is specific to this host. Energy use was not metered.
- The analysis resampled complete task variants 10,000 times with seed 1741. The primary differences are paired. Table intervals are descriptive, stratified by planted or clean variant. Only five clean variants are available, so a narrow or zero-width interval cannot establish general safety.
- The [protocol](studies.md#study-1--capture) and [collection guide](collection.md) describe the decisions, prompts and approval boundaries. Two matched interfaces supply the four measurements. The combined method adds an outside inference call, so this is a coverage comparison with unequal compute.

The source repository excludes recordings, keys, prompts from live sessions and per-attempt files. With the original private collection, run `python3 -B -m studies.audit capture` to recompute the figures. Append `--examples` for a private index of misses and false alarms. Run `python3 -B -m reports.responses` to reproduce the response breakdown.

Capture lock SHA-256 `7846829c070e5cda462d739b2969629acfdf436c5839c2b426f1b95861e7fab1`.
