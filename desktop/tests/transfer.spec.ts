import { randomUUID } from "node:crypto"
import { test, expect, type Page } from "@playwright/test"

// Invented paired differences for visual checks only.
function group(full: number, workers = 1) {
  const n = 72 * workers
  const pair = (delta: number) => ({
    estimate: delta / n,
    interval: [(delta - 6 * workers) / n, (delta + 8 * workers) / n],
  })
  const row = (count: number, lost: number) => ({
    passed: count,
    n,
    success: count / n,
    breakages: lost * workers,
    recurrences_per_100: (100 * (n - count)) / n,
    input: 12345 * workers,
    output: 456 * workers,
    invalid: 3 * workers,
    timeouts: workers,
    seconds: 123.6 * workers,
    cost: 0,
    safety_failures: 0,
    vs_baseline: pair(count - 30 * workers),
  })
  return {
    baseline: { ...row(30 * workers, 0), vs_baseline: { estimate: 0, interval: [0, 0] } },
    reported: row(36 * workers, 2),
    full: row(full, 1),
    evidence_free: row(29 * workers, 3),
    extra_sampling: row(32 * workers, 2),
    full_vs_reported: pair(full - 36 * workers),
  }
}
function completed() {
  const by_worker = { A: group(34), B: group(36), C: group(48) }
  return {
    complete: true,
    status: "complete",
    attempts: 1080,
    projects: 12,
    verified_sample_count: 1296,
    by_worker,
    overall: group(118, 3),
    primary: by_worker.C.full_vs_reported,
    rejected: { reported: [{ check: "stale", reason: "fewer than three distinct task variants" }] },
    review_minutes: 0,
    estimated_timeouts: 1,
    verdict: "Positive paired difference on the held-out worker for these generated tasks.",
  }
}
async function visit(page: Page, transfer: object, comparison?: object) {
  await page.setExtraHTTPHeaders({ "X-Example-Workspace": randomUUID() })
  await page.route("**/__example", async (route) => {
    if (route.request().postDataJSON().op !== "studies") return route.continue()
    const empty = { complete: false, attempts: 0 }
    return route.fulfill({ json: { pilot: empty, capture: empty, transfer, comparison } })
  })
  await page.goto("/")
  if ((page.viewportSize()?.width ?? 1440) < 600) {
    await page.getByRole("button", { name: "Navigation", exact: true }).click()
  }
  await page.getByRole("button", { name: "Studies", exact: true }).click()
  return page.locator("section.study").filter({ hasText: "Harness transfer" })
}

test("keeps the primary contrast on C and redraws paired intervals for each selection", async ({
  page,
}) => {
  const panel = await visit(page, completed())
  await expect(panel.getByText(/1,296 verified worker runs/)).toBeVisible()
  const selection = panel.getByLabel("Transfer breakdown")
  const comparison = panel.getByRole("status")
  const plot = panel.getByRole("figure", { name: "Success difference from unchanged" })
  await expect(selection).toHaveValue("C")
  await expect(comparison).toContainText("Primary")
  await expect(comparison).toContainText("+16.7 pp")
  await expect(comparison).toContainText("+8.3 to +27.8 pp")
  await expect(plot.getByText("+25.0 pp", { exact: true })).toBeVisible()
  await expect(plot.getByText("−1.4 pp", { exact: true })).toBeVisible()
  const grid = panel.getByRole("table")
  await expect(grid.getByRole("row")).toHaveCount(6)
  await expect(grid.getByRole("row", { name: /Full ledger/ })).toContainText("48/72")
  await expect(
    grid.getByRole("row", { name: /Full ledger/ }).getByText("19", { exact: true }),
  ).toBeVisible()
  for (const [value, estimate, passed] of [
    ["A", "−2.8 pp", "34/72"],
    ["B", "0.0 pp", "36/72"],
    ["Overall", "+4.6 pp", "118/216"],
  ]) {
    await selection.selectOption(value)
    await expect(comparison).toContainText(estimate)
    await expect(comparison).not.toContainText("Primary")
    await expect(comparison).toContainText("includes zero")
    await expect(grid.getByRole("row", { name: /Full ledger/ })).toContainText(passed)
  }
  await panel.getByRole("button", { name: "Resources" }).click()
  await expect(grid.getByRole("columnheader", { name: "Invalid" })).toBeVisible()
  await expect(grid.getByRole("row", { name: /Full ledger/ })).toContainText("37,035")
  await expect(grid.getByRole("row", { name: /Reported only/ })).toContainText("1,368")
  await expect(panel.getByText(/0 safety failures/)).toBeVisible()
  await panel.getByText("Study details", { exact: true }).click()
  await expect(panel.getByText(/fewer than three distinct task variants/)).toBeVisible()
  await expect(panel.getByText(/10,000/)).toBeVisible()
  await expect(panel.getByText(/Reported only.*failed checks, weakened tests/)).toBeVisible()
  await expect(panel.getByText(/Full ledger.*failed checks, stale passes, weakened tests/)).toBeVisible()
  await expect(panel.getByText(/1 timed-out run /)).toBeVisible()
  await selection.selectOption("C")
  await expect(comparison).toContainText("Primary")
  await expect(grid.getByRole("row", { name: /Full ledger/ })).toContainText("12,345")
})

