import { expect, test, type Page } from "@playwright/test";

// The test browser has no voices: record what the page asks to be spoken and finish each sentence on demand.
const fakeVoice = () => {
  const w = window as any;
  w.spoken = [];
  w.pending = [];
  w.SpeechSynthesisUtterance = class {
    constructor(public text: string) {}
  };
  Object.defineProperty(window, "speechSynthesis", {
    value: {
      getVoices: () => [
        { name: "Online", lang: "en-US", localService: false, default: true },
        { name: "Installed", lang: "en-GB", localService: true, default: false },
      ],
      speak: (u: any) => {
        w.spoken.push(u.text);
        w.voice = u.voice?.name;
        w.pending.push(u);
      },
      cancel: () => w.pending.splice(0).forEach((u: any) => u.onerror?.({ error: "canceled" })),
    },
  });
};
const spoken = (page: Page) => page.evaluate(() => ((window as any).spoken as string[]).join(" "));
const finish = (page: Page) =>
  page.evaluate(() => {
    const w = window as any;
    w.spoken = [];
    w.pending.splice(0).forEach((u: any) => u.onend?.());
  });
const open = async (page: Page, symbol: string) => {
  await page.getByTestId(`watch-${symbol}`).click();
  await expect(page.getByRole("heading", { name: `Technical analysis · ${symbol}` })).toBeVisible();
};

test.beforeEach(({ page }) => page.addInitScript(fakeVoice));

test("silent by default, but the summary can be played and stopped", async ({ page }) => {
  await page.goto("/");
  await open(page, "DEMO");
  await open(page, "BREAKOUT");
  const box = page.getByRole("group", { name: "Spoken summary" });
  await expect(box.getByLabel("Read aloud")).not.toBeChecked();
  await expect(page.getByLabel("What to do now")).toBeVisible();
  expect(await spoken(page)).toBe("");

  await box.getByRole("button", { name: "Play summary" }).click();
  await expect(box.getByTestId("spoken-text")).toContainText("rules");
  await expect.poll(() => spoken(page)).toBe(await box.getByTestId("spoken-text").innerText());
  expect(await page.evaluate(() => (window as any).voice)).toBe("Installed"); // works without internet
  await box.getByRole("button", { name: "Stop" }).click();
  await expect(box.getByRole("button", { name: "Play summary" })).toBeVisible();
  expect(await page.evaluate(() => (window as any).pending.length)).toBe(0);
});

test("read aloud speaks on switching assets: in full once a day, then in one line", async ({ page }) => {
  await page.goto("/");
  await open(page, "BREAKOUT");
  const box = page.getByRole("group", { name: "Spoken summary" });
  await box.getByLabel("Read aloud").check();
  await expect.poll(() => spoken(page)).toContain("BREAKOUT");

  // Switching stops the voice of the previous asset
  await open(page, "DEMO");
  await expect.poll(() => spoken(page)).toContain("DEMO");
  expect(await page.evaluate(() => (window as any).pending.every((u: any) => !u.text.includes("BREAKOUT")))).toBe(true);
  const text = await spoken(page);
  expect(text).toMatch(/A daily close (above|below) [\d.,]+, [\d.]+ percent (higher|lower),/);
  expect(text).toContain("Coming up Thursday: earnings.");
  await finish(page);
  await expect(box.getByRole("button", { name: "Play summary" })).toBeVisible();

  await open(page, "BREAKOUT"); // was cut off before: in full again
  await expect.poll(() => spoken(page)).toMatch(/BREAKOUT.*rules/);
  await finish(page);
  await open(page, "DEMO"); // heard in full: one line
  await expect.poll(() => spoken(page)).toMatch(/^DEMO.*: still [a-z ]+\.$/);

  // The choice survives a reload, and opening the page does not speak by itself
  await page.reload();
  await expect(box.getByLabel("Read aloud")).toBeChecked();
  await expect(page.getByLabel("What to do now")).toBeVisible();
  expect(await spoken(page)).toBe("");
});

test("week and month are optional, go before the day part and speak by themselves once", async ({ page }) => {
  await page.goto("/");
  await open(page, "BREAKOUT");
  const box = page.getByRole("group", { name: "Spoken summary" });
  const play = box.getByRole("button", { name: "Play summary" });
  await expect(box.getByLabel("Day")).toBeChecked();
  await expect(box.getByLabel("Week")).not.toBeChecked();
  await expect(box.getByLabel("Month")).not.toBeChecked();
  await box.getByLabel("Week").check();
  await box.getByLabel("Month").check();
  await box.getByLabel("Read aloud").check();
  const all = /^BREAKOUT\S*\. Month: .*10-month average\. Week: last week .* Today: /;
  await expect.poll(() => spoken(page)).toMatch(all);
  await finish(page);
  await expect(play).toBeVisible();

  await open(page, "DEMO");
  await expect.poll(() => spoken(page)).toContain("Month: ");
  await finish(page);
  await open(page, "BREAKOUT"); // everything heard: one line
  await expect.poll(() => spoken(page)).toMatch(/^BREAKOUT.*: still [a-z ]+\.$/);
  await finish(page);
  await play.click(); // on demand: everything again
  await expect.poll(() => spoken(page)).toMatch(all);
  await box.getByRole("button", { name: "Stop" }).click();

  // Only the week, remembered after a reload; nothing ticked means nothing to play
  await box.getByLabel("Day").uncheck();
  await box.getByLabel("Month").uncheck();
  await page.reload();
  await expect(box.getByLabel("Week")).toBeChecked();
  await expect(box.getByLabel("Day")).not.toBeChecked();
  await play.click();
  await expect.poll(() => spoken(page)).toMatch(/^DEMO\. Week: last week [^:]*$/);
  await box.getByRole("button", { name: "Stop" }).click();
  await box.getByLabel("Week").uncheck();
  await expect(play).toBeDisabled();
});

test("the summary says the same action as the verdict and mentions an owned position", async ({ request }) => {
  const verdict = (await (await request.get("/api/strategies?symbol=DEMO")).json()).verdict.action as string;
  const pos = await (await request.post("/api/positions", { data: { symbol: "DEMO", quantity: 2, entry_price: 50 } })).json();
  try {
    const b = await (await request.get("/api/brief?symbol=DEMO")).json();
    expect(b.day.sentences[0]).toContain(`: ${verdict.toLowerCase().replace(" / ", " or ")}.`);
    expect(b.day.sentences.join(" ")).toMatch(/You own it, up [\d.]+ percent\./);
  } finally {
    await request.delete(`/api/positions/${pos.id}`);
  }
});
