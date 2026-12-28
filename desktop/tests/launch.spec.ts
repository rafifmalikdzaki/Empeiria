import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"

test("opens the sandbox on request without loading sessions or running a check", async ({ page }) => {
  await page.setExtraHTTPHeaders({ "X-Example-Workspace": randomUUID() })
  await page.addInitScript(() => Object.assign(window, { __EMPEIRIA_SANDBOX__: true }))
  const ops = new Set<string>()
  page.on("request", (request) => {
    if (request.url().endsWith("/__example")) {
      const { op, scope } = request.postDataJSON()
      ops.add(scope + "/" + op)
    }
  })
  await page.goto("/")
  await expect(page.getByText("The quote does not appear in event 2.")).toBeVisible()
  await expect(page.getByText("No recorded checks yet.")).toBeVisible()
  expect([...ops].sort()).toEqual([
    "sandbox/sandbox_cases",
    "sandbox/sandbox_history",
    "sandbox/sandbox_preview",
  ])
  await page.getByRole("button", { name: "Sessions", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Run timeline" })).toBeVisible()
})

test("opens Studies directly and reads only summaries until a session is requested", async ({
  page,
}) => {
  await page.setExtraHTTPHeaders({ "X-Example-Workspace": randomUUID() })
  await page.addInitScript(() => Object.assign(window, { __EMPEIRIA_STUDIES__: true }))
  const ops = new Set<string>()
  page.on("request", (request) => {
    if (request.url().endsWith("/__example")) ops.add(request.postDataJSON().op)
  })
  await page.goto("/")
  await expect(page.getByRole("heading", { name: "Capture study" })).toBeVisible()
  await expect(page.getByText("Recent sessions")).toHaveCount(0)
  await page.getByRole("button", { name: "Update", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Feasibility pilot" })).toBeVisible()
  expect([...ops]).toEqual(["studies"])
  await page.keyboard.press("Control+k")
  await expect(page.getByRole("dialog")).toBeVisible()
  await expect.poll(() => ops.has("list")).toBe(true)
  await page.keyboard.press("Escape")
  await page.getByRole("button", { name: "Sessions", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Run timeline" })).toBeVisible()
})
