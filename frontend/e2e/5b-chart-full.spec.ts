import { expect, test, type Page } from "@playwright/test";

async function openChart(page: Page) {
  await page.goto("/");
  await page.getByTestId("watch-DEMO").click();
  await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
}

// The chart draws on canvases that autoSize keeps in step with its box.
const canvasWidth = (page: Page) =>
  page.getByTestId("chart").locator("canvas").first().evaluate((c) => c.getBoundingClientRect().width);

for (const [width, height] of [[390, 844], [390, 664], [1366, 768], [1920, 1080]]) {
  test(`the chart does not cover the buttons under it at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openChart(page);
    await page.getByRole("button", { name: "Rule details" }).click();
    const chart = (await page.getByTestId("chart").boundingBox())!;
    const rules = (await page.getByRole("group", { name: "Arrows for rule" }).boundingBox())!;
    expect(rules.y).toBeGreaterThanOrEqual(chart.y + chart.height);
    await page.getByRole("button", { name: "Momentum" }).click({ position: { x: 20, y: 3 } }); // its top edge
    await expect(page.getByRole("button", { name: "Momentum" })).toHaveAttribute("aria-pressed", "true");
  });
}

test.describe("full-size chart", () => {
  test("expands to fill the window and closes with Esc", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openChart(page);
    const card = page.getByTestId("chart-card");
    const before = await canvasWidth(page);
    await page.getByRole("button", { name: "Full size" }).click();
    await expect(card).toHaveClass(/\bfull\b/);
    const box = (await card.boundingBox())!;
    expect(box.x).toBe(0);
    expect(box.y).toBe(0);
    expect(box.width).toBeGreaterThanOrEqual(1440 - 1);
    expect(box.height).toBeGreaterThanOrEqual(900 - 1);
    await expect.poll(() => canvasWidth(page)).toBeGreaterThan(before + 100);
    // The tools keep working in the big view.
    await expect(page.getByRole("button", { name: "Measure" })).toBeVisible();
    await expect(page.getByRole("group", { name: "Timeframe" })).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(card).not.toHaveClass(/\bfull\b/);
    await expect.poll(() => canvasWidth(page)).toBeCloseTo(before, 0);
    await expect(page.getByRole("button", { name: "Full size" })).toHaveAttribute("aria-pressed", "false");
  });

  test("works by touch on a phone and closes with the close button", async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const page = await context.newPage();
    await page.addInitScript(() => localStorage.setItem("traderz.tourDone", "1"));
    await openChart(page);
    await page.getByRole("button", { name: "Full size" }).tap();
    const card = page.getByTestId("chart-card");
    await expect(card).toHaveClass(/\bfull\b/);
    const box = (await card.boundingBox())!;
    expect(box.width).toBeGreaterThanOrEqual(389);
    expect(box.height).toBeGreaterThanOrEqual(843);
    const chart = (await page.getByTestId("chart").boundingBox())!;
    expect(chart.height).toBeGreaterThan(500); // the chart gets most of the screen, not the 340 px of the page layout
    await page.getByRole("button", { name: "✕ Close", exact: true }).tap();
    await expect(card).not.toHaveClass(/\bfull\b/);
    await context.close();
  });
});
