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
    expect(bySymbol["DEMOCOIN/USD"].reasons.join()).toContain("never sold short");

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

  test("candles carry warmed-up EMAs for the chart overlay", async ({ request }) => {
    const candles = await (await request.get("/api/candles?symbol=DEMO&timeframe=1d")).json();
    expect(candles.length).toBeGreaterThan(0);
    expect(candles.every((c: { ema20: number | null; ema200: number | null }) => c.ema20 !== null && c.ema200 !== null)).toBe(true);
  });

  test("playbook checks list each gate with its value", async ({ request }) => {
    const res = await (await request.get("/api/checks?symbol=DEMOCOIN/USD")).json();
    const rules = res.checks.map((c: { rule: string }) => c.rule);
    expect(rules).toContain("Daily trend");
    expect(res.checks.find((c: { rule: string }) => c.rule === "Long-only (crypto spot)").ok).toBe(false);
    expect((await request.get("/api/checks?symbol=NOPE")).status()).toBe(404);
  });

  test("index.html is revalidated so redeploys show up without a hard refresh", async ({ request }) => {
    const res = await request.get("/");
    expect(res.headers()["cache-control"]).toBe("no-cache");
  });

  test("analysis lists every watchlist symbol with name, exchange and strategies", async ({ request }) => {
    const rows = await (await request.get("/api/analysis")).json();
    expect(rows.map((r: { symbol: string }) => r.symbol)).toEqual(["DEMO", "CHOP", "BREAKOUT", "DEMOCOIN/USD"]);
    for (const r of rows) {
      expect(r.error).toBeNull();
      expect(r.strategies).toHaveLength(4);
      expect(r.currency).toBeTruthy();
    }
    const items = await (await request.get("/api/watchlist")).json();
    expect(items[0]).toMatchObject({ symbol: "DEMO", name: "DEMO", exchange: "US", currency: "USD" });
  });

  test("strategies report state and guidance on closed daily bars", async ({ request }) => {
    const res = await (await request.get("/api/strategies?symbol=BREAKOUT")).json();
    expect(res.strategies.map((s: { id: string }) => s.id)).toEqual([
      "trend_sma200",
      "tsmom_12m",
      "donchian_55_20",
      "rsi2_meanrev",
    ]);
    const donchian = res.strategies.find((s: { id: string }) => s.id === "donchian_55_20");
    expect(donchian.action).toBe("BUY");
    expect(donchian.exit_level).toBeLessThan(res.close);
    expect(new Date(res.bar_ts).getTime() + 86_400_000).toBeLessThanOrEqual(Date.parse("2026-12-15T15:30:00Z"));
  });

  test("strategy alerts are stored once per bar", async ({ request }) => {
    await request.post("/api/scan", { data: {} });
    const first = await (await request.get("/api/alerts")).json();
    const keys = first.map((a: { strategy: string; symbol: string }) => `${a.symbol}:${a.strategy}`);
    expect(keys).toContain("BREAKOUT:donchian_55_20");
    expect(new Set(keys).size).toBe(keys.length);
    await request.post("/api/scan", { data: {} });
    expect(await (await request.get("/api/alerts")).json()).toHaveLength(first.length);
  });

  test("strategy backtest covers every strategy with costs", async ({ request }) => {
    const res = await (await request.get("/api/strategies/backtest?symbol=DEMO")).json();
    expect(res.results).toHaveLength(4);
    expect(res.cost_bps_per_side).toBeGreaterThan(0);
    for (const r of res.results) {
      expect(r.max_drawdown_pct).toBeLessThanOrEqual(0);
      expect(r.exposure_pct).toBeGreaterThanOrEqual(0);
      expect(r).toHaveProperty("sharpe");
      expect(r).toHaveProperty("buy_hold_sharpe");
      expect(r.out_of_sample.period[1]).toBe(r.period[1]);
    }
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
