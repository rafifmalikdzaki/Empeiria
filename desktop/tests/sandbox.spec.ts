import { randomUUID } from "node:crypto"
import { expect, test, type Page } from "@playwright/test"

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true })
const code = (page: Page) => page.getByRole("textbox", { name: "Draft editor" })

async function openSandbox(page: Page) {
  await button(page, "Sandbox").click()
  await expect(page.getByRole("heading", { name: "Misquoted result" })).toBeVisible()
}

test.beforeEach(async ({ page }) => {
  await page.setExtraHTTPHeaders({ "X-Example-Workspace": randomUUID() })
  await page.goto("/")
})

test("runs a draft, compares the repair and follows the recorded check", async ({ page }) => {
  await openSandbox(page)
  await expect(code(page)).toContainText("All 8 rows verified")
  await expect(page.getByRole("heading", { name: "Starter checks" })).toBeVisible()
  await expect(page.getByText("The quote does not appear in event 2.")).toBeVisible()
  await expect(page.getByText("No recorded checks yet.")).toBeVisible()
  await button(page, "Run checks").click()
  await expect(page.getByRole("heading", { name: "Check results" })).toBeVisible()
  await expect(page.getByText("2 of 4 passed", { exact: true })).toBeVisible()
  await button(page, "Use example fix").click()
  await expect(code(page)).toContainText("Expected 8 rows, got 7")
  await expect(page.getByText("Draft changed", { exact: true })).toBeVisible()
  await page.getByRole("tab", { name: "Changes" }).click()
  await expect(page.locator(".cm-deletedChunk")).toContainText(["All 8 rows verified"])
  await page.getByRole("tab", { name: "report.json" }).click()
  await code(page).focus()
  await page.keyboard.press("Control+Enter")
  await expect(page.getByText("4 of 4 passed", { exact: true })).toBeVisible()
  await expect(page.getByText("2 more passed")).toBeVisible()
  await page.getByRole("button", { name: /Inspect run .*2 of 4/ }).click()
  await button(page, "Open Cited evidence in timeline").click()
  await expect(page.getByText("Event details")).toBeVisible()
  await expect(
    page.getByText("The quote does not appear in event 2.", { exact: false }).first(),
  ).toBeVisible()
  await openSandbox(page)
  await expect(code(page)).toContainText("Expected 8 rows, got 7")
  await expect(page.getByRole("button", { name: /Inspect run / })).toHaveCount(2)
  await button(page, "Reset draft").click()
  await expect(code(page)).toContainText("All 8 rows verified")
})

test("distinguishes missing evidence, contract validity and exercise coverage", async ({ page }) => {
  await openSandbox(page)
  await button(page, "Silent fallback").click()
  await expect(page.getByText("No citations to verify. Empty issues are allowed.")).toBeVisible()
  await expect(page.getByText("Missing event 2 (environment).")).toBeVisible()
  await page.getByLabel("Worker exit").selectOption("unknown")
  await button(page, "Run checks").click()
  await expect(page.getByText("Outcome unknown", { exact: true })).toBeVisible()
  await expect(page.getByText("No worker exit was supplied.")).toHaveCount(3)
  await page.getByLabel("Worker exit").selectOption("0")
  await code(page).focus()
  await page.keyboard.press("Control+a")
  await page.keyboard.insertText('{"report":"testing a draft", "issues":')
  await button(page, "Run checks").click()
  await expect(page.getByText("Use one JSON object with unique keys.")).toBeVisible()
  await button(page, "Stale test result").click()
  await button(page, "Silent fallback").click()
  await expect(code(page)).toContainText("testing a draft")
  await expect(page.getByRole("button", { name: /Inspect run / })).toHaveCount(2)
  await page.reload()
  await openSandbox(page)
  await button(page, "Silent fallback").click()
  await expect(code(page)).not.toContainText("testing a draft")
  await expect(page.getByRole("button", { name: /Inspect run / })).toHaveCount(2)
})

