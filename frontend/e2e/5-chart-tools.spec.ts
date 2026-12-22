import { expect, test } from "@playwright/test";

test.describe("chart tools", () => {
  test("measure tool shows the change between two clicked points", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await page.getByRole("button", { name: "Measure" }).click();
    const result = page.getByTestId("measure-result");
    await expect(result).toHaveText("Click the start point");
    const box = (await chart.boundingBox())!;
    await page.mouse.click(box.x + box.width * 0.3, box.y + box.height * 0.6);
    await expect(result).toContainText("click the end point");
    await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.45, { steps: 5 });
    await expect(result).toContainText("click to fix"); // live preview while moving
    await page.waitForTimeout(600); // a second click right after the first counts as a double click
    await page.mouse.click(box.x + box.width * 0.7, box.y + box.height * 0.3);
    await expect(result).toContainText(/^\+\d+\.\d{2}% \$[\d.,]+ → \$[\d.,]+ \(\+[\d.,]+\) · \d+ bars, \d+ days$/);
    await page.keyboard.press("Escape");
    await expect(result).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Measure" })).toHaveAttribute("aria-pressed", "false");
  });

  test("indicators can be switched on and are remembered", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    const panes = () => chart.locator("table > tr").count();
    const before = await panes();
    await page.getByText("Indicators", { exact: true }).click();
    const menu = page.getByRole("group", { name: "Indicators" });
    await menu.getByLabel("EMA 20", { exact: true }).uncheck();
    await menu.getByLabel("Bollinger Bands (20, 2)").check();
    await menu.getByLabel("RSI 14").check();
    await menu.getByLabel("MACD (12, 26, 9)").check();
    const legend = page.getByRole("list", { name: "Chart levels" });
    await expect(legend).toContainText("RSI 14");
    await expect(legend).toContainText("Bollinger Bands (20, 2)");
    await expect(legend).not.toContainText(/EMA 20(?!0)/);
    await expect.poll(panes).toBeGreaterThan(before);
    await page.reload();
    await expect(page.getByRole("list", { name: "Chart levels" })).toContainText("MACD (12, 26, 9)");
  });

  test("volume is split into estimated buying and selling", async ({ page, request }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    const rows = await (await request.get("/api/candles", { params: { symbol: "DEMO", timeframe: "1d", limit: 400 } })).json();
    const last = rows.at(-1);
    const share = Math.round(((last.close - last.low) / (last.high - last.low)) * 100);
    const legend = page.getByTestId("volume-legend");
    await expect(legend).toContainText(`(${share}%)`);
    await expect(legend).toContainText("estimated split");

    // Pointing at an older candle shows that candle's numbers.
    const before = await legend.innerText();
    const box = (await chart.boundingBox())!;
    await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.5);
    await expect(legend).not.toHaveText(before);

    await page.getByText("Indicators", { exact: true }).click();
    await page.getByRole("group", { name: "Indicators" }).getByLabel("Volume (buy/sell estimate)").uncheck();
    await expect(legend).toHaveCount(0);
  });

  test("prices switch between USD and EUR", async ({ page, request }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    await expect(chart).toHaveAttribute("data-currency", "USD");
    const level = page.getByRole("list", { name: "Chart levels" }).locator("li", { hasText: "Sell signal below" });
    const usd = Number((await level.locator("strong").innerText()).replace(/,/g, ""));
    await page.getByRole("group", { name: "Currency" }).getByRole("button", { name: "EUR" }).click();
    await expect(chart).toHaveAttribute("data-currency", "EUR");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await expect(level.locator("strong")).not.toHaveText(String(usd));
    const eur = Number((await level.locator("strong").innerText()).replace(/,/g, ""));
    expect(eur).toBeLessThan(usd); // 1 EUR costs more than 1 USD in the demo rates

    const [a, b] = await Promise.all(
      [undefined, "EUR"].map(async (c) =>
        (await request.get("/api/candles", { params: { symbol: "DEMO", timeframe: "1d", ...(c ? { currency: c } : {}) } })).json(),
      ),
    );
    const last = b.length - 1;
    expect(b[last].close).toBeCloseTo(a[last].close * b[last].fx, 3);
    expect(a[last].fx).toBe(1);
    expect((await request.get("/api/candles", { params: { symbol: "DEMO", currency: "GBP" } })).status()).toBe(400);
  });
});
