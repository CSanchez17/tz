import { expect, test } from "@playwright/test";

test.describe("simulation with 1,000 per asset", () => {
  test("shows accounts, trades and the comparison with holding", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    const card = page.getByRole("region", { name: "Simulation" });
    await expect(card).toContainText("Pretend money, no real orders");
    await expect(card.getByTestId("sim-DEMO")).toContainText("Invested since");
    await expect(card.getByTestId("sim-DEMOCOIN/USD")).toContainText("In cash, waits for BUY / HOLD");
    await expect(card.getByTestId("sim-DEMOCOIN/USD")).toContainText("1,000.00 USD");
    await expect(card.getByTestId("sim-total-USD")).toContainText("just holding");
    await expect(card.getByRole("table", { name: "Simulated trades" })).toContainText("Bought 1,000.00 USD at");
  });

  test("the page does not get wider on a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    await expect(page.getByTestId("sim-DEMO")).toBeAttached();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  });

  test("needs a sign-in in the multi-user edition", async ({ request }) => {
    expect((await request.get("http://127.0.0.1:8504/api/simulation")).status()).toBe(401);
  });
});
