import { expect, test } from "@playwright/test";

test.describe("portfolio", () => {
  test("positions get profit/loss and what to do, and show on the dashboard", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Portfolio" }).click();
    const main = page.getByRole("main", { name: "Portfolio" });
    await expect(main).toContainText("No positions yet");

    const form = main.getByRole("form", { name: "Add position" });
    await form.getByLabel("Symbol").selectOption("DEMO");
    await form.getByLabel("Quantity").fill("10");
    await form.getByLabel("Buy price").fill("100");
    await form.getByLabel("Bought on").fill("2026-11-02");
    await form.getByRole("button", { name: "Add position" }).click();

    const row = main.getByTestId("position-DEMO");
    await expect(row).toContainText("BUY / HOLD");
    await expect(row).toContainText("Keep it. Sell only at STAY OUT.");
    await expect(row.locator("td.up")).toContainText(/\+1\d\d\.\d+ \(\+1\d\.\d+%\)/); // bought at 100, now ~115
    await expect(main.getByRole("table", { name: "Positions" })).toContainText("Total USD");

    const index = main.getByRole("region", { name: "You against the S&P 500" });
    await expect(index).toContainText(/You are [\d,.]+ EUR (ahead of|behind) an S&P 500 fund bought with the same money/);
    await expect(index).toContainText("Your positions now");
    await expect(index).not.toContainText("Left out");

    await row.getByRole("button", { name: "DEMO", exact: true }).click(); // opens the chart
    await expect(page.getByTestId("holding")).toContainText(/You own 10 at 100\.00 \(\+1\d\.\d%\): Keep it/);

    await page.getByRole("button", { name: "Portfolio" }).click();
    page.once("dialog", (d) => d.dismiss());
    await main.getByRole("button", { name: "Remove DEMO position" }).click();
    await expect(row).toBeVisible();
    page.once("dialog", (d) => d.accept());
    await main.getByRole("button", { name: "Remove DEMO position" }).click();
    await expect(main).toContainText("No positions yet");
  });

  test("api validates positions", async ({ request }) => {
    expect((await request.post("/api/positions", { data: { symbol: "NOPE", quantity: 1, entry_price: 1 } })).status()).toBe(404);
    expect((await request.post("/api/positions", { data: { symbol: "DEMO", quantity: 0, entry_price: 1 } })).status()).toBe(422);
    expect((await request.delete("/api/positions/999999")).status()).toBe(404);
    const res = await request.post("/api/positions", { data: { symbol: "democoin/usd", quantity: 0.5, entry_price: 50000 } });
    expect(res.status()).toBe(201);
    const id = (await res.json()).id;
    const pf = await (await request.get("/api/positions")).json();
    const p = pf.positions.find((x: { id: number }) => x.id === id);
    expect(p).toMatchObject({ symbol: "DEMOCOIN/USD", action: "STAY OUT", currency: "USD" });
    expect(p.pnl).toBeLessThan(0);
    expect(p.advice).toContain("Consider selling");
    expect((await request.delete(`/api/positions/${id}`)).status()).toBe(204);
  });
});
