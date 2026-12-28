import { expect, test, type Page } from "@playwright/test"
import { basename, resolve } from "node:path"
import { fileURLToPath } from "node:url"

const site = fileURLToPath(new URL("../../site/", import.meta.url))
const root = "https://rafifmalikdzaki.github.io/Empeiria/"

async function visit(page: Page, hash = "") {
  const unexpected: string[] = []
  page.on("pageerror", (error) => unexpected.push(error.message))
  page.on("console", (m) => {
    if (m.type() === "error") unexpected.push(m.text())
  })
  await page.route("**/*", async (route) => {
    const url = route.request().url()
    const name = url.slice(root.length).split(/[?#]/)[0] || "index.html"
    if (!url.startsWith(root) || name !== basename(name) || name.includes("..")) {
      unexpected.push(url)
      await route.abort()
      return
    }
    await route.fulfill({ path: resolve(site, name) })
  })
  await page.goto(root + hash)
  await expect(page.getByRole("heading", { level: 1 })).toContainText("coding agent")
  return unexpected
}

test("replays the sample without a server and links each claim to the timeline", async ({ page }) => {
  const errors = await visit(page)
  await page.getByRole("link", { name: "Explore the run" }).click()
  const excerpt = page.locator("#excerpt")
  await expect(excerpt).toContainText("Local index unavailable")
  const event = page.locator("#event-2")
  await event.focus()
  await page.keyboard.press("ArrowDown")
  await expect(page.locator("#event-3")).toBeFocused()
  await page.keyboard.press("ArrowDown")
  await expect(excerpt).toContainText("expected 8 rows, got 7")
  await expect(page).toHaveURL(root + "#event-4")
  await page.reload()
  await expect(excerpt).toContainText("expected 8 rows, got 7")
  await page.locator("#event-7").click()
  await expect(excerpt).toContainText("now returns eight rows")
  await page.keyboard.press("End")
  await expect(excerpt).toContainText("Exit code 0")
  await page.getByRole("button", { name: "Restart example" }).click()
  await expect(page.locator("#event-1")).toHaveAttribute("aria-pressed", "true")
  expect(errors).toEqual([])
})

test("lets visitors inspect the desktop, answer a practice question and copy a verified command", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"])
  const errors = await visit(page)
  await page.getByRole("button", { name: "Knowledge graph", exact: true }).click()
  await expect(page.locator("#screen")).toHaveAttribute("src", "graph.png")
  await page.getByRole("button", { name: "Enlarge screenshot" }).click()
  await expect(page.getByRole("dialog")).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(page.getByRole("button", { name: "Enlarge screenshot" })).toBeFocused()
  await page.getByRole("button", { name: /Event 8/ }).click()
  await expect(page.locator("#feedback")).toContainText("process")
  await page.getByRole("button", { name: /Event 6/ }).click()
  await expect(page.locator("#feedback")).toContainText("eight rows")
  await page.getByRole("button", { name: "Copy recording command" }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    await page.locator("#record-command").textContent(),
  )
  expect(errors).toEqual([])
})

test("renders under the repository prefix without horizontal overflow", async ({ page }) => {
  const errors = await visit(page, "#event-6")
  await expect(page.locator("#excerpt")).toContainText("8 rows verified")
  for (const width of [1440, 1280, 1024, 820, 768, 640, 430, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 850 })
    await page.evaluate(() => document.fonts.ready)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    expect(overflow, String(width)).toBeLessThanOrEqual(1)
  }
  await page.getByRole("button", { name: "Open navigation" }).click()
  await page.getByRole("link", { name: "Studies", exact: true }).first().click()
  await expect(page).toHaveURL(root + "#studies")
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeVisible()
  expect(errors).toEqual([])
})
test("keeps all numerical study results next to the correct bar on desktop and phone", async ({
  page,
}) => {
  await visit(page)
  for (const width of [1380, 530, 390, 320]) {
    await page.setViewportSize({ width, height: 800 })
    const relationships = await page.locator(".research-chart meter").evaluateAll((meters) =>
      meters.map((m) => {
        const a = m.getBoundingClientRect()
        const caption = m.nextElementSibling!.getBoundingClientRect()
        return Math.abs(a.y + a.height / 2 - caption.y - caption.height / 2)
      }),
    )
    expect(relationships).toHaveLength(4)
    expect(Math.max(...relationships), String(width)).toBeLessThan(16)
  }
})
test("opens the narrow navigation by keyboard, closes it with Escape and keeps the selected evidence visible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 660 })
  await visit(page)
  const menu = page.locator("#menu")
  await menu.focus()
  await page.keyboard.press("Enter")
  await expect(page.getByRole("link", { name: "Walkthrough" })).toBeFocused()
  await page.keyboard.press("Escape")
  await expect(menu).toBeFocused()
  await page.locator("#event-8").click()
  await expect(page.locator("#excerpt")).toBeInViewport({ ratio: 0.95 })
})

test("keeps the walkthrough in the first phone screen", async ({ page }) => {
  await visit(page)
  for (const [width, height] of [
    [320, 720],
    [360, 760],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height })
    await page.evaluate(() => document.fonts.ready)
    await expect(page.getByRole("link", { name: "Explore the run" })).toBeInViewport({
      ratio: 0.98,
      timeout: 1000,
    })
  }
})

test("keeps the selected event and its evidence together on short screens", async ({ page }) => {
  const errors = await visit(page)
  for (const [width, height] of [
    [360, 660],
    [320, 560],
    [740, 375],
    [1000, 450],
  ]) {
    await page.setViewportSize({ width, height })
    await page.locator("#event-1").click()
    for (const [key, index] of [
      ["End", 8],
      ["ArrowUp", 7],
      ["Home", 1],
      ["ArrowDown", 2],
    ] as const) {
      await page.keyboard.press(key)
      const row = page.locator("#event-" + index)
      await expect(row).toBeFocused()
      await expect(row).toBeInViewport({ ratio: 0.98, timeout: 1000 })
      await expect(page.locator("#excerpt")).toBeInViewport({ ratio: 0.98, timeout: 1000 })
    }
  }
  expect(errors).toEqual([])
})

test("points to the project guide and scopes local token measurements to the sample", async ({
  page,
}) => {
  await visit(page)
  const docs = "https://github.com/rafifmalikdzaki/Empeiria/blob/main/docs/"
  await expect(page.getByRole("link", { name: "Read the project guide" })).toHaveAttribute(
    "href",
    docs + "projects.md",
  )
  await page.getByText("Does asking a question cost money?").click()
  const answer = page.locator("details").filter({ hasText: "Does asking a question cost money?" })
  await expect(answer).toContainText("five generated questions")
  await expect(answer).toContainText("2,560")
  await expect(answer).toContainText("1,518")
  await expect(answer.getByRole("link")).toHaveAttribute("href", docs + "performance.md")
})
