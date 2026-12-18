import { expect, test } from "@playwright/test";

test.describe("market regime, buy plan and rebalancing", () => {
  test("analysis tab shows the market regime with its checks", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Analysis" }).click();
    const card = page.getByRole("region", { name: "Market regime" });
    await expect(card.getByTestId("regime")).toHaveText(/Tailwind|Mixed|Headwind/);
    for (const name of ["Trend", "Momentum", "Breadth", "Volatility"]) await expect(card).toContainText(name);
    await expect(card).toContainText("VIX (fear gauge)");
    await expect(card).toContainText("EUR/USD");
  });

  test("dashboard shows a staged buy plan for the selected symbol", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-DEMO").click();
    const plan = page.getByRole("region", { name: "Buy plan" });
    await expect(plan).toContainText("Buy plan · DEMO");
    // DEMO trends up, but the demo market regime is a headwind: the first third waits
    await expect(plan.getByTestId("buy-plan-summary")).toContainText("The broad market is a headwind");
    await expect(plan.getByTestId("tranche-1")).toContainText("When the market regime improves");
    await expect(plan.getByTestId("tranche-1")).toContainText("Wait");
    await expect(plan.getByTestId("tranche-2")).toContainText("Limit order");
    await expect(plan.getByTestId("tranche-3")).toContainText("Limit order");
    await expect(plan.getByTestId("structural-stop")).toContainText(/weekly close below [\d.,]+/);
    await expect(plan.getByTestId("position-size")).toContainText(/at most [\d.]+% of it/);
    // DEMO is quoted in USD and the base currency is EUR
    await expect(plan.getByTestId("currency-risk")).toContainText("You pay in EUR");
  });

  test("a target weight outside the band asks to rebalance", async ({ page, request }) => {
    const a = await (await request.post("/api/positions", { data: { symbol: "DEMO", quantity: 10, entry_price: 100 } })).json();
    const b = await (
      await request.post("/api/positions", { data: { symbol: "BREAKOUT", quantity: 1, entry_price: 50 } })
    ).json();
    try {
      await page.goto("/");
      await page.getByRole("button", { name: "Portfolio" }).click();
      const table = page.getByRole("table", { name: "Allocation" });
      await expect(table.getByTestId("alloc-DEMO")).toContainText("No target set.");
      await table.getByLabel("Target % for DEMO").fill("50");
      await table.getByLabel("Target % for DEMO").press("Enter");
      await expect(table.getByTestId("alloc-DEMO")).toContainText(/Over target by [\d.]+ pp: sell about [\d,]+ EUR/);
      // close the page first: the e2e server shares one in-memory SQLite connection between requests
      await page.goto("about:blank");
      await request.post("/api/scan", { data: {} });
      const alerts = await (await request.get("/api/smart-alerts")).json();
      expect(alerts.some((x: { kind: string; symbol: string }) => x.kind === "REBALANCE" && x.symbol === "DEMO")).toBe(true);
    } finally {
      await request.put("/api/targets", { data: { symbol: "DEMO", weight_pct: null } });
      await request.delete(`/api/positions/${a.id}`);
      await request.delete(`/api/positions/${b.id}`);
    }
  });
});
