import { type APIRequestContext, expect, type Page, test } from "@playwright/test";

const list = async (request: APIRequestContext, timeframe = "1d") =>
  (await request.get("/api/drawings", { params: { symbol: "DEMO", timeframe } })).json();

const clearAll = async (request: APIRequestContext) => {
  for (const tf of ["1h", "1d"]) for (const d of await list(request, tf)) await request.delete(`/api/drawings/${d.id}`);
};

// The other specs click on the same chart.
test.afterAll(async ({ request }) => clearAll(request));

async function openChart(page: Page) {
  await page.goto("/");
  await page.getByTestId("watch-DEMO").click();
  const chart = page.getByTestId("chart");
  await expect(chart).not.toHaveAttribute("data-candles", "0");
  await expect(chart).toHaveAttribute("data-drawings", /\d+/);
  // Below the fold on a phone. Bring the tools and the chart into view together, so that pressing a tool does not scroll.
  await page.getByTestId("chart-card").evaluate((card) => {
    const top = document.querySelector(".top")!.getBoundingClientRect().height;
    window.scrollBy(0, card.getBoundingClientRect().top - top);
  });
  return { chart, box: (await chart.boundingBox())! };
}

test.describe("chart drawings", () => {
  test.beforeEach(async ({ request }) => clearAll(request));

  test("a horizontal line is saved and shows on every timeframe", async ({ page, request }) => {
    const { chart, box } = await openChart(page);
    await page.getByRole("button", { name: "Horizontal line" }).click();
    await expect(page.getByTestId("draw-hint")).toContainText("where the line goes");
    await page.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.35);
    await expect(chart).toHaveAttribute("data-drawings", "1");
    await expect(page.getByRole("button", { name: "Horizontal line" })).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByRole("toolbar", { name: "Selected drawing" })).toContainText("Horizontal line");

    await expect.poll(async () => (await list(request)).length).toBe(1);
    const [saved] = await list(request);
    expect(saved).toMatchObject({ kind: "hline", timeframe: null, symbol: "DEMO" });
    expect(await list(request, "1h")).toHaveLength(1); // a price level belongs to every timeframe

    await page.reload();
    await page.getByTestId("watch-DEMO").click();
    await expect(chart).toHaveAttribute("data-drawings", "1");
    await page.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: "1h" }).click();
    await expect(chart).toHaveAttribute("data-drawings", "1");
  });

  test("a trend line is drawn with two clicks, moved, recolored and deleted", async ({ page, request }) => {
    const { chart, box } = await openChart(page);
    const A = { x: box.x + box.width * 0.3, y: box.y + box.height * 0.55 };
    const B = { x: box.x + box.width * 0.6, y: box.y + box.height * 0.3 };
    await page.getByRole("button", { name: "Trend line" }).click();
    await page.mouse.click(A.x, A.y);
    await expect(page.getByTestId("draw-hint")).toContainText("end point");
    await page.mouse.move(B.x, B.y, { steps: 4 }); // dashed preview follows the mouse
    await page.mouse.click(B.x, B.y);
    await expect(chart).toHaveAttribute("data-drawings", "1");
    await expect.poll(async () => (await list(request)).length).toBe(1);
    const [first] = await list(request);
    expect(first).toMatchObject({ kind: "trend", timeframe: "1d" });
    expect(first.points[0].time).toBeLessThan(first.points[1].time);
    expect(first.points[0].price).toBeLessThan(first.points[1].price);

    // Drag the middle of the line down: both ends move.
    const mid = { x: (A.x + B.x) / 2, y: (A.y + B.y) / 2 };
    await page.mouse.move(mid.x, mid.y);
    await page.mouse.down();
    await page.mouse.move(mid.x, mid.y + 60, { steps: 6 });
    await page.mouse.up();
    await expect
      .poll(async () => (await list(request))[0].points[1].price)
      .toBeLessThan(first.points[1].price);
    const [moved] = await list(request);
    expect(moved.points[0].time).toBe(first.points[0].time); // straight down: same bars
    expect(moved.points[0].price).toBeLessThan(first.points[0].price);

    // Drag the end point only.
    await page.mouse.move(B.x, B.y + 60);
    await page.mouse.down();
    await page.mouse.move(B.x + 50, B.y - 20, { steps: 6 });
    await page.mouse.up();
    await expect.poll(async () => (await list(request))[0].points[1].time).toBeGreaterThan(moved.points[1].time);
    expect((await list(request))[0].points[0]).toEqual(moved.points[0]);

    const toolbar = page.getByRole("toolbar", { name: "Selected drawing" });
    await toolbar.getByRole("button", { name: "Color #f472b6" }).click();
    await expect.poll(async () => (await list(request))[0].color).toBe("#f472b6");

    await toolbar.getByRole("button", { name: "Delete" }).click();
    await expect(chart).toHaveAttribute("data-drawings", "0");
    await expect.poll(async () => (await list(request)).length).toBe(0);
  });

  test("clicking a line selects it and the Delete key removes it", async ({ page, request }) => {
    const { chart, box } = await openChart(page);
    const y = box.y + box.height * 0.4;
    await page.getByRole("button", { name: "Vertical line" }).click();
    await page.mouse.click(box.x + box.width * 0.45, y);
    await page.getByRole("button", { name: "Horizontal ray" }).click();
    await page.mouse.click(box.x + box.width * 0.2, y + 80);
    await expect.poll(async () => (await list(request)).map((d: { kind: string }) => d.kind)).toEqual(["vline", "ray"]);
    const toolbar = page.getByRole("toolbar", { name: "Selected drawing" });
    await expect(toolbar).toContainText("Horizontal ray");

    await page.mouse.click(box.x + box.width * 0.75, box.y + box.height * 0.15); // empty spot
    await expect(toolbar).toHaveCount(0);
    await page.mouse.click(box.x + box.width * 0.45, box.y + box.height * 0.7); // on the vertical line
    await expect(toolbar).toContainText("Vertical line");
    await page.keyboard.press("Delete");
    await expect(chart).toHaveAttribute("data-drawings", "1");
    await expect.poll(async () => (await list(request)).map((d: { kind: string }) => d.kind)).toEqual(["ray"]);
    await expect(page.getByTestId("draw-hint")).toHaveCount(0);

    // Esc cancels a tool without drawing anything.
    await page.getByRole("button", { name: "Trend line" }).click();
    await page.mouse.click(box.x + box.width * 0.3, y);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("button", { name: "Trend line" })).toHaveAttribute("aria-pressed", "false");
    await expect(chart).toHaveAttribute("data-drawings", "1");
  });

  test("the API rejects drawings with the wrong number of points", async ({ request }) => {
    const p = { time: 1765800000, price: 100 };
    const bad = await request.post("/api/drawings", { data: { symbol: "DEMO", timeframe: "1d", kind: "trend", points: [p] } });
    expect(bad.status()).toBe(422);
    const unknown = await request.post("/api/drawings", { data: { symbol: "NOPE", timeframe: "1d", kind: "hline", points: [p] } });
    expect(unknown.status()).toBe(404);
    const ok = await request.post("/api/drawings", { data: { symbol: "DEMO", timeframe: "1d", kind: "ray", points: [p] } });
    const row = await ok.json();
    expect((await request.put(`/api/drawings/${row.id}`, { data: { points: [p, p] } })).status()).toBe(422);
    expect((await request.delete(`/api/drawings/${row.id}`)).status()).toBe(204);
    expect((await request.delete(`/api/drawings/${row.id}`)).status()).toBe(404);
  });
});

