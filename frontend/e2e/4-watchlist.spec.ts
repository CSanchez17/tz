import { expect, test } from "@playwright/test";

// Runs after the other specs (shared database). Every test leaves the demo watchlist as it found it.
const DEMO_SYMBOLS = ["DEMO", "CHOP", "BREAKOUT", "DEMOCOIN/USD"];

test.describe("editable watchlist", () => {
  test("api validates, adds and removes symbols", async ({ request }) => {
    const bad = await request.post("/api/watchlist", { data: { symbol: "BAD SYMBOL!" } });
    expect(bad.status()).toBe(400);
    expect((await bad.json()).detail).toContain("not a valid ticker");

    expect((await request.post("/api/watchlist", { data: { symbol: "DEMO", asset_class: "STOCK" } })).status()).toBe(409);
    const noClass = await request.post("/api/watchlist", { data: { symbol: "TESTCO" } });
    expect(noClass.status()).toBe(400);
    expect((await noClass.json()).detail).toContain("STOCK or ETF");
    const wrongClass = await request.post("/api/watchlist", { data: { symbol: "SOL/USD", asset_class: "STOCK" } });
    expect(wrongClass.status()).toBe(400);

    const added = await request.post("/api/watchlist", { data: { symbol: " testco ", asset_class: "ETF", name: "Test Co" } });
    expect(added.status()).toBe(201);
    expect(await added.json()).toEqual({ symbol: "TESTCO", asset_class: "ETF", name: "Test Co" });
    const crypto = await request.post("/api/watchlist", { data: { symbol: "sol/usd" } });
    expect(await crypto.json()).toMatchObject({ symbol: "SOL/USD", asset_class: "CRYPTO" });

    const list = await (await request.get("/api/watchlist")).json();
    expect(list.map((w: { symbol: string }) => w.symbol)).toEqual([...DEMO_SYMBOLS, "TESTCO", "SOL/USD"]);
    expect(list.find((w: { symbol: string }) => w.symbol === "TESTCO")).toMatchObject({ name: "Test Co", asset_class: "ETF" });
    expect((await request.get("/api/candles?symbol=TESTCO&timeframe=1d")).ok()).toBeTruthy();
    expect((await request.get("/api/strategies?symbol=SOL%2FUSD")).ok()).toBeTruthy();

    expect((await request.delete("/api/watchlist/TESTCO")).ok()).toBeTruthy();
    expect((await request.delete(`/api/watchlist/${encodeURIComponent("SOL/USD")}`)).ok()).toBeTruthy();
    expect((await request.delete("/api/watchlist/TESTCO")).status()).toBe(404);
    expect((await request.get("/api/candles?symbol=TESTCO&timeframe=1d")).status()).toBe(404);
    const after = await (await request.get("/api/watchlist")).json();
    expect(after.map((w: { symbol: string }) => w.symbol)).toEqual(DEMO_SYMBOLS);
  });

  test("removing a symbol keeps its signal history", async ({ request }) => {
    await request.post("/api/scan", { data: { symbols: ["CHOP"] } });
    const before = await (await request.get("/api/signals?symbol=CHOP")).json();
    expect(before.length).toBeGreaterThan(0);

    expect((await request.delete("/api/watchlist/CHOP")).ok()).toBeTruthy();
    expect(await (await request.get("/api/signals?symbol=CHOP")).json()).toHaveLength(before.length);

    // restore: re-added symbols go to the end, so put the others back behind it to keep the demo order
    expect((await request.post("/api/watchlist", { data: { symbol: "CHOP", asset_class: "ETF" } })).status()).toBe(201);
    for (const s of ["BREAKOUT", "DEMOCOIN/USD"]) {
      await request.delete(`/api/watchlist/${encodeURIComponent(s)}`);
      await request.post("/api/watchlist", { data: { symbol: s, asset_class: s.includes("/") ? undefined : "ETF" } });
    }
    const list = await (await request.get("/api/watchlist")).json();
    expect(list.map((w: { symbol: string }) => w.symbol)).toEqual(DEMO_SYMBOLS);
  });

  test("add and remove a symbol from the dashboard", async ({ page }) => {
    await page.goto("/");
    const list = page.getByLabel("Watchlist", { exact: true });
    await expect(list.getByRole("listitem")).toHaveCount(4);

    await page.getByTestId("watchlist-edit").click();
    const form = page.getByRole("form", { name: "Add symbol" });
    await form.getByLabel("Ticker").fill("bad ticker!");
    await form.getByRole("button", { name: "Add" }).click();
    await expect(form.getByRole("alert")).toContainText("not a valid ticker");

    await form.getByLabel("Ticker").fill("newco");
    await form.getByLabel("Asset class").selectOption("ETF");
    await form.getByRole("button", { name: "Add" }).click();
    await expect(page.getByTestId("watch-NEWCO")).toBeVisible();
    await expect(list.getByRole("listitem")).toHaveCount(5);
    // the new symbol opens right away
    await expect(page.locator("[data-tour=chart] h2")).toContainText("NEWCO");
    await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");

    // crypto pairs need no class: the select disappears
    await form.getByLabel("Ticker").fill("SOL/USD");
    await expect(form.getByLabel("Asset class")).toHaveCount(0);
    await form.getByLabel("Ticker").fill("");

    await page.getByRole("button", { name: "Remove NEWCO" }).click();
    await expect(page.getByTestId("watch-NEWCO")).toHaveCount(0);
    await expect(list.getByRole("listitem")).toHaveCount(4);
    // the removed symbol was selected: the first one takes over
    await expect(page.locator("[data-tour=chart] h2")).toContainText("DEMO");

    await page.getByTestId("watchlist-edit").click();
    await expect(form).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(0);
  });
});

