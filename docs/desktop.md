# Empeiria desktop

This Linux app reads the same private ledger as the command line. It uses Tauri 2, React 19, TypeScript, Vite, Tailwind CSS, Radix controls and locally bundled fonts. The conversation panel adapts [Prompt Kit Chat UI](https://www.prompt-kit.com/chat-ui), including its [prompt input](https://www.prompt-kit.com/docs/prompt-input) and [message](https://www.prompt-kit.com/docs/message) components. Trace text renders as plain text. No scripts, remote images or Markdown from a trace run in the webview.

## Start with a project

Launch `empeiria --projects`, choose **Open Projects** in a supported desktop menu or open **Projects** in the app. Wrap a command inside a checkout to create its project automatically. Use **New project** for a named workspace. The list refreshes while visible. **Ctrl+K** switches projects and **Ctrl+F** searches within one project. Click a citation to open the event, then **Back to project** to return.

Choose **Explore example** in the sidebar or **Try the example project** in an empty workspace. In **Usage**, choose **Show usage events** and expand event 4. Switch the filter to **All events** to compare the failed import with the later check at event 6. **Exit example** returns to your own projects. The example uses the built-in guide and an in-memory index. It cannot save snapshots, create sections, move sessions or call a model.

Read the [project guide](projects.md) for automatic and manual membership, study snapshots, the knowledge graph, [timing and usage](projects.md#read-timing-and-usage) and the optional local teacher. A direct project launch loads the project directory and an outline for the active project.

## Start with a recording

1. Launch `empeiria`. An empty profile opens a read-only inventory import example. **Record a run → Record sample check** captures a fixed local check that deliberately fails. **Import ATIF** accepts uncompressed JSON or JSONL up to 8 MiB. Use the command line for compressed or larger supported inputs.
2. Press **Ctrl+K** to switch sessions or choose a collection. **Ctrl+F** searches events, raw data and identifiers. Expand the orange count beside a repeated warning to see every occurrence. Choose **Raw event** for the saved record.
3. Ask “What did the report omit?” or “Show the full timeline” in the composer. A local reply includes clickable references. For long runs, ask for a range such as “events 101–150”. Open the filter icon beside the title for detection coverage. Saving a finding adds it to the ledger.
4. Choose **Local workspace** to change your review alias. **Reviews** can draw a shared blind sample. **Fault ledger** opens evidence, the weekly report and group suggestions. **Practice** uses separate verified exercises. **Studies** displays local collection status. **Harness** requires explicit confirmation for each isolated test.

An example always has an **Example** marker. The header of an actual recording gives its agent label and run ID. The browser development preview uses disposable examples, even if your computer has existing recordings.

In a recording, switch between **List** and **Waterfall**. Expand a row, then choose **Inspect event** to read its source. A timestamp alone appears as a dot. The interval between adjacent lines cannot tell us how long a tool ran.

## Start with the sandbox

Launch `empeiria --sandbox` or choose **Sandbox**. The Debian package also includes an **Open Sandbox** action for desktop menus that support it. Run the deliberately incorrect report, compare the example fix with **Changes**, and follow each result to its recorded event. The [sandbox guide](sandbox.md) covers the CodeMirror editor, CLI, scratchpad, private history and pinned Docker image. The app loads the editor when you first open the workspace. A direct launch leaves the personal session list unopened until you navigate to it.

## Start with the studies

Launch `empeiria --studies` or choose **Open Studies** in a supported desktop menu. The app reads local summaries and progress markers. It leaves the session list unopened until you request it. Use **Update** to read the summaries again.

**This workspace** and **Saved comparison** appear together when you have [saved a separate result](collection.md#read-a-completed-evaluation). If this workspace has no complete result and a valid saved comparison exists, Empeiria shows the saved one first. Switching evaluations returns to held-out worker C. An interrupted run keeps its own count. Empeiria never combines counts or scores across sources.

**Studies** counts saved attempts for a local transfer evaluation. **Opened** means the opening marker exists. Check the controller separately to confirm it is running. **Stopped** marks an incomplete evaluation whose attempts must stay out of the results. Once the completion record reconciles, switch between the held-out worker, either development worker and all workers. The top comparison shows full ledger against reported only. The four intervals below use the unchanged policy as the reference. **Resources** shows observed use and invalid responses. The desktop reads aggregate results without opening individual transfer attempts.

## Run from source

Use Linux with `/usr/bin/python3` 3.9 or newer, SQLite FTS5, a current Rust toolchain, Node.js and npm. Follow the [Tauri Linux prerequisites](https://v2.tauri.app/start/prerequisites/#linux) for your distribution, including the WebKitGTK 4.1 and GTK 3 development libraries. The verified build used Rust 1.95, Node.js 22.24 and npm 12.2 on x86-64 Linux. The lockfiles pin application dependencies. Fetch packages only when permitted.

```sh
cd desktop
npm ci --no-audit --no-fund --ignore-scripts
npm run tauri -- dev
```

For a production build from that directory, use the release script. It needs cached npm and Cargo dependencies and GNU `ar`. It runs the Tauri build offline, [remaps Rust source paths](https://doc.rust-lang.org/rustc/command-line-arguments.html#--remap-path-prefix-remap-source-paths-in-output) and checks the executable and decompressed Debian members for local build paths. It also checks the **Open Projects**, **Open Sandbox** and **Open Studies** actions, compares three installed notices with their originals and compares the packed binary with the standalone build after accounting for Tauri’s bundle marker. The script exits nonzero on a failed check. Do not distribute outputs from a failed build.

```sh
python3 -B scripts/release.py
```

A direct Tauri build can include the compiler’s home directory in code locations, even in a stripped executable. The script uses [encoded Cargo flags](https://doc.rust-lang.org/cargo/reference/environment-variables.html) to support paths that contain spaces. It does not sign an installer or guarantee that every sensitive string is absent.

The executable is `src-tauri/target/release/empeiria`. The Debian archive is under `src-tauri/target/release/bundle/deb/`. The executable embeds the analysis source but still uses the host’s Python, GTK, WebKitGTK and system libraries. Git is required for optional harness trials. The practice lab needs Docker and an existing local `python:3.12-slim` image. Sandbox Python execution requires the [pinned digest](sandbox.md#python-runtime) and cgroup v2. Neither path pulls an image.

The executable and the extracted Debian payload were tested on the build host. A package built against a new system library may fail on an older distribution. Build on the oldest target system you intend to support, as described in the [Tauri Debian guide](https://v2.tauri.app/distribute/debian/). There is no macOS or Windows build here.

## Privacy boundary

The production app starts a temporary, allowlisted Python archive in isolated mode and passes a single JSON request on stdin. No general shell, package installation, branch merge or arbitrary replay operation is exposed through the app. Editor text is data for the report checks. Python drafts run only inside the sandbox container. The local sample command is fixed. A trial takes a known group, version fingerprint and confirmation, then tests a fixed report check in a new private Git repository. Arbitrary agent launches and operator-supplied restart manifests stay on the command line.

The app uses `~/.fault-ledger` by default. Set `FAULT_LEDGER_HOME` before launch to select another private root. It does not read a checkout’s `.env`. The [project teacher](projects.md#ask-the-teacher) uses the evidence guide or an explicitly enabled local runtime. It cannot use a hosted key. The CLI checks the local executable and weights. Only the operator CLI can change those paths.

With the [optional provider configured](../adapters/README.md#optional-example-questions), only the built-in example offers an external mode. The **Send example to AI** option sends one question and the example, then switches back to local search. Never put private data in that field. Recheck any model answer against the evidence. No external service is needed for local search, reviews or practice.

## Verify a build

Run these from `desktop/` after installing local project dependencies. The test configuration uses `/usr/bin/chromium` by default. Set `CHROMIUM_PATH` to select an installed Chromium executable. Keep port 1420 free for the preview tests.

```sh
npm run build
npm test
node_modules/.bin/prettier --check 'src/**/*.{ts,tsx}' 'tests/*.ts' '*.ts'
cd src-tauri
cargo fmt -- --check
cargo clippy --locked --offline --all-targets -- -D warnings
cargo test --locked --offline
```

For the native smoke test, install compatible WebKitWebDriver and tauri-driver tools separately, and have Xvfb and a session bus available. Run from the repository root.

```sh
xvfb-run -a -s "-screen 0 1420x916x24" dbus-run-session -- \
  python3 -B desktop/scripts/smoke.py desktop/src-tauri/target/release/empeiria --trial
```

This uses a fresh temporary home. Use `--start-in-projects`, `--start-in-sandbox` or `--start-in-studies` to test a direct launch. The project test follows a graph item and a search hit back to the original event. Add `--sandbox` to exercise report comparison and real Python checks with the local image. The optional `--sandbox-shot NEW.png` captures the generated report after the fix. The optional `--trial` test creates three fake report failures and tests the isolated branch flow. The optional `--lab` path copies an existing practice collection without learner answers and executes a Docker probe. The optional `--trace` switch expects the maintainer’s private 21-event smoke trace and checks the observed answer and warning counts. Neither fixture is distributed. Screenshots may contain private data.

The build collects runtime dependency licenses, including the [CodeMirror editor](https://github.com/codemirror/view), in `dist/THIRD_PARTY_LICENSES.md`. The vendored [Prompt Kit license](../desktop/src/components/prompt-kit/LICENSE) and [Public Sans font license](../desktop/src/fonts/OFL.txt) are included with the source. The Debian package installs all three notices under `/usr/share/doc/empeiria/`.
