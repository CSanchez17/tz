import { expect, test } from "@playwright/test";

test.describe("chart patterns", () => {
  test("library shows every pattern with an example and real cases", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Patterns", exact: true }).click();
    const library = page.getByRole("region", { name: "Pattern library" });
    await expect(library.getByRole("article")).toHaveCount(52);
    const w = library.getByTestId("pattern-double_bottom");
    await expect(w.getByRole("heading")).toContainText("W (double bottom)");
    await expect(w).toContainText("Close above the high in the middle.");
    await expect(w.getByTestId("pattern-stats")).toContainText(/target reached in \d+%, from random days in \d+%/);
    await expect(w.getByRole("img", { name: "Example: W (double bottom)" })).toBeVisible();

    await library.getByRole("button", { name: "Candles" }).click();
    await expect(library.getByRole("article")).toHaveCount(17);
    await library.getByRole("button", { name: "Between two lines" }).click();
    const rectangle = library.getByTestId("pattern-rectangle");
    await rectangle.getByText("Real examples from your watchlist").click();
    await expect(rectangle.getByTestId("real-example").first()).toContainText(/Confirmed on .*: closed (above|below)/);
  });

  test("watchlist table opens the chart in the view of the pattern", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Patterns", exact: true }).click();
    const row = page.getByTestId("patterns-BREAKOUT");
    await expect(row.getByRole("cell")).toHaveCount(5); // symbol, hour, day, month, year
    await row.getByRole("cell").nth(1).getByRole("button").first().click();
    await expect(page.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: "1h" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("pattern-title").first()).toHaveAttribute("title", /an hourly close|Confirmed on|Failed on/);
  });

  test("the chart names patterns in every view and can hide them", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => r.url().includes("/api/patterns?") && asked.push(r.url()));
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const titles = page.getByTestId("pattern-title");
    const views = page.getByRole("group", { name: "Timeframe" });
    for (const view of ["1h", "1d", "1Y"]) {
      await views.getByRole("button", { name: view, exact: true }).click();
      await expect(titles.first(), view).toBeVisible();
    }
    await expect(titles.first()).toContainText("Rectangle");
    expect(asked.some((u) => u.includes("period=All"))).toBe(false); // the whole history only when it is opened
    await views.getByRole("button", { name: "All", exact: true }).click();
    await expect.poll(() => asked.some((u) => u.includes("period=All"))).toBe(true);

    await views.getByRole("button", { name: "1d", exact: true }).click();
    const toggle = page.getByRole("button", { name: "Chart patterns" });
    await toggle.click();
    await expect(titles).toHaveCount(0);
    await page.reload();
    await expect(toggle).toHaveAttribute("aria-pressed", "false"); // the choice is remembered
  });

  test("chart reading lists the patterns of hour, day, month and year", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const list = page.getByTestId("read-patterns");
    for (const period of ["Hour", "Day", "Month", "Year"]) await expect(list).toContainText(period);
    await expect(list).toContainText(/Rectangle\. Confirmed on .*: closed above/);
  });

  test("patterns from saved prices say so on the chart, in the reading and in the tab", async ({ page }) => {
    const until = "2026-12-13T00:00:00+00:00";
    await page.route("**/api/patterns?**", async (route) => {
      const json = await (await route.fetch()).json();
      await route.fulfill({ json: { ...json, saved_until: { "1d": until } } });
    });
    await page.route("**/api/patterns/watchlist", async (route) => {
      const rows = await (await route.fetch()).json();
      rows[0].saved_until = { "1d": until };
      await route.fulfill({ json: rows });
    });
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    await expect(page.getByTestId("patterns-saved")).toContainText("Saved prices until Dec 13: newer candles are missing");
    await expect(page.getByTestId("read-patterns").getByText("Saved prices until Dec 13")).toHaveCount(1);
    await page.getByRole("button", { name: "Patterns", exact: true }).click();
    await expect(page.getByText("Saved prices, not current")).toHaveCount(1);
  });

  test("recession and Fed check stands beside the patterns, not on crypto", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const line = page.getByTestId("pattern-background-line");
    await expect(line).toContainText("No US recession visible; the Fed is raising rates, so a W may take longer.");
    await page.getByTestId("watch-DEMOCOIN/USD").click();
    await expect(page.getByTestId("read-patterns")).toBeVisible();
    await expect(line).toHaveCount(0);

    await page.getByRole("button", { name: "Patterns", exact: true }).click();
    const card = page.getByRole("region", { name: "Recession and Fed" });
    await expect(card.getByTestId("economy-recession")).toContainText("With none visible, 10 of 19 Ws reached their target.");
    await expect(card.getByTestId("economy-warning")).toContainText("None");
    await expect(card.getByTestId("economy-fed")).toContainText("Raising");
  });

  test("the advice word has its meaning as a title", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    await expect(page.getByLabel("What to do now").getByRole("heading")).toHaveText("BUY / HOLD Buy or keep it");
  });

  test("the tab fits a phone, and an unknown pattern is refused", async ({ page, request }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Patterns", exact: true }).click();
    await expect(page.getByTestId("pattern-double_bottom")).toBeAttached();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
    expect((await request.get("/api/patterns/library/nope/examples")).status()).toBe(404);
  });
});
