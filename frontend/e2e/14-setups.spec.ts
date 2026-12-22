import { expect, test } from "@playwright/test";

test.describe("setups on trial", () => {
  test("setups tab shows results, finds, bases and pretend trades", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Setups" }).click();
    const tab = page.getByRole("main", { name: "Setups" });
    await expect(tab).toContainText("Not advice. As fixed rules, these setups lost money");
    await expect(tab.getByTestId("scan-info")).toContainText("Last scan: close of Dec 14");

    const results = tab.getByRole("table", { name: "Setup results" });
    await expect(results.getByRole("row").filter({ hasText: "Breakout" })).toContainText("0 of 200");
    await expect(results.getByRole("row").filter({ hasText: "Episodic pivot" })).toContainText("1 of 200");
    await expect(results.getByRole("row").filter({ hasText: "Random stocks, same days" })).toHaveCount(2);

    await expect(tab.getByTestId("found-GAPPER")).toContainText("opened 16% higher");
    await expect(tab.getByTestId("found-GAPPER")).toContainText("6.0x usual");
    await expect(tab.getByTestId("base-BASEUP")).toContainText("41.00");
    await expect(tab.getByTestId("trade-BRKOUT")).toContainText("40% sold, stop");
    await expect(tab.getByTestId("trade-GAPPER")).toContainText(/ended .*-\d\.\d\d R/s);
  });

  test("tables scroll inside their card on a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Setups" }).click();
    await expect(page.getByTestId("base-BASEUP")).toBeAttached();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  });

  test("a found stock can be put on the watchlist and opened as a chart", async ({ page, request }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Setups" }).click();
    try {
      await page.getByTestId("base-BASEUP").getByRole("button", { name: "Watch + chart" }).click();
      await expect(page.getByRole("region", { name: "Technical analysis" })).toContainText("Technical analysis · BASEUP");
      await expect(page.getByTestId("watch-BASEUP")).toContainText("Demo base");
    } finally {
      await page.goto("about:blank");
      await request.delete("/api/watchlist/BASEUP");
    }
  });

  test("the trial sends no alert and stays out of the public record", async ({ request }) => {
    for (const path of ["/api/alerts", "/api/track-record", "/api/paper"]) {
      expect(await (await request.get(path)).text()).not.toContain("BRKOUT");
    }
  });

  test("market light and vertical-rise warning are shown as information", async ({ page }) => {
    await page.route("**/api/strategies?**", async (route) => {
      const json = await (await route.fetch()).json();
      await route.fulfill({ json: { ...json, vertical_rise: "Up 63% in five days: don't chase it." } });
    });
    await page.goto("/");
    await expect(page.getByTestId("vertical-rise")).toContainText("Vertical rise. Up 63% in five days");
    await page.getByRole("button", { name: "Analysis" }).click();
    await expect(page.getByTestId("market-light")).toContainText(/10\/20-day light (green|red)/);
    await expect(page.getByTestId("market-light")).toContainText("not part of the regime or the advice");
  });

  test("the scan is off in the multi-user edition", async ({ request }) => {
    const config = await (await request.get("/api/config")).json();
    expect(config.setups).toBe(true);
    expect((await request.get("http://127.0.0.1:8504/api/setups")).status()).toBe(401);
  });
});
