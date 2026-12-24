import { expect, test, type Page } from "@playwright/test";

type Row = { symbol: string; bar_ts: string; stale: boolean; long_count: number; verdict: { action: string } };

/** Replaces parts of the answers, so that every case can be shown. */
async function change(page: Page, rows: Record<string, (r: Row) => void>, positions: object[] = [], personal = true) {
  await page.route("**/api/analysis", async (route) => {
    const response = await route.fetch();
    const all: Row[] = await response.json();
    for (const r of all) rows[r.symbol]?.(r);
    await route.fulfill({ response, json: all });
  });
  await page.route("**/api/positions", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), positions, personal_advice: personal } });
  });
}
const own = (symbol: string, plan: string | null = null) => ({
  id: 1, symbol, name: symbol, currency: "USD", quantity: 1, entry_price: 100, opened_at: null, note: "", on_watchlist: true, last: 100,
  cost: 100, value: 100, pnl: 0, pnl_pct: 0, action: null, advice: "", stop: null, plan: plan && { action: plan, text: "" },
});
const card = (page: Page) => page.getByTestId("game-card");
const heading = (page: Page) => card(page).getByRole("heading");
const tab = (page: Page) => page.getByRole("group", { name: "Rounds" }).getByRole("button", { name: /^Daily round/ });
const pick = (page: Page, symbol: string) => page.getByTestId(`game-${symbol}`).getByRole("button", { name: symbol }).first().click();
async function openGame(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: /^Play/ }).click();
}
const move = (page: Page) => page.getByTestId("move");
const gotIt = (page: Page) => page.getByRole("button", { name: /^Got it/ });

