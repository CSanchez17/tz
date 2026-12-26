import { expect, test, type APIRequestContext } from "@playwright/test";
import { AUTH_BASE } from "./accounts";

async function rpc(request: APIRequestContext, method: string, params: object = {}, headers: Record<string, string> = {}) {
  return request.post("/mcp", {
    data: { jsonrpc: "2.0", id: 1, method, params },
    headers: { Accept: "application/json, text/event-stream", ...headers },
  });
}

async function call(request: APIRequestContext, name: string, args: object = {}) {
  const res = await rpc(request, "tools/call", { name, arguments: args });
  expect(res.ok()).toBeTruthy();
  return (await res.json()).result;
}

test.describe("search engines", () => {
  test("a private install asks every crawler to stay away", async ({ page, request }) => {
    expect(await (await request.get("/robots.txt")).text()).toBe("User-agent: *\nDisallow: /\n");
    expect((await request.get("/sitemap.xml")).status()).toBe(404);
    await page.goto("/");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
    await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /Not investment advice/);
    await expect(page.locator('link[rel="canonical"]')).toHaveCount(0);
  });
});

test.describe("MCP server", () => {
  test("offers read-only tools", async ({ request }) => {
    const { tools } = (await (await rpc(request, "tools/list")).json()).result;
    expect(tools.map((t: { name: string }) => t.name)).toEqual([
      "watchlist_overview", "asset_summary", "asset_news", "hourly_setups", "market_state", "coming_events", "portfolio", "track_record",
    ]);
    for (const t of tools) expect(t.annotations.readOnlyHint).toBe(true);
  });

  test("every tool answers with what the dashboard shows", async ({ request }) => {
    const analysis = await (await request.get("/api/analysis")).json();
    const overview = (await call(request, "watchlist_overview")).structuredContent.result;
    expect(overview.map((r: { symbol: string }) => r.symbol)).toEqual(analysis.map((r: { symbol: string }) => r.symbol));
    expect(overview[0].action).toBe(analysis[0].verdict.action);

    const summary = (await call(request, "asset_summary", { symbol: "DEMO" })).structuredContent;
    expect(summary.summary).toEqual(await (await request.get("/api/brief?symbol=DEMO")).json());
    for (const [name, args] of [
      ["asset_news", { symbol: "DEMO" }], ["hourly_setups", {}], ["market_state", {}],
      ["coming_events", { days: 10 }], ["portfolio", {}], ["track_record", {}],
    ] as const) {
      expect((await call(request, name, args)).isError, name).toBeFalsy();
    }
  });

  test("an unknown symbol gives a readable error", async ({ request }) => {
    const res = await call(request, "asset_news", { symbol: "NOPE" });
    expect(res.isError).toBe(true);
    expect(res.content[0].text).toContain("NOPE is not on the watchlist");
  });

  test("other websites and foreign host names are refused", async ({ request }) => {
    expect((await rpc(request, "tools/list", {}, { Origin: "https://evil.example" })).status()).toBe(403);
    expect((await rpc(request, "tools/list", {}, { Host: "evil.example" })).status()).toBe(421);
  });

  test("is off when users sign in", async ({ request }) => {
    const res = await request.post(`${AUTH_BASE}/mcp`, { data: {} });
    expect([404, 405]).toContain(res.status());
  });
});
