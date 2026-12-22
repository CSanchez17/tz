import { expect, test, type APIRequestContext, type Browser } from "@playwright/test";

// AUTH_MODE=on server: every account has its own watchlist, positions, targets and drawings.
const BASE = "http://127.0.0.1:8504";
test.use({ baseURL: BASE, storageState: { cookies: [], origins: [{ origin: BASE, localStorage: [{ name: "traderz.tourDone", value: "1" }] }] } });

const PASSWORD = "correct horse battery";

/** A confirmed, signed-in account in its own browser context. */
async function account(browser: Browser, name: string) {
  const context = await browser.newContext({ baseURL: BASE });
  const api: APIRequestContext = context.request;
  const email = `${name}-${Date.now()}@example.com`;
  expect((await api.post("/api/auth/register", { data: { email, password: PASSWORD, accept_terms: true } })).status()).toBe(202);
  const mails: { to: string; body: string }[] = await (await api.get("/api/auth/dev-outbox")).json();
  const token = mails.filter((m) => m.to === email).at(-1)!.body.match(/verify=(\S+)/)![1];
  expect((await api.post("/api/auth/verify", { data: { token } })).ok()).toBeTruthy();
  expect((await api.post("/api/auth/login", { data: { email, password: PASSWORD } })).status()).toBe(204);
  return { context, api, email };
}

const symbols = async (api: APIRequestContext) =>
  ((await (await api.get("/api/watchlist")).json()) as { symbol: string }[]).map((w) => w.symbol);

test("two accounts never see each other's watchlist, holdings or drawings", async ({ browser }) => {
  const a = await account(browser, "ana");
  const b = await account(browser, "ben");
  const defaults = ["DEMO", "CHOP", "BREAKOUT", "DEMOCOIN/USD"];
  expect(await symbols(a.api)).toEqual(defaults); // a new account starts with the default list
  expect(await symbols(b.api)).toEqual(defaults);

  // Ana: own symbol, position, target and drawing.
  expect((await a.api.post("/api/watchlist", { data: { symbol: "ANACO", asset_class: "ETF" } })).status()).toBe(201);
  const pos = await (await a.api.post("/api/positions", { data: { symbol: "DEMO", quantity: 3, entry_price: 100 } })).json();
  expect((await a.api.put("/api/targets", { data: { symbol: "DEMO", weight_pct: 40 } })).ok()).toBeTruthy();
  const line = await (
    await a.api.post("/api/drawings", {
      data: { symbol: "DEMO", timeframe: "1d", kind: "hline", points: [{ time: 1765800000, price: 101 }] },
    })
  ).json();
  await a.api.post("/api/scan", { data: { symbols: ["ANACO"] } });

  expect(await symbols(a.api)).toEqual([...defaults, "ANACO"]);
  expect((await (await a.api.get("/api/positions")).json()).positions).toHaveLength(1);
  expect(await (await a.api.get("/api/drawings?symbol=DEMO&timeframe=1d")).json()).toHaveLength(1);

  // Ben sees none of it and cannot touch it.
  expect(await symbols(b.api)).toEqual(defaults);
  expect((await (await b.api.get("/api/positions")).json()).positions).toHaveLength(0);
  expect(await (await b.api.get("/api/drawings?symbol=DEMO&timeframe=1d")).json()).toHaveLength(0);
  expect((await b.api.get("/api/candles?symbol=ANACO&timeframe=1d")).status()).toBe(404);
  expect(await (await b.api.get("/api/signals?symbol=ANACO")).json()).toHaveLength(0);
  expect((await b.api.delete(`/api/positions/${pos.id}`)).status()).toBe(404);
  expect((await b.api.put(`/api/drawings/${line.id}`, { data: { color: "#ef4444" } })).status()).toBe(404);
  expect((await b.api.delete(`/api/drawings/${line.id}`)).status()).toBe(404);
  // Same symbol, separate lists: Ben removing DEMO leaves Ana's list alone.
  expect((await b.api.delete("/api/watchlist/DEMO")).ok()).toBeTruthy();
  expect(await symbols(a.api)).toContain("DEMO");
  expect((await (await a.api.get("/api/positions")).json()).positions).toHaveLength(1);

  // And in the dashboard.
  const page = await a.context.newPage();
  await page.goto("/");
  await expect(page.getByLabel("Watchlist", { exact: true }).getByText("ANACO", { exact: true })).toBeVisible();
  const pageB = await b.context.newPage();
  await pageB.goto("/");
  await expect(pageB.getByLabel("Watchlist", { exact: true }).getByRole("listitem")).toHaveCount(3);
  await expect(pageB.getByLabel("Watchlist", { exact: true }).getByText("ANACO", { exact: true })).toHaveCount(0);

  await a.context.close();
  await b.context.close();
});
