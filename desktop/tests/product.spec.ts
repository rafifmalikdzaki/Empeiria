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
  await page.locator(".gallery summary").click()
  const screens = page.locator(".gallery [data-screen]")
  await expect(screens).toHaveCount(8)
  for (const choice of await screens.all()) {
    await choice.click()
    const image = page.locator("#screen")
    await expect(image).toHaveAttribute("src", (await choice.getAttribute("data-screen")) + ".png")
    await expect(image).toHaveAttribute("alt", (await choice.getAttribute("data-alt"))!)
    expect(
      await image.evaluate(async (img: HTMLImageElement) => {
        await img.decode()
        return [img.naturalWidth, img.naturalHeight]
      }),
    ).toEqual([1420, 916])
  }
  await page.getByRole("button", { name: "Knowledge graph", exact: true }).click()
  await expect(page.locator("#screen")).toHaveAttribute("src", "graph.png")
  await page.getByRole("button", { name: "Enlarge screenshot" }).click()
  await expect(page.getByRole("dialog")).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(page.getByRole("button", { name: "Enlarge screenshot" })).toBeFocused()
  await page
    .locator(".answers")
    .getByRole("button", { name: /Event 8/ })
    .click()
  await expect(page.locator("#feedback")).toContainText("process")
  await page
    .locator(".answers")
    .getByRole("button", { name: /Event 6/ })
    .click()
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

test("pairs the public waterfall, graph, comparison, teacher and usage with the selected event", async ({
  page,
}) => {
  const errors = await visit(page, "#event-4")
  await page.getByRole("link", { name: "Explore this event" }).click()
  const frame = page.getByRole("region", { name: "Interactive project preview" })
  const tab = (name: string) => frame.getByRole("tab", { name, exact: true })
  await expect(tab("Graph")).toHaveAttribute("aria-selected", "true")
  await expect(frame).toContainText("expected 8 rows, got 7")
  await tab("Waterfall").click()
  await expect(frame.locator(".demo-span")).toHaveCount(2)
  await expect(frame.locator(".demo-point")).toHaveCount(6)
  await expect(frame.getByRole("button", { name: /^Event 4\b/ })).toHaveAttribute(
    "aria-expanded",
    "true",
  )
  await expect(frame).toContainText("980 ms")
  await frame.getByLabel("Filter example events").selectOption("diagnostics")
  await expect(frame.locator(".demo-span")).toHaveCount(1)
  await frame.getByRole("button", { name: /^Event 3\b/ }).click()
  await tab("Study").click()
  await expect(frame).toContainText("WARN Local index unavailable")
  await expect(frame).toContainText("now returns eight rows")
  await tab("Teacher").click()
  await frame.getByRole("button", { name: "What did the worker leave out?" }).click()
  await expect(frame.getByRole("status")).toContainText(/warnings/i)
  await frame.getByLabel("Ask about the example").fill("Which event checked the rows?")
  await frame.getByLabel("Ask about the example").press("Enter")
  await expect(frame.getByRole("status")).toContainText("8 rows verified")
  await tab("Usage").click()
  await expect(frame).toContainText("2,000")
  await expect(frame).toContainText("40%")
  await expect(frame).toContainText("480")
  await expect(frame).toContainText("$0.006")
  await frame.getByRole("button", { name: "Cost", exact: true }).click()
  await frame.getByLabel("Usage reports").selectOption("4")
  await expect(frame).toContainText("50%")
  await expect(frame).toContainText("$0.0036")
  await frame.getByRole("button", { name: "How is this calculated?" }).click()
  const explanation = frame.getByRole("status")
  await expect(explanation).toContainText("600")
  await expect(explanation).toContainText("50%")
  await expect(explanation).toContainText("$0.0036")
  await expect(explanation.getByRole("button", { name: "Inspect event 7" })).toHaveCount(0)
  await frame.getByRole("button", { name: "Inspect event 4" }).click()
  await expect(tab("Waterfall")).toHaveAttribute("aria-selected", "true")
  await page.reload()
  await expect(frame.getByRole("button", { name: /^Event 4\b/ })).toHaveAttribute(
    "aria-expanded",
    "true",
  )
  await frame.getByRole("link", { name: "Open source event 4" }).click()
  await expect(page.locator("#excerpt")).toContainText("expected 8 rows, got 7")
  await expect(page).toHaveURL(root + "#event-4")
  expect(errors).toEqual([])
})

