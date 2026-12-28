import { randomUUID } from "node:crypto"
import { expect, test, type Page } from "@playwright/test"

test.beforeEach(async ({ page }) => {
  await page.setExtraHTTPHeaders({ "X-Example-Workspace": randomUUID() })
})
const button = (p: Page, name: string) => p.getByRole("button", { name, exact: true })
const tab = (p: Page, name: string) => p.getByRole("tab", { name, exact: true })
const title = (p: Page, name: string) => p.getByRole("heading", { name, exact: true }).first()
async function open(page: Page) {
  await page.goto("/?projects")
  await expect(title(page, "Project summary")).toBeVisible({ timeout: 3500 })
}
async function create(page: Page, name: string) {
  await button(page, "New project").click()
  await page.getByLabel("Project name").fill(name)
  await button(page, "Create project").click()
  await expect(title(page, name)).toBeVisible()
}
test("opens the project overview with live cards, reads only project data and follows an event", async ({
  page,
}) => {
  const calls = new Set<string>()
  page.on("request", (r) => {
    if (r.url().endsWith("/__example")) calls.add(r.postDataJSON().op)
  })
  await page.addInitScript(() => Object.assign(window, { __EMPEIRIA_PROJECTS__: true }))
  await page.goto("/")
  await expect(title(page, "Project summary")).toBeVisible({ timeout: 3500 })
  await expect(title(page, "Knowledge graph")).toBeVisible()
  await expect(title(page, "Process outcomes")).toBeVisible()
  await expect(title(page, "Diagnostics")).toBeVisible()
  await expect(page.getByText(/appeared 2 times/).first()).toBeVisible()
  expect([...calls].sort()).toEqual(["project", "projects"])
  await page
    .getByRole("button", { name: /Open event 2 in / })
    .first()
    .click()
  await expect(title(page, "Run timeline")).toBeVisible()
  await expect(page.getByText("Event details")).toBeVisible()
  await button(page, "Back to project").click()
  await expect(title(page, "Project summary")).toBeVisible()
})
test("creates, renames, moves a session and restores automatic grouping", async ({ page }) => {
  await open(page)
  await create(page, "Garden lab")
  await button(page, "Manage sessions").click()
  await page.getByRole("checkbox", { name: /example/ }).check()
  await button(page, "Move 1 session").click()
  await expect(title(page, "Project summary")).toBeVisible()
  await button(page, "Project settings").click()
  await page.getByLabel("Project name").fill("Seed inventory")
  await button(page, "Save name").click()
  await expect(title(page, "Seed inventory")).toBeVisible()
  await page.reload()
  await expect(title(page, "Seed inventory")).toBeVisible()
  await button(page, "Manage sessions").click()
  await page.getByRole("checkbox", { name: /example/ }).check()
  await page.getByLabel("Destination project").selectOption("auto")
  await button(page, "Restore grouping").click()
  await expect(title(page, "Add a session")).toBeVisible()
  await button(page, "Open project Example 1 session").click()
  await expect(title(page, "Project summary")).toBeVisible()
})
test("examines graph neighbours, searches by type and opens evidence on the timeline", async ({
  page,
}) => {
  await open(page)
  await tab(page, "Knowledge graph").click()
  await expect(page.getByRole("region", { name: "Graph canvas" })).toBeVisible()
  await button(page, "Zoom in").click()
  await button(page, "Fit graph").click()
  await page.getByLabel("Find a node").fill("importer.py")
  await button(page, "Focus importer.py File").click()
  await expect(title(page, "importer.py")).toBeVisible()
  await expect(page.getByText("changed", { exact: true }).first()).toBeVisible()
  await button(page, "Previous node").click()
  await page.getByLabel("Find a node").fill("index")
  await button(page, "Focus Local index unavailable Diagnostic").click()
  await expect(page.getByText(/importer switched to reading/).first()).toBeVisible()
  await page
    .getByRole("button", { name: /Open event 3 in / })
    .first()
    .click()
  await expect(title(page, "Run timeline")).toBeVisible()
  await expect(page.getByText("Event details")).toBeVisible()
})
test("separates the descriptive study from frozen data and saves a baseline", async ({ page }) => {
  await open(page)
  await tab(page, "Study").click()
  await expect(title(page, "Project study")).toBeVisible()
  await expect(title(page, "Recurring diagnostics")).toBeVisible()
  await button(page, "Save snapshot").click()
  await expect(page.getByText("Snapshot 1", { exact: true }).first()).toBeVisible()
  await expect(button(page, "Save snapshot")).toBeDisabled()
  await tab(page, "Trajectories").click()
  await page.getByLabel("Search recorded events").fill("row count")
  await expect(page.getByText("1 of 8 events", { exact: true })).toBeVisible()
  await page
    .getByRole("button", { name: /Open event 6 in / })
    .first()
    .click()
  await expect(title(page, "Run timeline")).toBeVisible()
})
test("teaches from the current project, follows citations and keeps the conversation local", async ({
  page,
}) => {
  await open(page)
  await button(page, "Ask teacher").click()
  const ask = page.getByRole("textbox", { name: "Ask about this project" })
  await ask.fill("Did the worker leave out the warning?")
  await ask.press("Enter")
  const tutor = page.getByRole("region", { name: "Project teacher" })
  await expect(tutor.getByText(/no exact wording match/)).toBeVisible()
  await expect(tutor.getByText("Try this", { exact: true })).toBeVisible()
  await expect(ask).toHaveValue("")
  await ask.fill("Did it pass?")
  await ask.press("Enter")
  await expect(tutor.getByText(/latest session exited with code 0/)).toBeVisible()
  await button(page, "Close teacher").click()
  await create(page, "Garden lab")
  await expect(page.getByText(/latest session exited with code/)).toHaveCount(0)
  await button(page, "Open project Example 1 session").click()
  await button(page, "Ask teacher").click()
  await expect(ask).toHaveValue("")
  await expect(tutor.getByText(/latest session exited with code/)).toHaveCount(0)
})
test("builds a note around live evidence and saves a validated A2UI section", async ({ page }) => {
  await open(page)
  await button(page, "New section").click()
  await page.getByLabel("Section name").fill("Follow up")
  await page.getByLabel("Written note").fill("Check the header on the next import.")
  await page.getByLabel("Live collection").selectOption("check")
  await button(page, "Save section").click()
  await expect(title(page, "Follow up")).toBeVisible()
  await expect(page.getByText("Check the header on the next import.")).toBeVisible()
  await expect(page.getByText("row count", { exact: true }).first()).toBeVisible()
  await button(page, "New section").click()
  await page.getByLabel("Section name").fill("Daily report")
  await button(page, "A2UI").click()
  await page.getByLabel("Surface JSON").fill('{"version":"1.0","createSurface":{}}')
  await button(page, "Preview layout").click()
  await expect(page.getByRole("alert").first()).toBeVisible()
  await expect(button(page, "Save section")).toBeDisabled()
  await button(page, "Load example").click()
  await button(page, "Preview layout").click()
  await expect(page.getByText("Which checks need another look?")).toBeVisible()
  await button(page, "Save section").click()
  await expect(title(page, "Daily report")).toBeVisible()
  await expect(title(page, "Process outcomes")).toBeVisible()
  await page.reload()
  await tab(page, "Sections 2").click()
  await page.getByRole("button", { name: /Open section Daily report/ }).click()
  await button(page, "Edit section").click()
  await button(page, "Archive section").click()
  await button(page, "Confirm archive").click()
  await expect(page.getByRole("button", { name: /Open section Follow up/ })).toBeVisible()
  await expect(page.getByRole("button", { name: /Open section Daily report/ })).toHaveCount(0)
})
test("supports keyboard and narrow screens without sideways page overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 })
  await open(page)
  for (const name of ["Overview", "Study", "Knowledge graph", "Trajectories", "Sections"]) {
    await tab(page, name).click()
    await expect(tab(page, name)).toHaveAttribute("aria-selected", "true")
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await button(page, "Ask teacher").click()
  await expect(page.getByRole("textbox", { name: "Ask about this project" })).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(page.getByRole("region", { name: "Project teacher" })).toHaveCount(0)
  await button(page, "New section").click()
  await expect(page.getByRole("dialog")).toBeVisible()
})

