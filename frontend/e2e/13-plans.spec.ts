import { expect, test } from "@playwright/test";
import { account, adminAccount, AUTH_BASE, AUTH_STORAGE, setPlan, symbols } from "./accounts";

// AUTH_MODE=on server: plan limits are enforced on the server; admins manage plans and accounts.
test.use({ baseURL: AUTH_BASE, storageState: AUTH_STORAGE });

test("free plan: 3 symbols, no crypto; upgrade lifts it, downgrade pauses the extra symbol", async ({ browser }) => {
  const u = await account(browser, "fay");
  const boss = await adminAccount(browser);
  expect(await symbols(u.api)).toEqual(["DEMO", "CHOP", "BREAKOUT"]);

  const full = await u.api.post("/api/watchlist", { data: { symbol: "FAYCO", asset_class: "ETF" } });
  expect(full.status()).toBe(403);
  expect((await full.json()).detail).toContain("Free plan allows 3 symbols");
  await u.api.delete("/api/watchlist/CHOP");
  const coin = await u.api.post("/api/watchlist", { data: { symbol: "SOL/USD" } });
  expect(coin.status()).toBe(403);
  expect((await coin.json()).detail).toContain("Crypto needs the Premium plan");
  await u.api.post("/api/watchlist", { data: { symbol: "CHOP", asset_class: "ETF" } });

  await setPlan(boss.api, u.email, "pro");
  expect((await u.api.post("/api/watchlist", { data: { symbol: "FAYCO", asset_class: "ETF" } })).status()).toBe(201);
  const me = await (await u.api.get("/api/auth/me")).json();
  expect(me.limits).toMatchObject({ plan: "pro", label: "Pro", symbols: 30, crypto: false });

  await setPlan(boss.api, u.email, "free");
  const list: { symbol: string; paused: boolean }[] = await (await u.api.get("/api/watchlist")).json();
  expect(list.map((w) => [w.symbol, w.paused])).toEqual([
    ["DEMO", false],
    ["BREAKOUT", false],
    ["CHOP", false], // re-added, so it moved to the end
    ["FAYCO", true],
  ]);

  const page = await u.context.newPage();
  await page.goto("/");
  await expect(page.getByTestId("account")).toContainText("Free");
  await expect(page.getByTestId("watch-FAYCO")).toContainText("paused");
  await page.getByTestId("watchlist-edit").click();
  await expect(page.getByTestId("plan-hint")).toContainText("Free plan: up to 3 symbols, no crypto. The list is full");
  const form = page.getByRole("form", { name: "Add symbol" });
  await form.getByLabel("Ticker").fill("OTHER");
  await form.getByLabel("Asset class").selectOption("ETF");
  await form.getByRole("button", { name: "Add" }).click();
  await expect(form.getByRole("alert")).toContainText("Upgrade to Pro for 30");

  await u.context.close();
  await boss.context.close();
});

test("admins list accounts, change plans and disable accounts; others get 403", async ({ browser }) => {
  const u = await account(browser, "gus");
  expect((await u.api.get("/api/admin/users")).status()).toBe(403);

  const boss = await adminAccount(browser);
  const page = await boss.context.newPage();
  await page.goto("/");
  await page.getByRole("button", { name: "Users" }).click();
  const row = page.getByTestId(`user-${u.email}`);
  await expect(row).toContainText("yes"); // confirmed
  await expect(page.getByTestId("user-owner@localhost")).toHaveCount(0); // the built-in account is not listed

  await row.getByLabel(`Plan of ${u.email}`).selectOption("premium");
  await expect.poll(async () => (await (await u.api.get("/api/auth/me")).json()).plan).toBe("premium");

  await row.getByRole("button", { name: "Disable" }).click();
  await expect(row.getByRole("button", { name: "Enable" })).toBeVisible();
  expect((await u.api.get("/api/watchlist")).status()).toBe(401); // signed out at once
  expect((await u.api.post("/api/auth/login", { data: { email: u.email, password: "correct horse battery" } })).status()).toBe(401);

  await expect(page.getByTestId("user-admin@example.com")).toContainText("you"); // cannot disable yourself
  const me = (await (await boss.api.get("/api/admin/users")).json()).find((x: { email: string }) => x.email === "admin@example.com");
  expect((await boss.api.patch(`/api/admin/users/${me.id}`, { data: { disabled: true } })).status()).toBe(400);

  await row.getByRole("button", { name: "Enable" }).click();
  await expect(row.getByRole("button", { name: "Disable" })).toBeVisible();
  expect((await u.api.post("/api/auth/login", { data: { email: u.email, password: "correct horse battery" } })).status()).toBe(204);

  await u.context.close();
  await boss.context.close();
});
