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
