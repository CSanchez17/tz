import { expect, test } from "@playwright/test";

// The demo has every daily price, so the answers of the app are marked here.
test("days estimated from hourly prices are named on the chart and next to the advice", async ({ page, request }) => {
  const strategies = await (await request.get("/api/strategies?symbol=DEMO")).json();
  await page.route("**/api/strategies?symbol=DEMO", (r) =>
    r.fulfill({ json: { ...strategies, estimated_days: ["2026-12-11", "2026-12-14"] } }),
  );
  await page.route("**/api/candles?symbol=DEMO&timeframe=1d*", async (r) => {
    const rows = await (await r.fetch()).json();
    rows[rows.length - 1].estimated = true;
    await r.fulfill({ json: rows });
  });
  await page.goto("/");
  await page.getByTestId("watch-DEMO").click();
  await expect(page.getByTestId("chart-estimated")).toContainText(/Estimated: [A-Z][a-z]{2} \d+$/);
  await expect(page.getByTestId("estimated-days")).toContainText("Estimated from hourly prices: Dec 11, Dec 14.");
  await page.getByTestId("watch-CHOP").click();
  await expect(page.getByTestId("estimated-days")).toHaveCount(0);
  await expect(page.getByTestId("chart-estimated")).toHaveCount(0);
});
