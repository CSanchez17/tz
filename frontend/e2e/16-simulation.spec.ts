import { expect, test } from "@playwright/test";

test.describe("simulation with 1,000 per asset", () => {
  test("shows accounts, trades and the comparison with holding", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Simulation" }).click();
    const card = page.getByRole("region", { name: "The app trades" });
    await expect(card).toContainText("Pretend money, no real orders");
    await expect(card.getByTestId("sim-DEMO")).toContainText("invested");
    await expect(card.getByTestId("sim-DEMOCOIN/USD-daily")).toContainText("in cash");
    // CHOP: the daily rules wait, the monthly lights are all on
    await expect(card.getByTestId("sim-CHOP-daily")).toContainText("in cash");
    await expect(card.getByTestId("sim-CHOP-monthly")).toContainText("invested");
    await expect(card.getByTestId("sim-CHOP-monthly")).toContainText("holding -0.03%");
    for (const h of ["daily", "monthly", "long"]) {
      await expect(card.getByTestId(`sim-total-${h}-USD`)).toContainText("4,000.00 USD");
    }
    await expect(card.getByRole("table", { name: "Simulated trades" })).toContainText("Bought 1,000.00 USD at");
  });

  test("buy and sell by hand with pretend money", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Simulation" }).click();
    const card = page.getByRole("region", { name: "Your trades" });
    await expect(card.getByTestId("practice-cash")).toHaveText("12,000.00");
    const form = card.getByRole("form", { name: "Buy with pretend money" });
    await form.getByLabel("Asset").selectOption("DEMO");
    await form.getByLabel("Amount in EUR").fill("20000");
    await form.getByRole("button", { name: "Buy" }).click();
    await expect(card).toContainText("Not enough pretend money");
    await form.getByLabel("Amount in EUR").fill("2000");
    await form.getByRole("button", { name: "Buy" }).click();
    await expect(card.getByTestId("practice-cash")).toHaveText("10,000.00");
    await expect(card).not.toContainText("Not enough pretend money");
    await card.getByRole("button", { name: "Sell half of DEMO" }).click();
    await expect(card.getByTestId("practice-cash")).toHaveText("10,999.40");
    await card.getByRole("button", { name: "Sell all of DEMO" }).click();
    await expect(card.getByTestId("practice-DEMO")).toHaveCount(0);
    await expect(card.getByTestId("practice-total")).toHaveText("11,998.80");
    await expect(card.getByRole("table", { name: "Your pretend trades" }).locator("tbody tr")).toHaveCount(3);
  });

  test("the page does not get wider on a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Simulation" }).click();
    await expect(page.getByTestId("sim-DEMO")).toBeAttached();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  });

  test("needs a sign-in in the multi-user edition", async ({ request }) => {
    expect((await request.get("http://127.0.0.1:8504/api/simulation")).status()).toBe(401);
  });
});
