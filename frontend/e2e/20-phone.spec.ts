import { expect, test } from "@playwright/test";

test.use({ viewport: { width: 412, height: 839 } });

test("opening a symbol goes to its chart, from the watchlist and from the Analysis tab", async ({ page }) => {
  await page.goto("/");
  const title = page.locator("[data-tour=chart] h2");
  await page.getByTestId("watch-CHOP").click();
  await expect(title).toContainText("CHOP");
  // Below the page header, not under it.
  const inView = () =>
    title.evaluate((e) => {
      const top = e.getBoundingClientRect().top;
      return top >= document.querySelector("header")!.getBoundingClientRect().bottom && top < window.innerHeight / 2;
    });
  await expect.poll(inView).toBe(true);

  await page.getByRole("button", { name: "Analysis" }).click();
  await page.getByTestId("analysis-BREAKOUT").getByRole("button", { name: "Chart" }).click();
  await expect(title).toContainText("BREAKOUT");
  await expect.poll(inView).toBe(true);
});

test("the Analysis table comes first and shows the advice without scrolling sideways", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Analysis" }).click();
  const table = page.getByRole("table", { name: "Strategy overview" });
  await expect(table).toBeInViewport();
  const row = page.getByTestId("analysis-BREAKOUT");
  await expect(row).toContainText("Buy or keep it");
  await expect(row.getByRole("button", { name: "Chart" })).toBeVisible();
  expect(await table.locator("..").evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
});

test("positions show profit or loss and advice without scrolling sideways", async ({ page, request }) => {
  const { id } = await (await request.post("/api/positions", { data: { symbol: "DEMO", quantity: 10, entry_price: 100 } })).json();
  try {
    await page.goto("/");
    await page.getByRole("button", { name: "Portfolio" }).click();
    const row = page.getByTestId("position-DEMO");
    await expect(row).toContainText("Keep it. Sell only at STAY OUT.");
    const table = page.getByRole("table", { name: "Positions" });
    expect(await table.locator("..").evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
  } finally {
    await request.delete(`/api/positions/${id}`);
  }
});