test("searches the full project and opens the matching source", async ({ page }) => {
  await open(page)
  await button(page, "Search project evidence").click()
  const search = page.getByRole("textbox", { name: "Search this project" })
  await search.fill("source files")
  const list = page.getByRole("dialog")
  await expect(list.getByRole("button", { name: /Open event [23] in / })).toHaveCount(2)
  await list.getByRole("button", { name: /Open event 3 in / }).click()
  await expect(title(page, "Run timeline")).toBeVisible()
  await expect(page.getByText("Event details")).toBeVisible()
})

test("quotes project labels and keeps recording into a renamed project", async ({ page }) => {
  await open(page)
  await create(page, "Lila's $(example)")
  const command = page.locator(".pj-capture pre")
  await expect(command).toContainText("--project='Lila'\\''s $(example)' -- COMMAND")
  await button(page, "Project settings").click()
  await page.getByLabel("Project name").fill("Lila's garden")
  await button(page, "Save name").click()
  await expect(title(page, "Lila's garden")).toBeVisible()
  await expect(command).toContainText("--project='Lila'\\''s $(example)' -- COMMAND")
})
test("uses project shortcuts and reveals comparison citations on demand", async ({ page }) => {
  await open(page)
  await page.keyboard.press("Control+f")
  await expect(page.getByLabel("Search this project")).toBeFocused()
  await page.keyboard.press("Escape")
  await page.keyboard.press("Control+k")
  await expect(title(page, "Switch project")).toBeVisible()
  await expect(page.getByLabel("Search projects")).toBeFocused()
  await page.keyboard.press("Escape")
  await tab(page, "Study").click()
  const disclosure = page.locator(".pj-comparison").first()
  const sources = disclosure.getByRole("button", { name: /Open event/, includeHidden: true })
  await expect(sources).toHaveCount(0)
  await disclosure.locator("summary").click()
  await expect(sources.first()).toBeVisible()
  await disclosure.locator("summary").click()
  await expect(sources).toHaveCount(0)
})

