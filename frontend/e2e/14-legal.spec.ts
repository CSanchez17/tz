import { expect, test } from "@playwright/test";
import { account, adminAccount, AUTH_BASE, AUTH_STORAGE, PASSWORD } from "./accounts";

// AUTH_MODE=on server: consumer buttons, draft legal pages, data export and account deletion.
test.use({ baseURL: AUTH_BASE, storageState: AUTH_STORAGE });

type Mail = { to: string; subject: string; body: string };
const mails = async (request: import("@playwright/test").APIRequestContext, to: string): Promise<Mail[]> =>
  ((await (await request.get("/api/auth/dev-outbox")).json()) as Mail[]).filter((m) => m.to === to);

test("cancel without signing in: button on the sign-in page, confirmation on screen and by email", async ({ page, request }) => {
  const email = `carl-${Date.now()}@example.com`;
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByRole("link", { name: "Verträge hier kündigen" }).click();
  await expect(page.getByRole("heading", { name: "Verträge hier kündigen" })).toBeVisible();

  await page.getByLabel("Your name").fill("Carl Example");
  await page.getByLabel("Email address of your account").fill(email);
  await page.getByLabel("Type of cancellation").selectOption("extraordinary");
  await page.getByLabel("Reason").fill(" ");
  await page.getByRole("button", { name: "jetzt kündigen" }).click();
  await expect(page.getByRole("alert")).toContainText("reason");

  await page.getByLabel("Type of cancellation").selectOption("ordinary");
  await page.getByRole("button", { name: "jetzt kündigen" }).click();
  const receipt = page.getByRole("status", { name: "Confirmation" });
  await expect(receipt).toContainText("Confirmation of your cancellation");
  await expect(receipt).toContainText("Cancellation received: 20");
  await expect(receipt).toContainText("Ends: at the earliest possible date");
  await expect(receipt.getByRole("link", { name: "Save confirmation" })).toHaveAttribute("download", /traderz-cancel-\d+\.txt/);
  const sent = await mails(request, email);
  expect(sent.at(-1)!.subject).toBe("Confirmation of your cancellation");
  expect(sent.at(-1)!.body).toContain("Name: Carl Example");
});

test("withdraw within 14 days; admins see both notices", async ({ page, browser, request }) => {
  const email = `wanda-${Date.now()}@example.com`;
  await page.goto("/withdraw");
  await expect(page.getByRole("heading", { name: "Vertrag widerrufen" })).toBeVisible();
  await page.getByLabel("Your name").fill("Wanda Example");
  await page.getByLabel("Email address of your account").fill(email);
  await page.getByLabel("Contract").fill("Traderz Pro, monthly");
  await page.getByRole("button", { name: "Widerruf bestätigen" }).click();
  await expect(page.getByRole("status", { name: "Confirmation" })).toContainText("Withdrawal received: 20");
  expect((await mails(request, email)).at(-1)!.body).toContain("Contract: Traderz Pro, monthly");

  const boss = await adminAccount(browser);
  const admin = await boss.context.newPage();
  await admin.goto("/");
  await admin.getByRole("button", { name: "Users" }).click();
  const table = admin.getByRole("table", { name: "Cancellations and withdrawals" });
  await expect(table.getByRole("row").filter({ hasText: email })).toContainText("Withdrawal");
  await boss.context.close();
});

test("legal pages are marked as drafts and reachable from every page", async ({ page }) => {
  await page.goto("/legal/terms");
  await expect(page).toHaveTitle("Traderz · Terms of use");
  await expect(page.getByRole("note")).toHaveText("Draft, not yet checked by a lawyer.");
  await expect(page.getByRole("heading", { name: "Terms of use" })).toBeVisible();
  await page.getByRole("link", { name: "Risk notice" }).first().click();
  await expect(page.getByRole("heading", { name: "Risk notice" })).toBeVisible();
  await expect(page.getByText("You can lose money, up to all of it.")).toBeVisible();
  await page.goto("/legal/privacy");
  await expect(page.getByRole("table")).toContainText("Art. 6(1)(b)");
  await page.goto("/legal/imprint");
  await expect(page.getByText("[operator name]").first()).toBeVisible(); // LEGAL_NAME is not set on the test server
});

test("download all my data, then delete the account", async ({ browser }) => {
  const u = await account(browser, "dora");
  await u.api.post("/api/positions", { data: { symbol: "DEMO", quantity: 1, entry_price: 100 } });
  await u.api.post("/api/legal/cancel", { data: { name: "Dora", email: u.email, contract: "Traderz Pro" } });

  const page = await u.context.newPage();
  await page.goto("/");
  await expect(page.getByRole("contentinfo").getByRole("link", { name: "Vertrag widerrufen" })).toBeVisible();
  await page.getByRole("button", { name: "Account" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download my data" }).click();
  const data = JSON.parse(await (await (await download).createReadStream()).toArray().then((b) => Buffer.concat(b).toString()));
  expect(data.account.email).toBe(u.email);
  expect(data.watchlist_items.map((w: { symbol: string }) => w.symbol)).toContain("DEMO");
  expect(data.positions).toHaveLength(1);
  expect(data.consents.map((c: { document: string }) => c.document).sort()).toEqual(["privacy", "risk", "terms"]);
  expect(data.contract_notices).toHaveLength(1);
  expect(JSON.stringify(data)).not.toMatch(/password_hash|token_hash/);

  await page.getByRole("button", { name: "Delete account…" }).click();
  await page.getByLabel("Password to confirm").fill("not my password!");
  await page.getByRole("button", { name: "Delete my account for good" }).click();
  await expect(page.getByRole("alert")).toContainText("Wrong password");
  await page.getByLabel("Password to confirm").fill(PASSWORD);
  await page.getByRole("button", { name: "Delete my account for good" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  expect((await u.api.get("/api/account/export")).status()).toBe(401);
  expect((await u.api.post("/api/auth/login", { data: { email: u.email, password: PASSWORD } })).status()).toBe(401);
  const boss = await adminAccount(browser);
  const users: { email: string }[] = await (await boss.api.get("/api/admin/users")).json();
  expect(users.map((x) => x.email)).not.toContain(u.email);
  const kept = (await (await boss.api.get("/api/admin/notices")).json()).find((n: { email: string }) => n.email === u.email);
  expect(kept.has_account).toBe(false); // proof of the cancellation stays, unlinked
  await boss.context.close();
  await u.context.close();
});

test("the single-user install has no consumer buttons or account pages", async ({ request }) => {
  const off = "http://127.0.0.1:8503";
  expect((await request.get(`${off}/cancel`)).status()).toBe(404);
  expect((await request.post(`${off}/api/legal/withdraw`, { data: { name: "X Y", email: "x@example.com", contract: "Traderz" } })).status()).toBe(404);
  expect((await request.get(`${off}/api/account/export`)).status()).toBe(404);
});