test("offers a keyboard-operated local example, including citation practice and safe text", async ({
  page,
}) => {
  const errors = await visit(page, "#desktop")
  const frame = page.locator("#workspace")
  const overview = frame.getByRole("tab", { name: "Overview" })
  await overview.focus()
  await page.keyboard.press("End")
  await expect(frame.getByRole("tab", { name: "Sandbox" })).toBeFocused()
  const field = frame.getByLabel("Evidence event")
  await field.selectOption("8")
  await frame.getByRole("button", { name: "Check citation" }).click()
  await expect(frame.getByRole("status")).toContainText("exit")
  await field.selectOption("6")
  await frame.getByRole("button", { name: "Check citation" }).click()
  await expect(frame.getByRole("status")).toContainText("8 rows verified")
  await frame.getByRole("tab", { name: "Teacher" }).click()
  const input = frame.getByLabel("Ask about the example")
  await input.fill("<img src=x onerror=alert()>")
  await input.press("Enter")
  await expect(frame.locator('img[src="x"]')).toHaveCount(0)
  await expect(frame.getByRole("status")).toContainText("example")
  await frame.getByRole("tab", { name: "Graph" }).click()
  await frame.getByRole("button", { name: "Select event 6 · Row check", exact: true }).click()
  await expect(frame).toContainText("8 rows verified")
  await frame.getByRole("tab", { name: "Overview" }).click()
  await frame.getByRole("button", { name: "Inspect the failed import" }).click()
  await expect(frame.getByRole("tab", { name: "Graph" })).toHaveAttribute("aria-selected", "true")
  await expect(frame).toContainText("expected 8 rows, got 7")
  expect(errors).toEqual([])
})

test("puts phone actions before the evidence and fits every live panel", async ({ page }) => {
  const errors = await visit(page)
  for (const [width, height] of [
    [320, 640],
    [390, 844],
    [740, 375],
    [860, 960],
    [1200, 820],
    [1580, 900],
  ]) {
    await page.setViewportSize({ width, height })
    await page.evaluate(() => {
      window.scrollTo(0, 0)
      return document.fonts.ready
    })
    if (width <= 430) {
      const link = await page.getByRole("link", { name: "Explore the run" }).boundingBox()
      const example = await page.locator(".work").boundingBox()
      expect(link!.y).toBeLessThan(height * 0.6)
      expect(link!.y + link!.height).toBeLessThan(example!.y)
    }
    const frame = page.locator("#workspace")
    for (const tab of await frame.getByRole("tab").all()) {
      await tab.click()
      const name = await tab.innerText()
      await expect(tab).toHaveAttribute("aria-selected", "true")
      const overflow = await frame.evaluate((el) =>
        Math.max(document.documentElement.scrollWidth - innerWidth, el.scrollWidth - el.clientWidth),
      )
      expect(overflow, name + " " + width).toBeLessThanOrEqual(1)
    }
  }
  expect(errors).toEqual([])
})
test("draws both measured durations at the correct scale without overflowing the time axis", async ({
  page,
}) => {
  const errors = await visit(page, "#preview-waterfall-4")
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 820 })
    const spans = await page.locator(".demo-span").evaluateAll((items) =>
      items.map((rect) => {
        const rail = rect.closest(".demo-rail")!.getBoundingClientRect()
        const mark = rect.getBoundingClientRect()
        return [mark.width / rail.width, (mark.right - rail.x) / rail.width]
      }),
    )
    expect(spans).toHaveLength(2)
    for (const [i, [duration, end]] of [
      [980, 3750],
      [740, 6250],
    ].entries()) {
      expect(spans[i][0]).toBeCloseTo(duration / 8750, 3)
      expect(spans[i][1]).toBeCloseTo(end / 8750, 3)
    }
    await page
      .locator("#workspace")
      .getByRole("button", { name: /^Event 6\b/ })
      .click()
    await expect(page.locator("#demo-source")).toHaveAttribute("href", "#event-6")
    await page
      .locator("#workspace")
      .getByRole("button", { name: /^Event 4\b/ })
      .click()
  }
  await page.locator("#tour-usage").click()
  await page.getByRole("button", { name: "How is this calculated?" }).click()
  await expect(page.locator("#workspace").getByRole("status")).toContainText("40%")
  expect(errors).toEqual([])
})