test("goes through the watchlist card by card and ends with what to do", async ({ page }) => {
  await openGame(page);
  await expect(heading(page)).toHaveText("DEMO");
  await expect(move(page)).toHaveText("You can buy");
  await expect(card(page).getByRole("list", { name: "4 of 4 lights on" }).getByRole("listitem")).toHaveCount(4);
  await expect(tab(page)).toHaveText("Daily round · 0 of 4");
  await expect(page.getByTestId("advice-bar")).toHaveCount(0); // the card says the same

  await gotIt(page).click();
  await expect(heading(page)).toHaveText("CHOP");
  await expect(move(page)).toHaveText("Wait");
  await expect(page.getByTestId("levels")).toHaveText(/Next light above [\d.]+ \(\+3\.8%\)/);
  await expect(page.locator("[data-tour=chart] h2")).toContainText("CHOP"); // the chart follows the card
  await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
  await expect(page.getByTestId("game-DEMO").getByRole("img", { name: "Checked" })).toBeVisible();

  // Another page and a reload keep the round.
  await page.getByRole("button", { name: "Guide" }).click();
  await expect(page.getByRole("button", { name: "Play · 3 open" })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Play · 3 open" }).click();
  await expect(heading(page)).toHaveText("CHOP");
  await gotIt(page).click();
  await gotIt(page).click();
  await expect(gotIt(page)).toHaveText("Got it, finish");
  await gotIt(page).click();

  await expect(tab(page)).toHaveText("Daily round · ✓ done");
  await expect(gotIt(page)).toHaveCount(0);
  const result = page.getByRole("status", { name: "Result" });
  await expect(result).toContainText("All 4 checked. This is what to do:");
  await expect(result).toContainText(/You can buy\s*DEMO\s*BREAKOUT/);
  await expect(result).toContainText(/Wait\s*CHOP\s*DEMOCOIN\/USD/);
  await result.getByRole("button", { name: "BREAKOUT" }).click();
  await expect(heading(page)).toHaveText("BREAKOUT");
});

test("every asset shows its Day, Month and Year move; a click opens card and chart", async ({ page }) => {
  await openGame(page);
  for (const [symbol, day, month, year] of [
    ["DEMO", "Can buy", "Can buy", "Can buy"], ["CHOP", "Wait", "Can buy", "Can buy"],
    ["BREAKOUT", "Can buy", "Can buy", "Can buy"], ["DEMOCOIN/USD", "Wait", "Wait", "Wait"],
  ]) {
    const line = page.getByTestId(`game-${symbol}`);
    await expect(line.getByRole("button", { name: `${symbol}, Day: ${day}` })).toBeVisible();
    await expect(line.getByRole("button", { name: `${symbol}, Month: ${month}` })).toBeVisible();
    await expect(line.getByRole("button", { name: `${symbol}, Year: ${year}` })).toBeVisible();
  }
  await expect(page.getByTestId("game-DEMO").getByRole("button", { name: /^DEMO, Year: .*, sell below [\d.]+$/ })).toContainText("▼");
  await page.getByRole("button", { name: "CHOP, Month: Can buy" }).click();
  await expect(heading(page)).toHaveText("CHOP");
  await expect(move(page)).toHaveText("You can buy");
  await expect(card(page)).toContainText("above the 10-month average");
  await expect(page.locator("[data-tour=chart]").getByRole("button", { name: "1Y" })).toHaveClass(/active/);
  await card(page).getByRole("button", { name: "Day", exact: true }).click();
  await expect(move(page)).toHaveText("Wait");
  await expect(page.locator("[data-tour=chart]").getByRole("button", { name: "1d" })).toHaveClass(/active/);

  // From another page a move opens its own card.
  await page.getByRole("button", { name: "Dashboard" }).click();
  await page.getByRole("button", { name: "CHOP, Year: Can buy" }).click();
  await expect(card(page).getByRole("button", { name: "Year", exact: true })).toHaveAttribute("aria-pressed", "true");
});

test("each card names its sell price, or why there is none", async ({ page }) => {
  type Sell = { price: number | null; change_pct: number | null; from: string | null; now: boolean; text: string };
  const sell = (s: Partial<Sell>): Sell => ({ price: null, change_pct: null, from: null, now: false, text: "Why.", ...s });
  await change(page, {
    DEMO: (r) => Object.assign(r, { sell_prices: {
      daily: sell({ price: 101.5, change_pct: -11.1 }),
      monthly: sell({ price: 98, change_pct: -14.2, from: "2026-12-31" }),
      long: sell({ text: "No sell price: broad index funds are always kept." }),
    } }),
  }, [{ ...own("DEMO", "HOLD"), plan: { action: "HOLD", text: "", stop: 105, target_1: 120, target_2: 130 } }]);
  await openGame(page);
  await pick(page, "DEMO");
  const box = page.getByTestId("sell-at");
  await expect(box).toContainText("Sell below101.50 (-11.1%)");
  await expect(box).toContainText("not a forecast");
  await expect(page.getByTestId("exit-plan")).toHaveText("Your exit plan: stop 105.00 · target 1 120.00 · target 2 130.00");
  await page.keyboard.press("m");
  await expect(box).toContainText("about 98.00 (-14.2%) · not before Dec 31");
  await expect(page.getByTestId("exit-plan")).toHaveCount(0);
  await page.keyboard.press("y");
  await expect(box).toContainText("No price");
  await expect(box).toContainText("always kept");
  await page.unrouteAll({ behavior: "wait" });
  await openGame(page);
  await pick(page, "DEMOCOIN/USD");
  await expect(box).toContainText("The move is sell already.");
});

test("plays with the keyboard, but not while typing or in the tour", async ({ page }) => {
  await openGame(page);
  await expect(heading(page)).toHaveText("DEMO");
  await page.keyboard.press("m");
  await expect(card(page)).toContainText("3 of 3 monthly lights were on");
  await page.keyboard.press("ArrowRight");
  await expect(heading(page)).toHaveText("CHOP");
  await expect(tab(page)).toHaveText("Daily round · 1 of 4");
  await page.keyboard.press("ArrowDown");
  await expect(heading(page)).toHaveText("BREAKOUT");
  await page.keyboard.press("ArrowUp");
  await expect(heading(page)).toHaveText("CHOP");
  await page.getByRole("button", { name: "Full size" }).click();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Escape");
  await expect(heading(page)).toHaveText("CHOP");
});

for (const [action, owned, free] of [
  ["BUY / HOLD", "Keep it", "You can buy"],
  ["HOLD", "Keep it", "Wait"],
  ["WAIT", "Keep it", "Wait"],
  ["STAY OUT", "Sell", "Wait"],
]) {
  test(`${action}: ${owned} when owned, ${free} when not, both without personal advice`, async ({ page }) => {
    const rows = { DEMO: (r: Row) => void (r.verdict.action = action) };
    for (const [positions, personal, text] of [
      [[own("DEMO")], true, owned],
      [[], true, free],
      [[own("DEMO")], false, new RegExp(`^If you own it: ${owned}\\. If you don't: ${free}\\.$`, "i")],
    ] as const) {
      await page.unrouteAll({ behavior: "wait" });
      await change(page, rows, [...positions], personal);
      await page.goto("/");
      await page.getByTestId("watch-DEMO").click();
      await expect(move(page)).toHaveText(text); // the line below the menu on the other pages
      await page.getByRole("button", { name: /^Play/ }).click();
      await expect(heading(page)).toHaveText("DEMO");
      await expect(move(page)).toHaveText(text);
      if (!personal) await expect(card(page)).not.toContainText("own it ·");
    }
  });
}

test("sales come first, also when only the stop of the exit plan is reached", async ({ page }) => {
  await change(page, {}, [own("BREAKOUT", "SELL"), own("CHOP", "TAKE PROFIT")]);
  await page.goto("/");
  await expect(page.getByTestId("advice-bar")).toContainText("BREAKOUT · you own it");
  await openGame(page);
  await expect(heading(page)).toHaveText("BREAKOUT");
  await expect(move(page)).toHaveText("Sell");
  await expect(card(page)).toContainText("below the stop of your exit plan");
  await expect(page.getByRole("button", { name: "BREAKOUT, Day: Sell" })).toBeVisible();
  await pick(page, "CHOP");
  await expect(move(page)).toHaveText("Keep it");
  await expect(card(page)).toContainText("A target of your exit plan is reached");
});

test("a new close opens the card again, changed advice first", async ({ page }) => {
  await openGame(page);
  for (let i = 0; i < 4; i++) await gotIt(page).click();
  await expect(tab(page)).toContainText("done");
  await change(page, {
    CHOP: (r) => void (r.bar_ts = "2026-12-16T00:00:00+00:00"),
    BREAKOUT: (r) => Object.assign(r, { bar_ts: "2026-12-16T00:00:00+00:00", verdict: { ...r.verdict, action: "HOLD" } }),
  });
  await openGame(page);
  await expect(heading(page)).toHaveText("BREAKOUT");
  await expect(tab(page)).toHaveText("Daily round · 2 of 4");
  await expect(gotIt(page)).toHaveText("Got it, next: CHOP");
});

test("no move from saved prices or without enough history", async ({ page }) => {
  await change(page, { DEMO: (r) => void (r.stale = true), CHOP: (r) => void (r.verdict.action = "N/A") });
  await openGame(page);
  await expect(heading(page)).toHaveText("BREAKOUT");
  await expect(tab(page)).toHaveText("Daily round · 0 of 2");
  await expect(page.getByRole("button", { name: /^DEMO, (Day|Month|Year): no move yet/ })).toHaveCount(3);
  await pick(page, "DEMO");
  await expect(card(page)).toContainText("No move until the prices are current");
  await pick(page, "CHOP");
  await expect(card(page)).toContainText("No move yet: not enough price history");
  await expect(move(page)).toHaveCount(0);
});

test("opens the practice account with the asset of the card", async ({ page }) => {
  await openGame(page);
  await pick(page, "BREAKOUT");
  await card(page).getByRole("button", { name: "Try it with pretend money" }).click();
  await expect(page.getByRole("form", { name: "Buy with pretend money" }).getByLabel("Asset")).toHaveValue("BREAKOUT");
});

for (const [width, height] of [[360, 800], [390, 844], [1024, 768], [1366, 768], [1440, 900]]) {
  test(`the Game page fits at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    expect((await page.getByTestId("advice-bar").boundingBox())!.height).toBeLessThan(width < 820 ? 130 : 80);
    await openGame(page);
    await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
    await expect(gotIt(page)).toBeInViewport({ ratio: 1 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    // The chart does not cover the buttons under it.
    const chart = (await page.getByTestId("chart").boundingBox())!;
    const rules = (await page.getByRole("button", { name: "Momentum", exact: true }).boundingBox())!;
    expect(rules.y).toBeGreaterThanOrEqual(chart.y + chart.height - 1);
    if (width < 820) {
      await pick(page, "BREAKOUT"); // the list is below the card: the page goes back up to it
      await expect(move(page)).toBeInViewport({ ratio: 1 });
    }
  });
}
