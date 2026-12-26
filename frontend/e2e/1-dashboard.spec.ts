import { expect, test } from "@playwright/test";

test.describe("dashboard", () => {
  test("pushes scan results live over the websocket", async ({ page, request }) => {
    await page.goto("/");
    await expect(page.getByText("DEMO DATA")).toBeVisible();
    await expect(page.locator(".dot.on")).toBeVisible(); // websocket connected
    const demo = page.getByTestId("watch-DEMO");
    await expect(demo).not.toContainText("Experimental 1h");

    // Scan through the API, not the UI: only the websocket can update the page.
    await request.post("/api/scan", { data: {} });
    await expect(demo).toContainText("Experimental 1h LONG");
    await expect(page.getByRole("list", { name: "Signal feed" })).toContainText("DEMO");
    await expect(page.locator("[data-tour=signals]")).toContainText("EXPERIMENTAL");
    // The same scan evaluates the daily strategies: BREAKOUT broke its 55-day high.
    await expect(page.getByRole("list", { name: "Strategy alerts" })).toContainText("BREAKOUT");
  });

  test("shows watchlist with all asset classes", async ({ page }) => {
    await page.goto("/");
    const list = page.getByRole("list", { name: "Watchlist" });
    await expect(list.getByRole("listitem")).toHaveCount(4);
    await expect(list).toContainText("STOCK");
    await expect(list).toContainText("ETF");
    await expect(list).toContainText("CRYPTO");
  });

  test("the watchlist shows the daily advice of every symbol", async ({ page }) => {
    await page.goto("/");
    for (const [symbol, action, meaning] of [["DEMO", "BUY / HOLD", "Buy or keep it"], ["CHOP", "HOLD", "Keep it, don't buy more"], ["DEMOCOIN/USD", "STAY OUT", "Sell and stay out"]]) {
      await expect(page.getByTestId(`watch-${symbol}`).locator(".badge.verdict")).toHaveText(action);
      await expect(page.getByTestId(`watch-${symbol}`)).toContainText(meaning);
    }
  });

  test("scan button evaluates the watchlist", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Scan now" }).click();
    await expect(page.getByRole("button", { name: "Scan now" })).toBeEnabled();
    await page.getByTestId("watch-CHOP").click();
    await expect(page.getByTestId("signal-panel")).toContainText("NO TRADE");
  });

  test("renders the trade ticket and chart levels for a LONG signal", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();

    const panel = page.getByTestId("signal-panel");
    await expect(panel).toContainText("LONG SIGNAL");
    // Bar opened 14:00 UTC; the viewer runs in Europe/Berlin (UTC+1), so local time must be shown.
    await expect(panel).toContainText("1h bar of Dec 15, 03:00 PM");
    await expect(panel.getByText("EXPERIMENTAL", { exact: true })).toBeVisible();
    await expect(page.getByTestId("experimental-note")).toContainText("lost 0.37 of the amount risked");
    const ticket = panel.getByRole("region", { name: "Trade ticket" });
    await expect(ticket).toContainText("LONG DEMO");
    await expect(ticket).toContainText(/Entry [\d.,]+ – [\d.,]+/);
    await expect(page.getByTestId("risk")).toContainText(/\d+ units · \$[\d.,]+ at risk · R:R [\d.]+/);
    await expect(panel.getByRole("region", { name: "Reasons to fail" }).getByRole("listitem")).toHaveCount(3);
    await expect(panel.getByRole("region", { name: "Narrative audit" })).toContainText("Rule-based news check (no AI)");

    const chart = page.getByTestId("chart");
    await expect(chart.locator("canvas").first()).toBeVisible();
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    const legend = page.getByRole("list", { name: "Chart levels" });
    await expect(legend).not.toContainText("Entry zone"); // the chart shows the advice, not the experimental setup
    await page.getByRole("button", { name: "Rule details" }).click();
    for (const level of ["EMA 20", "EMA 200", "Entry zone top", "Entry zone bottom", "Stop loss", "Target 1", "Target 2"]) {
      await expect(legend).toContainText(level);
    }
    await expect(panel.getByRole("region", { name: "Playbook checks" })).toContainText(/\((\d+)\/\1 passed\)/);
  });

  test("shows last price and day change in the watchlist", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("quote-DEMO")).toHaveText(/^[\d.,]+ [+-]\d+\.\d{2}%$/);
  });

  test("switches the chart between daily and hourly bars", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    const timeframe = page.getByRole("group", { name: "Timeframe" });
    await expect(timeframe.getByRole("button", { name: "1d" })).toHaveAttribute("aria-pressed", "true");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await timeframe.getByRole("button", { name: "1h" }).click();
    await expect(timeframe.getByRole("button", { name: "1h" })).toHaveAttribute("aria-pressed", "true");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await expect(page.getByText("Buy/sell arrows show on the 1d chart")).toBeVisible();
  });

  test("month and year use the loaded daily bars, all loads the history only when opened", async ({ page }) => {
    const loads: string[] = [];
    page.on("request", (r) => {
      const url = new URL(r.url());
      if (url.pathname === "/api/candles") loads.push(url.searchParams.get("timeframe")!);
    });
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const chart = page.getByTestId("chart");
    const view = page.getByRole("group", { name: "Timeframe" });
    const show = (name: string) => view.getByRole("button", { name, exact: true }).click();
    await expect(chart).toHaveAttribute("data-candles", "400");
    const before = loads.length;

    await show("1M");
    await expect(chart).toHaveAttribute("data-visible", "31");
    await show("1Y");
    await expect(chart).toHaveAttribute("data-visible", "366");
    expect(loads).toHaveLength(before); // no request for either

    expect(loads).not.toContain("1w");
    await show("All");
    await expect(page.getByText("Weekly candles.")).toBeVisible();
    await expect.poll(async () => Number(await chart.getAttribute("data-candles"))).toBeGreaterThan(500); // ten years
    await expect(chart).toHaveAttribute("data-visible", (await chart.getAttribute("data-candles"))!);
    expect(loads.filter((t) => t === "1w")).toHaveLength(1);
  });

  test("the chart explains the signals and previews the next close", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const levels = page.getByRole("list", { name: "Chart levels" });
    const rules = page.getByRole("group", { name: "Arrows for rule" });
    await expect(rules).toHaveCount(0);
    await page.getByRole("button", { name: "Rule details" }).click();
    await expect(page.getByTestId("marker-legend")).toContainText(/▲ Buy \/ ▼ Sell signal of this rule alone, not the advice \([1-9]\d* on this chart\)/);
    await expect(rules.getByRole("button", { name: "Trend" })).toHaveAttribute("aria-pressed", "true");
    await rules.getByRole("button", { name: "RSI2" }).click();
    await expect(rules.getByRole("button", { name: "RSI2" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("marker-legend")).toContainText(/\([1-9]\d* on this chart\)/);
    await expect(levels).toContainText(/(Trend|Breakout) sells below: [\d.]+/);
    const next = page.getByRole("region", { name: "Technical analysis" }).getByRole("list", { name: "What the next close can change" });
    await expect(next.getByTestId("scenario-below")).toContainText(/▼ Close below [\d.]+ \(-\d+\.\d%\)/);
    await expect(next.getByTestId("scenario-below")).toContainText(/(HOLD|WAIT).+ turns to sell/);
    await expect(next.locator("li")).not.toHaveCount(0);
  });

  test("explains why crypto short bias produces no trade", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMOCOIN/USD").click();
    const panel = page.getByTestId("signal-panel");
    await expect(panel).toContainText("NO TRADE");
    await expect(panel.getByRole("list", { name: "Reasons" })).toContainText("never sold short");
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

  test("shows daily strategies with what to do now", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const ta = page.getByRole("region", { name: "Technical analysis" });
    await expect(ta.locator(".ta-grid > li")).toHaveCount(4);
    const donchian = ta.getByTestId("strategy-donchian_55_20");
    await expect(donchian).toContainText("BUY");
    await expect(donchian).toContainText(/Buy signal at the close \([\d.]+\)\. Exit on a daily close below [\d.]+/);
    await donchian.getByText("Rules and evidence").click();
    await expect(donchian).toContainText("55-day high");
  });

  test("the chart takes most of the screen, with the advice above it and its details below", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const ta = page.getByRole("region", { name: "Technical analysis" });
    await expect(ta.getByRole("heading", { name: /Technical analysis · BREAKOUT/ })).toBeVisible();
    const todo = ta.getByLabel("What to do now");
    await expect(page.getByTestId("advice-bar")).toBeInViewport({ ratio: 1 });
    await expect(todo).toContainText("BUY / HOLD");
    await expect(todo).toContainText("Signal today: BUY: Trend filter");
    await expect(todo).toContainText(/Close below [\d.]+/);
    const chart = await page.getByTestId("chart").boundingBox();
    const box = await ta.boundingBox();
    expect(box!.y).toBeGreaterThan(chart!.y + chart!.height - 1);
    expect(chart!.height).toBeGreaterThanOrEqual(900 * 0.45);
  });

  test("separate advice for days, months and long term, also readable on a phone", async ({ page, request }) => {
    const { holding_times: times, longer } = await (await request.get("/api/strategies?symbol=DEMO")).json();
    expect(times.map((t: { period: string }) => t.period)).toEqual(["Days", "Months", "Long term"]);
    expect(times[0].action).toBe("N/A"); // DEMO is a single stock
    expect(times[1].action).toBe(longer.monthly.action);
    expect(times[2].action).toBe(longer.long.action);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    const list = page.getByRole("region", { name: "Technical analysis" }).getByRole("list", { name: "Advice by holding time" });
    await expect(list.getByRole("listitem")).toHaveCount(3);
    await expect(list).toContainText("only worked on broad index funds");
    await expect(list.getByRole("listitem").nth(1)).toContainText("✓ higher than 12 months ago");
    for (const li of await list.getByRole("listitem").all()) {
      expect(await li.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true);
    }
  });

  test("switching symbols clears the old chart and shows the new one", async ({ page }) => {
    await page.goto("/");
    const chart = page.getByTestId("chart");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await page.route("**/api/candles?symbol=CHOP*", async (route) => {
      await new Promise((r) => setTimeout(r, 800)); // slow network
      await route.continue();
    });
    await page.getByTestId("watch-CHOP").click();
    await expect(page.locator("[data-tour=chart] h2")).toContainText("CHOP");
    await expect(page.getByRole("status").filter({ hasText: "Loading CHOP 1d chart" })).toBeVisible();
    await expect(chart).toHaveAttribute("data-candles", "0");
    await expect(chart).not.toHaveAttribute("data-candles", "0");
    await expect(page.getByRole("status").filter({ hasText: "Loading" })).toHaveCount(0);
  });

  test("a long watchlist scrolls inside its card instead of covering the feeds", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.route("**/api/watchlist", async (route) => {
      const items: { symbol: string }[] = await (await route.fetch()).json();
      const copies = [1, 2].flatMap((n) => items.map((i) => ({ ...i, symbol: `${i.symbol}${n}` })));
      await route.fulfill({ json: [...items, ...copies] });
    });
    await page.goto("/");
    await expect(page.getByLabel("Watchlist").getByRole("listitem")).toHaveCount(12);
    const watch = await page.locator("[data-tour=watchlist]").boundingBox();
    const alerts = await page.locator("[data-tour=alerts]").boundingBox();
    expect(watch!.y + watch!.height).toBeLessThanOrEqual(alerts!.y);
    expect(alerts!.height).toBeGreaterThanOrEqual(120);
  });

  test("analysis tab shows every symbol's strategies and opens the chart", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    const board = page.getByRole("main", { name: "Analysis" }).getByRole("table", { name: "Strategy overview" });
    await expect(board.locator("tbody tr")).toHaveCount(4);
    const row = board.getByTestId("analysis-BREAKOUT");
    await expect(row).toContainText("BUY / HOLD");
    await expect(row).toContainText("3/4");
    await expect(board.locator("svg.sparkline")).toHaveCount(4);
    await row.click();
    const guidance = board.getByRole("list", { name: "What to do: BREAKOUT" });
    await expect(guidance.getByRole("listitem")).toHaveCount(4);
    await expect(guidance).toContainText(/Buy signal at the close/);
    await expect(board.getByLabel("What to do now")).toContainText("Strong: 3 of 4 rules are long");
    await row.getByRole("button", { name: "Chart" }).click();
    await expect(page.getByRole("region", { name: "Technical analysis" })).toContainText("Technical analysis · BREAKOUT");
  });

  test("backtests every strategy against buy and hold", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    const bt = page.getByLabel("Strategy backtest");
    await bt.getByLabel("Backtest symbol").selectOption("DEMO");
    const rows = bt.locator("table").first().locator("tbody tr");
    await expect(rows).toHaveCount(5);
    await expect(rows.last()).toContainText("Buy and hold");
    await expect(rows.first()).toContainText(/Trend filter.*-?\d+\.\d%/);
    // honest backtest: out-of-sample period compared with buy and hold on drawdown and Sharpe
    const oos = bt.getByRole("table", { name: "Out of sample" });
    await expect(oos.getByTestId("oos-trend_sma200")).toContainText(/(Better|Worse) risk-adjusted \(B&H/);
    await expect(bt.getByTestId("backtest-rules")).toContainText("fixed before testing");
  });

  test("guide explains the app and starts the tour", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Guide" }).click();
    const guide = page.getByRole("main", { name: "Guide" });
    for (const text of ["What Traderz does", "Playbook checks", "Technical analysis (daily)", "NO TRADE", "Settings", "Indicators: what they measure", "Evidence and limits", "RSI = 100 − 100 / (1 + RS)", "out of sample"]) {
      await expect(guide).toContainText(text);
    }
    await guide.getByRole("button", { name: "Start the tour" }).click();
    await expect(page.getByRole("dialog", { name: "Tour" })).toContainText("Welcome to Traderz");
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

  test("paper record turns every BUY alert into a pretend trade", async ({ page, request }) => {
    await request.post("/api/scan", { data: {} });
    const paper = await (await request.get("/api/paper")).json();
    const alerts = await (await request.get("/api/alerts")).json();
    const buys = alerts.filter((a: { action: string }) => a.action === "BUY").length;
    const count = (id: string) => paper.trades.filter((t: { strategy: string }) => t.strategy === id).length;
    expect(paper.trades.filter((t: { strategy: string }) => !t.strategy.startsWith("test_")).length).toBe(buys);
    expect([count("test_monthly"), count("test_long_term")]).toEqual([3, 4]); // DEMOCOIN has no monthly light on
    const trade = paper.trades.find((t: { symbol: string; strategy: string }) => t.symbol === "BREAKOUT" && t.strategy === "donchian_55_20");
    expect(trade.open).toBe(true);
    expect(typeof trade.return_pct).toBe("number");

    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    const card = page.getByRole("region", { name: "Paper record" });
    await expect(card.getByRole("table", { name: "Paper record by strategy" })).toContainText("Donchian breakout");
    const row = card.getByRole("table", { name: "Pretend trades" }).getByRole("row").filter({ hasText: "BREAKOUT" }).first();
    await expect(row).toContainText("still holding");
    await expect(row).toContainText(/[+-]?\d+\.\d{2}% so far/);
  });

  test("the deep-fall signal on trial is marked as a test and leaves the advice alone", async ({ page }) => {
    await page.route("**/api/analysis", async (route) => {
      const rows = await (await route.fetch()).json();
      const row = rows.find((r: { symbol: string }) => r.symbol === "DEMO");
      row.test_signal = { in_position: true, started: false, since: "2026-12-10T00:00:00+00:00", rsi: 38.2 };
      await route.fulfill({ json: rows });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    const row = page.getByTestId("analysis-DEMO");
    await expect(row).toContainText("Test: deep fall");
    await expect(page.getByTestId("analysis-DEMOCOIN/USD")).not.toContainText("Test: deep fall");
    await row.click();
    const list = page.getByRole("list", { name: "What to do: DEMO" });
    await expect(list).toContainText("14-day RSI closes above 50 (now 38)");
    await expect(list).toContainText("not part of the advice above");
  });

  test("the combined signal on trial is a separate test line and leaves the advice alone", async ({ page }) => {
    await page.route("**/api/analysis", async (route) => {
      const rows = await (await route.fetch()).json();
      const row = rows.find((r: { symbol: string }) => r.symbol === "DEMO");
      row.combined_test = { share: 0.75, text: "Would own 75% of the planned amount: the long-term trend is up." };
      await route.fulfill({ json: rows });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    await page.getByTestId("analysis-DEMO").click();
    const list = page.getByRole("list", { name: "What to do: DEMO" });
    await expect(list).toContainText("Combined signal: Would own 75% of the planned amount");
    await expect(list).toContainText("not part of the advice above");
    await page.getByTestId("analysis-DEMOCOIN/USD").click();
    await expect(page.getByRole("list", { name: "What to do: DEMOCOIN/USD" })).not.toContainText("Combined signal");
  });

  test("the dip trade on trial shows its order as a test and leaves the advice alone", async ({ page }) => {
    await page.route("**/api/analysis", async (route) => {
      const rows = await (await route.fetch()).json();
      const row = rows.find((r: { symbol: string }) => r.symbol === "DEMO");
      row.dip_test = "Would place a limit order at 98.50 (half a daily range below the close), for the next session only.";
      await route.fulfill({ json: rows });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    const row = page.getByTestId("analysis-DEMO");
    await expect(row).toContainText("Test: dip trade");
    await expect(page.getByTestId("analysis-DEMOCOIN/USD")).not.toContainText("Test: dip trade");
    await row.click();
    const list = page.getByRole("list", { name: "What to do: DEMO" });
    await expect(list).toContainText("Dip trade: Would place a limit order at 98.50");
    await expect(list).toContainText("not part of the advice above");
  });

  test("public track record shows every alert and setup, and nothing personal", async ({ page, request }) => {
    await request.post("/api/scan", { data: {} });
    const rec = await (await request.get("/api/track-record")).json();
    expect(rec.trades.length).toBeGreaterThan(0);
    expect(rec.trades[0].entry_given_at).toBeTruthy();
    expect(rec.signals.some((s: { symbol: string; action: string }) => s.symbol === "DEMO" && s.action === "LONG")).toBe(true);
    expect(rec.since).toBeTruthy();

    await page.goto("/track-record");
    await expect(page).toHaveTitle("Traderz · Track record");
    await expect(page.getByRole("region", { name: "Results by strategy" })).toContainText("Donchian breakout");
    await expect(page.getByRole("region", { name: "Every alert" })).toContainText("BREAKOUT");
    const setups = page.getByRole("region", { name: "Intraday setups" });
    await expect(setups).toContainText("DEMO");
    await expect(setups).toContainText("EXPERIMENTAL");
    await expect(page.getByRole("button", { name: "Portfolio" })).toHaveCount(0);
    await expect(page.getByTestId("watch-DEMO")).toHaveCount(0);
  });
});