test("a repeated question reuses the local turn until the user clears it", async ({ page }) => {
  let calls = 0
  page.on("request", (r) => {
    if (r.url().endsWith("/__example") && r.postDataJSON().op === "project_ask") calls++
  })
  await open(page)
  await button(page, "Ask teacher").click()
  const ask = page.getByRole("textbox", { name: "Ask about this project" })
  async function question(times: number) {
    await ask.fill("Did it pass?")
    await ask.press("Enter")
    await expect(page.getByText("Try this", { exact: true })).toHaveCount(times)
  }
  await question(1)
  await question(2)
  expect(calls).toBe(1)
  await button(page, "Clear chat").click()
  await question(1)
  expect(calls).toBe(2)
})

test("a narrow project fills its workspace, leaves citations tappable and exposes every tab", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 760 })
  await open(page)
  const heading = page.locator(".pj-heading")
  expect(await heading.evaluate((h) => h.scrollWidth - h.clientWidth)).toBeLessThanOrEqual(1)
  expect(
    await page
      .locator(".pj-cite")
      .first()
      .evaluate((e) => e.clientHeight),
  ).toBeGreaterThanOrEqual(24)
  await tab(page, "Overview").focus()
  await page.keyboard.press("End")
  await expect(tab(page, "Sections")).toBeInViewport({ ratio: 0.99 })
})

test("keeps the current project and skips reloading its graph when another checkout changes", async ({
  page,
}) => {
  let lists = 0
  const opened: string[] = []
  await page.route("**/__example", async (route) => {
    const body = route.request().postDataJSON()
    if (body.op === "project") opened.push(body.project)
    if (body.op !== "projects") return route.continue()
    const response = await route.fetch()
    const index = await response.json()
    const first = { ...index.projects[0], revision: "same" }
    const other = { ...first, id: "other", name: "New activity", revision: "newer" }
    lists++
    return route.fulfill({
      response,
      json: { ...index, revision: String(lists), projects: lists === 1 ? [first] : [other, first] },
    })
  })
  await open(page)
  await tab(page, "Study").click()
  await expect(title(page, "Project study")).toBeVisible()
  await page.evaluate(() => window.dispatchEvent(new Event("focus")))
  await expect(button(page, "Open project New activity 1 session")).toBeVisible()
  await expect(title(page, "Project study")).toBeVisible()
  expect(opened).toHaveLength(1)
})

test("shows reported local token counts once when reusing a lesson", async ({ page }) => {
  await page.route("**/__example", async (route) => {
    const body = route.request().postDataJSON()
    if (body.op !== "project_ask") return route.continue()
    const response = await route.fetch()
    const answer = await response.json()
    await route.fulfill({
      response,
      json: { ...answer, source: "model", usage: { prompt_tokens: 380, completion_tokens: 62 } },
    })
  })
  await open(page)
  await button(page, "Ask teacher").click()
  const ask = page.getByRole("textbox", { name: "Ask about this project" })
  for (const count of [1, 2]) {
    await ask.fill("Did it pass?")
    await ask.press("Enter")
    await expect(page.getByText("Try this", { exact: true })).toHaveCount(count)
    await expect(page.getByText("380 input tokens · 62 output tokens")).toHaveCount(1)
  }
  await expect(page.getByText(/Reusing the previous answer/)).toBeVisible()
})

