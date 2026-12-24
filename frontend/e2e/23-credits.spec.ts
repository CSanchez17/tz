import { expect, test, type Page } from "@playwright/test";

const total = async (page: Page) => Number((await page.getByTestId("credits-total").innerText()).replace(",", ""));
const trades = (page: Page) => page.getByRole("list", { name: "All trades" }).getByRole("listitem");
const pick = (page: Page, symbol: string) => page.getByTestId(`game-${symbol}`).getByRole("button", { name: symbol }).first().click();

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Game", exact: true }).click();
});
test.afterAll(async ({ request }) => {
  await request.put("/api/practice/auto", { data: { on: false } });
  for (const symbol of ["DEMO", "BREAKOUT", "CHOP"]) await request.post("/api/practice/trades", { data: { symbol, side: "SELL", share: 1 } });
});

test("buys and sells with credits on the card and lists the trades", async ({ page }) => {
  await pick(page, "DEMO");
  const box = page.getByTestId("trade-box");
  await expect(box).toContainText("No credits in DEMO");
  await box.getByLabel("Amount in EUR").fill("99999");
  await box.getByRole("button", { name: "Buy" }).click();
  await expect(page.getByTestId("credits").getByRole("alert")).toContainText("Not enough pretend money");
  await box.getByLabel("Amount in EUR").fill("2000");
  await box.getByRole("button", { name: "Buy" }).click();
  await expect(box).toContainText("Credits in it: 1,999.40");
  await expect(box).toContainText("Day: keep it");
  await box.getByRole("button", { name: "Sell half" }).click();
  await expect(box).toContainText("Credits in it: 999.70");
  await page.getByRole("button", { name: /^Trades · / }).click();
  await expect(trades(page).nth(0)).toContainText("Sold DEMO");
  await expect(trades(page).nth(1)).toContainText("Bought DEMO");
  await expect(trades(page).nth(1)).toContainText("by you");
  await page.getByTestId("trade-box").getByRole("button", { name: "Sell all" }).click();
  await expect(page.getByRole("region", { name: "Your trades" })).toContainText("Only free credits.");
});

test("auto mode trades by the moves the user follows, and hand trading is off", async ({ page, request }) => {
  await pick(page, "BREAKOUT");
  const auto = page.getByRole("switch", { name: "Auto mode" });
  await expect(auto).toHaveAttribute("aria-checked", "false");
  const part = (await total(page)) / 4; // four assets on the list
  await auto.click();
  await expect(auto).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("trade-box")).toContainText("Auto mode follows Day here.");
  await expect(page.getByTestId("trade-box").getByRole("button")).toHaveCount(0);
  await page.getByRole("button", { name: /^Trades · / }).click();
  const held = page.getByRole("list", { name: "Assets in your account" }).getByRole("listitem");
  await expect(held).toHaveCount(2); // DEMO and BREAKOUT say buy; CHOP waits, the coin is a sell
  await expect(trades(page).nth(0)).toContainText("App, Day: ");
  const { trades: made } = await (await request.get("/api/practice")).json();
  expect(made[0].amount).toBeCloseTo(part, 0);

  const refused = await request.post("/api/practice/trades", { data: { symbol: "DEMO", side: "BUY", amount: 10 } });
  expect(refused.status()).toBe(409);
  await page.reload(); // saved for the account, not in the browser
  await page.getByRole("button", { name: "Simulation" }).click();
  await expect(page.getByRole("region", { name: "Your trades" })).toContainText("auto mode is on");
  await expect(page.getByRole("button", { name: "Sell all of DEMO" })).toBeDisabled();
  await page.getByRole("button", { name: "Game", exact: true }).click();
  await auto.click();
  await expect(auto).toHaveAttribute("aria-checked", "false");
  await expect(page.getByTestId("trade-box").getByRole("button", { name: "Buy" })).toBeEnabled();
});

test("credits and trades fit on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.getByRole("button", { name: /^Trades · / }).click();
  await expect(trades(page).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});
