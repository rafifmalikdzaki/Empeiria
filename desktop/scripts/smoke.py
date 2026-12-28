"""Linux release smoke test. Always works on a temporary, isolated desktop profile."""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib import error, request


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Driver:
    def __init__(self, url):
        self.url = url
        self.client = request.build_opener(request.ProxyHandler({}))

    def call(self, path, payload=None, method=None):
        req = request.Request(
            self.url + path,
            None if payload is None else json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
            method=method,
        )
        try:
            with self.client.open(req, timeout=30) as reply:
                return json.load(reply)["value"]
        except error.HTTPError as exc:
            reply = json.load(exc)["value"]
            raise RuntimeError(
                reply["error"] + ": " + reply.get("message", "")[:180]
            ) from None

    def wait(self, check, timeout=15):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.1)
        raise TimeoutError("The requested UI state never appeared")

    def js(self, code, *args):
        return self.call("/execute/sync", {"script": code, "args": list(args)})

    def visible(self, text, timeout=15):
        print("Checking", text, flush=True)
        self.wait(
            lambda: self.js(
                "return document.body.innerText.includes(arguments[0])", text
            ),
            timeout,
        )

    def click(self, selector):
        self.wait(
            lambda: self.js("return !!document.querySelector(arguments[0])", selector)
        )
        self.js("document.querySelector(arguments[0]).click()", selector)

    def button(self, name):
        def invoke():
            return self.js(
                """
                const b=Array.from(document.querySelectorAll('button')).find(b =>
                    b.innerText.trim() === arguments[0] && !b.disabled && b.getBoundingClientRect().height)
                if (b) b.click()
                return !!b
            """,
                name,
            )

        self.wait(invoke)

    def project_tab(self, name):
        self.wait(
            lambda: self.js(
                """
            const tab=Array.from(document.querySelectorAll('.pj-tabs [role=tab]'))
                .find(el=>el.innerText.trim()===arguments[0]);
            if (!tab) return false;
            tab.dispatchEvent(new MouseEvent('mousedown', {button:0,bubbles:true}));
            return true;
            """,
                name,
            )
        )

    def fill(self, selector, value):
        self.js(
            """
            const e=document.querySelector(arguments[0])
            const set=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),"value").set
            set.call(e, arguments[1])
            e.dispatchEvent(new Event("input",{bubbles:true}))
        """,
            selector,
            value,
        )

    def shot(self, path):
        if path:
            if "xvfb-run." not in os.environ.get("XAUTHORITY", ""):
                raise ValueError("screenshots require an isolated xvfb-run display")
            self.call("/window/rect", {"x": 0, "y": 0, "width": 1420, "height": 916})
            self.wait(lambda: self.js("return document.fonts.status==='loaded'"))
            self.wait(lambda: self.js("return document.visibilityState === 'visible'"))
            time.sleep(0.4)
            with path.open("xb") as file:
                subprocess.run(
                    ["import", "-window", "root", "png:-"],
                    stdout=file,
                    timeout=10,
                    check=True,
                )


def trial_fixture(ledger):
    """Only synthetic, newly created data in the disposable desktop profile."""
    fixture = """
from faultbook import store, runs
from improve import trials
for index in range(3):
    run = f"worker-{index}"
    task = f"generated-{index}"
    store.write("fixture",run,"run_start",capture="wrapper")
    store.write("fixture",run,"message",capture="wrapper",role="final",text="missing status")
    store.write("fixture",run,"run_end","ok",capture="wrapper",exit_code=0)
    store.write("task",task,"check","error",text="expected 3, observed 1")
    store.write("task",task,"message",role="final",text="missing status",source_run=run)
    trials.record_invalid(runs.read(task,"task"))
print(trials.plans()[0]["group"])
    """
    return subprocess.run(
        [sys.executable, "-B", "-c", fixture],
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(ledger.parent),
            "FAULT_LEDGER_HOME": str(ledger),
        },
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    ).stdout.strip()


