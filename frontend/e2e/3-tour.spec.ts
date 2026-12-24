import { expect, test } from "@playwright/test";

test.describe("tour", () => {
  test.use({ storageState: { cookies: [], origins: [] } }); // first visit

  test("runs on the first visit, walks every step and does not come back", async ({ page }) => {
    await page.goto("/");
    const tour = page.getByRole("dialog", { name: "Tour" });
    await expect(tour).toContainText("Welcome to Traderz");
    const titles = ["What to do now", "Watchlist", "Chart", "Decision", "Playbook checks", "Technical analysis", "Alerts"];
    for (const title of titles) {
      await tour.getByRole("button", { name: "Next" }).click();
      await expect(tour.getByRole("heading")).toHaveText(title);
    }
    await tour.getByRole("button", { name: "Back" }).click();
    await expect(tour.getByRole("heading")).toHaveText("Technical analysis");
    while (await tour.getByRole("button", { name: "Next" }).isVisible()) {
      await tour.getByRole("button", { name: "Next" }).click();
    }
    await tour.getByRole("button", { name: "Done" }).click();
    await expect(tour).toBeHidden();

    await page.reload();
    await expect(page.getByTestId("watch-DEMO")).toBeVisible();
    await expect(tour).toBeHidden();
    await page.getByRole("button", { name: "Tour" }).click();
    await expect(tour).toContainText("Welcome to Traderz");
    await tour.getByRole("button", { name: "Skip" }).click();
    await expect(tour).toBeHidden();
  });
});
