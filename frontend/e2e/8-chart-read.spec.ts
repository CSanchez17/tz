import { expect, test } from "@playwright/test";

test.describe("chart reading without looking at the chart", () => {
  test("api returns levels, events and a Spanish commentary", async ({ request }) => {
    const res = await request.get("/api/chart-read?symbol=BREAKOUT");
    expect(res.ok()).toBeTruthy();
    const d = await res.json();
    expect(d.lang).toBe("es");
    expect(d.reading.supports.length).toBeGreaterThan(0);
    // BREAKOUT closes above its range on the last demo day
    expect(d.reading.events.map((e: { kind: string }) => e.kind)).toContain("breakout");
    expect(d.commentary[0]).toMatch(/^BREAKOUT cierra en/);
  });

  test("card shows the commentary and the chart draws levels and marks", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const card = page.getByRole("region", { name: "Chart reading" });
    await expect(card).toContainText("Chart reading · BREAKOUT");
    await expect(card.getByTestId("read-supports")).toContainText(/Support [\d.,]+/);
    await expect(card.getByTestId("read-resistances")).toContainText("none (at highs)");
    const text = card.getByTestId("read-commentary");
    await expect(text).toHaveAttribute("lang", "es");
    await expect(text).toContainText("rompió al alza la resistencia");
    await expect(text).toContainText("Qué vigilar");

    await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
    await page.getByRole("group", { name: "Arrows for rule" }).getByRole("button", { name: "Chart reading" }).click();
    const legend = page.getByRole("list", { name: "Chart levels" });
    await expect(legend.getByTestId("marker-legend")).toContainText(/Support \/ resistance .* \(\d+ on this chart\)/);
    await expect(legend).toContainText(/Support 1: [\d.,]+/);
    await expect(legend).not.toContainText("Buy signal above");
  });
});
