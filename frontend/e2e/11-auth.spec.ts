import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

// Runs against the second test server (AUTH_MODE=on, own database). Mails land in the demo outbox.
const BASE = "http://127.0.0.1:8504";
test.use({ baseURL: BASE, storageState: { cookies: [], origins: [{ origin: BASE, localStorage: [{ name: "traderz.tourDone", value: "1" }] }] } });

const PASSWORD = "correct horse battery";

async function lastLink(request: APIRequestContext, to: string, kind: "verify" | "reset"): Promise<string> {
  const mails: { to: string; body: string }[] = await (await request.get("/api/auth/dev-outbox")).json();
  const mail = mails.filter((m) => m.to === to && m.body.includes(`?${kind}=`)).at(-1);
  expect(mail, `a ${kind} mail to ${to}`).toBeTruthy();
  return new URL(mail!.body.match(/https?:\/\/\S+/)![0]).search;
}

async function signIn(page: Page, email: string, password: string) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test.describe("accounts (AUTH_MODE=on)", () => {
  test("api needs a session; public routes stay open", async ({ request }) => {
    expect((await request.get("/api/watchlist")).status()).toBe(401);
    expect((await request.get("/api/config")).status()).toBe(401);
    expect((await request.get("/api/auth/me")).status()).toBe(401);
    expect((await request.get("/api/health")).ok()).toBeTruthy();
    expect((await request.get("/api/track-record")).ok()).toBeTruthy();
    const cross = await request.post("/api/auth/login", {
      data: { email: "x@example.com", password: "whatever" },
      headers: { Origin: "https://evil.example" },
    });
    expect(cross.status()).toBe(403);
  });

  test("register, confirm email, sign in, sign out", async ({ page, request }) => {
    const email = `ana-${Date.now()}@example.com`;
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

    await page.getByRole("button", { name: "Create an account" }).click();
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("short");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("alert")).toContainText("at least 12 characters");

    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("alert")).toContainText("Accept the terms");
    await page.getByLabel("I accept the terms").check();
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("status")).toContainText("Check your inbox");

    // Not confirmed yet: sign-in is refused and a new link is sent.
    await page.getByRole("button", { name: "Back to sign in" }).click();
    await signIn(page, email, PASSWORD);
    await expect(page.getByRole("alert")).toContainText("Confirm your email first");

    await page.goto(`/${await lastLink(request, email, "verify")}`);
    await expect(page.getByRole("status")).toContainText("Email confirmed");
    await expect(page).toHaveURL(`${BASE}/`); // token removed from the address bar

    await signIn(page, email, "wrong password!!");
    await expect(page.getByRole("alert")).toContainText("Wrong email or password");
    await signIn(page, email, PASSWORD);
    await expect(page.getByTestId("account")).toContainText(email);
    await expect(page.getByRole("heading", { name: "Watchlist" })).toBeVisible();
    expect((await page.request.get("/api/watchlist")).ok()).toBeTruthy(); // cookie session

    await page.reload(); // session survives a reload
    await expect(page.getByTestId("account")).toContainText(email);

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    expect((await page.request.get("/api/watchlist")).status()).toBe(401);
  });

  test("same answer for unknown emails; reset password signs out everywhere", async ({ page, browser, request }) => {
    const email = `ben-${Date.now()}@example.com`;
    const reg = await request.post("/api/auth/register", { data: { email, password: PASSWORD, accept_terms: true } });
    const unknown = await request.post("/api/auth/reset-request", { data: { email: `nobody-${Date.now()}@example.com` } });
    expect(reg.status()).toBe(202);
    expect(unknown.status()).toBe(202);
    expect((await unknown.json()).detail).toContain("Check your inbox");
    const verify = new URLSearchParams(await lastLink(request, email, "verify")).get("verify");
    expect((await request.post("/api/auth/verify", { data: { token: verify } })).ok()).toBeTruthy();
    expect((await request.post("/api/auth/verify", { data: { token: verify } })).status()).toBe(400); // one use

    // A second browser stays signed in until the password changes.
    const other = await browser.newContext({ baseURL: BASE });
    expect((await other.request.post("/api/auth/login", { data: { email, password: PASSWORD } })).status()).toBe(204);
    expect((await other.request.get("/api/watchlist")).ok()).toBeTruthy();

    await page.goto("/");
    await page.getByRole("button", { name: "Forgot password?" }).click();
    await page.getByLabel("Email").fill(email);
    await page.getByRole("button", { name: "Send reset link" }).click();
    await expect(page.getByRole("status")).toContainText("Check your inbox");

    const newPassword = "a much better passphrase";
    await page.goto(`/${await lastLink(request, email, "reset")}`);
    await expect(page.getByRole("heading", { name: "New password" })).toBeVisible();
    await page.getByLabel("New password").fill(newPassword);
    await page.getByRole("button", { name: "Save password" }).click();
    await expect(page.getByRole("status")).toContainText("Password changed");

    expect((await other.request.get("/api/watchlist")).status()).toBe(401);
    await other.close();

    await signIn(page, email, PASSWORD);
    await expect(page.getByRole("alert")).toContainText("Wrong email or password");
    await signIn(page, email, newPassword);
    await expect(page.getByTestId("account")).toContainText(email);
  });
});
