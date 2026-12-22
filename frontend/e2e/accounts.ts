import { expect, type APIRequestContext, type Browser, type BrowserContext } from "@playwright/test";

// Helpers for the AUTH_MODE=on test server (mails land in the demo outbox).
export const AUTH_BASE = "http://127.0.0.1:8504";
export const AUTH_STORAGE = {
  cookies: [],
  origins: [{ origin: AUTH_BASE, localStorage: [{ name: "traderz.tourDone", value: "1" }] }],
};
export const PASSWORD = "correct horse battery";
export const ADMIN_EMAIL = "admin@example.com"; // in ADMIN_EMAILS of the test server

export interface TestAccount {
  context: BrowserContext;
  api: APIRequestContext;
  email: string;
}

async function confirm(api: APIRequestContext, email: string) {
  const mails: { to: string; body: string }[] = await (await api.get("/api/auth/dev-outbox")).json();
  const token = mails.filter((m) => m.to === email).at(-1)!.body.match(/verify=(\S+)/)![1];
  expect((await api.post("/api/auth/verify", { data: { token } })).ok()).toBeTruthy();
}

/** A confirmed, signed-in account in its own browser context. `email` given: reuse it if it exists. */
export async function account(browser: Browser, name: string, email?: string): Promise<TestAccount> {
  const context = await browser.newContext({ baseURL: AUTH_BASE, storageState: AUTH_STORAGE });
  const api = context.request;
  email ??= `${name}-${Date.now()}@example.com`;
  if ((await api.post("/api/auth/login", { data: { email, password: PASSWORD } })).status() !== 204) {
    expect((await api.post("/api/auth/register", { data: { email, password: PASSWORD, accept_terms: true } })).status()).toBe(202);
    await confirm(api, email);
    expect((await api.post("/api/auth/login", { data: { email, password: PASSWORD } })).status()).toBe(204);
  }
  return { context, api, email };
}

export const adminAccount = (browser: Browser) => account(browser, "admin", ADMIN_EMAIL);

export async function setPlan(adminApi: APIRequestContext, email: string, plan: string) {
  const users: { id: number; email: string }[] = await (await adminApi.get("/api/admin/users")).json();
  const id = users.find((u) => u.email === email)!.id;
  expect((await adminApi.patch(`/api/admin/users/${id}`, { data: { plan } })).ok()).toBeTruthy();
}

export const symbols = async (api: APIRequestContext) =>
  ((await (await api.get("/api/watchlist")).json()) as { symbol: string }[]).map((w) => w.symbol);