test.describe("chart drawings on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  test.beforeEach(async ({ request }) => clearAll(request));

  test("tap places a line, dragging it moves the line", async ({ page, request }) => {
    const { chart, box } = await openChart(page);
    const x = box.x + box.width * 0.4;
    const y = box.y + box.height * 0.3;
    await page.getByRole("button", { name: "Horizontal line" }).tap();
    await page.touchscreen.tap(x, y);
    await expect(chart).toHaveAttribute("data-drawings", "1");
    await expect.poll(async () => (await list(request)).length).toBe(1);
    const [before] = await list(request);

    // Real touch events through CDP: press on the line, drag down, release.
    const cdp = await page.context().newCDPSession(page);
    const touch = (type: "touchStart" | "touchMove" | "touchEnd", ty: number) =>
      cdp.send("Input.dispatchTouchEvent", {
        type,
        touchPoints: type === "touchEnd" ? [] : [{ x: x - 30, y: ty }],
      });
    await touch("touchStart", y);
    for (let i = 1; i <= 6; i++) await touch("touchMove", y + i * 10);
    await touch("touchEnd", y + 60);
    await expect.poll(async () => (await list(request))[0].points[0].price).toBeLessThan(before.points[0].price);

    // Trend line by tap, tap.
    await page.getByRole("button", { name: "Trend line" }).tap();
    await page.touchscreen.tap(box.x + box.width * 0.2, box.y + box.height * 0.6);
    await expect(page.getByTestId("draw-hint")).toContainText("end point");
    await page.touchscreen.tap(box.x + box.width * 0.6, box.y + box.height * 0.45);
    await expect(chart).toHaveAttribute("data-drawings", "2");
    await page.getByRole("toolbar", { name: "Selected drawing" }).getByRole("button", { name: "Delete" }).tap();
    await expect.poll(async () => (await list(request)).map((d: { kind: string }) => d.kind)).toEqual(["hline"]);
  });
});
