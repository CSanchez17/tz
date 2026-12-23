import { expect, test } from "@playwright/test";

// Demo clock: Tue 2026-12-15. Fri Dec 18 is quad witching; DEMO reports earnings on Dec 17.
test.describe("events, news and exit alerts", () => {
  test("calendar lists expiries, holidays and earnings with what to do", async ({ request }) => {
    const events = await (await request.get("/api/events?days=30")).json();
    const quad = events.find((e: { kind: string }) => e.kind === "quad_witching");
    expect(quad.date).toBe("2026-12-18");
    expect(quad.todo).toContain("limit orders");
    expect(events.some((e: { title: string }) => e.title === "US market closed: Christmas")).toBe(true);
    expect(events.some((e: { kind: string; symbol: string }) => e.kind === "earnings" && e.symbol === "DEMO")).toBe(true);
  });

  test("dashboard shows upcoming market days and news", async ({ page }) => {
    await page.goto("/");
    const banner = page.getByRole("region", { name: "Market events" });
    await expect(banner).toContainText("Fri, Dec 18 · Quad witching");
    await banner.getByText(/Quad witching/).click();
    await expect(banner).toContainText("What to do: Avoid market orders near the close");
    await page.getByTestId("watch-DEMO").click();
    const news = page.getByRole("region", { name: "News" });
    await expect(news).toContainText("DEMO: demo headline about quarterly results");
    // Each headline is marked good, bad or neutral for the symbol.
    await expect(news.getByTestId("news-count")).toHaveText("0 good 1 bad");
    await expect(news.getByRole("listitem").filter({ hasText: "share offering" })).toContainText("Bad · Dilution risk");
    await expect(news.getByRole("listitem").filter({ hasText: "share offering" }).locator(".badge .thumb.down")).toBeVisible();
    await expect(news.getByRole("listitem").filter({ hasText: "Analyst note" })).toContainText("● Neutral");
    // Other sources are listed with the usual one.
    await expect(news.getByRole("listitem").filter({ hasText: "major agreement" })).toContainText("SEC filing");
  });

  test("results warning and the reason for a large move", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const news = page.getByRole("region", { name: "News" });
    await expect(news.getByTestId("results-warning")).toContainText("Company results on Dec 17");
    await expect(news.getByTestId("results-warning")).toContainText(/last 8 results days DEMO moved [\d.]+% on average/);
    await page.getByTestId("watch-BREAKOUT").click();
    await expect(news.getByTestId("why-moved")).toContainText(/Why did it move\? \+[\d.]+% on Dec 1\d/);
    await expect(news.getByTestId("why-moved")).toContainText("Headlines around that day");
    await expect(news.getByTestId("results-warning")).toHaveCount(0);
  });

  test("the news signal names the headlines behind it and leaves the advice alone", async ({ page, request }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const signal = page.getByRole("region", { name: "Technical analysis" }).getByTestId("news-signal");
    await expect(signal).toContainText("Bad");
    await expect(signal).toContainText("0 good, 1 bad in the last 3 days");
    await expect(signal).toContainText("it does not change the advice");
    await expect(signal.getByRole("listitem")).toHaveCount(1);
    await expect(signal.getByRole("listitem")).toContainText("DEMO announces $200 million share offering");
    await page.getByTestId("watch-BREAKOUT").click();
    await expect(signal).toContainText("◆ Mixed");
    await expect(signal).toContainText("Good · Contract or deal");

    await page.getByRole("button", { name: "Analysis" }).click();
    await expect(page.getByTestId("news-DEMO")).toHaveText("Bad");
    await expect(page.getByTestId("news-BREAKOUT")).toHaveText("◆ Mixed");
    await page.getByTestId("analysis-DEMO").click();
    await expect(page.getByTestId("news-signal")).toContainText("share offering");

    const all = await (await request.get("/api/news-signals")).json();
    expect(all.DEMO.signal).toBe("BAD");
    expect((await request.get("/api/news-signals?symbol=NOPE")).status()).toBe(404);
  });

  test("a headline can be marked by hand and the news signal follows", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const news = page.getByRole("region", { name: "News" });
    const signal = page.getByRole("region", { name: "Technical analysis" }).getByTestId("news-signal");
    await expect(signal).toContainText("Bad");
    const note = news.getByRole("listitem").filter({ hasText: "Analyst note" });
    const offering = news.getByRole("listitem").filter({ hasText: "share offering" });
    await note.getByRole("button", { name: "Mark as good" }).click();
    await expect(note).toContainText("Good · Your mark");
    await expect(signal).toContainText("◆ Mixed");
    await offering.getByRole("button", { name: "Mark as neutral" }).click();
    await expect(signal).toContainText("Good");
    await expect(signal).toContainText("1 good, 0 bad");

    await page.reload(); // saved
    await page.getByTestId("watch-DEMO").click();
    await expect(note).toContainText("Good · Your mark");
    await page.getByTestId("watch-CHOP").click(); // only for this symbol
    await expect(news.getByTestId("news-count")).toHaveText("0 good 1 bad");
    await page.getByTestId("watch-DEMO").click();
    await note.getByRole("button", { name: "Undo" }).click();
    await offering.getByRole("button", { name: "Undo" }).click();
    await expect(note).toContainText("● Neutral");
    await expect(offering).toContainText("Bad · Dilution risk");
    await expect(signal).toContainText("Bad");
  });

  test("news dots on the chart open the headlines of that candle", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const card = page.getByTestId("chart-card");
    const dots = card.getByTestId("news-dot");
    const pop = card.getByRole("dialog", { name: "News of this candle" });
    await expect(card.getByRole("button", { name: "Dec 14, 2026: 1 news, bad" })).toBeVisible();
    await card.getByRole("button", { name: "Dec 14, 2026: 1 news, bad" }).click();
    await expect(pop).toContainText("DEMO announces $200 million share offering");
    await expect(pop).toContainText("Bad · Dilution risk");
    await page.keyboard.press("Escape");
    await expect(pop).toHaveCount(0);

    // A year back: the results days, colored by the price move after them.
    await card.getByRole("button", { name: "1Y", exact: true }).click();
    await expect.poll(() => dots.count()).toBeGreaterThanOrEqual(4);
    await dots.first().click();
    await expect(pop).toContainText(/DEMO published its results\. First close after them: [+-][\d.]+%/);

    // The dots leave room for the drawing tools and can be switched off.
    await card.getByRole("button", { name: "Measure" }).click();
    await expect(dots).toHaveCount(0);
    await card.getByRole("button", { name: "Measure" }).click();
    await card.getByText("Indicators", { exact: true }).click();
    await card.getByLabel("News dots").uncheck();
    await expect(dots).toHaveCount(0);
  });

  test("important news without a direction shows what the price did after it", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-CHOP").click();
    const news = page.locator(".news-card li", { hasText: "CHOP launches a new product" });
    await expect(news).toContainText("● Neutral · New product");
    await expect(news).toContainText("Demo (official)");
    const card = page.getByTestId("chart-card");
    await card.getByRole("button", { name: /^Dec 14, 2026/ }).click();
    const pop = card.getByRole("dialog", { name: "News of this candle" });
    await expect(pop).toContainText("CHOP launches a new product");
    await expect(pop).toContainText("New product");
    await expect(pop).toContainText(/First close after it: [+-][\d.]+%\. A normal day is up to [\d.]+% either way/);
  });

  test("dots after the last candle explain the coming events", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const card = page.getByTestId("chart-card");
    const dots = card.getByTestId("event-dot");
    const pop = card.getByRole("dialog", { name: "Coming events" });
    for (const view of ["1h", "1d", "1M", "1Y", "All"]) {
      await card.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: view, exact: true }).click();
      await expect(dots, view).toHaveCount(4);
    }
    await dots.first().click();
    await expect(pop).toContainText("DEMO reports earnings");
    await expect(pop).toContainText("Estimated date");
    await expect(pop).toContainText(/at most [\d.]+% of your capital in DEMO/);
    await dots.last().click(); // the rest
    await expect(pop).toContainText("Fed rate decision");
    await expect(pop).toContainText("Date set");
    await page.keyboard.press("Escape");
    await expect(pop).toHaveCount(0);
    // A news dot closes the box of a coming event.
    await card.getByRole("button", { name: "1d", exact: true }).click();
    await dots.first().click();
    await card.getByTestId("news-dot").last().click();
    await expect(pop).toHaveCount(0);
    await page.keyboard.press("Escape");

    await expect(page.getByTestId("results-size")).toContainText(/at most [\d.]+% of your capital in DEMO/);
    await page.getByTestId("watch-DEMOCOIN/USD").click();
    await expect(card.getByRole("button", { name: /Quarterly Bitcoin and Ether options expiry/ })).toBeVisible();

    await card.getByText("Indicators", { exact: true }).click();
    await card.getByLabel("Coming events").uncheck();
    await expect(dots).toHaveCount(0);
  });

  test("analysis tab shows the market mood as background", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    const mood = page.getByRole("region", { name: "Market mood" });
    await expect(mood).toContainText("Background, not a signal");
    await expect(mood.getByTestId("mood-news")).toContainText("Low");
    await expect(mood.getByTestId("mood-war")).toContainText("High");
    await expect(mood.getByTestId("mood-policy")).toContainText("Normal");
    await expect(mood.getByTestId("mood-fear")).toContainText(/Low|Normal|High/);
    await expect(mood.getByTestId("mood-trials")).toContainText("waiting for a VIX close above 40");
  });

  test("analysis tab shows the market calendar", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    const cal = page.getByRole("table", { name: "Market calendar" });
    await expect(cal).toContainText("Quad witching");
    await expect(cal).not.toContainText("short day");
    await page.getByLabel("Show minor events").check();
    await expect(cal).toContainText("US short day");
  });

  test("a held position gets an exit plan and alerts after a scan", async ({ page, request }) => {
    const res = await request.post("/api/positions", {
      data: { symbol: "DEMO", quantity: 5, entry_price: 100, opened_at: "2026-11-02" },
    });
    const pos = await res.json();
    try {
      await request.post("/api/scan", { data: {} });
      const alerts = await (await request.get("/api/smart-alerts")).json();
      const kinds = alerts.map((a: { kind: string }) => a.kind);
      expect(kinds).toContain("EARNINGS");
      expect(kinds).toContain("TARGET");
      await page.goto("/");
      const feed = page.getByRole("list", { name: "Position and market alerts" });
      await expect(feed).toContainText("DEMO reports earnings Thu Dec 17");
      await page.getByRole("button", { name: "Portfolio" }).click();
      const plan = page.getByTestId("plan-DEMO");
      await expect(plan).toContainText(/Stop [\d.,]+ · Target 1 [\d.,]+ · Target 2 [\d.,]+/);
      await expect(plan).toContainText("TAKE PROFIT");
    } finally {
      await request.delete(`/api/positions/${pos.id}`);
    }
  });
});