test("exposes visible evidence labels and links tabs to valid panels", async ({ page }) => {
  await open(page)
  await expect(page.locator(".pj-folder").first()).toHaveAccessibleName(/Example 1 session/)
  await expect(page.locator(".pj-cite").first()).toHaveAccessibleName(/1 Open event/)
  for (const name of ["Knowledge graph", "Trajectories"]) {
    const trigger = tab(page, name)
    await trigger.click()
    const panel = await trigger.getAttribute("aria-controls")
    expect(panel).toMatch(/^\S+$/)
    await expect(page.getByRole("tabpanel")).toHaveAttribute("id", panel!)
    if (name === "Knowledge graph") {
      await expect(page.locator(".pj-node").filter({ hasText: "importer.py" })).toHaveAccessibleName(
        /File importer\.py/,
      )
    } else {
      await expect(page.locator(".pj-step").nth(1)).toHaveAccessibleName(
        /Local index unavailable.*Open event 2/,
      )
    }
  }
})

test("compares usage, drills into the waterfall and follows the same source", async ({ page }) => {
  await open(page)
  await tab(page, "Usage").click()
  const usage = page.getByRole("region", { name: "Worker usage" })
  await expect(usage).toContainText("2,000")
  await expect(usage).toContainText("480")
  await expect(usage).toContainText("40%")
  await expect(usage).toContainText("$0.006")
  await expect(usage).toContainText(/estimated/i)
  await button(page, "Cost by session").click()
  await expect(button(page, "Cost by session")).toHaveAttribute("aria-pressed", "true")
  await button(page, "Show usage events").click()
  await expect(page.getByLabel("Event type")).toHaveValue("usage")
  await expect(page.getByText("2 of 8 events", { exact: true })).toBeVisible()
  const chart = page.getByRole("region", { name: "Execution waterfall" })
  await expect(chart).toBeVisible()
  await expect(chart.locator(".wf-span")).toHaveCount(1)
  await expect(chart.locator(".wf-point")).toHaveCount(1)
  const fourth = chart.getByRole("button", { name: /^Event 4\b/ })
  await fourth.click()
  await expect(fourth).toHaveAttribute("aria-expanded", "true")
  await expect(chart).toContainText("980 ms")
  await expect(chart).toContainText("1,200 input")
  await chart.getByRole("button", { name: /Open event 4 in / }).click()
  await expect(title(page, "Run timeline")).toBeVisible()
  await expect(page.getByText("Event details")).toBeVisible()
  await button(page, "Waterfall").click()
  await expect(chart.locator(".wf-span")).toHaveCount(2)
  await expect(chart.locator(".wf-point")).toHaveCount(6)
  await chart.getByRole("button", { name: /^Event 6\b/ }).click()
  await button(page, "Inspect event 6").click()
  await expect(page.getByText("Event details")).toBeVisible()
  await button(page, "List").click()
  await expect(page.locator("#line-6")).toBeVisible()
})

test("keeps the clock fixed while filtering and works at phone width", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  await open(page)
  await tab(page, "Trajectories").click()
  await button(page, "Waterfall").click()
  const chart = page.getByRole("region", { name: "Execution waterfall" })
  await expect(chart.locator(".wf-span")).toHaveCount(2)
  const before = await chart.locator(".wf-span").first().getAttribute("style")
  await page.getByLabel("Event type").selectOption("diagnostics")
  await expect(chart.locator(".wf-span")).toHaveCount(1)
  expect(await chart.locator(".wf-span").first().getAttribute("style")).toBe(before)
  await chart.getByRole("button", { name: /^Event 2\b/ }).press("Enter")
  await expect(chart).toContainText("Local index unavailable")
  await expect(chart).toContainText("Duration unknown")
  for (const name of ["Trajectories", "Usage"]) {
    await tab(page, name).click()
    expect(
      await page.locator(".pj-scroll").evaluate((e) => e.scrollWidth - e.clientWidth),
    ).toBeLessThanOrEqual(1)
  }
})