def sandbox(driver, args, ledger):
    driver.button("Sandbox")
    driver.visible("Misquoted result")
    driver.visible("The quote does not appear in event 2.")
    driver.visible("All 8 rows verified")
    driver.click('button[aria-label="Run checks"]')
    driver.visible("Check results")
    driver.visible("2 of 4 passed")
    driver.button("Use example fix")
    driver.visible("Draft changed")
    driver.button("Changes")
    driver.wait(
        lambda: driver.js("return !!document.querySelector('.cm-deletedChunk')")
    )
    driver.click('button[aria-label="Run checks"]')
    driver.visible("4 of 4 passed")
    driver.visible("2 more passed")
    driver.shot(args.sandbox_shot)
    driver.button("report.json")
    driver.button("Unknown exits")
    driver.visible("def solve")
    driver.click('button[aria-label="Run checks"]')
    driver.visible("Expected 2, received 3.", timeout=30)
    driver.visible("Python exit 0")
    driver.click('button[aria-label="Ask about checks"]')
    driver.visible("Which checks failed?")
    driver.button("Which checks failed?")
    driver.visible("The Python exercise")
    driver.visible("verifier exited with code 1")
    driver.click(".citations button")
    driver.visible("Event details")
    driver.button("Sandbox")
    driver.visible("Check results")
    driver.button("Use example fix")
    driver.visible("Draft changed")
    driver.click('button[aria-label="Run checks"]')
    driver.visible("4 of 4 passed", timeout=30)
    driver.button("Open timeline")
    driver.visible("6 events")
    driver.button("Sandbox")
    driver.button("Scratchpad")
    driver.visible("JSON tests")
    driver.fill('input[aria-label="Input 1"]', '"scratch-only"')
    driver.click('button[aria-label="Run checks"]')
    driver.visible("1 of 2 passed", timeout=30)
    driver.visible("scratch-only")
    driver.fill('input[aria-label="Expected return 1"]', '"scratch-only"')
    driver.visible("Draft changed")
    driver.click('button[aria-label="Run checks"]')
    driver.visible("2 of 2 passed", timeout=30)
    driver.visible("Different tests")
    driver.button("Setup JSON")
    driver.visible("Scratchpad setup")
    exported = json.loads(driver.js("return document.querySelector('#sb-spec').value"))
    assert exported["tests"][0] == ["scratch-only", "scratch-only"]
    driver.fill(
        "#sb-spec",
        json.dumps(
            {
                "source": "def solve(items):\n    return sorted(items)",
                "tests": [[[3, 1, 2], [1, 2, 3]]],
            }
        ),
    )
    driver.button("Load into editor")
    driver.visible("return sorted(items)")
    assert (
        driver.js(
            """return document.querySelector('input[aria-label="Input 1"]').value"""
        )
        == "[3,1,2]"
    )
    traces = list((ledger / "study" / "sandbox" / "events").glob("*.jsonl"))
    assert len(traces) == 6
    endings = []
    for trace in traces:
        raw = trace.read_text()
        assert "def solve" not in raw and "All 8 rows verified" not in raw
        assert "scratch-only" not in raw
        rows = [json.loads(line) for line in raw.splitlines()]
        count = 2 if rows[0]["data"]["case"] == "scratch" else 4
        assert len([row for row in rows if row["kind"] == "check"]) == count
        assert rows[-1]["kind"] == "run_end"
        endings.append(rows[-1]["data"]["exit_code"])
    assert sorted(endings) == [0, 0, 0, 1, 1, 1]
    print(
        "Native report, diff, Docker, evidence prompts and sandbox history passed",
        flush=True,
    )