test("keeps Python execution off the development server and describes the boundary", async ({
  page,
}) => {
  await openSandbox(page)
  await button(page, "Unknown exits").click()
  await expect(code(page)).toContainText("def solve")
  await expect(button(page, "Run checks")).toBeDisabled()
  await expect(page.getByText(/Open the desktop app to run Python/)).toBeVisible()
  await button(page, "Use example fix").click()
  await expect(code(page)).toContainText("code is not None")
  const status = await page.evaluate(
    async () =>
      (
        await fetch("/__example", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            op: "sandbox_python",
            scope: "sandbox",
            case: "exits",
            source: "def solve(values): return 0",
          }),
        })
      ).status,
  )
  expect(status).toBe(400)
  await button(page, "Sandbox privacy").click()
  await expect(page.getByRole("dialog")).toContainText("96 MiB")
  await page.keyboard.press("Escape")
  await expect(button(page, "Sandbox privacy")).toBeFocused()
})

test("preserves drafts on errors, bounds size and prevents repeated submissions", async ({ page }) => {
  await openSandbox(page)
  const editor = code(page)
  await editor.focus()
  await page.keyboard.press("Control+a")
  await page.keyboard.insertText("é".repeat(4100))
  await expect(button(page, "Run checks")).toBeDisabled()
  await expect(page.getByText(/8,192 bytes/)).toBeVisible()
  await button(page, "Reset draft").click()
  await button(page, "Use example fix").click()
  let count = 0
  let complete!: () => void
  const gate = new Promise<void>((resolve) => {
    complete = resolve
  })
  await page.route("**/__example", async (route) => {
    if (route.request().postDataJSON()?.op === "sandbox_report") {
      count++
      await gate
      return route.fulfill({ status: 400, body: "rejected" })
    }
    return route.continue()
  })
  await button(page, "Run checks").click()
  await expect(button(page, "Running checks")).toBeDisabled()
  await page.keyboard.press("Control+Enter")
  await expect.poll(() => count).toBe(1)
  complete()
  await expect(page.getByText(/Could not process this request/).first()).toBeVisible()
  await expect(editor).toContainText("Expected 8 rows, got 7")
  await page.unroute("**/__example")
  await button(page, "Run checks").click()
  await expect(page.getByText("4 of 4 passed", { exact: true })).toBeVisible()
})

test("compact exercise switcher, keyboard return and reduced motion", async ({ page }) => {
  await openSandbox(page)
  await page.emulateMedia({ reducedMotion: "reduce" })
  for (const width of [1180, 860, 600, 390, 320]) {
    await page.setViewportSize({ width, height: 720 })
    await expect(code(page)).toBeVisible()
    await expect(button(page, "Run checks")).toBeVisible()
    expect(
      await page.evaluate(() =>
        [document.documentElement, ...document.querySelectorAll(".sandbox,.sb-layout,.sb-header")].every(
          (node) => node.scrollWidth <= node.clientWidth + 1,
        ),
      ),
    ).toBe(true)
  }
  await button(page, "Switch exercise").click()
  await page.getByRole("dialog").getByRole("button", { name: "Stale test result" }).click()
  await expect(page.getByRole("heading", { name: "Stale test result" })).toBeVisible()
  await expect(button(page, "Switch exercise")).toBeFocused()
  await button(page, "Run checks").click()
  await expect(page.getByRole("heading", { name: "Check results" })).toBeVisible()
  await button(page, "Open timeline").click()
  await expect(page.getByRole("heading", { name: "Run timeline" })).toBeVisible()
})

test("does not pair a previous window's pass with the unedited starter", async ({ page }) => {
  await openSandbox(page)
  await button(page, "Use example fix").click()
  await button(page, "Run checks").click()
  await expect(page.getByText("4 of 4 passed", { exact: true })).toBeVisible()
  await page.reload()
  await openSandbox(page)
  await expect(code(page)).toContainText("All 8 rows verified")
  const old = page.getByRole("button", { name: /Inspect run .*4 of 4/ })
  await expect(old).toHaveAttribute("aria-pressed", "false")
  await expect(page.getByRole("heading", { name: "Starter checks" })).toBeVisible()
  await expect(page.getByText("2 of 4 passed", { exact: true })).toBeVisible()
  await old.click()
  await expect(page.getByText("Saved result · draft unavailable")).toBeVisible()
  await expect(page.getByText("4 of 4 passed", { exact: true })).toBeVisible()
  await expect(button(page, "Restore draft")).toHaveCount(0)
  await button(page, "Back to starter checks").click()
  await expect(page.getByText("2 of 4 passed", { exact: true })).toBeVisible()
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(
    "The import saved",
  )
})

