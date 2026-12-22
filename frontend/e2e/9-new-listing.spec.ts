import { expect, test } from "@playwright/test";

// NEWIPO is a demo listing with 21 sessions; it is added for this test and removed again.
test.describe("new listing (recent IPO)", () => {
  test("gets a short-history reading, a two-half plan and the dates the rules become ready", async ({ page, request }) => {
    expect((await request.post("/api/watchlist", { data: { symbol: "NEWIPO", asset_class: "STOCK", name: "New IPO" } })).ok()).toBeTruthy();
    try {
      const st = await (await request.get("/api/strategies?symbol=NEWIPO")).json();
      expect(st.history_bars).toBe(21);
      expect(st.verdict.headline).toMatch(/^New listing: /);
      expect(st.young.rules_ready.map((r: { bars: number }) => r.bars)).toEqual([56, 200, 200, 253]);
      const read = await (await request.get("/api/chart-read?symbol=NEWIPO")).json();
      expect(read.reading.short_history).toBe(true);
      expect(read.reading.supports.length).toBeGreaterThan(0);
      const plan = await (await request.get("/api/buy-plan?symbol=NEWIPO")).json();
      expect(plan.plan.young).toBe(true);
      expect(plan.plan.tranches).toHaveLength(2);
      // no EMA 200 on 21 bars
      const candles = await (await request.get("/api/candles?symbol=NEWIPO&timeframe=1d")).json();
      expect(candles.every((c: { ema200: number | null }) => c.ema200 === null)).toBeTruthy();

      await page.goto("/");
      await page.getByTestId("watch-NEWIPO").click();
      // The average that cannot exist yet says why instead of looking like a drawn line.
      const levels = page.getByRole("list", { name: "Chart levels" });
      await expect(levels).toContainText("EMA 200: needs 200 candles, only 21 so far");
      await expect(levels).not.toContainText("EMA 20:");
      const ta = page.getByRole("region", { name: "Technical analysis" });
      await expect(ta.getByLabel("What to do now")).toContainText("New listing: new high since the listing, but stretched");
      await expect(ta.getByTestId("new-listing")).toContainText("21 sessions");
      await expect(ta.getByTestId("rules-ready")).toContainText("Donchian breakout");
      const bp = page.getByRole("region", { name: "Buy plan" });
      await expect(bp.getByTestId("tranche-1")).toContainText("(1/2)");
      await expect(page.getByRole("region", { name: "Chart reading" }).getByTestId("read-commentary")).toContainText("Short history");
    } finally {
      await page.goto("about:blank");
      expect((await request.delete("/api/watchlist/NEWIPO")).ok()).toBeTruthy();
    }
  });
});
