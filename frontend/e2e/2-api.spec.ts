import { expect, test } from "@playwright/test";

test.describe("api", () => {
  test("health reports demo mode", async ({ request }) => {
    const res = await request.get("/api/health");
    expect(res.ok()).toBeTruthy();
    expect(await res.json()).toEqual({ status: "ok", data_mode: "demo" });
  });

  test("scan produces a valid LONG and is idempotent per bar", async ({ request }) => {
    const first = await (await request.post("/api/scan", { data: {} })).json();
    const bySymbol = Object.fromEntries(first.map((r: { symbol: string }) => [r.symbol, r]));

    const demo = bySymbol["DEMO"];
    expect(demo.status).toBe("LONG");
    const s = demo.signal;
    expect(s.stop_loss).toBeLessThan(s.entry_zone[0]);
    expect(s.entry_zone[0]).toBeLessThanOrEqual(s.entry_zone[1]);
    expect(s.take_profit_1).toBeGreaterThan(s.entry_zone[1]);
    expect(s.take_profit_2).toBeGreaterThanOrEqual(s.take_profit_1);
    expect(demo.risk.reward_risk).toBeGreaterThanOrEqual(2.5);
    expect(demo.risk.dollar_risk).toBeLessThanOrEqual(100); // 1% of 10k default equity
    expect(demo.outcome).toBe("OPEN");

    expect(bySymbol["DEMOCOIN/USD"].status).toBe("NO_TRADE");
    expect(bySymbol["DEMOCOIN/USD"].reasons.join()).toContain("LONG-only");

    const second = await (await request.post("/api/scan", { data: {} })).json();
    expect(second.map((r: { id: number }) => r.id)).toEqual(first.map((r: { id: number }) => r.id));
  });

  test("rejects unknown symbols", async ({ request }) => {
    const res = await request.post("/api/scan", { data: { symbols: ["NOPE"] } });
    expect(res.status()).toBe(404);
  });

  test("tradingview webhook requires the shared secret", async ({ request }) => {
    const bad = await request.post("/api/webhook/tradingview", { data: { symbol: "DEMO", secret: "wrong" } });
    expect(bad.status()).toBe(401);
    const ok = await request.post("/api/webhook/tradingview", { data: { symbol: "DEMO", secret: "e2e-secret" } });
    expect(ok.ok()).toBeTruthy();
    expect((await ok.json())[0].symbol).toBe("DEMO");
  });

  test("candles contain only closed bars", async ({ request }) => {
    const res = await request.get("/api/candles", { params: { symbol: "DEMOCOIN/USD", timeframe: "1h" } });
    const candles = await res.json();
    expect(candles.length).toBeGreaterThan(200);
    const last = candles[candles.length - 1];
    expect(last.time + 3600).toBeLessThanOrEqual(Date.now() / 1000);
  });

  test("paper order fails cleanly without broker keys", async ({ request }) => {
    const [long] = await (await request.get("/api/signals", { params: { status: "LONG" } })).json();
    const res = await request.post(`/api/signals/${long.id}/paper-order`);
    expect(res.status()).toBe(400);
    expect((await res.json()).detail).toContain("Alpaca keys");
  });

  test("performance aggregates statuses", async ({ request }) => {
    const perf = await (await request.get("/api/performance")).json();
    expect(perf.status_counts.LONG).toBe(1);
    expect(perf.signals.trades).toBe(0);
    expect(perf.cloud_spend_month_usd).toBe(0);
  });
});
