import { expect, test, type Page } from "@playwright/test";

// The chart shows the move of the Game page, not the signals of single rules.
const said = (page: Page) => page.getByTestId("chart-move");
const levels = (page: Page) => page.getByRole("list", { name: "Chart levels" });

async function own(page: Page, symbol: string) {
  await page.route("**/api/positions", async (route) => {
    const response = await route.fetch();
    const position = {
      id: 1, symbol, name: symbol, currency: "USD", quantity: 1, entry_price: 100, opened_at: null, note: "", on_watchlist: true,
      last: 100, cost: 100, value: 100, pnl: 0, pnl_pct: 0, action: null, advice: "", stop: null, plan: null,
    };
    await route.fulfill({ response, json: { ...(await response.json()), positions: [position] } });
  });
}

test("one sentence and its lines say what the Game says", async ({ page, request }) => {
  const st = await (await request.get("/api/strategies?symbol=CHOP")).json();
  const usd = (n: number) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  await page.goto("/");
  await page.getByTestId("watch-CHOP").click();
  await expect(said(page)).toHaveText(`Day Wait. Buy above ${usd(st.buy_prices.daily.price)}. If you own it: keep.`);
  await expect(levels(page)).toContainText(`Buy above: ${usd(st.buy_prices.daily.price)}`);
  await expect(levels(page)).not.toContainText(/Sell below|buys above|sells below/);
  await expect(page.getByTestId("marker-legend")).toContainText("the Day move turned at this close");

  await page.getByRole("button", { name: /^Play/ }).click();
  await page.getByTestId("game-CHOP").getByRole("button", { name: "CHOP" }).first().click();
  await expect(page.getByTestId("move")).toHaveText("Wait");
  await expect(said(page)).toContainText("Day Wait.");
  await page.getByRole("group", { name: "Holding time" }).getByRole("button", { name: "Month" }).click();
  await expect(page.getByTestId("move")).toHaveText("You can buy");
  await expect(said(page)).toContainText(/^Month You can buy\. If you own it: keep, at today's price it would turn to sell on \w+ \d+\.$/);
});

test("an owner sees when to sell, not when to buy", async ({ page }) => {
  await own(page, "BREAKOUT");
  await page.goto("/");
  await page.getByTestId("watch-BREAKOUT").click();
  await expect(said(page)).toHaveText(/^Day Keep it\. Sell below (about )?[\d.]+(, not before \w+ \d+)?\.$/);
  await expect(levels(page)).toContainText("Sell below");
  await expect(levels(page)).not.toContainText("Buy above");
});

test("a price past its level is a date in the text, not a line on the wrong side", async ({ page }) => {
  await page.route("**/api/analysis", async (route) => {
    const response = await route.fetch();
    const rows = await response.json();
    for (const r of rows) {
      if (r.symbol === "CHOP") r.buy_prices.daily = { price: r.close * 0.98, from: "2026-12-31" };
      if (r.symbol === "BREAKOUT") Object.assign(r.sell_prices.daily, { price: r.close * 1.02, from: "2027-01-04" });
    }
    await route.fulfill({ response, json: rows });
  });
  await page.goto("/");
  await page.getByTestId("watch-CHOP").click();
  await expect(said(page)).toHaveText("Day Wait. At today's price it would turn to buy on Dec 31. If you own it: keep.");
  await expect(levels(page)).not.toContainText("Buy above");
  await page.getByTestId("watch-BREAKOUT").click();
  await expect(said(page)).toHaveText("Day You can buy. If you own it: keep, at today's price it would turn to sell on Jan 4.");
  await expect(levels(page)).not.toContainText("Sell below");
});

test("sell now, and no move from saved prices", async ({ page }) => {
  await own(page, "DEMOCOIN/USD");
  await page.route("**/api/analysis", async (route) => {
    const response = await route.fetch();
    const rows = await response.json();
    for (const r of rows) if (r.symbol === "CHOP") r.stale = true;
    await route.fulfill({ response, json: rows });
  });
  await page.goto("/");
  await page.getByTestId("watch-DEMOCOIN/USD").click();
  await expect(said(page)).toHaveText("Day Sell now.");
  await expect(page.getByTestId("marker-legend")).toHaveText("The Day move did not turn to buy or sell in this time");
  await page.getByTestId("watch-CHOP").click();
  await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
  await expect(said(page)).toHaveCount(0);
  await expect(levels(page)).not.toContainText(/above|below/);
});
