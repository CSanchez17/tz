import { expect, test } from "@playwright/test";

for (const [width, height] of [[390, 844], [412, 780], [1280, 720], [1366, 768], [1440, 900], [1920, 1080]]) {
  test(`the advice is the first line on every page and stays there at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.getByTestId("watch-BREAKOUT").click();
    const bar = page.getByTestId("advice-bar");
    const isFirst = async () => {
      await expect(bar).toContainText("What to do now · BREAKOUT");
      await expect(bar.getByTestId("move")).toHaveText("You can buy");
      await expect.poll(async () => (await bar.boundingBox())!.y).toBe(0);
    };
    await isFirst();
    await page.getByRole("region", { name: "Buy plan" }).scrollIntoViewIfNeeded();
    await isFirst();
    await page.getByRole("button", { name: "Guide" }).click();
    await isFirst();

    // From any page a click opens the full box, below the part that stays at the top.
    await bar.getByRole("button", { name: "Details" }).click();
    const heading = page.getByLabel("What to do now").getByRole("heading");
    await expect(heading).toHaveText("BUY / HOLD Buy or keep it");
    await expect
      .poll(() =>
        heading.evaluate((e) => {
          const r = e.getBoundingClientRect();
          return r.top >= document.querySelector(".top")!.getBoundingClientRect().bottom && r.bottom <= window.innerHeight;
        }),
      )
      .toBe(true);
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