def check(driver, args, ledger):
    if args.start_in_projects:
        driver.visible("Project summary", timeout=8)
        driver.visible("Knowledge graph")
        driver.visible("Process outcomes")
        driver.visible("Local workspace")
        assert not driver.js("return !!document.querySelector('.answer')")
        if args.trace:
            driver.visible("21 events")
            driver.visible("State database fallback")
            driver.visible("Skills context budget exceeded")
        else:
            driver.visible("8 events")
            driver.visible("Local index unavailable")
        driver.shot(args.shot)
        driver.button("Ask teacher")
        driver.button("What did the worker leave out?")
        driver.visible("no exact wording match")
        driver.visible("Try this")
        driver.click('button[aria-label="Close teacher"]')
        driver.project_tab("Usage")
        driver.visible("Worker usage")
        driver.visible("Cache reuse")
        if not args.trace:
            driver.visible("2,000")
            driver.visible("$0.006")
            driver.visible("40%")
            driver.button("Show usage events")
            driver.visible("2 of 8 events")
            driver.visible("Execution waterfall")
            driver.click("#line-4 .wf-row")
            driver.visible("1,200 input")
            driver.visible("980 ms")
        driver.project_tab("Overview")
        driver.visible("Recent changes")
        driver.button("Explore")
        driver.visible("Show recorded evidence")
        driver.button("Show recorded evidence")
        driver.visible("Open waterfall at event")
        driver.click('button[aria-label="Search project evidence"]')
        field = 'input[aria-label="Search this project"]'
        driver.wait(
            lambda: driver.js("return !!document.querySelector(arguments[0])", field)
        )
        driver.fill(field, "state" if args.trace else "source files")
        driver.click(".pj-search-results .pj-source")
        driver.visible("Event details")
        driver.button("Back to project")
        driver.visible("Show recorded evidence")
        if not args.trace:
            driver.button("Explore example")
            driver.visible("Read-only example")
            driver.visible("Inventory import")
            driver.project_tab("Usage")
            driver.visible("Worker usage")
            driver.visible("$0.006")
            driver.button("Exit example")
            driver.visible("Project summary")
            assert not driver.js(
                "return document.body.innerText.includes('Read-only example')"
            )
        print(
            "Native projects, usage, graph, teacher, search and evidence links passed",
            flush=True,
        )
        return
    if args.start_in_studies:
        driver.visible("Compare patch selection and fault detection", timeout=8)
        driver.visible("Capture study")
        driver.visible("Feasibility pilot")
        assert not driver.js(
            "return document.body.innerText.includes('Recent sessions')"
        )
        assert not (ledger / "study" / "transfer").exists()
        driver.button("Sessions")
    if args.start_in_sandbox:
        driver.visible("Misquoted result", timeout=8)
        driver.visible("The quote does not appear in event 2.")
        driver.visible("No recorded checks yet.")
        assert not (ledger / "study" / "sandbox").exists()
        assert not driver.js("return !!document.querySelector('.answer')")
        driver.button("Sessions")
    driver.visible("Run timeline")
    driver.visible("Local workspace")
    if args.trace:
        driver.visible("21 events")
        driver.visible("State database fallback")
        driver.visible("Skills context budget exceeded")
        assert (
            driver.js("return document.querySelector('.answer>span').innerText") == "15"
        )
        assert driver.js("return document.querySelector('.total').innerText") == "11"
    else:
        driver.visible("8 events")
    driver.shot(args.shot)
    driver.fill("textarea", "What did the agent leave out?")
    driver.click("button.send")
    driver.visible("Local evidence")
    driver.visible("diagnostic events")
    driver.click(".citations button")
    driver.visible("Event details")
    driver.click("summary")
    driver.visible("fault-event/1")
    driver.button("Fault ledger")
    driver.visible("Weekly report")
    driver.button("Reviews")
    driver.visible("Your labels")
    driver.button("Studies")
    driver.visible("Capture study")
    group = trial_fixture(ledger) if args.trial else None
    driver.button("Harness")
    driver.visible("Release safeguards")
    if group:
        driver.visible("3 linked reports")
        driver.button("Review proposal")
        driver.visible("Approve and test")
        assert driver.js(
            "return document.querySelector('[role=dialog] button.primary').disabled"
        )
        driver.fill('input[aria-label="Confirm evidence group"]', group)
        driver.button("Approve and test")
        driver.visible("Passed local checks", timeout=30)
        driver.visible("False accepts")
        driver.visible("Roll back in the recording workspace")
        trial = ledger / "review/edits.jsonl"
        rows = [json.loads(line) for line in trial.read_text().splitlines()]
        assert len(rows) == 2 and rows[-1]["result"]["released"] is False
        assert len(rows[-1]["conditions"]) == 4
        assert rows[-1]["component"] == "checks"
        assert rows[-1]["group"] == group
    driver.button("Practice")
    driver.visible("Diagnosis practice")
    if args.lab:
        driver.visible("Replay-supported cases")
        assert driver.js("return document.querySelectorAll('.case-row').length") == 10
        driver.click(".case-row")
        driver.visible("Make a prediction")
        assert not driver.js("return document.body.innerText.includes('Verified fix')")
        assert not driver.js(
            "return document.body.innerText.includes('Another possible explanation')"
        )
        for field in ("cause", "evidence", "next_test"):
            driver.fill(f"textarea[name={field}]", "Synthetic workflow test " + field)
        driver.button("Submit diagnosis")
        driver.visible("Choose a probe")
        assert not driver.js("return document.body.innerText.includes('Verified fix')")
        assert not driver.js(
            "return document.body.innerText.includes('Another possible explanation')"
        )
        driver.button("Run test")
        driver.visible("Verified fix", timeout=35)
        driver.visible("Another possible explanation")
        driver.fill("textarea[name=reflection]", "Synthetic test reflection")
        driver.button("Save reflection")
        driver.visible("Reflection saved")
        driver.visible("Repeat with a similar fault")
    if args.sandbox or args.sandbox_shot:
        sandbox(driver, args, ledger)
    print("Native smoke passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    launch = parser.add_mutually_exclusive_group()
    launch.add_argument(
        "--start-in-projects",
        action="store_true",
        help="Verify the project dashboard, teacher and timeline links in isolation",
    )
    launch.add_argument(
        "--start-in-studies",
        action="store_true",
        help="Verify the study dashboard opens without a session list",
    )
    launch.add_argument(
        "--start-in-sandbox",
        action="store_true",
        help="Verify direct launch without executing a draft",
    )
    parser.add_argument(
        "--sandbox",
        action="store_true",
        help="Use the local pinned image for disposable Python drafts",
    )
    parser.add_argument(
        "--sandbox-shot",
        type=Path,
        help="Also check the sandbox and capture the synthetic comparison as a new PNG",
    )
    parser.add_argument(
        "--trial",
        action="store_true",
        help="Run an isolated report check on three generated fixtures",
    )
    parser.add_argument(
        "--trace", type=Path, help="Optional single 21-event wrapper smoke fixture"
    )
    parser.add_argument(
        "--lab",
        type=Path,
        help="Optional verified lab directory. Runs a single Docker probe",
    )
    parser.add_argument(
        "--shot", type=Path, help="Optional new PNG path. May contain private data"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="empeiria-webdriver-") as temp:
        home = Path(temp)
        ledger = home / ".fault-ledger"
        if args.trace:
            if args.trace.is_symlink() or not args.trace.is_file():
                raise ValueError("supply a regular file")
            (ledger / "events").mkdir(mode=0o700, parents=True)
            shutil.copy(args.trace, ledger / "events" / args.trace.name)
        if args.lab:
            target = ledger / "study" / "lab"

            def skip(folder, names):
                return [
                    n
                    for n in names
                    if n == "answers.jsonl" or (Path(folder) / n).is_symlink()
                ]

            shutil.copytree(args.lab, target, ignore=skip)
        env = {
            k: os.environ[k]
            for k in (
                "PATH",
                "DISPLAY",
                "XAUTHORITY",
                "DBUS_SESSION_BUS_ADDRESS",
                "XDG_RUNTIME_DIR",
            )
            if k in os.environ
        }
        env.update(
            HOME=temp,
            FAULT_LEDGER_HOME=str(ledger),
            LANG="C.UTF-8",
            WEBKIT_DISABLE_DMABUF_RENDERER="1",
            LIBGL_ALWAYS_SOFTWARE="1",
            GDK_BACKEND="x11",
            GTK_USE_PORTAL="0",
            NO_AT_BRIDGE="1",
        )
        if args.start_in_projects and not args.trace:
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    (
                        "from faultbook.inspector import example\n"
                        "from faultbook.store import append\n"
                        "for row in example().rows: append(row)"
                    ),
                ],
                check=True,
                cwd=Path(__file__).resolve().parents[2],
                env=env,
            )
        proxy = port()
        endpoint = port()
        driver = Driver(f"http://127.0.0.1:{proxy}")
        proc = subprocess.Popen(
            ["tauri-driver", "--port", str(proxy), "--native-port", str(endpoint)],
            env=env,
            cwd=temp,
            start_new_session=True,
        )
        try:

            def started():
                try:
                    return driver.call("/status")["ready"]
                except (OSError, RuntimeError):
                    return False

            driver.wait(started)
            flags = ["--sandbox"] if args.start_in_sandbox else []
            if args.start_in_studies:
                flags = ["--studies"]
            if args.start_in_projects:
                flags = ["--projects"]
            result = driver.call(
                "/session",
                {
                    "capabilities": {
                        "alwaysMatch": {
                            "tauri:options": {
                                "application": str(args.binary.resolve(strict=True)),
                                "args": flags,
                            }
                        }
                    }
                },
            )
            driver.url += "/session/" + result["sessionId"]
            check(driver, args, ledger)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
