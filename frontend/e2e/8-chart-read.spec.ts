import { expect, test } from "@playwright/test";

test.describe("chart reading without looking at the chart", () => {
  test("api returns levels, events and an English commentary", async ({ request }) => {
    const res = await request.get("/api/chart-read?symbol=BREAKOUT");
    expect(res.ok()).toBeTruthy();
    const d = await res.json();
    expect(d.lang).toBe("en");
    expect(d.reading.supports.length).toBeGreaterThan(0);
    // BREAKOUT closes above its range on the last demo day
    expect(d.reading.events.map((e: { kind: string }) => e.kind)).toContain("breakout");
    expect(d.commentary[0]).toMatch(/^BREAKOUT closed at/);
  });

  test("card shows the commentary and the chart draws levels and marks", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const card = page.getByRole("region", { name: "Chart reading" });
    await expect(card).toContainText("Chart reading · BREAKOUT");
    await expect(card.getByTestId("read-supports")).toContainText(/Support [\d.,]+/);
    await expect(card.getByTestId("read-resistances")).toContainText("none (at highs)");
    const text = card.getByTestId("read-commentary");
    await expect(text).toHaveAttribute("lang", "en");
    await expect(text).toContainText("broke above resistance");
    await expect(text).toContainText("What to watch");

    await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
    await page.getByRole("button", { name: "Rule details" }).click();
    await page.getByRole("group", { name: "Arrows for rule" }).getByRole("button", { name: "Chart reading" }).click();
    const legend = page.getByRole("list", { name: "Chart levels" });
    await expect(legend.getByTestId("marker-legend")).toContainText(/Support \/ resistance .* \(\d+ on this chart\)/);
    await expect(legend).toContainText(/Support 1: [\d.,]+/);
    await expect(legend).not.toContainText(/(buys|Buy) above/);
    // The levels have their own row under the rule buttons, and nothing is cut off sideways.
    for (const width of [1920, 1366, 390]) {
      await page.setViewportSize({ width, height: 800 });
      const buttons = (await page.getByRole("group", { name: "Arrows for rule" }).boundingBox())!;
      const info = (await legend.boundingBox())!;
      expect(info.y).toBeGreaterThanOrEqual(buttons.y + buttons.height);
      expect(await legend.evaluate((l) => l.scrollWidth - l.clientWidth)).toBeLessThanOrEqual(0);
    }
  });

  test("cards under the chart keep their full height and never overlap", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 800 });
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const reading = page.getByRole("region", { name: "Chart reading" });
    await expect(reading.getByTestId("read-commentary")).toBeVisible();
    await expect(page.locator(".col.center > *").last()).toBeVisible();
    const cards = await page.locator(".col.center > *").evaluateAll((els) =>
      els.map((el) => {
        const r = el.getBoundingClientRect();
        return { top: r.top, bottom: r.bottom, content: el.scrollHeight, box: el.clientHeight };
      }),
    );
    for (let i = 0; i < cards.length; i++) {
      expect(cards[i].content, `card ${i} is cut off`).toBeLessThanOrEqual(cards[i].box + 1);
      if (i > 0) expect(cards[i].top, `card ${i} overlaps the one above`).toBeGreaterThanOrEqual(cards[i - 1].bottom);
    }
  });
});
