import { expect, test } from "@playwright/test";

for (const [width, height] of [[390, 844], [412, 780], [1280, 720], [1366, 768], [1440, 900], [1920, 1080]]) {
  test(`the advice is in view on opening and after scrolling at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const heading = page.getByLabel("What to do now").getByRole("heading");
    const bar = page.getByTestId("advice-bar");
    await expect(page.getByTestId("chart")).not.toHaveAttribute("data-candles", "0");
    await expect(heading).toHaveText("BUY / HOLD Buy or keep it");

    // The bar shows whenever the box does not, and nothing lies on top of it.
    const adviceInView = async () => {
      await expect
        .poll(async () => {
          const target = (await bar.count()) ? bar : heading;
          return target.evaluate((e) => {
            const r = e.getBoundingClientRect();
            const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            return r.top >= 0 && r.bottom <= window.innerHeight && e.contains(top);
          });
        })
        .toBe(true);
    };
    await adviceInView();
    await page.getByRole("region", { name: "Buy plan" }).scrollIntoViewIfNeeded();
    await adviceInView();
    await expect(bar).toContainText("What to do now · BREAKOUT");
    await expect(bar).toContainText("Buy or keep it");

    await bar.click();
    await expect(heading).toBeInViewport({ ratio: 1 });
    await expect(bar).toHaveCount(0);
  });
}

test("the decision card keeps its full height beside long news and company cards", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto("/");
  await page.getByTestId("watch-DEMO").click();
  await expect(page.getByLabel("Company check")).toBeVisible();
  const card = page.locator("[data-tour=decision]");
  await expect(card.getByRole("heading", { name: "Decision" })).toBeInViewport({ ratio: 1 });
  await expect(card.getByLabel("Playbook checks").first()).toBeAttached();
  expect(await card.evaluate((e) => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(1);
  // The column scrolls inside its own height instead of running over the footer.
  const column = (await page.locator(".col.right").boundingBox())!;
  const footer = (await page.locator("footer").boundingBox())!;
  expect(column.y + column.height).toBeLessThanOrEqual(footer.y);
});
