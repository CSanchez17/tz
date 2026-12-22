import { expect, test } from "@playwright/test";

test.describe("ideas from well-known investors", () => {
  test("company check shows for a US company only", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const card = page.getByRole("region", { name: "Company check" });
    await expect(card.getByTestId("company-score")).toHaveText("7 of 9 passed");
    await expect(card).toContainText("Background, not a signal");
    await card.getByText("The 9 checks").click();
    await expect(card.getByRole("listitem")).toHaveCount(9);
    await page.getByTestId("watch-DEMOCOIN/USD").click();
    await expect(page.getByRole("region", { name: "News" })).toContainText("DEMOCOIN/USD");
    await expect(card).toHaveCount(0);
  });

  test("model portfolios show what they own next to the S&P 500", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    const card = page.getByRole("region", { name: "Model portfolios" });
    await expect(card).toContainText("This is not advice");
    await expect(card.locator("tbody tr")).toHaveCount(5);
    await expect(card.getByTestId("model-sp500")).toContainText("100% US large companies (SPY)");
    await expect(card.getByTestId("model-all_weather")).toContainText("Long US government bonds");
    await expect(card.getByTestId("model-hybrid")).toContainText("+9.4% a year");
  });

  test("the page does not get wider on a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Performance" }).click();
    await expect(page.getByTestId("model-hybrid")).toBeAttached();
    await expect(page.getByRole("columnheader", { name: "Time in market" }).first()).toBeAttached();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  });

  test("model portfolios need a sign-in in the multi-user edition", async ({ request }) => {
    expect((await request.get("http://127.0.0.1:8504/api/model-portfolios")).status()).toBe(401);
  });
});
