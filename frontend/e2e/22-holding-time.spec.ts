import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

type Rule = { action: string; as_of: string; text: string; lights: { on: boolean; text: string }[] };
type Row = { symbol: string; longer: { monthly: Rule; long: Rule; suggested: string; next_check: string; first_move: string | null } };

const bar = (page: Page) => page.getByTestId("advice-bar");
const move = (page: Page) => page.getByTestId("move");
const gotIt = (page: Page) => page.getByRole("button", { name: /^Got it/ });
const tab = (page: Page, name: RegExp) => page.getByRole("group", { name: "Rounds" }).getByRole("button", { name });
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

test("the answer moves an asset to its round, on every device", async ({ page, browser }) => {
  await page.goto("/");
  await expect(page.getByRole("group", { name: "Rounds" })).toHaveCount(0); // only the daily round is in use
  await page.getByTestId("watch-CHOP").click();
  await expect(move(page)).toHaveText("Wait");
  const ask = page.getByRole("group", { name: "How long do you want to hold CHOP?" });
  await expect(ask.getByRole("button")).toHaveText(["Days", "Months (suggested)", "Years"]);
  await ask.getByRole("button", { name: "Months" }).click();

  await expect(bar(page)).toContainText("CHOP · held for months · you don't own it");
  await expect(move(page)).toHaveText("You can buy");
  await expect(bar(page).getByRole("img", { name: "3 of 3 monthly lights were on at the end of November." })).toBeVisible();
  await expect(bar(page)).toContainText("Checked at month end · next: Dec 31");
  await expect(page.getByTestId("other-holding-times")).toHaveText("Daily: wait · Long term: can buy");
  await expect(bar(page)).toContainText("Monthly round: 0 of 1 checked · 1 you can buy");
  await expect(tab(page, /^Daily/)).toHaveText("Daily · 0 of 3");
  // The rest of the page follows the choice too.
  await expect(page.getByTestId("watch-CHOP")).toContainText("BUY / HOLD");
  await expect(page.getByTestId("watch-CHOP")).toContainText("For months");
  await expect(page.getByLabel("Daily advice")).toContainText('follow the line "Months" below');

  const phone = await browser.newPage();
  await phone.addInitScript(() => localStorage.setItem("traderz.tourDone", "1"));
  await phone.goto(page.url());
  await phone.getByTestId("watch-CHOP").click();
  await expect(bar(phone)).toContainText("held for months");
  await phone.close();

  await bar(page).getByRole("button", { name: "Change holding time" }).click();
  await ask.getByRole("button", { name: "Days" }).click();
  await expect(bar(page)).toContainText("CHOP · followed daily");
  await expect(move(page)).toHaveText("Wait");
  await expect(page.getByRole("group", { name: "Rounds" })).toHaveCount(0);
});

test("one round leads to the next, and a new month opens it again", async ({ page }) => {
  await show(page, { CHOP: "monthly", DEMO: "long" });
  await page.goto("/");
  await expect(bar(page)).toContainText("BREAKOUT");
  await gotIt(page).click();
  await expect(gotIt(page)).toHaveText("Got it, next: CHOP");
  await gotIt(page).click();
  await expect(tab(page, /^Daily/)).toHaveText("Daily · ✓ done");
  await expect(tab(page, /^Monthly/)).toHaveAttribute("aria-pressed", "true");
  await gotIt(page).click();
  await expect(bar(page)).toContainText("DEMO · held for years");
  await expect(gotIt(page)).toHaveText("Got it, finish the round");
  await gotIt(page).click();
  await expect(bar(page)).toContainText("Next round after the close of Dec 31");
  await tab(page, /^Daily/).click();
  await expect(bar(page)).toContainText("Next round after the next close");

  await page.unrouteAll({ behavior: "wait" });
  await show(page, { CHOP: "monthly", DEMO: "long" }, (r) => void (r.longer.monthly.as_of = "2026-12-31"));
  await page.reload();
  await expect(bar(page)).toContainText("CHOP");
  await expect(tab(page, /^Monthly/)).toHaveText("Monthly · 0 of 1");
  await expect(tab(page, /^Long term/)).toHaveText("Long term · ✓ done");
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
  await page.goto("/");
  await page.getByTestId("watch-DEMO").click();
  await expect(bar(page)).toContainText("No move yet: the first one comes on Jun 30, 2027");
  await expect(gotIt(page)).toHaveCount(0);
  await expect(tab(page, /^Monthly/)).toHaveCount(0);
  await page.getByTestId("watch-CHOP").click();
  await expect(move(page)).toHaveText("You can buy");
  await expect(bar(page)).toContainText("Broad index fund: keep it.");
  await expect(bar(page).locator(".lights")).toHaveCount(0);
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

test("on a phone all three rounds fit", async ({ page }) => {
  await show(page, { CHOP: "monthly", DEMO: "long" });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  for (const s of ["CHOP", "DEMO", "BREAKOUT"]) {
    await page.getByTestId(`watch-${s}`).click();
    await expect(move(page)).toBeVisible();
    expect((await bar(page).boundingBox())!.height).toBeLessThan(180);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  }
});