test("keeps a failed check separate from a restored draft and resets its exit setting", async ({
  page,
}) => {
  await openSandbox(page)
  await button(page, "Use example fix").click()
  await page.getByLabel("Worker exit").selectOption("1")
  await button(page, "Run checks").click()
  await expect(page.getByText("1 of 4 passed", { exact: true })).toBeVisible()
  await button(page, "Reset draft").click()
  await expect(page.getByLabel("Worker exit")).toHaveValue("0")
  await button(page, "Restore draft").click()
  await expect(code(page)).toContainText("The import saved")
  await expect(page.getByLabel("Worker exit")).toHaveValue("1")
  await expect(page.getByText("Draft changed", { exact: true })).toHaveCount(0)
})

test("asks about the validator through the local composer and follows the original sample", async ({
  page,
}) => {
  await openSandbox(page)
  await button(page, "Run checks").click()
  await button(page, "Ask about checks").click()
  await expect(page.getByRole("heading", { name: "Ask about this run" })).toBeVisible()
  const composer = page.getByRole("textbox", { name: "Ask about this run" })
  await composer.fill("Why did the report fail with exit 0?")
  await composer.press("Enter")
  await expect(page.getByText(/simulated worker exit was 0/)).toBeVisible()
  await expect(page.getByText(/verifier exited with code 1/)).toBeVisible()
  await button(page, "Go to event 3").click()
  await expect(page.getByText("Event details")).toBeVisible()
  await page.getByRole("tab", { name: "Overview" }).click()
  await expect(page.getByRole("heading", { name: "Verifier result" })).toBeVisible()
  await expect(page.getByText("No final message was captured.")).toHaveCount(0)
  await expect(page.getByText("Sample event 2", { exact: true }).first()).toBeVisible()
})

