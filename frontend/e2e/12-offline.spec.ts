import { expect, test } from "@playwright/test";

// The demo source always answers, so the status of the price sources is replaced here.
test("saved prices are marked while the price source is down, and reloaded when it is back", async ({ page, request }) => {
  let down = true;
  await page.clock.install();
  await page.route("**/api/data-status", (r) =>
    r.fulfill({
      json: {
        stock: { ok: !down, saved_until: down ? "2026-12-14T21:00:00Z" : null },
        crypto: { ok: true, saved_until: null },
      },
    }),
  );
  const strategies = await (await request.get("/api/strategies?symbol=DEMO")).json();
  await page.route("**/api/strategies?symbol=DEMO", (r) => r.fulfill({ json: { ...strategies, stale: down } }));
  await page.goto("/");
  await page.getByTestId("watch-DEMO").click();

  const banner = page.getByTestId("offline");
  await expect(banner).toContainText("These are saved prices, not current ones");
  await expect(banner).toContainText("Stocks and funds: until Dec 14, 10:00 PM");
  await expect(banner).not.toContainText("Crypto");
  await expect(page.getByTestId("chart-saved")).toBeVisible();
  await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
  await expect(page.getByLabel("What the saved prices said")).toContainText("From saved prices, not current");

  await page.getByTestId("watch-DEMOCOIN/USD").click();
  await expect(page.getByTestId("chart-saved")).toHaveCount(0); // its source answers
  await page.getByTestId("watch-DEMO").click();

  down = false;
  const reloaded = page.waitForRequest((r) => r.url().includes("/api/candles"));
  await page.clock.fastForward(31_000);
  await reloaded;
  await expect(banner).toHaveCount(0);
  await expect(page.getByTestId("chart-saved")).toHaveCount(0);
  await expect(page.getByLabel("What to do now")).toBeVisible();
});

test("every price source answers in the demo", async ({ request }) => {
  const res = await request.get("/api/data-status");
  expect(await res.json()).toEqual({
    crypto: { ok: true, saved_until: null },
    stock: { ok: true, saved_until: null },
  });
});
