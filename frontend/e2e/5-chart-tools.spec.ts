import { expect, type Locator, test } from "@playwright/test";

/** Share of the chart's width where a line of this color is really painted. */
const painted = (chart: Locator, rgb: [number, number, number]) =>
  chart.evaluate((el, [r, g, b]) => {
    const columns = new Set<number>();
    let width = 1;
    for (const c of el.querySelectorAll("canvas")) {
      if (c.width < 200) continue; // the price axis
      width = c.width;
      const px = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
      for (let i = 0; i < px.length; i += 4)
        if (px[i + 3] > 200 && Math.abs(px[i] - r) + Math.abs(px[i + 1] - g) + Math.abs(px[i + 2] - b) < 12) columns.add((i / 4) % c.width);
    }
    return columns.size / width;
  }, rgb);
const EMA200: [number, number, number] = [167, 139, 250];

test.describe("chart tools", () => {
  for (const [device, viewport] of [["desktop", { width: 1440, height: 900 }], ["phone", { width: 412, height: 839 }]] as const) {
    test(`the EMA 200 line is clearly drawn in every view on a ${device}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto("/");
      await page.getByTestId("watch-DEMOCOIN/USD").click(); // no setup, so no level labels over the line
      const chart = page.getByTestId("chart");
      for (const view of ["1h", "1d", "1M", "1Y", "All"]) {
        await page.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: view, exact: true }).click();
        await expect(chart).not.toHaveAttribute("data-candles", "0");
        // All starts before the average has its first 200 weeks
        await expect.poll(() => painted(chart, EMA200), { message: view }).toBeGreaterThan(view === "All" ? 0.45 : 0.8);
      }
    });
  }

  test("a price axis stretched by hand does not hide the next symbol", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    const box = (await chart.boundingBox())!;
    const x = box.x + box.width - 20;
    await page.mouse.move(x, box.y + 100);
    await page.mouse.down();
    await page.mouse.move(x, box.y + 20, { steps: 5 });
    await page.mouse.up();
    await page.getByTestId("watch-DEMOCOIN/USD").click();
    await expect.poll(() => painted(chart, EMA200)).toBeGreaterThan(0.8);
  });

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

  for (const [device, viewport] of [["desktop", { width: 1440, height: 900 }], ["phone", { width: 412, height: 839 }]] as const) {
    test(`the high and low of the candle under the cursor show in every view on a ${device}`, async ({ page, request }) => {
      await page.setViewportSize(viewport);
      await page.goto("/");
      await page.getByTestId("watch-DEMO").click();
      const chart = page.getByTestId("chart");
      const range = page.getByTestId("bar-range");
      const usd = (n: number) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      const date = (t: number) =>
        new Date(t * 1000).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
      for (const [view, timeframe, limit] of [["1h", "1h", 300], ["1d", "1d", 400], ["1M", "1d", 400], ["1Y", "1d", 400], ["All", "1w", 5000]] as const) {
        await page.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: view, exact: true }).click();
        await expect(chart).not.toHaveAttribute("data-candles", "0");
        const rows: { time: number; high: number; low: number }[] = await (
          await request.get("/api/candles", { params: { symbol: "DEMO", timeframe, limit } })
        ).json();
        const text = (d: (typeof rows)[number]) => `High ${usd(d.high)} Low ${usd(d.low)}`;

        // Without a cursor: the latest candle.
        await page.mouse.move(0, 0);
        await expect(range, view).toContainText(text(rows.at(-1)!));

        await chart.scrollIntoViewIfNeeded();
        const box = (await chart.boundingBox())!;
        await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.5);
        await expect(range, view).not.toContainText(text(rows.at(-1)!));
        const shown = await range.innerText();
        const bar = rows.find((d) => shown.includes(text(d)));
        expect(bar, `${view}: ${shown}`).toBeDefined();
        if (view !== "1h") expect(shown).toContain(date(bar!.time));
      }
    });
  }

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

  test("the indicator menu closes with a click elsewhere", async ({ page }) => {
    await page.goto("/");
    await page.getByText("Indicators", { exact: true }).click();
    const menu = page.getByRole("group", { name: "Indicators" });
    await menu.getByLabel("EMA 50").check();
    await expect(menu).toBeVisible(); // choosing does not close it
    await page.getByTestId("chart").click({ position: { x: 300, y: 200 } });
    await expect(menu).toBeHidden();
  });

  test("leaving the dashboard logs no chart error", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto("/");
    await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
    await page.getByRole("button", { name: "Guide" }).click();
    await expect(page.getByRole("main", { name: "Guide" })).toBeVisible();
    await page.waitForTimeout(300); // the error came with the next drawn frame
    expect(errors).toEqual([]);
  });
});