test("edits private scratchpad inputs, validates JSON, restores defaults and bounds the test count", async ({
  page,
}) => {
  await openSandbox(page)
  await button(page, "Scratchpad").click()
  await expect(page.getByRole("heading", { name: "Scratchpad" })).toBeVisible()
  await expect(button(page, "Use example fix")).toHaveCount(0)
  await expect(code(page)).toContainText("def solve(value)")
  const input = page.getByRole("textbox", { name: "Input 1", exact: true })
  await expect(input).toHaveValue("[1,2,3]")
  await input.fill("not-json")
  await expect(input).toHaveAttribute("aria-invalid", "true")
  await expect(page.getByText("Enter a JSON value for input 1.")).toBeVisible()
  await input.fill('{"local":"private-note"}')
  await expect(input).toHaveAttribute("aria-invalid", "false")
  await page.getByRole("textbox", { name: "Expected return 1" }).fill("true")
  await button(page, "Remove test 2").click()
  await expect(button(page, "Remove test 1")).toBeDisabled()
  for (let i = 0; i < 5; i++) await button(page, "Add test").click()
  await expect(button(page, "Add test")).toBeDisabled()
  await expect(page.getByRole("textbox", { name: "Input 6" })).toBeFocused()
  await button(page, "Unknown exits").click()
  await button(page, "Scratchpad").click()
  await expect(input).toHaveValue('{"local":"private-note"}')
  await button(page, "Reset draft").click()
  await expect(input).toHaveValue("[1,2,3]")
  await expect(page.getByRole("textbox", { name: "Input 3" })).toHaveCount(0)
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(
    "private-note",
  )
  await page.setViewportSize({ width: 320, height: 650 })
  expect(await page.locator(".sb-private-tests").evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(
    true,
  )
})

test("flags ambiguous or non-finite tests at the field without rounding valid integers", async ({
  page,
}) => {
  await openSandbox(page)
  await button(page, "Scratchpad").click()
  const input = page.getByRole("textbox", { name: "Input 1", exact: true })
  const expected = page.getByRole("textbox", {
    name: "Expected return 2",
    exact: true,
  })
  const problem = page.getByRole("alert")
  for (const [value, hint] of [
    ['{"a":[{"k":1,"\\u006b":2}]}', "Use unique object keys"],
    ["[[[[[[[[[0]]]]]]]]]", "Use at most eight nested"],
    ['{"n":-1.23e500}', "Use finite numbers"],
    ['"\\ud800"', "Use valid Unicode"],
  ]) {
    await input.fill(value)
    await expect(input).toHaveAttribute("aria-invalid", "true")
    await expect(problem).toContainText(hint)
    await expect(problem).toContainText("input 1")
  }
  const valid = '[{"x":{"x":"} [ {} \\"x\\": 1e500"}},{"x":"🌱"},' + "9".repeat(400) + "]"
  await input.fill(valid)
  await expect(input).toHaveAttribute("aria-invalid", "false")
  await expected.fill("1e500")
  await expect(expected).toHaveAttribute("aria-invalid", "true")
  await expect(problem).toContainText("expected return 2")
  await expected.fill("[[[[[[[[1.0]]]]]]]]")
  await expect(problem).toHaveCount(0)
  await button(page, "Setup JSON").click()
  expect(await page.getByRole("textbox", { name: "Scratchpad setup" }).inputValue()).toContain(valid)
})

test("the editor status line fits Python and the changes view in small desktop windows", async ({
  page,
}) => {
  await openSandbox(page)
  await button(page, "Unknown exits").click()
  await expect(code(page)).toContainText("def solve")
  await button(page, "Use example fix").click()
  await page.setViewportSize({ width: 860, height: 620 })
  for (const tab of ["exits.py", "Changes"]) {
    await page.getByRole("tab", { name: tab }).click()
    const [lang, cursor, action] = await Promise.all(
      [".sb-editor-foot>span", ".sb-cursor", ".sb-editor-foot>button"].map((k) =>
        page.locator(k).boundingBox(),
      ),
    )
    expect(lang!.x + lang!.width + 6).toBeLessThanOrEqual(cursor!.x)
    expect(cursor!.x + cursor!.width + 6).toBeLessThanOrEqual(action!.x)
  }
})

test("round-trips a scratchpad setup as CLI JSON without running or persisting it", async ({ page }) => {
  await openSandbox(page)
  await button(page, "Scratchpad").click()
  const sent: string[] = []
  page.on("request", (request) => {
    if (request.url().endsWith("/__example")) sent.push(request.postDataJSON().op)
  })
  const open = button(page, "Setup JSON")
  await open.click()
  const box = page.getByRole("textbox", { name: "Scratchpad setup" })
  const apply = button(page, "Load into editor")
  const init = JSON.parse(await box.inputValue())
  expect(init.tests).toEqual([
    [
      [1, 2, 3],
      [1, 2, 3],
    ],
    [5, 5],
  ])
  await expect(apply).toBeDisabled()
  await box.fill('{"source":"secret-setup","tests":[[1]]}')
  await apply.click()
  await expect(page.getByRole("alert")).toContainText("Check the source")
  await button(page, "Cancel").click()
  await expect(code(page)).toContainText("def solve(value)")
  await open.click()
  const doc =
    '{"source":"def solve(x):\\n    return x + 1","tests":[[9007199254740993,9007199254740994],[1.0,2.0]]}'
  await box.fill(doc)
  await page.keyboard.press("Control+Enter")
  await apply.click()
  await expect(open).toBeFocused()
  await expect(code(page)).toContainText("return x + 1")
  await expect(page.getByRole("textbox", { name: "Input 1", exact: true })).toHaveValue(
    "9007199254740993",
  )
  await expect(page.getByRole("textbox", { name: "Input 2", exact: true })).toHaveValue("1.0")
  await open.click()
  await expect(box).toHaveValue(/9007199254740993/)
  await expect(box).toHaveValue(/1\.0/)
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"])
  await button(page, "Copy setup").click()
  await expect(button(page, "Copied")).toBeVisible()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(await box.inputValue())
  await page.setViewportSize({ width: 340, height: 660 })
  const dialog = page.getByRole("dialog")
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
  await page.keyboard.press("Escape")
  await expect(page.getByText("No recorded checks yet.")).toBeVisible()
  expect(
    sent.filter((op) => op.startsWith("sandbox_") && !["sandbox_history", "sandbox_cases"].includes(op)),
  ).toEqual(["sandbox_load", "sandbox_load"])
  await page.setViewportSize({ width: 1440, height: 928 })
  await page.reload()
  await openSandbox(page)
  await button(page, "Scratchpad").click()
  await expect(code(page)).toContainText("def solve(value)")
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(
    "9007199254740993",
  )
})
