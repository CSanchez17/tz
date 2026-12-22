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
    // Rule-based news check: the demo share offering is tagged as a warning.
    await expect(news.getByTestId("news-check")).toHaveText("1 warning");
    await expect(news.getByRole("listitem").filter({ hasText: "share offering" })).toContainText("Dilution risk");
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