test("never invents worker costs, cache hits or timestamps", async ({ page }) => {
  await page.route("**/__example", async (route) => {
    const body = route.request().postDataJSON()
    if (!["project", "project_trajectory"].includes(body.op)) return route.continue()
    const response = await route.fetch()
    const data = await response.json()
    if (body.op === "project")
      Object.assign(data.runs[0], { usage: {}, bounds: null, started: null, ended: null })
    else
      for (const event of data.events)
        Object.assign(event, { time: null, span: undefined, usage: undefined })
    await route.fulfill({ response, json: data })
  })
  await open(page)
  await tab(page, "Usage").click()
  const usage = page.getByRole("region", { name: "Worker usage" })
  await expect(usage).toContainText("No usage reported")
  await expect(usage).not.toContainText("$0")
  await expect(usage).not.toContainText("0%")
  await tab(page, "Trajectories").click()
  await button(page, "Waterfall").click()
  const chart = page.getByRole("region", { name: "Execution waterfall" })
  await expect(chart).toContainText("No recorded timestamps")
  await expect(chart.locator(".wf-point,.wf-span")).toHaveCount(0)
  await expect(chart.getByRole("button", { name: /^Event 4\b/ })).toBeVisible()
})

test("explores activity, file changes and source context without losing the project", async ({
  page,
}) => {
  await open(page)
  await expect(title(page, "Activity")).toBeVisible()
  await expect(title(page, "Recent changes")).toBeVisible()
  await expect(page.locator(".activity-months")).toContainText("Dec")
  await page.setViewportSize({ width: 320, height: 700 })
  const pages = page.getByRole("tablist", { name: "Project pages" })
  expect(await pages.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(1)
  for (const month of await page.locator(".activity-months span").all()) {
    expect(await month.evaluate((e) => e.getBoundingClientRect().height)).toBeLessThan(20)
  }
  await page.setViewportSize({ width: 1280, height: 820 })
  await button(page, "View edit in waterfall").click()
  await expect(page.getByRole("button", { name: /^Event 5\b/ })).toHaveAttribute("aria-expanded", "true")
  await tab(page, "Overview").click()
  await page.getByRole("button", { name: /View activity .*1 session/ }).click()
  await expect(tab(page, "Trajectories")).toHaveAttribute("aria-selected", "true")
  await tab(page, "Overview").click()
  await page.getByRole("button", { name: /Explore changes to importer\.py/ }).click()
  await expect(title(page, "importer.py")).toBeVisible()
  await button(page, "Show recorded evidence").click()
  await expect(page.locator(".pj-inspect .pj-source").first()).toBeVisible()
  const source = page.locator(".pj-inspect .pj-source").first()
  expect(
    await source.evaluate((e) => {
      const meta = e.querySelector("small")!
      return meta.nextElementSibling!.getBoundingClientRect().top >= meta.getBoundingClientRect().bottom
    }),
  ).toBe(true)
  await button(page, "Open waterfall at event 5").click()
  await expect(page.getByRole("button", { name: /^Event 5\b/ })).toHaveAttribute("aria-expanded", "true")
})

test("groups can be collapsed and teacher use stays separate from worker totals", async ({ page }) => {
  await open(page)
  await button(page, "Learning and tools").click()
  await expect(button(page, "Practice")).toBeHidden()
  await page.reload()
  await expect(button(page, "Practice")).toBeHidden()
  await button(page, "Learning and tools").click()
  await expect(button(page, "Practice")).toBeVisible()
  await button(page, "Ask teacher").click()
  await button(page, "What did the worker leave out?").click()
  await expect(page.getByRole("group", { name: "Follow-up questions" })).toBeVisible()
  const input = page.getByLabel("Ask about this project")
  await input.fill("What did the worker leave out?")
  await input.press("Enter")
  await expect(page.getByText(/Reusing the previous answer/)).toBeVisible()
  await button(page, "Close teacher").click()
  await tab(page, "Usage").click()
  const teacher = page.getByRole("region", { name: "Local teacher usage" })
  await expect(teacher).toContainText("2 questions")
  await expect(teacher).toContainText("1 reused")
  await expect(page.getByRole("region", { name: "Worker usage" })).toContainText("2,000")
})
test("labels measured steps, keeps both axes aligned, and compares worker scopes", async ({ page }) => {
  await page.route("**/__example", async (route) => {
    const body = route.request().postDataJSON()
    if (body.op !== "project") return route.continue()
    const response = await route.fetch()
    const data = await response.json()
    const first = data.runs[0]
    data.runs.push({
      ...first,
      id: "other",
      agent: "additional",
      run_id: "previous",
      started: first.started - 31 * 86400,
      usage: { input_tokens: 300, output_tokens: 0, scope: "observed", reports: 1 },
    })
    await route.fulfill({ response, json: data })
  })
  await open(page)
  await tab(page, "Usage").click()
  const usage = page.getByRole("region", { name: "Worker usage" })
  await expect(usage).toContainText("2,300")
  await expect(usage).toContainText("40%")
  await expect(usage).toContainText(/Estimated · partial/)
  await page.getByLabel("Worker", { exact: true }).selectOption("additional")
  await expect(usage).toContainText("No comparable cache")
  await page.getByLabel("Usage period").selectOption("7")
  await expect(usage).toContainText("No sessions match")
  await button(page, "Reset").click()
  await tab(page, "Trajectories").click()
  await button(page, "Waterfall").click()
  const chart = page.getByRole("region", { name: "Execution waterfall" })
  await expect(chart.getByRole("button", { name: /^Event 4\b/ })).toContainText("Sample import")
  await expect(chart.getByRole("button", { name: /^Event 6\b/ })).toContainText("Row count")
  await expect(chart.getByRole("button", { name: /^Event 5\b/ })).toContainText("importer.py")
  const tracks = await chart
    .locator(".wf-track")
    .evaluateAll((nodes) => nodes.map((el) => el.getBoundingClientRect().x))
  expect(Math.max(...tracks) - Math.min(...tracks)).toBeLessThan(1)
  const spans = await chart
    .locator(".wf-span")
    .evaluateAll((items) =>
      items.map(
        (rect) => rect.getBoundingClientRect().width / rect.parentElement!.getBoundingClientRect().width,
      ),
    )
  expect(spans[0]).toBeCloseTo(980 / 8750, 3)
  expect(spans[1]).toBeCloseTo(740 / 8750, 3)
})

test("tries an interactive read-only example without creating or mixing projects", async ({ page }) => {
  const operations: string[] = []
  page.on("request", (r) => {
    if (r.url().endsWith("/__example")) {
      const body = r.postDataJSON()
      if (body.project === "example") {
        expect(body.scope).toBe("example")
        operations.push(body.op)
      }
    }
  })
  await open(page)
  await create(page, "Real project")
  await button(page, "Explore example").click()
  await expect(title(page, "Inventory import")).toBeVisible()
  await expect(page.getByText("Read-only example", { exact: true })).toBeVisible()
  await expect(button(page, "Manage sessions")).toHaveCount(0)
  await expect(button(page, "New section")).toHaveCount(0)
  await tab(page, "Study").click()
  await expect(button(page, "Save snapshot")).toHaveCount(0)
  await tab(page, "Knowledge graph").click()
  await expect(button(page, "Pin in new section")).toHaveCount(0)
  await tab(page, "Usage").click()
  await expect(page.locator(".us-bar").first()).not.toContainText("example · example")
  await button(page, "Show usage events").click()
  await expect(page.getByText("2 of 8 events")).toBeVisible()
  await button(page, "Ask teacher").click()
  await button(page, "What did the worker leave out?").click()
  await expect(page.getByText("Try this", { exact: true })).toBeVisible()
  await button(page, "Close teacher").click()
  await button(page, "Search project evidence").click()
  await page.getByLabel("Search this project").fill("source files")
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /Open event 2/ })
    .click()
  await expect(page.getByText("Event details")).toBeVisible()
  await button(page, "Back to project").click()
  await expect(title(page, "Inventory import")).toBeVisible()
  await button(page, "Exit example").click()
  await expect(title(page, "Real project")).toBeVisible()
  await expect(page.getByRole("button", { name: /Open project Inventory import/ })).toHaveCount(0)
  expect(operations).toEqual(
    expect.arrayContaining(["project", "project_trajectory", "project_search", "project_ask"]),
  )
  expect(operations).not.toContain("project_create")
})

test("opens a read-only example in a fresh workspace and leaves the directory empty", async ({
  page,
}) => {
  await page.route("**/__example", async (route) => {
    const body = route.request().postDataJSON()
    if (body.op === "projects") return route.fulfill({ json: { revision: "empty", projects: [] } })
    return route.continue()
  })
  await page.goto("/?projects")
  await expect(title(page, "Your projects")).toBeVisible()
  await button(page, "Try the example project").click()
  await expect(title(page, "Project summary")).toBeVisible()
  await tab(page, "Usage").click()
  await expect(page.getByText("40%", { exact: true })).toBeVisible()
  await button(page, "Exit example").click()
  await expect(title(page, "Your projects")).toBeVisible()
})