test.describe("alert notifications", () => {
  test("toggle asks for permission and a live alert shows a desktop notification", async ({ page }) => {
    await page.addInitScript(() => {
      const w = window as unknown as { __notes: { title: string; body: string }[]; Notification: unknown };
      w.__notes = [];
      class FakeNotification {
        static permission = "default";
        static async requestPermission() {
          FakeNotification.permission = "granted";
          return "granted";
        }
        constructor(title: string, opts: { body: string }) {
          w.__notes.push({ title, body: opts.body });
        }
      }
      w.Notification = FakeNotification;
    });
    let pushAlert: () => void = () => {};
    let pushSmart: () => void = () => {};
    await page.routeWebSocket("**/api/ws", (ws) => {
      pushAlert = () =>
        ws.send(
          JSON.stringify({
            type: "alert",
            data: { id: 9001, strategy: "rsi2_meanrev", symbol: "DEMO", bar_ts: "2026-12-14T00:00:00Z", action: "SELL", price: 123.45, guidance: "Exit at the close." },
          }),
        );
      pushSmart = () =>
        ws.send(
          JSON.stringify({
            type: "smart_alert",
            data: { id: 9002, kind: "STOP", severity: "action", symbol: "DEMO", title: "Stop hit", body: "Closed below the stop at 120.00.", created_at: "2026-12-14T00:00:00Z" },
          }),
        );
    });
    await page.goto("/");
    const toggle = page.getByTestId("notify-toggle");
    await expect(toggle).toHaveText("Alerts: off");

    await toggle.click();
    await expect(toggle).toHaveText("Alerts: on");
    expect(await page.evaluate(() => localStorage.getItem("traderz.notify"))).toBe("1");

    pushAlert();
    await expect.poll(() => page.evaluate(() => (window as unknown as { __notes: unknown[] }).__notes)).toEqual([
      { title: "DEMO: SELL signal", body: "rsi2_meanrev at 123.45. Exit at the close." },
    ]);
    pushSmart();
    await expect.poll(() => page.evaluate(() => (window as unknown as { __notes: unknown[] }).__notes)).toHaveLength(2);
    expect(await page.evaluate(() => (window as unknown as { __notes: unknown[] }).__notes)).toContainEqual({
      title: "DEMO: Stop hit",
      body: "Closed below the stop at 120.00.",
    });

    await toggle.click();
    await expect(toggle).toHaveText("Alerts: off");
    pushAlert();
    pushSmart();
    await page.waitForTimeout(300);
    expect(await page.evaluate(() => (window as unknown as { __notes: unknown[] }).__notes)).toHaveLength(2);
  });
});

test("analysis marks a same-day signal next to an unchanged verdict", async ({ page }) => {
  await page.route("**/api/analysis", async (route) => {
    const rows = await (await route.fetch()).json();
    rows[0].verdict = { ...rows[0].verdict, action: "HOLD", today: ["SELL: RSI(2) pullback (Connors)"] };
    await route.fulfill({ json: rows });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Analysis" }).click();
  const row = page.getByTestId("analysis-DEMO");
  await expect(row).toContainText("HOLD");
  await expect(row.locator(".today-marker")).toHaveText("SELL today · RSI(2) pullback");
  await page.unrouteAll({ behavior: "ignoreErrors" }); // a refresh may still be loading when the test ends
});
