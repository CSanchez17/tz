import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

type Rule = { action: string; as_of: string; text: string; lights: { on: boolean; text: string }[] };
type Row = { symbol: string; longer: { monthly: Rule; long: Rule; suggested: string; next_check: string; first_move: string | null } };

const card = (page: Page) => page.getByTestId("game-card");
const heading = (page: Page) => card(page).getByRole("heading");
const move = (page: Page) => page.getByTestId("move");
const gotIt = (page: Page) => page.getByRole("button", { name: /^Got it/ });
const tab = (page: Page, name: RegExp) => page.getByRole("group", { name: "Rounds" }).getByRole("button", { name });
const pick = (page: Page, symbol: string) => page.getByTestId(`game-${symbol}`).getByRole("button", { name: symbol }).first().click();
async function openGame(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: /^(Play|Game: done)/ }).click();
}
const save = (request: APIRequestContext, symbol: string, holding: string | null) =>
  request.put("/api/holding-time", { data: { symbol, holding } });

/** Holding times, changed advice and positions for this page only. */
async function show(page: Page, held: Record<string, string>, change: (r: Row) => void = () => {}, owned: string[] = [], personal = true) {
  await page.route("**/api/watchlist", async (route) => {
    const response = await route.fetch();
    const all = await response.json();
    await route.fulfill({ response, json: all.map((w: { symbol: string }) => ({ ...w, holding: held[w.symbol] ?? null })) });
  });
  await page.route("**/api/analysis", async (route) => {
    const response = await route.fetch();
    const all: Row[] = await response.json();
    all.forEach(change);
    await route.fulfill({ response, json: all });
  });
  await page.route("**/api/positions", async (route) => {
    const response = await route.fetch();
    const positions = owned.map((symbol, id) => ({
      id, symbol, name: symbol, currency: "USD", quantity: 1, entry_price: 100, opened_at: null, note: "", on_watchlist: true, last: 100,
      cost: 100, value: 100, pnl: 0, pnl_pct: 0, action: null, advice: "", stop: null, plan: { action: "SELL", text: "" },
    }));
    await route.fulfill({ response, json: { ...(await response.json()), positions, personal_advice: personal } });
  });
}

test.afterAll(async ({ request }) => {
  for (const s of ["DEMO", "CHOP"]) await save(request, s, null);
});

test("following Month moves an asset to its round, on every page and device", async ({ page, browser }) => {
  await openGame(page);
  await expect(tab(page, /round/)).toHaveCount(1); // only the daily round is in use
  await pick(page, "CHOP");
  await expect(move(page)).toHaveText("Wait");
  await expect(page.getByTestId("follow")).toContainText("Suggested: Month");
  await card(page).getByRole("button", { name: "Month", exact: true }).click();
  await expect(tab(page, /round/)).toHaveCount(1); // looking is not choosing
  await card(page).getByRole("button", { name: "Follow Month" }).click();

  await expect(page.getByTestId("follow")).toContainText("You follow Month");
  await expect(move(page)).toHaveText("You can buy");
  await expect(card(page).getByRole("list", { name: "3 of 3 lights on" })).toBeVisible();
  await expect(card(page)).toContainText("Checked at month end · next: Dec 31");
  await expect(tab(page, /^Monthly/)).toHaveText("Monthly round · 0 of 1");
  await expect(tab(page, /^Daily/)).toHaveText("Daily round · 0 of 3");
  // The other pages follow the choice too.
  await page.getByRole("button", { name: "Dashboard" }).click();
  await expect(page.getByTestId("advice-bar")).toContainText("CHOP · held for months · you don't own it");
  await expect(move(page)).toHaveText("You can buy");
  await expect(page.getByTestId("watch-CHOP")).toContainText("BUY / HOLD");
  await expect(page.getByTestId("watch-CHOP")).toContainText("For months");
  await expect(page.getByLabel("Daily advice")).toContainText('follow the line "Months" below');

  const phone = await browser.newPage();
  await phone.addInitScript(() => localStorage.setItem("traderz.tourDone", "1"));
  await phone.goto(page.url());
  await phone.getByTestId("watch-CHOP").click();
  await expect(phone.getByTestId("advice-bar")).toContainText("held for months");
  await phone.close();

  await page.getByRole("button", { name: "CHOP, Day: Wait" }).click();
  await card(page).getByRole("button", { name: "Follow Day" }).click();
  await expect(page.getByTestId("follow")).toContainText("You follow Day");
  await expect(tab(page, /round/)).toHaveCount(1);
});

