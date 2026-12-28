# Empeiria local retrieval and cost

Empeiria can assemble a project overview, compare reports, find events and teach from recorded evidence without a hosted API, an embedding job or a model-built index. The optional local model generates a practice suggestion only when someone asks. The agent being recorded can still have its own usage charges.

## What changed

The earlier project reader rebuilt every session graph, loaded every trajectory and sent the first few citations to the teacher. Repeated warnings often occupied the entire excerpt budget. The new reader uses the project, session and event hierarchy already present in the recordings. This applies the idea of hierarchical navigation from [PageIndex](https://github.com/VectifyAI/PageIndex) to structured traces. Empeiria implements its own local index. It does not use the PageIndex service, library or a language model to route queries.

1. **Directory** reads session headers, checks project assignments and identifies unique wrapper parents. A revision covers file identity, size, modification and change times, journal inputs and link dependencies. Ambiguous parent IDs detach linked evidence. Mixed hook files and shared journals can invalidate several projects. An incoming session keeps the active project selected.
2. **Session analysis** runs for changed sessions on demand. It stores a graph fragment with the latest shared request and answer. The project combines those fragments into a summary, counts, graph and descriptive study. Event text never becomes an instruction.
3. **Event retrieval** uses [SQLite FTS5 BM25](https://www.sqlite.org/fts5.html#the_bm25_function). A hit in the short event heading has four times the weight of one in the body. All query words must match. Operators are quoted, parameters are bound and a session filter can restrict the query. Indexing is limited to visible fields with a 20,000-character limit per long text field. A build without FTS5 falls back to a literal word scan with different ranking and normalization.
4. **Desktop reads** start with an outline, summary citations and the first 36 events of up to four recent sessions. The UI fetches up to 100 missing citations together and pages a trajectory 50 events at a time. A warm search, citation lookup or trajectory page skips decoding the project graph. A complete CLI response is still available. Counts and graph references can grow with the project.
5. **Teaching** keeps the recorded observation separate from the proposed exercise. The local model sees at most four distinct 240-character event excerpts, a 900-character observation, two prior questions of up to 256 characters each and the current question. The budgets are in characters. A repeated question can reuse the last turn in the same view. If a named result is absent the guide can return unknown without starting the model.

The capture process never opens the search database. Readers verify the private file, checksum and schema version before opening an immutable snapshot. An update builds in memory and publishes a new file by atomic replacement. An unsafe or unavailable cache falls back to memory. File permissions, links, a corrupted page, a missing extended attribute or a version mismatch can force a rebuild. This protects against accidental damage. Other programs running as the same user can still change the ledger.

## Measured on generated recordings

These are [individual results and token counters](project-measurements.json) from one x86-64 Linux machine with Python 3.14.10 and SQLite 3.55.0. The baseline is [1456464](https://github.com/rafifmalikdzaki/Empeiria/commit/1456464). The indexed reader is [aee2311](https://github.com/rafifmalikdzaki/Empeiria/commit/aee2311). Both used the same benchmark, inputs, event order and interpreter. The comparison includes changes to startup, redaction and the desktop payload as well as indexing.

| Operation | 3,072 events before | 3,072 after | 12,288 events before | 12,288 after |
| --- | ---: | ---: | ---: | ---: |
| First full project read | 1,374.5 ms | 580.9 ms | 4,766.6 ms | 1,618.1 ms |
| Reopen full project | 1,283.1 ms | 242.9 ms | 4,426.6 ms | 456.3 ms |
| Reopen overview | 1,307.9 ms | 182.2 ms | 4,446.0 ms | 222.6 ms |
| Overview after one change | 1,243.8 ms | 206.9 ms | 4,439.7 ms | 314.5 ms |
| Evidence guide | 907.9 ms | 171.2 ms | 2,967.0 ms | 189.4 ms |
| Indexed term lookup | unavailable | 156.1 ms | unavailable | 173.3 ms |
| Overview response | 1,420,765 B | 334,094 B | 5,478,470 B | 887,399 B |
| Disposable index | 0 B | 2,748,416 B | 0 B | 10,682,368 B |

The first read is a single sample with an empty application cache. Other timings are medians of five fresh CLI processes, including startup and JSON output. The guide uses five distinct questions. The earlier implementation returned the whole project for the outline request. Each changed overview follows one appended diagnostic. The benchmark excludes desktop rendering, recording time and model inference. It does not clear operating system caches or estimate tail latency. A larger project still costs memory and disk space. Verifying the checksum reads the index file and updating it copies the database.

The test embeds one distinctive passage in the middle session. The indexed guide cited its exact event in both workloads. The earlier guide missed it in both. This regression check covers a single query. Accuracy on ordinary work remains unknown.

## Model input

On 48 generated sessions, five serialized question-and-evidence messages shrank from 5,330 to 1,993 UTF-8 bytes. On 128 sessions, they shrank from 5,342 to 2,000 bytes. The benchmark intercepts the local teacher call before generation and measures its user content, excluding the system instruction.

In a separate offline measurement the same local runtime processed both sets of five inputs for the 48-session case. The system instruction, response schema and weights were held fixed. Requests alternated between versions. The runtime measured the entire prompt, including template overhead.

| Question topic | Before, input tokens | After, input tokens |
| --- | ---: | ---: |
| Index warning | 507 | 290 |
| Missing report wording | 486 | 349 |
| Check results | 477 | 312 |
| Distinctive passage | 603 | 283 |
| Process exit | 487 | 284 |
| **Total** | **2,560** | **1,518** |

That is **40.7% fewer input tokens** for this sample. The runtime also produced 371 versus 265 output tokens. Output length varies and the exercise quality was not scored. These counts depend on the local tokenizer and template. No hosted provider received these requests. The measurements do not estimate a bill or a change in the worker's own costs.

## Reproduce

Run the following from a Git checkout. The first comparison uses temporary, generated records only. It does not need model weights.

```sh
work=$(mktemp -d)
for rev in 1456464 aee2311
do
    mkdir "$work/$rev"
    git archive "$rev" | tar -xf - -C "$work/$rev"
    cp tests/bench_projects.py tests/bench_teacher.py "$work/$rev/tests/"
    (
        cd "$work/$rev"
        python3 -B -m tests.bench_projects --sessions 48 --events 64 --repeats 5
        python3 -B -m tests.bench_projects --sessions 128 --events 96 --repeats 5
        python3 -B -m tests.bench_teacher collect > "$work/$rev.generated.json"
    )
done
```

To compare actual token counts, use the current checkout and a [trusted local runtime](projects.md#ask-the-teacher). This optional command starts five local generations per sample and reports the runtime counters. It leaves personal teacher settings alone. Supply only the generated files above and set `WEIGHTS` to the absolute path of your own compatible GGUF file. A different tokenizer will give different counts.

```sh
for rev in 1456464 aee2311
do
    python3 -B -m tests.bench_teacher measure "$WEIGHTS" < "$work/$rev.generated.json"
done
```