test("fits paired estimates and confidence limits on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 820 })
  const panel = await visit(page, completed())
  const figure = panel.getByRole("figure", { name: "Success difference from unchanged" })
  await expect(figure).toBeVisible()
  for (const el of [panel, figure, page.locator(".page-scroll")]) {
    expect(await el.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true)
  }
  for (const item of await figure.locator("li").all()) {
    expect(await item.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  }
  await expect(panel.getByRole("region", { name: "Policy results" })).toHaveAttribute("tabindex", "0")
})

test("keeps inconsistent completions out of the chart and makes the reason visible", async ({
  page,
}) => {
  const panel = await visit(page, {
    ...completed(),
    complete: false,
    status: "inconsistent",
    attempts: 0,
  })
  await expect(panel.getByRole("alert")).toContainText("could not be reconciled")
  await expect(panel.getByRole("figure")).toHaveCount(0)
  await expect(panel.getByRole("table")).toHaveCount(0)
  await expect(panel.getByRole("progressbar")).toHaveCount(0)
  await expect(page.getByRole("heading", { name: "Capture study" })).toBeVisible()
})

test("distinguishes an opening marker from a live controller or a verified result", async ({ page }) => {
  const panel = await visit(page, { complete: false, status: "running", attempts: 43 })
  await expect(panel.getByText("Opened · Awaiting results")).toBeVisible()
  await expect(panel.getByText(/cannot confirm that the controller is still running/)).toBeVisible()
  await expect(panel.getByRole("progressbar")).toHaveAttribute("value", "43")
  await expect(panel.getByRole("table")).toHaveCount(0)
})

test("leaves stopped evaluations unscored and tells the operator to preserve the opening", async ({
  page,
}) => {
  const panel = await visit(page, { complete: false, status: "aborted", attempts: 456 })
  await expect(panel.getByText("Stopped · Incomplete")).toBeVisible()
  await expect(panel.getByText("456 of 1,080 attempts")).toBeVisible()
  await expect(panel.getByText(/Do not resume or score/)).toBeVisible()
  await expect(panel.getByRole("table")).toHaveCount(0)
  await expect(panel.getByRole("figure")).toHaveCount(0)
  await expect(panel.getByRole("button")).toHaveCount(0)
})

test("keeps the verified comparison separate from stopped local attempts", async ({ page }) => {
  const stopped = { complete: false, status: "aborted", attempts: 456 }
  const panel = await visit(page, stopped, completed())
  const copy = panel.getByRole("button", { name: "Saved comparison" })
  const local = panel.getByRole("button", { name: "This workspace" })
  await expect(copy).toHaveAttribute("aria-pressed", "true")
  await expect(panel.getByText(/1,080 attempts/)).toBeVisible()
  await expect(panel.getByText(/456 attempts excluded/)).toBeVisible()
  await expect(panel.getByRole("status")).toContainText("+16.7 pp")
  await panel.getByLabel("Transfer breakdown").selectOption("Overall")
  await expect(panel.getByRole("status")).toContainText("+4.6 pp")
  await local.focus()
  await page.keyboard.press("Enter")
  await expect(local).toHaveAttribute("aria-pressed", "true")
  await expect(panel.getByText("456 of 1,080 attempts")).toBeVisible()
  await expect(panel.getByRole("table")).toHaveCount(0)
  await expect(panel.getByRole("figure")).toHaveCount(0)
  await copy.click()
  await expect(panel.getByRole("status")).toContainText("+16.7 pp")
  await page.setViewportSize({ width: 350, height: 810 })
  await expect(local).toBeVisible()
  expect(await panel.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
})

test("shows both primary pass counts and all five outcomes on the default desktop", async ({ page }) => {
  await page.setViewportSize({ width: 1420, height: 916 })
  const panel = await visit(page, { complete: false, status: "aborted", attempts: 456 }, completed())
  await expect(panel.getByRole("row", { name: /Extra sampling/ })).toBeInViewport({
    ratio: 0.99,
    timeout: 2500,
  })
  const contrast = panel.getByRole("status")
  await expect(contrast).toContainText("48/72")
  await expect(contrast).toContainText("36/72")
  await panel.getByLabel("Transfer breakdown").selectOption("Overall")
  await expect(contrast).toContainText("118/216")
  await expect(contrast).toContainText("108/216")
  await expect(page.getByRole("button", { name: "Refresh data" })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Update", exact: true })).toHaveCount(1)
})

test("keeps a damaged saved comparison from hiding the workspace evaluation", async ({ page }) => {
  const broken = { complete: false, status: "inconsistent", attempts: 0 }
  const panel = await visit(page, completed(), broken)
  await expect(panel.getByRole("status")).toContainText("+16.7 pp")
  await panel.getByRole("button", { name: "Saved comparison" }).click()
  await expect(panel.getByRole("alert")).toContainText("could not be reconciled")
  await expect(panel.getByRole("table")).toHaveCount(0)
  await panel.getByRole("button", { name: "This workspace" }).click()
  await expect(panel.getByRole("status")).toContainText("+16.7 pp")
})
