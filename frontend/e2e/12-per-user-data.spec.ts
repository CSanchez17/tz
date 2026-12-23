import { expect, test } from "@playwright/test";
import { account, adminAccount, AUTH_BASE, AUTH_STORAGE, setPlan, symbols } from "./accounts";

// AUTH_MODE=on server: every account has its own watchlist, positions, targets and drawings.
test.use({ baseURL: AUTH_BASE, storageState: AUTH_STORAGE });

test("two accounts never see each other's watchlist, holdings or drawings", async ({ browser }) => {
  const a = await account(browser, "ana");
  const b = await account(browser, "ben");
  const defaults = ["DEMO", "CHOP", "BREAKOUT"]; // the defaults a Free plan covers (no crypto)
  expect(await symbols(a.api)).toEqual(defaults); // a new account starts with the default list
  expect(await symbols(b.api)).toEqual(defaults);
  const boss = await adminAccount(browser);
  await setPlan(boss.api, a.email, "pro"); // room for a fourth symbol
  await boss.context.close();

  // Ana: own symbol, position, target and drawing.
  expect((await a.api.post("/api/watchlist", { data: { symbol: "ANACO", asset_class: "ETF" } })).status()).toBe(201);
  const pos = await (await a.api.post("/api/positions", { data: { symbol: "DEMO", quantity: 3, entry_price: 100 } })).json();
  expect((await a.api.put("/api/targets", { data: { symbol: "DEMO", weight_pct: 40 } })).ok()).toBeTruthy();
  expect((await a.api.post("/api/practice/trades", { data: { symbol: "DEMO", side: "BUY", amount: 100 } })).status()).toBe(201);
  const line = await (
    await a.api.post("/api/drawings", {
      data: { symbol: "DEMO", timeframe: "1d", kind: "hline", points: [{ time: 1765800000, price: 101 }] },
    })
  ).json();
  const headline = "Analyst note on DEMO (demo)";
  expect((await a.api.put("/api/news-marks", { data: { symbol: "DEMO", headline, mark: "good" } })).ok()).toBeTruthy();
  await a.api.post("/api/scan", { data: { symbols: ["ANACO"] } });

  expect(await symbols(a.api)).toEqual([...defaults, "ANACO"]);
  expect((await (await a.api.get("/api/positions")).json()).positions).toHaveLength(1);
  expect(await (await a.api.get("/api/drawings?symbol=DEMO&timeframe=1d")).json()).toHaveLength(1);

  const mark = async (api: typeof a.api) =>
    (await (await api.get("/api/news?symbol=DEMO")).json()).find((n: { headline: string }) => n.headline === headline).tone.mark;
  expect(await mark(a.api)).toBe("good");

  // Ben sees none of it and cannot touch it.
  expect((await (await b.api.get("/api/practice")).json()).trades).toHaveLength(0);
  expect(await mark(b.api)).toBe("neutral");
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
  await expect(pageB.getByLabel("Watchlist", { exact: true }).getByRole("listitem")).toHaveCount(2);
  await expect(pageB.getByLabel("Watchlist", { exact: true }).getByText("ANACO", { exact: true })).toHaveCount(0);

  await a.context.close();
  await b.context.close();
});
