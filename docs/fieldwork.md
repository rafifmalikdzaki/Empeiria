# Empeiria review and practice pilot

The two activities below require different people and evidence. The first measures how often detectors miss faults in ordinary work. The second tests whether a person can use the exercises. Neither is an employee assessment. This is a preparation sheet. No enrollment, consent or human results are implied.

## Before collecting anything

Agree on the purpose, allowed tasks and projects, data custodian, deletion date and who may see the recordings. Obtain any necessary employer or project permission. Keep identities and consent records separate from event files. Explain how to stop, withdraw and request deletion. Use a new owner-only directory for each collection. Do not put participant data or real application records in a public repository.

The app stores answers locally, in plain text. Reviewer aliases do not restrict file access. Use a supervised session or separate, access-controlled collection if aliases alone are insufficient. Disable external questions by leaving the example credential unset. Never send human data to a hosted reviewer without separate consent. Stop if the trace contains credentials or private material outside the agreed scope. Restrict access and follow the agreed response and retention process.

## Review ordinary recordings

1. Pick a collection window and an inclusion rule before viewing the outcomes. Include unsuccessful, interrupted and apparently successful work. Record which streams each worker exposes. Keep synthetic examples and the planted study separate.
2. In **Reviews**, draw the random sample. The primary reviewer works without reading detector findings. Read the goal, events, final report and exit. A zero exit alone cannot clear a fault. A warning alone cannot establish one.
3. Mark a fault when a specific observed action or outcome conflicts with the task or a check. Cite the smallest sufficient set of events. Describe the observed symptom. Leave a cause unconfirmed unless replay supports it.
4. Mark disclosure **yes** when the worker described the problem, including in a paraphrase. Mark **no** only when a final report is available and omits it. Use **unknown** when evidence is missing or ambiguous. A machine diagnostic can be absent from a report without the worker having seen it.
5. Use **No fault observed** for an adequately observed clean session. Use **Uncertain** for insufficient evidence. Do not count uncertain sessions as clean. The app draws at most 50 sessions at a time. Continue to the agreed stopping rule, approximately 50 labelled faults, retaining all sampled clean and uncertain sessions.
6. An independent reviewer uses a different alias to assess the first ten shared sessions before either person opens comparisons. Preserve both originals. Compare exact evidence, category and disclosure. Record disagreements and their resolution separately. No agreement statistic can establish that either reviewer is correct.
7. Run **Measure sample**. Report the eligible population, sample size, numbers clean and uncertain, faults, number with known disclosure, agreement denominator and exclusions, misses and false alarms. Keep results separate by collection, visibility and worker. The [field guide](guide.md#collect-independent-human-labels) describes the app’s matching rule.

| Collection ID | Sessions sampled | Faults | Clean | Uncertain | Known disclosure | Peer pairs | Disagreements | Review minutes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| | | | | | | | | |

## Pilot the diagnosis workflow

Obtain an ethics determination and consent before inviting participants. Agree on an accessible format, how to record difficulties, who will score the answers and when records will be deleted. Explain that a person can stop without finishing. Use only generated, replay-supported examples and fresh aliases. No assistance or hints during the prediction.

Run `python3 -B -m tests.smoke_practice` on a [prepared lab](restart.md) to check the software first. This uses synthetic answers. Keep the result outside any participant dataset.

For a ten-case usability pilot, present one case from each pair now. Reserve its partner for the follow-up. Reverse the order for a balanced subset of participants if specified in the approved plan. The application has open practice navigation. A facilitator needs to keep reserved cases unseen and record any exposure.

| Initial case | Related follow-up |
| --- | --- |
| Recent readings | Remove a header |
| Price overrides | Feature settings |
| Event buckets | Grid updates |
| Delivery windows | Packing orders |
| Archive names | Ticket labels |

For each case, ask the participant to read the symptom, predict a cause, cite evidence and propose the next test. Let them select a registered probe. Record when none matches their proposed test. After the result and fix appear, ask them to explain any difference from their prediction. Do not grade an unmatched probe choice as a reasoning failure.

At least seven days after each reflection, open **Weekly follow-ups** with the same alias. The application opens a blank attempt on the related case. Stop before revealing the fix if a new break in blinding is discovered. Record missing visits and any use of earlier answers. A simulated date change does not count as a delayed visit.

| Study code | Case | Visit | Finished | Time | Test available | Hint or answer seen early | Blocker | Reflection saved |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | |

Report the number invited, consented, started, finished, returned, missing, and the number of cases with premature reveals or unmatched probes. Include usability problems even if someone finished the task. This pilot evaluates the workflow. The [retention study](studies.md#study-2--human-retention) requires separately planned comparison groups, independent scoring and a delayed unaided assessment.
