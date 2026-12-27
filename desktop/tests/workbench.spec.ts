import { randomUUID } from "node:crypto"
import { test, expect } from "@playwright/test"

test.beforeEach(async ({ page }) => {
  await page.setExtraHTTPHeaders({ "X-Example-Workspace": randomUUID() })
  await page.goto("/")
  await expect(page.getByRole("heading", { name: "Run timeline" })).toBeVisible()
})

test("navigates diagnostics and verifies a quoted event", async ({ page }) => {
  await page.getByRole("button", { name: "Warnings", exact: false }).first().click()
  await expect(page.getByText("2 of 8 events")).toBeVisible()
  await page.getByRole("button", { name: /Event 2,/ }).click()
  await expect(page.getByText("Event details")).toBeVisible()
  await page.getByText("Raw event", { exact: true }).click()
  await expect(page.getByText(/"schema": "fault-event\/1"/)).toBeVisible()
  await page.getByRole("button", { name: "All events", exact: false }).first().click()
  await expect(page.getByRole("button", { name: /Event 8,/ })).toBeAttached()
})

test("asks locally, follows a citation and clears the question", async ({ page }) => {
  const chat = page.getByRole("textbox", { name: "Ask about this run" })
  await chat.fill("What did the agent leave out? What warnings?")
  await chat.press("Enter")
  await expect(chat).toHaveValue("")
  await expect(page.getByText(/diagnostic events in/)).toBeVisible()
  await page.getByRole("button", { name: "Go to event 2", exact: true }).first().click()
  await expect(page.getByText("Event details")).toBeVisible()
  await page.getByRole("button", { name: "Conversation" }).click()
  await expect(page.getByText(/diagnostic events in/)).toBeVisible()
})

test("no overflow on compact windows or phone", async ({ page }) => {
  for (const width of [1180, 900, 390]) {
    await page.setViewportSize({ width, height: 780 })
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
      .toBe(true)
    await expect(page.getByRole("heading", { name: "Run timeline" })).toBeVisible()
  }
})

