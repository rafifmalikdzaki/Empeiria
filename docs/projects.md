# Empeiria projects

A project connects recorded sessions, source events and what you learned from them. Launch `empeiria --projects`, choose **Projects** in the sidebar or use **Open Projects** in the desktop menu. The [public walkthrough](https://rafifmalikdzaki.github.io/Empeiria/#run) uses generated evidence.

![An example project summary, graph, diagnostic counts and process outcomes](../site/overview.png)

## Start in a checkout

1. Run the wrapper from the directory where you want the work grouped. Use an absolute path to the recorder if Empeiria lives elsewhere. Only commands you wrap, configured hooks, explicit events and imports enter the ledger. Opening the app does not scan your repositories or launch a worker.
2. Empeiria uses the Git root's directory name and a local identifier derived from the absolute root. The first captured session creates the project in **Projects**. A second checkout with the same name has its own identifier. Moving the root changes the identifier.
3. The visible project list checks for changes every 15 seconds and when the window regains focus. Use **Refresh data** to check sooner. Press **Ctrl+K** to change projects or **Ctrl+F** to search the current project's visible event text.

To see a warning and a clean exit together, run these commands from the Empeiria checkout.

```sh
python3 faultrec.py run --agent demo -- python3 -c 'print("WARN Local index unavailable")'
python3 faultrec.py timeline --latest --agent demo
python3 empeiria.py projects
```

Replace the command after `--` with your own worker command. To prepare a project before recording, run `python3 /path/to/Empeiria/empeiria.py project-here` in the target checkout. A label takes precedence over automatic checkout grouping.

```sh
python3 faultrec.py run --agent demo --project "Inventory" -- python3 -c 'print("WARN Rows missing")'
```

Use **New project** to reserve a name before its first capture. An explicit label on the first recording can also create a workspace. Labels are case-insensitive. Use the original recording label shown in **Project settings** after a rename. A named workspace and a Git checkout can share a display name and remain distinct. A neutral event can carry a project label in its first record. Hooks also accept `--project`. A hook linked to one wrapper belongs to that session. Ambiguous parent IDs stay separate.

Older recordings and imports without a usable project identity appear in **Unassigned**. Choose **Manage sessions** to move them. **Restore automatic grouping** returns the selected sessions to their source projects. Renames, moves, saved sections and study snapshots append local records. They leave the event files intact.

## Read the evidence

| View | What to look for |
| --- | --- |
| **Overview** | Follow a numbered citation in the written summary. Select a day in the 16-week activity grid to see those sessions, or a recently edited file to explore it in the graph. A warning count can include many repetitions from one session. |
| **Study** | Compare occurrences against affected sessions. An unmatched diagnostic has no exact wording match in the corresponding observed final answer. The worker may have paraphrased it. Missing answers stay out of that denominator. |
| **Knowledge graph** | Search for a file, check, diagnostic, worker or decision. Select a node, follow a labeled connection and open its source events. The edges describe observations. They cannot establish cause. |
| **Trajectories** | Pick a session, filter or search its ordered events, then switch to **Waterfall** to see their timing. Private reasoning is excluded. Explicit explanations and decisions are worker statements. |
| **Usage** | Compare tokens, cache reuse and recorded costs. Select a bar to focus on one session. Choose **Show usage events** to see only the reports, or **Full waterfall** for context. |
| **Sections** | The app creates collections for the kinds of evidence it finds. Add a note, a live collection and up to 50 pins, or preview a reviewed [A2UI section](a2ui/README.md). Sections stay local to their project. |

**Save snapshot** records counts and a fingerprint of the reviewed evidence. After another capture, use the comparison to see changes since a chosen snapshot. A changed source prompts a fresh review before saving. The separate **Studies** area shows the [controlled evaluations](studies.md). A project snapshot alone cannot establish that a harness edit helped.

![A session connected to its evidence in the desktop graph](../site/graph.png)

## Read timing and usage

Open **Explore example** and follow [the failed import](https://rafifmalikdzaki.github.io/Empeiria/#preview-waterfall-4). Event 4 records a 980 ms operation that returned seven rows. Event 6 records a 740 ms check that verified eight rows. The intervening edit gives a place to start investigating. Replay would be needed to show what fixed the mismatch.

The waterfall uses the full session's time range even when filtering. A bar needs a recorded start and end, or a positive `data.duration_ms` on a timed check or tool result. A dot marks a recorded timestamp. Events without timing remain in order with no mark. In particular, importing an undated event does not give it an execution time. Overlapping bars can represent concurrent work.

![Execution waterfall with the failed import expanded](../site/waterfall.png)

The activity calendar and usage periods end on the latest recorded session day in UTC. **All dates** also includes sessions without a date. Select **Tokens** or **Cost** to change the bar chart. Missing amounts stay unknown. Partial sums include only the available figures. The app makes no pricing requests.

- Structured reports can supply `data.usage` with `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` and `cost_usd`. The optional `cost_source` distinguishes `reported` and `estimated`. An absent source stays unspecified. No amount is inferred from the worker's prose.
- Input includes cached tokens. Reuse divides the sum of cache reads by the sum of input tokens for sessions with comparable counts. The [example dashboard](https://rafifmalikdzaki.github.io/Empeiria/#preview-usage-4) shows 800 of 2,000 tokens reused, or 40%. Its $0.006 estimate is illustrative.
- A session counter marked `data.usage_scope = "total"` takes precedence for each field it supplies, including zero. Other fields use the observed reports. [ATIF 1.8](https://atif.harborframework.com/spec/v1.8) prompt, completion and cached counts map to the same fields. [ATIF 2.0](https://atif.harborframework.com/spec/v2.0) stream updates for the same response or action replace earlier counter values. Copied steps are excluded, along with final totals that could include them.
- **Local teacher** covers the current conversation separately. Reusing a reply does not add another model call. Worker totals never include the teacher's tokens.

![Worker usage showing token totals, cache reuse and recording details](../site/usage.png)

## Ask the teacher

Choose **Ask teacher** for a project or **Explain this** for a graph item. Start with “What did the worker leave out?”, “Which checks recovered?” or a specific phrase from output. Select a citation to inspect the recorded event. Clear the focus to return to project-wide questions.

**Evidence guide** runs locally without a model. It retrieves events, explains how to verify them and asks a practice question. It distinguishes an unknown result from an observed failure. Search accepts up to 32 words. It uses lexical matches, so an unrelated synonym can miss. Try a filename, check name or a distinctive term from the diagnostic.

**Local teacher** is optional. It adds an unverified practice suggestion to the recorded observations. To enable it, supply trusted local GGUF weights and a compatible `llama-server` that supports offline operation, a Unix socket, a JSON schema and disabled reasoning. The executable must be in `~/.local/bin`, `/usr/bin` or `/usr/local/bin`. Check ownership and permissions of the files and resolved parent directories. The app does not download a runtime or model.

```sh
python3 empeiria.py enable-teacher /absolute/path/to/local.gguf --cpu
python3 empeiria.py disable-teacher
```

Use the first command to enable the teacher. Omit `--cpu` to allow the runtime's usual device selection. The second command returns to the guide. While enabled, the app offers both modes. Only a submitted model question starts a local process. The command line defaults to the guide. The app displays input and output token counts when the local runtime reports them. Repeating the last question in the same mode and focus with unchanged evidence can reuse the answer. **Clear chat** removes the conversation from that panel.

The model receives a question, up to two short previous questions, a bounded observation and up to four distinct event excerpts. It has no app tools. The app checks the response shape and citation numbers, labels the suggestion as unverified and falls back to the guide if validation fails. Check the proposal independently. A valid citation does not guarantee the proposed test is useful. Project questions never use the separate [hosted example](../adapters/README.md#optional-example-questions).

## Use the CLI

Copy a project ID from **Project settings** or `python3 empeiria.py projects`. Substitute it for `PROJECT_ID`. The commands return JSON and may print private content.

```sh
python3 empeiria.py project PROJECT_ID
python3 empeiria.py project_search PROJECT_ID "row count" --limit 8
python3 empeiria.py project_ask PROJECT_ID "What did the worker leave out?"
python3 empeiria.py project_ask PROJECT_ID "How can I verify the row count?" --mode model
python3 empeiria.py project_members
```

Use `--run SESSION_KEY` on `project_search` to restrict it to one session. The key is the membership ID from `project_members`. The original worker's run ID is used by `faultrec.py timeline`. The full `project` result includes every event excerpt. For a smaller desktop-style overview, pipe `{"op":"project","project":"PROJECT_ID","outline":true}` to `python3 empeiria.py request`.

## Local storage

The default root is `~/.fault-ledger`. Set `FAULT_LEDGER_HOME` consistently for the recorder, CLI and app to use another private directory. Treat traces, reviews, settings, search files and exported results as private. Redaction is best effort. The checkout identifier is a truncated hash, which can still be matched against a guessed path.

The [local index](performance.md) is disposable. With the app closed and no readers running, removing only the `p-*.sqlite` files in the private `index/` directory forces a rebuild on the next read. Never remove `events/` or `review/` to rebuild search. Moving a session or deleting a source does not erase old index copies, backups or disk history. Reopen affected projects to refresh their views or remove the disposable files when retention requires it.