test("one round leads to the next, and a new month opens it again", async ({ page }) => {
  await show(page, { CHOP: "monthly", DEMO: "long" });
  await openGame(page);
  await expect(heading(page)).toHaveText("BREAKOUT");
  await gotIt(page).click();
  await expect(gotIt(page)).toHaveText("Got it, next: CHOP");
  await gotIt(page).click();
  await expect(tab(page, /^Daily/)).toHaveText("Daily round · ✓ done");
  await expect(tab(page, /^Monthly/)).toHaveAttribute("aria-pressed", "true");
  await gotIt(page).click();
  await expect(heading(page)).toHaveText("DEMO");
  await expect(card(page).getByRole("button", { name: "Year", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(gotIt(page)).toHaveText("Got it, finish");
  await gotIt(page).click();
  await expect(page.getByRole("status", { name: "Result" })).toContainText("the monthly ones after the close of Dec 31");

  await page.unrouteAll({ behavior: "wait" });
  await show(page, { CHOP: "monthly", DEMO: "long" }, (r) => void (r.longer.monthly.as_of = "2026-12-31"));
  await openGame(page);
  await expect(heading(page)).toHaveText("CHOP");
  await expect(tab(page, /^Monthly/)).toHaveText("Monthly round · 0 of 1");
  await expect(tab(page, /^Yearly/)).toHaveText("Yearly round · ✓ done");
});

for (const [holding, action, owned, free] of [
  ["monthly", "BUY / HOLD", "Keep it", "You can buy"],
  ["monthly", "WAIT", "Keep it", "Wait"],
  ["monthly", "STAY OUT", "Sell", "Wait"],
  ["long", "BUY / HOLD", "Keep it", "You can buy"],
  ["long", "KEEP HALF", "Keep only half", "Wait"],
] as const) {
  test(`${holding}, ${action}: ${owned} when owned, ${free} when not`, async ({ page }) => {
    for (const [positions, personal, text] of [
      [["DEMO"], true, owned], // also when the exit plan, which is daily, says sell
      [[], true, free],
      [["DEMO"], false, new RegExp(`^If you own it: ${owned}\\. If you don't: ${free}\\.$`, "i")],
    ] as const) {
      await page.unrouteAll({ behavior: "wait" });
      await show(page, { DEMO: holding }, (r) => void (r.longer[holding].action = action), [...positions], personal);
      await page.goto("/");
      await page.getByTestId("watch-DEMO").click();
      await expect(move(page)).toHaveText(text);
    }
  });
}

test("a new asset shows the date of its first move, a broad index fund needs no lights", async ({ page }) => {
  await show(page, { DEMO: "monthly", CHOP: "long" }, (r) => {
    if (r.symbol === "DEMO") {
      Object.assign(r.longer, { first_move: "2027-06-30", suggested: "daily" });
      Object.assign(r.longer.monthly, { action: "N/A", lights: [] });
    }
    if (r.symbol === "CHOP") Object.assign(r.longer.long, { lights: [], text: "Broad index fund: keep it." });
  });
  await openGame(page);
  await pick(page, "DEMO");
  await expect(card(page)).toContainText("No move yet: the first one comes on Jun 30, 2027");
  await expect(page.getByRole("button", { name: "DEMO, Month: no move yet" })).toHaveAttribute("title", "First move on Jun 30, 2027");
  await expect(tab(page, /^Monthly/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Next: BREAKOUT" })).toBeVisible(); // nothing to check on this card
  await pick(page, "CHOP");
  await expect(move(page)).toHaveText("You can buy");
  await expect(card(page)).toContainText("Broad index fund: keep it.");
  await expect(card(page).locator(".game-lights")).toHaveCount(0);
});

test("the Portfolio follows the holding time", async ({ page, request }) => {
  const { id } = await (await request.post("/api/positions", { data: { symbol: "DEMO", quantity: 1, entry_price: 100 } })).json();
  try {
    await save(request, "DEMO", "monthly");
    await page.goto("/");
    await page.getByRole("button", { name: "Portfolio" }).click();
    await expect(page.getByTestId("position-DEMO")).toContainText("Keep it. 3 of 3 monthly lights were on at the end of November.");
    expect((await save(request, "NOPE", "monthly")).status()).toBe(404);
    expect((await save(request, "DEMO", "weekly")).status()).toBe(422);
  } finally {
    await save(request, "DEMO", null);
    await request.delete(`/api/positions/${id}`);
  }
});