test("supports search by keyboard, labels, ledger and practice", async ({ page }) => {
  await page.keyboard.press("Control+f")
  const field = page.getByRole("searchbox", { name: "Filter events" })
  await expect(field).toBeFocused()
  await field.fill("nothing matches")
  await expect(page.getByText("No matching events")).toBeVisible()
  await field.press("Escape")
  await page.getByRole("button", { name: /Event 4,/ }).click()
  await page.getByRole("button", { name: "Label event" }).click()
  await page.getByLabel("Symptom").fill("Import missed one row")
  await page.getByRole("button", { name: "Save label" }).click()
  await expect(page.getByText("Label saved")).toBeVisible()
  await page.getByRole("button", { name: "Reviews", exact: true }).click()
  await expect(page.getByText("Import missed one row")).toBeVisible()
  await page.getByRole("button", { name: "Add to ledger" }).first().click()
  await page.getByRole("button", { name: "Fault ledger", exact: true }).click()
  await expect(page.getByText("Import missed one row").first()).toBeVisible()
  await page.getByRole("button", { name: "Practice", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Diagnosis practice" })).toBeVisible()
})

test("expands one burst, then collapses it without disturbing filters", async ({ page }) => {
  await page.getByRole("button", { name: "Expand 2 repeated events" }).click()
  await expect(page.getByRole("button", { name: /Event 3,/ })).toBeVisible()
  await page.getByRole("button", { name: "Collapse 2 repeated events" }).click()
  await expect(page.getByRole("button", { name: /Event 3,/ })).toHaveCount(0)
  await page.getByRole("button", { name: "Filter by stream" }).click()
  await page.getByRole("menuitem", { name: "stderr" }).click()
  await expect(page.getByText("2 of 8 events")).toBeVisible()
  await page.getByRole("button", { name: "Show all occurrences" }).click()
  await expect(page.getByRole("button", { name: /Event 3,/ })).toBeVisible()
})

test("separates label drafts when switching reviewers and clears stale comparisons", async ({
  page,
}) => {
  await page.getByRole("button", { name: /Event 5,/ }).click()
  await page.getByRole("button", { name: "Label event" }).click()
  await page.getByLabel("Symptom").fill("First review only")
  await page.getByRole("button", { name: "Save label" }).click()
  await expect(page.getByText("Label saved")).toBeVisible()
  await page.getByRole("button", { name: /Example workspace/ }).click()
  await page.getByLabel("Reviewer alias").fill("second")
  await page.getByRole("button", { name: "Save reviewer" }).click()
  await page.getByRole("button", { name: "Reviews", exact: true }).click()
  await expect(page.getByText("No labels saved")).toBeVisible()
  await expect(page.getByText("First review only")).toHaveCount(0)
  await page.getByLabel("Second reviewer alias").fill("reader")
  await page.getByRole("button", { name: "Compare", exact: true }).click()
  await expect(page.getByText(/both reviewers need/i)).toBeVisible()
})

test("works from keyboard and mobile inspector without horizontal scroll", async ({ page }) => {
  await page.keyboard.press("Control+k")
  const dialog = page.getByRole("dialog")
  await expect(dialog).toBeVisible()
  await page.getByRole("searchbox", { name: "Search sessions" }).fill("missing")
  await expect(page.getByText(/no matching sessions/i)).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(dialog).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 800 })
  await page.getByRole("button", { name: "Inspect", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Final answer" })).toBeVisible()
  await page.getByRole("button", { name: "Close inspector" }).click()
  await page.getByRole("button", { name: /Event 4,/ }).click()
  await expect(page.getByRole("heading", { name: "Event details" })).toBeVisible()
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    .toBe(true)
})

test("shows transfer status while the evaluation is sealed", async ({ page }) => {
  await page.getByRole("button", { name: "Studies", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Harness transfer" })).toBeVisible()
  await expect(page.getByText(/Not run · No final results/)).toBeVisible()
  await expect(page.getByRole("button", { name: /launch|run study|unlock/i })).toHaveCount(0)
})

test("keeps each study filter independent and labels aggregate outcomes", async ({ page }) => {
  const rate = (found: number, planted: number, clean: number) => ({
    ordinary: {
      found,
      planted,
      clean,
      clean_alarms: 1,
      recall: found / planted,
      precision: 1,
      clean_alarm_rate: 1 / clean,
    },
  })
  function record(pilot: boolean) {
    const attempts = pilot ? 30 : 540
    const metric = { estimate: 0, interval: [-0.12, 0.12] }
    return {
      complete: true,
      feasible: pilot,
      stats: {
        attempts,
        wrapper_exits: pilot ? { 0: 30 } : { 0: 537, 1: 3 },
        tokens: { input: 150, output: 27 },
        invalid_worker: 4,
        invalid_review: 1,
        overall: rate(3, pilot ? 12 : 225, pilot ? 3 : 45),
        by_worker: { A: rate(1, pilot ? 4 : 75, pilot ? 1 : 15) },
        recall_difference: metric,
        alarm_difference: metric,
        unreported_share: 0.75,
      },
    }
  }
  await page.route("**/__example", async (route) => {
    if (route.request().postDataJSON().op !== "studies") return route.continue()
    return route.fulfill({
      json: {
        pilot: record(true),
        capture: record(false),
        transfer: { complete: false, status: "planned", attempts: 0 },
      },
    })
  })
  await page.getByRole("button", { name: "Studies", exact: true }).click()
  const main = page.locator("section.study").filter({ hasText: "Capture study" })
  const pilot = page.locator("section.study").filter({ hasText: "Feasibility pilot" })
  await page.getByLabel("Breakdown capture").selectOption("A")
  await expect(page.getByLabel("Breakdown pilot")).toHaveValue("Overall")
  await expect(main.getByText("1/75")).toBeVisible()
  await expect(main.getByText("6.7% (1/15)")).toBeVisible()
  await expect(pilot.getByText("3/12")).toBeVisible()
  await expect(main.getByText("Collection complete")).toBeVisible()
  await expect(pilot.getByText("Pilot passed")).toBeVisible()
  await expect(main.getByText(/All workers · 537 with exit 0 · 3 with exit 1/)).toBeVisible()
  await expect(main.getByText(/4 worker outputs and 1 outside review failed validation/)).toBeVisible()
  await expect(main.getByText(/Change in clean alarms/)).toHaveCount(0)
  await page.getByLabel("Breakdown capture").selectOption("Overall")
  await expect(main.getByText(/Change in clean alarms/)).toBeVisible()
  await expect(main.getByText(/5 percentage points/)).toBeVisible()
})

test("imports a local ATIF session, preserving unknown exit and escaped message text", async ({
  page,
}) => {
  const payload = {
    schema_version: "ATIF-v1.8",
    session_id: "safe-example",
    agent: { name: "DemoImporter", version: "1" },
    steps: [
      { step_id: 1, source: "user", message: "Review a fixture" },
      { step_id: 2, source: "agent", message: "<img onerror=alert(1)> done" },
    ],
  }
  await page.getByRole("button", { name: /Import ATIF/ }).click()
  await page.locator("input[type=file]").setInputFiles({
    name: "example.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(payload)),
  })
  await expect(page.getByText("Imported 1 session")).toBeVisible()
  await expect(page.getByText("Exit unknown")).toBeVisible()
  await expect(page.getByText(/<img onerror=alert/).first()).toBeVisible()
  await expect(page.locator("img[onerror]")).toHaveCount(0)
})

test("records an isolated failing example and opens its actual wrapper trace", async ({ page }) => {
  await page.getByRole("button", { name: "Record a run" }).click()
  await page.getByRole("button", { name: "Record sample check" }).click()
  await expect(page.getByText("Exit 3", { exact: true })).toBeVisible()
  await expect(page.getByText("Wrapper", { exact: true }).first()).toBeVisible()
  await expect(page.getByText(/expected 8 rows, found 7/i).first()).toBeVisible()
  await expect(page.getByText(/No final message was captured/)).toBeVisible()
})

test("reviews a shared sample blindly with a confirmed clean disagreement", async ({ page }) => {
  await page.getByRole("button", { name: "Reviews", exact: true }).click()
  await page.getByRole("button", { name: "Draw sample" }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByText("Select evidence")).toBeVisible()
  await expect(dialog.getByText(/Detector|diagnostic|findings/i)).toHaveCount(0)
  await dialog.getByRole("checkbox", { name: /Event 1,/ }).check()
  await dialog.getByLabel("Observed symptom").fill("Dropped a row")
  await dialog.getByLabel("Category").selectOption("tool use")
  await dialog.getByRole("button", { name: "Add fault" }).click()
  await dialog.getByRole("button", { name: "Submit review" }).click()
  await expect(page.getByText("1 of 1 reviewed")).toBeVisible()
  await page.getByRole("button", { name: "Measure sample" }).click()
  await expect(page.getByText("Clean alarm rate")).toBeVisible()
  await page.getByRole("button", { name: /Example workspace/ }).click()
  await page.getByLabel("Reviewer alias", { exact: true }).fill("peer")
  await page.getByRole("button", { name: "Save reviewer" }).click()
  await expect(page.getByText("Dropped a row")).toHaveCount(0)
  await expect(page.getByText("Clean alarm rate")).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 800 })
  await page.getByRole("button", { name: "Review sample" }).click()
  await expect(dialog.getByText("Select evidence")).toBeVisible()
  expect(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true)
  await dialog.getByRole("button", { name: "No fault observed" }).click()
  await expect(page.getByText("1 of 1 reviewed")).toBeVisible()
  await page.getByLabel("Compare sample with").fill("reader")
  await page.getByRole("button", { name: "Compare sample" }).click()
  await expect(page.getByText(/0% agreement across 1 session/)).toBeVisible()
  await expect(page.getByText(/peer · No fault \/ reader · Tool use · #1 \(unknown\)/)).toBeVisible()
})

test("asks for every event inline and follows a collapsed occurrence", async ({ page }) => {
  await page.getByRole("button", { name: "Conversation" }).click()
  await page.getByRole("button", { name: "Show the full timeline" }).click()
  await expect(page.getByText(/Events 1–8 of 8/)).toBeVisible()
  await expect(page.getByRole("button", { name: /Go to event \d+$/ })).toHaveCount(8)
  await expect(page.getByRole("button", { name: "Copy answer" })).toBeVisible()
  await page.getByRole("button", { name: "Go to event 3", exact: true }).click()
  await expect(page.getByText("Event #3", { exact: true })).toBeVisible()
  await expect(page.getByRole("button", { name: /Event 3,/ })).toBeVisible()
})

test("shows an evidence-bound trial without exposing a branch action in browser previews", async ({
  page,
}) => {
  let starts = 0
  await page.route("**/__example", async (route) => {
    const data = route.request().postDataJSON()
    if (data.op === "trial_start") starts++
    if (data.op === "plans") {
      return route.fulfill({
        json: [
          {
            group: "G-00000000000000123456",
            proof: "p",
            ready: true,
            candidate: "a".repeat(64),
            parent: "b".repeat(64),
            references: [1, 2, 3].map((n) => ({
              fault_id: "F-" + n,
              agent: "demo",
              run_id: "case-" + n,
              event: "e" + n,
              version: 1,
            })),
            limits: { repeats: 3, maximum_drop: 0, cost: 1, seconds: 10 },
          },
        ],
      })
    }
    await route.continue()
  })
  await page.getByRole("button", { name: "Harness", exact: true }).click()
  await expect(page.getByText("3 linked reports")).toBeVisible()
  await page.getByRole("button", { name: "Review proposal" }).click()
  const modal = page.getByRole("dialog")
  await expect(modal.getByText("G-00000000000000123456", { exact: true })).toBeVisible()
  await expect(modal.getByText(/Open the desktop app/)).toBeVisible()
  await expect(modal.getByRole("button", { name: "Approve and test" })).toHaveCount(0)
  await page.keyboard.press("Escape")
  await page.getByLabel("Trial collection").selectOption("pilot")
  await expect(page.getByText("Release safeguards")).toBeVisible()
  expect(starts).toBe(0)
})

test("browses beyond the first hundred sessions and resets paging for a search", async ({ page }) => {
  await page.route("**/__example", async (route) => {
    if (route.request().postDataJSON().op !== "list") return route.continue()
    const runs = Array.from({ length: 251 }, (_, i) => ({
      agent: "worker",
      capture: "event",
      run_id: "fixture-" + i,
      modified: 1700000000 + i,
    }))
    await route.fulfill({
      json: {
        categories: [],
        external: false,
        runs: [{ agent: "example", capture: "event", run_id: "example", modified: 1700000300 }, ...runs],
      },
    })
  })
  await page.getByRole("button", { name: "Refresh data" }).click()
  await page.keyboard.press("Control+k")
  const modal = page.getByRole("dialog")
  await modal.getByRole("button", { name: "Next sessions" }).click()
  await expect(modal.getByText("fixture-154", { exact: true })).toBeVisible()
  await modal.getByRole("button", { name: "Next sessions" }).click()
  await expect(modal.getByText("fixture-250", { exact: true })).toBeVisible()
  await modal.getByRole("button", { name: "Previous sessions" }).click()
  await modal.getByRole("searchbox").fill("fixture-25")
  await expect(modal.getByText("fixture-25", { exact: true })).toBeVisible()
  await expect(modal.getByText("fixture-250", { exact: true })).toBeVisible()
})

test("jumps into a long ATIF session without mounting the whole event list", async ({ page }) => {
  const payload = {
    schema_version: "ATIF-v1.8",
    session_id: "long",
    agent: { name: "long-worker", version: "1" },
    steps: Array.from({ length: 1200 }, (_, i) => ({
      step_id: i + 1,
      source: i % 2 ? "agent" : "user",
      message: "Example step " + i,
    })),
  }
  await page.getByRole("button", { name: "Import ATIF" }).click()
  await page.locator("input[type=file]").setInputFiles({
    name: "long.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(payload)),
  })
  await expect(page.getByText("1202 events").first()).toBeVisible()
  await expect(page.getByRole("listitem")).toHaveCount(150)
  expect(await page.locator(".mark").count()).toBeLessThan(600)
  const composer = page.getByRole("textbox", { name: "Ask about this run" })
  await composer.fill("Show events 1001–1003")
  await composer.press("Enter")
  await page.getByRole("button", { name: "Go to event 1002", exact: true }).click()
  await expect(page.getByRole("button", { name: /Event 1002,/ })).toBeVisible()
  await expect(page.getByRole("listitem")).toHaveCount(150)
  await page.getByRole("button", { name: "Previous events" }).click()
  await expect(page.getByRole("button", { name: /Event 751,/ })).toBeVisible()
  await page.getByRole("button", { name: "Next events" }).click()
  await expect(page.getByRole("button", { name: /Event 901,/ })).toBeVisible()
})

test("offers a fresh follow-up after both related exercises were completed", async ({ page }) => {
  const done = { step: "complete", task: "Respect a saved choice", title: "Feature settings" }
  const due = { ...done, id: "repeat-1", step: "diagnose", review_of: "price" }
  await page.route("**/__example", async (route) => {
    const q = route.request().postDataJSON()
    if (q.op === "cases")
      return route.fulfill({
        json: [
          { ...done, id: "price", title: "Price overrides", due_at: 900, follow_up: "switch" },
          { ...done, id: "switch" },
          due,
        ],
      })
    if (q.op === "start_case" && q.key === due.id)
      return route.fulfill({
        json: {
          ...due,
          fault_id: "switch",
          code: "return value or default",
          symptom: "wrong value",
          event_id: "123456789",
        },
      })
    await route.continue()
  })
  await page.getByRole("button", { name: "Practice", exact: true }).click()
  const group = page.getByRole("region", { name: "Weekly follow-ups" })
  await expect(group.getByText("0 of 1 complete")).toBeVisible()
  await expect(page.getByText("2 of 2 complete")).toBeVisible()
  await group.getByRole("button", { name: /Feature settings/ }).click()
  await expect(page.getByText("Make a prediction")).toBeVisible()
  await expect(page.getByText("Verified fix")).toHaveCount(0)
  await expect(page.getByText("Your prediction")).toHaveCount(0)
})

test("the automatic example checks its own provider capability and defaults to local", async ({
  page,
}) => {
  await page.route("**/__example", async (route) => {
    const q = route.request().postDataJSON()
    if (q.op === "list")
      return route.fulfill({ json: { runs: [], categories: [], external: q.scope === "example" } })
    return route.continue()
  })
  await page.reload()
  await expect(page.getByRole("heading", { name: "Run timeline" })).toBeVisible()
  await expect(page.getByLabel("Answer mode")).toHaveValue("local")
})

test("each external example prompt requires a visible opt-in after local replies", async ({ page }) => {
  const sends: boolean[] = []
  await page.route("**/__example", async (route) => {
    const q = route.request().postDataJSON()
    if (q.op === "list" && q.scope === "example")
      return route.fulfill({
        json: {
          runs: [{ agent: "example", run_id: "example", capture: "event", modified: 42 }],
          categories: [],
          external: true,
        },
      })
    if (q.op === "ask") {
      sends.push(q.external)
      if (q.external)
        return route.fulfill({
          json: { source: "external", numbers: [4], text: "Row check failed (#4)." },
        })
    }
    return route.continue()
  })
  await expect(page.getByLabel("Answer mode")).toHaveCount(0)
  await page.keyboard.press("Control+k")
  await page.getByLabel("Session collection").selectOption("example")
  await page.getByRole("dialog").locator(".browse-row").first().click()
  const mode = page.getByLabel("Answer mode")
  await expect(mode).toHaveValue("local")
  const field = page.getByLabel("Ask about this run", { exact: true })
  await field.fill("Show the final answer")
  await field.press("Enter")
  await expect(page.getByText("Local evidence")).toBeVisible()
  await mode.selectOption("remote")
  await expect(page.getByText(/sends your question and the built-in example/)).toBeVisible()
  await field.fill("Which example check failed?")
  await field.press("Enter")
  await expect(page.getByText("External suggestion")).toBeVisible()
  await expect(mode).toHaveValue("local")
  await field.fill("Show the final answer")
  await field.press("Enter")
  await expect(page.getByText("Local evidence")).toHaveCount(2)
  expect(sends).toEqual([false, true, false])
})

test("fits timeline controls and keeps marker targets separate at small widths", async ({ page }) => {
  for (const width of [320, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 720 })
    await expect
      .poll(() =>
        page.locator(".mark").evaluateAll((elements) => {
          const boxes = elements.map((e) => e.getBoundingClientRect())
          return (
            boxes.length > 0 &&
            boxes.every(
              (a, i) =>
                a.width >= 24 &&
                a.height >= 24 &&
                boxes
                  .slice(i + 1)
                  .every(
                    (b) =>
                      a.right <= b.left + 0.25 ||
                      b.right <= a.left + 0.25 ||
                      a.bottom <= b.top + 0.25 ||
                      b.bottom <= a.top + 0.25,
                  ),
            )
          )
        }),
      )
      .toBe(true)
    const invisible = await page
      .locator(".trace-tools button")
      .evaluateAll((elements) =>
        elements
          .filter((e) => e.getBoundingClientRect().right > innerWidth)
          .map((e) => e.getAttribute("aria-label")),
      )
    expect(invisible, "all toolbar actions fit at " + width).toEqual([])
    const targets = page.locator(".mark-evidence, .fold, .trace-bottom button")
    expect(
      await targets.evaluateAll((controls) =>
        controls.every((c) => {
          const r = c.getBoundingClientRect()
          return r.left >= 0 && r.width >= 24 && r.height >= 24 && r.right <= innerWidth
        }),
      ),
    ).toBe(true)
  }
  await page.getByRole("button", { name: "Locate event 4", exact: true }).click()
  await expect(page.getByText("Event #4", { exact: true })).toBeVisible()
})

test("keeps utilities mentioned only in non-UI files out of the stylesheet", async ({ page }) => {
  // This sentinel occurs only in this test. Scanning tests and build scripts
  // would unexpectedly generate a new CSS rule for the application.
  const padding = await page.evaluate(() => {
    const element = document.createElement("div")
    element.className = "pt-[347px]"
    document.body.append(element)
    const value = getComputedStyle(element).paddingTop
    element.remove()
    return value
  })
  expect(padding).toBe("0px")
})
