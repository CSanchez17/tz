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
const bar = (page: Page) => page.getByTestId("advice-bar");
const move = (page: Page) => page.getByTestId("move");
const gotIt = (page: Page) => page.getByRole("button", { name: /^Got it/ });

test("goes through the watchlist card by card and ends", async ({ page }) => {
  await page.goto("/");
  await expect(bar(page)).toContainText("DEMO · you don't own it");
  await expect(move(page)).toHaveText("You can buy");
  await expect(bar(page).getByRole("img", { name: "4 of 4 rules say buy" })).toBeVisible();
  await expect(bar(page)).toContainText("Today's round: 0 of 4 checked · 2 you can buy");

  await gotIt(page).click();
  await expect(bar(page)).toContainText("CHOP");
  await expect(move(page)).toHaveText("Wait");
  await expect(page.getByTestId("levels")).toHaveText(/Next light above [\d.]+ \(\+3\.8%\)/);
  await expect(page.locator("[data-tour=chart] h2")).toContainText("CHOP"); // the page follows the card

  // Any page keeps the round; a reload does too.
  await page.getByRole("button", { name: "Guide" }).click();
  await gotIt(page).click();
  await expect(bar(page)).toContainText("BREAKOUT");
  await expect(page.getByRole("main", { name: "Guide" })).toBeVisible();
  await page.reload();
  await expect(bar(page)).toContainText("BREAKOUT");
  await expect(bar(page)).toContainText("2 of 4 checked");

  await gotIt(page).click();
  await expect(gotIt(page)).toHaveText("Got it, finish the round");
  await gotIt(page).click();
  await expect(bar(page)).toContainText("Round done: 4 of 4 checked");
  await expect(bar(page)).toContainText("Next round after the next close");
  await expect(gotIt(page)).toHaveCount(0);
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
      await expect(bar(page)).toContainText("· DEMO");
      await expect(move(page)).toHaveText(text);
      if (!personal) await expect(bar(page).locator(".owned")).toHaveCount(0);
    }
  });
}

test("sales come first, also when only the stop of the exit plan is reached", async ({ page }) => {
  await change(page, {}, [own("BREAKOUT", "SELL"), own("CHOP", "TAKE PROFIT")]);
  await page.goto("/");
  await expect(bar(page)).toContainText("BREAKOUT · you own it");
  await expect(move(page)).toHaveText("Sell");
  await expect(bar(page)).toContainText("below the stop of your exit plan");
  await expect(bar(page)).toContainText("1 to sell · 1 you can buy");
  await page.getByTestId("watch-CHOP").click();
  await expect(move(page)).toHaveText("Keep it");
  await expect(bar(page)).toContainText("A target of your exit plan is reached");
});

test("a new close opens the card again, changed advice first", async ({ page }) => {
  await page.goto("/");
  for (let i = 0; i < 4; i++) await gotIt(page).click();
  await expect(bar(page)).toContainText("Round done");
  await change(page, {
    CHOP: (r) => void (r.bar_ts = "2026-12-16T00:00:00+00:00"),
    BREAKOUT: (r) => Object.assign(r, { bar_ts: "2026-12-16T00:00:00+00:00", verdict: { ...r.verdict, action: "HOLD" } }),
  });
  await page.reload();
  await expect(bar(page)).toContainText("BREAKOUT");
  await expect(bar(page)).toContainText("2 of 4 checked");
  await expect(gotIt(page)).toHaveText("Got it, next: CHOP");
});

test("no move from saved prices or without enough history", async ({ page }) => {
  await change(page, { DEMO: (r) => void (r.stale = true), CHOP: (r) => void (r.verdict.action = "N/A") });
  await page.goto("/");
  await expect(bar(page)).toContainText("BREAKOUT");
  await expect(bar(page)).toContainText("0 of 2 checked");
  await page.getByTestId("watch-DEMO").click();
  await expect(bar(page)).toContainText("No move until the prices are current");
  await page.getByTestId("watch-CHOP").click();
  await expect(bar(page)).toContainText("No move yet: not enough price history");
  await expect(move(page)).toHaveCount(0);
});

test("opens the practice account with the asset of the card", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("watch-BREAKOUT").click();
  await bar(page).getByRole("button", { name: "Try it with pretend money" }).click();
  await expect(page.getByRole("form", { name: "Buy with pretend money" }).getByLabel("Asset")).toHaveValue("BREAKOUT");
});

test("on a phone the card stays small and nothing is cut off", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  for (let i = 0; i < 4; i++) {
    await expect(move(page)).toBeVisible();
    expect((await bar(page).boundingBox())!.height).toBeLessThan(135);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
    await gotIt(page).click();
  }
  await expect(bar(page)).toContainText("4 of 4 checked");
});
