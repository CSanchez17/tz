import { expect, test } from "@playwright/test";

test.describe("dashboard", () => {
  test("pushes scan results live over the websocket", async ({ page, request }) => {
    await page.goto("/");
    await expect(page.getByText("DEMO DATA")).toBeVisible();
    await expect(page.locator(".dot.on")).toBeVisible(); // websocket connected
    const demo = page.getByTestId("watch-DEMO");
    await expect(demo).toContainText("NOT SCANNED");

    // Scan through the API, not the UI: only the websocket can update the page.
    await request.post("/api/scan", { data: {} });
    await expect(demo).toContainText("LONG SIGNAL");
    await expect(page.getByRole("list", { name: "Signal feed" })).toContainText("DEMO");
  });

  test("shows watchlist with all asset classes", async ({ page }) => {
    await page.goto("/");
    const list = page.getByRole("list", { name: "Watchlist" });
    await expect(list.getByRole("listitem")).toHaveCount(3);
    await expect(list).toContainText("STOCK");
    await expect(list).toContainText("ETF");
    await expect(list).toContainText("CRYPTO");
  });

  test("scan button evaluates the watchlist", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Scan now" }).click();
    await expect(page.getByRole("button", { name: "Scan now" })).toBeEnabled();
    await expect(page.getByTestId("watch-CHOP")).toContainText("NO TRADE");
  });

  test("renders the trade ticket and chart levels for a LONG signal", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();

    const panel = page.getByTestId("signal-panel");
    await expect(panel).toContainText("LONG SIGNAL");
    // Bar opened 14:00 UTC; the viewer runs in Europe/Berlin (UTC+1), so local time must be shown.
    await expect(panel).toContainText("1h bar of Dec 15, 03:00 PM");
    const ticket = panel.getByRole("region", { name: "Trade ticket" });
    await expect(ticket).toContainText("LONG DEMO");
    await expect(ticket).toContainText(/Entry [\d.,]+ – [\d.,]+/);
    await expect(page.getByTestId("risk")).toContainText(/\d+ units · \$[\d.,]+ at risk · R:R [\d.]+/);
    await expect(panel.getByRole("region", { name: "Reasons to fail" }).getByRole("listitem")).toHaveCount(3);
    await expect(panel.getByRole("region", { name: "Narrative audit" })).toContainText("SIMULATED audit");

    const chart = page.getByTestId("chart");
    await expect(chart.locator("canvas").first()).toBeVisible();
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    const legend = page.getByRole("list", { name: "Chart levels" });
    for (const level of ["EMA 20", "EMA 200", "Entry high", "Entry low", "Stop loss", "TP1", "TP2"]) {
      await expect(legend).toContainText(level);
    }
    await expect(panel.getByRole("region", { name: "Playbook checks" })).toContainText(/\((\d+)\/\1 passed\)/);
  });

  test("shows last price and day change in the watchlist", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("quote-DEMO")).toHaveText(/^[\d.,]+ [+-]\d+\.\d{2}%$/);
  });

  test("switches the chart between hourly and daily bars", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    const timeframe = page.getByRole("group", { name: "Timeframe" });
    await expect(timeframe.getByRole("button", { name: "1h" })).toHaveAttribute("aria-pressed", "true");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await timeframe.getByRole("button", { name: "1d" }).click();
    await expect(timeframe.getByRole("button", { name: "1d" })).toHaveAttribute("aria-pressed", "true");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
  });

  test("explains why crypto short bias produces no trade", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMOCOIN/USD").click();
    const panel = page.getByTestId("signal-panel");
    await expect(panel).toContainText("NO TRADE");
    await expect(panel.getByRole("list", { name: "Reasons" })).toContainText("crypto spot is LONG-only");
    const checks = panel.getByRole("region", { name: "Playbook checks" });
    await expect(checks.locator("li.fail").filter({ hasText: "Long-only (crypto spot)" })).toHaveCount(1);
    await expect(page.getByRole("list", { name: "Chart levels" })).not.toContainText("Stop loss");
  });

  test("disables paper trading without broker keys", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const button = page.getByRole("button", { name: "Send to Alpaca paper" });
    await expect(button).toBeDisabled();
    await expect(button).toHaveAttribute("title", /Alpaca keys/);
  });

  test("desktop layout fits the viewport and keeps panels scrollable", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByTestId("chart").locator("canvas").first()).toBeVisible();
    const size = await page.evaluate(() => ({
      height: document.documentElement.scrollHeight,
      width: document.documentElement.scrollWidth,
    }));
    expect(size.height).toBeLessThanOrEqual(900);
    expect(size.width).toBeLessThanOrEqual(1440);
  });

  test("mobile layout stacks panels without horizontal scrolling", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    await expect(page.getByTestId("signal-panel")).toBeVisible();
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width).toBeLessThanOrEqual(390);
    const chart = await page.getByTestId("chart").boundingBox();
    const panel = await page.getByTestId("signal-panel").boundingBox();
    expect(panel!.y).toBeGreaterThan(chart!.y); // decision panel below the chart
  });

  test("shows performance metrics", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    const perf = page.getByRole("main", { name: "Performance" });
    await expect(perf).toContainText("Closed trades");
    await expect(perf).toContainText("Vetoed (hypothetical)");
    await expect(perf).toContainText("LONG");
    await expect(perf).toContainText("Cloud spend (month)");
  });
});
