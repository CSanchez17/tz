# Traderz — User Management Plan

> Status: **phases 1–3 and 5 done** (accounts, per-user data, plans and limits, GDPR and consumer buttons; legal
> texts are drafts until a lawyer checks them). Phase 4 (Stripe) and 6 (live payments) are open.
> Research checked 2026-12-21. Payments and legal points are prepared for the
> lawyer and tax-advisor check in [MONETIZATION.md](MONETIZATION.md); they are not legal advice.

---

## Contents

1. [Recommendation](#1-recommendation)
2. [Options compared](#2-options-compared)
3. [Target architecture](#3-target-architecture)
4. [Accounts and sessions](#4-accounts-and-sessions)
5. [Roles, plans and limits](#5-roles-plans-and-limits)
6. [Payments hook](#6-payments-hook)
7. [Per-user data](#7-per-user-data)
8. [GDPR](#8-gdpr)
9. [Security rules](#9-security-rules)
10. [Phases](#10-phases)
11. [Open points](#11-open-points)
12. [Sources](#sources)

---

## 1. Recommendation

Build accounts **inside the existing FastAPI backend** (same Postgres, same SQLAlchemy models, same Alembic
migrations), with server-side sessions in an HttpOnly cookie and Argon2id password hashes (`pwdlib[argon2]`, the
library the FastAPI docs recommend). Take payments with **Stripe Checkout + Billing**, using **Stripe Managed
Payments** as merchant of record if Stripe approves the product, so Stripe collects and files EU VAT.

Why not Django: Django + django-allauth is a strong auth stack, but next to FastAPI it means a second framework,
a second ORM and a second migration system on one database, plus custom code to share the login between the two
apps. Moving the whole app to Django is a rewrite. The auth part that Traderz needs (email + password, email
verification, password reset, sessions, roles) is small enough to own.

```mermaid
flowchart LR
    U["Browser<br/>React dashboard"] -- "cookie session" --> API["FastAPI backend<br/>auth + app routes"]
    API --> DB[("PostgreSQL<br/>users, sessions,<br/>subscriptions, app data")]
    API -- "Checkout, Portal" --> S["Stripe<br/>Managed Payments"]
    S -- "signed webhooks" --> API
    API -- "verify / reset mails" --> M["Transactional<br/>email (EU)"]
```

---

## 2. Options compared

| Option | Fit for Traderz | Main cost / risk |
| :--- | :--- | :--- |
| **A. Own auth in FastAPI** (pwdlib + DB sessions) | One stack, one DB, one migration tool; data stays in our EU database; no per-user fees | We own the security code: needs care and e2e tests (section 9) |
| B. Django next to FastAPI (django-allauth, admin) | Mature login, MFA, social login, admin UI out of the box | Two frameworks, two ORMs, Django migrations + Alembic on the same Postgres, shared-session glue |
| C. Full move to Django | One framework with batteries | Rewrite of a working backend (async scans, websockets, scheduler) |
| D. `fastapi-users` library | Ready routes for FastAPI | In **maintenance mode** (security fixes only, no new features); its successor is not released yet |
| E. Self-hosted IdP (Keycloak, Zitadel, Authentik) | OIDC, MFA, admin console | An extra service to run and patch; Keycloak is Java and aimed at large orgs; Zitadel is AGPL-3.0; Authentik is aimed at internal SSO |
| F. Hosted auth (Clerk, Auth0, WorkOS, Supabase) | Fastest start, MFA/passkeys included | Per-user pricing at scale, vendor lock-in, user data with a (mostly US) processor → transfer clause in the privacy policy |

**Choice: A.** Revisit B or F only if MFA, passkeys or social login become a sales requirement before phase 5.

### Payment provider

| Provider | Status for Traderz |
| :--- | :--- |
| **Stripe Managed Payments** (merchant of record) | Germany is a supported seller country; SaaS tax codes are eligible; handles VAT in 80+ countries, receipts, disputes, refunds and data-deletion requests. Fee: **3.5 %** of the gross amount on top of card processing. Customers see "Sold through Link". |
| Stripe Billing + Stripe Tax (we are the merchant) | Fallback if Managed Payments refuses the product. We register for VAT OSS, issue invoices and keep them. |
| Paddle | **Not usable:** its acceptable-use policy prohibits "trading and financial services/advice", including trading signals. |
| Lemon Squeezy | **Not usable:** Stripe shuts it down on 2027-03-31 and moves sellers to Managed Payments. |

Stripe lists investment and brokerage services as *restricted* (needs approval); trading signals are not named.
Describe Traderz to Stripe as it is: **software that publishes the same rule-based buy and sell signals to every
customer**, no brokerage and no personal advice, and ask for written confirmation before launch.

---

## 3. Target architecture

```mermaid
flowchart TD
    subgraph Backend["FastAPI backend"]
        MW["Session middleware<br/>cookie → current user"] --> R["Routes<br/>/api/... (now per user)"]
        AUTH["/api/auth/*<br/>register, login, logout,<br/>verify, reset, me"] --> MW
        ACC["/api/account/*<br/>export, delete, consents"]
        BILL["/api/billing/*<br/>checkout, portal, webhook"]
        ENT["Entitlements<br/>plan → limits"] --> R
        BILL --> ENT
    end
    SCAN["Scanner<br/>union of all watchlists"] --> SIG[("Shared market data<br/>signals, bars, strategy alerts")]
    R --> USR[("Per-user data<br/>watchlist, positions,<br/>drawings, targets")]
    R --> SIG
```

- **Market data stays shared.** Signals, price bars, strategy alerts and verdicts are per symbol, computed once and
  read by every user who follows that symbol. This keeps data cost independent of the user count.
- **`AUTH_MODE=off`** (default for the private PC install and the demo e2e suite): every request runs as the
  built-in owner account, so today's behaviour and tests stay unchanged. **`AUTH_MODE=on`** for the sold edition.
- Same origin as today (backend serves `frontend/dist`), so the cookie needs no CORS setup.

---

## 4. Accounts and sessions

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ email_tokens : has
    users ||--o| subscriptions : has
    users ||--o{ consents : gives
    users ||--o{ watchlist_items : follows
    users ||--o{ positions : owns
    users ||--o{ drawings : draws
    users {
        int id PK
        string email UK "stored lower-case"
        string password_hash "argon2id"
        datetime email_verified_at
        string role "user | admin"
        string plan "free | pro | premium (cached from subscription)"
        bool disabled
        datetime created_at
        datetime last_login_at
    }
    sessions {
        string token_hash PK "sha256 of the cookie value"
        int user_id FK
        datetime created_at
        datetime expires_at "extended once a day while used"
    }
    email_tokens {
        string token_hash PK
        int user_id FK
        string purpose "verify | reset"
        datetime expires_at
        datetime used_at
    }
    subscriptions {
        int user_id PK
        string stripe_customer_id UK
        string stripe_subscription_id UK
        string plan
        string status "active | trialing | past_due | canceled"
        datetime current_period_end
        bool cancel_at_period_end
    }
    consents {
        int id PK
        int user_id FK
        string document "terms | privacy | immediate_start"
        string version
        datetime accepted_at
    }
```

### Flows

| Flow | Behaviour |
| :--- | :--- |
| Register | Email + password (min. 12 chars), accept terms + privacy (stored in `consents` with `TERMS_VERSION`), send verify link `/?verify=<token>` (valid 24 h). Same response whether or not the email exists. |
| Login | Verified email + password → new session row, cookie `tz_session` (HttpOnly, Secure, SameSite=Lax), 30-day sliding expiry. |
| Logout | Delete the session row; "log out everywhere" deletes all rows of the user. |
| Password reset | Mail a one-time link `/?reset=<token>` (valid 1 h); on use, set the new hash and delete all sessions. |
| Not confirmed | Sign-in is refused with a hint and a fresh confirm link is sent. |
| Change email | Verify the new address before switching (phase 5). |
| Delete account | Section 8. |

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant D as Postgres
    B->>A: POST /api/auth/login {email, password}
    A->>D: user by email
    A->>A: argon2id verify (constant time, dummy hash if no user)
    A->>D: insert session (sha256(token), expires_at)
    A-->>B: 204 + Set-Cookie tz_session (HttpOnly, Secure, SameSite=Lax)
    B->>A: GET /api/watchlist (cookie)
    A->>D: session by sha256(token), not expired
    A-->>B: this user's watchlist
```

Server-side sessions instead of JWTs: logout and "log out everywhere" take effect at once, and nothing secret is
readable by JavaScript. The websocket (`/api/ws`) reads the same cookie at the handshake.

---

## 5. Roles, plans and limits

- **Roles:** `user` and `admin`. Admin sees a user list (email, plan, status, created, last login) and can disable
  an account. No other roles until a real need appears.
- **Plans** follow [MONETIZATION.md §4](MONETIZATION.md#4-pricing-assumptions-validate-with-beta-users). Limits live
  in one table in code and are checked on the server, never only in the UI:

| Entitlement | Free | Pro | Premium |
| :--- | :--- | :--- | :--- |
| Watchlist symbols | 3 | 30 | 100 |
| Crypto symbols | no | no | yes |
| Scan frequency | end of day | intraday | intraday |
| Telegram alerts | no | yes | yes |
| AI audits / month | 1 | 20 | 60 |
| Signal feed | no | no | phase 4 of MONETIZATION only |

- **Downgrade:** symbols above the new limit stay visible but stop being scanned until the user removes some.

Done in phase 3 (`app/plans.py`, `app/admin.py`):

- Enforced now: watchlist size and crypto (403 with the reason and the upgrade path). A new account gets the
  default symbols its plan covers. Over-limit symbols show "paused" and the scanner skips them.
- Not enforced yet: scan frequency, Telegram and AI audits. Market data is shared and Telegram is still the
  owner's chat, so these limits come with per-user alerts and payments.
- Admins are the emails in `ADMIN_EMAILS` (role set at each sign-in). The Users tab lists every account (email,
  plan, symbol count, confirmed, joined, last sign-in), changes a plan by hand (beta users) and disables or
  enables an account; disabling signs it out at once. Admins cannot disable themselves. Limits apply only with
  `AUTH_MODE=on`.

---

## 6. Payments hook

Stripe is the source of truth for billing; our `subscriptions` row is a cache updated only by verified webhooks.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant S as Stripe
    B->>A: POST /api/billing/checkout {plan: "pro", interval: "month"}
    A->>S: create Checkout Session (mode=subscription, managed payments,<br/>client_reference_id=user id, price id)
    S-->>A: session url
    A-->>B: redirect to Stripe Checkout
    B->>S: pay (card / Apple Pay / Google Pay / Link)
    S->>A: webhook checkout.session.completed (signed)
    A->>A: verify Stripe-Signature, skip if event id already stored
    A->>A: upsert subscription, set users.plan
    S->>A: customer.subscription.updated / deleted, invoice.payment_failed
    A->>A: update status and plan
    B->>A: POST /api/billing/portal
    A-->>B: redirect to Stripe Customer Portal (change plan, cancel, payment method)
```

```mermaid
stateDiagram-v2
    [*] --> free
    free --> active: checkout completed
    active --> past_due: payment failed
    past_due --> active: payment succeeded
    past_due --> canceled: retries exhausted
    active --> canceling: cancel at period end
    canceling --> active: resumed
    canceling --> canceled: period ended
    canceled --> free: plan = free
```

- Table `stripe_events(event_id PK, type, received_at)` makes webhook handling idempotent.
- Webhook route reads the raw body and checks the signature with `STRIPE_WEBHOOK_SECRET`; no session cookie there.
- Prices (EUR, monthly + yearly) are created in the Stripe dashboard; their ids go into settings, not code.
- Products get a SaaS tax code (`txcd_10103000`, SaaS personal use) as Managed Payments requires.
- German "Kündigungsbutton" (§ 312k BGB): must work **without signing in** and lead to our own confirmation page with
  "jetzt kündigen" and an email receipt, so a link to the portal is not enough. Withdrawal button (§ 356a BGB, since
  2026-06-19) the same way: "Vertrag widerrufen", confirm step, email receipt. The 14-day right does not end when access
  starts (CJEU C-234/25), so there is no waiver to collect; ask for consent to an immediate start instead.
- All of this runs first in Stripe test mode with the Stripe CLI forwarding webhooks.

---

## 7. Per-user data

| Table | Today | After |
| :--- | :--- | :--- |
| `watchlist_items` | `symbol` is the primary key (one global list) | key `(user_id, symbol)`; scanner scans the distinct symbols of active users |
| `positions`, `target_weights`, `drawings` | global | add `user_id`, every query filtered by the current user |
| `smart_alerts` | global | `user_id` for position alerts; calendar and verdict alerts stay per symbol |
| `signals`, `strategy_alerts`, `price_bars`, `verdict_state`, `llm_usage` | per symbol | unchanged (shared) |

Migration `0004` creates the owner account (`owner@localhost`, no password, cannot sign in) and assigns every
existing row to it, so the private install keeps all data; with `AUTH_MODE=off` every request runs as the owner.
The watchlist cache is kept per user; the scanner and the warm-up use `all_symbols()`, the union of every list.

Done in phase 2 as well:

- With `AUTH_MODE=on`, signal and strategy-alert lists show only symbols on the user's own list (what others follow
  stays private). The single-user install still shows the history of removed symbols.
- Live updates (websocket) go only to the users who follow the symbol, holding alerts only to their owner.
- Telegram stays the owner's chat: it gets shared market alerts and the owner's holding alerts, never another user's.
- Someone else's position or drawing id answers 404, the same as a missing one.
- The public track record still lists every symbol any user follows.

Positions are personal financial data. The sold edition runs with `PERSONAL_ADVICE=false` (no keep/sell advice);
whether positions are offered at all there is a product decision (section 11).

---

## 8. GDPR

| Topic | Plan |
| :--- | :--- |
| Legal basis | Contract (Art. 6(1)(b)) for account and subscription; no marketing mails without separate opt-in |
| Data minimisation | Email, password hash, plan, the user's own watchlist/positions/drawings. No name or address unless billing needs it (Stripe collects that as merchant of record). Server logs keep IPs for at most 7 days. |
| Cookies | Only the strictly necessary session cookie, no analytics or tracking → no consent banner needed (§ 25(2) TDDDG). Adding analytics later changes this. |
| Right of access / portability (Art. 15, 20) | Done: Account → "Download my data", `GET /api/account/export` → one JSON file with every row that has the user's `user_id` (found by column, so new tables are included); password and token hashes are left out |
| Right to erasure (Art. 17) | Done: Account → "Delete account", `POST /api/account/delete` with the password: deletes sessions, tokens, consents and all per-user rows, then the user. Received cancellations and withdrawals stay as proof, unlinked from the account. With Stripe (phase 4) it must also cancel the subscription. |
| Rectification (Art. 16) | Change email / password in the account page |
| Processors (Art. 28) | DPA with hosting provider (EU region), Stripe, email provider. The cloud LLM receives no user data (public filings and news only). |
| Records of processing (Art. 30) | One page in the private business docs: purposes, data categories, processors, retention |
| Breach notification (Art. 33) | Report to the data-protection authority within 72 h; sessions can be revoked globally |
| Privacy policy, Impressum, AGB, risk notice | Drafts at `/legal/privacy`, `/legal/imprint`, `/legal/terms`, `/legal/risk` (`backend/app/legal/*.md`, operator from `LEGAL_NAME`, `LEGAL_ADDRESS`, `LEGAL_EMAIL`), each with a "Draft, not yet checked by a lawyer" banner. Registration stores consent to terms, privacy policy and risk notice. Final texts with the lawyer before the first paying user |
| Cancel button (§ 312k BGB) | Done: "Verträge hier kündigen" in the footer of every page and on the sign-in page, form at `/cancel` without sign-in: name, email, contract, ordinary or extraordinary (reason required), end date or earliest possible, button "jetzt kündigen". Confirmation with date and time on screen (save as file) and by email |
| Withdrawal button (§ 356a BGB) | Done: "Vertrag widerrufen", form at `/withdraw`: name, email, contract, button "Widerruf bestätigen", confirmation on screen and by email. Both are stored in `contract_notices` (migration `0017`) and listed for admins; without payments nothing changes by itself |
| Retention of notices | Privacy draft says 3 years after the year's end; no automatic purge yet |

---

## 9. Security rules

- Argon2id via `pwdlib`; rehash on login when parameters change.
- Session and email tokens: 32 random bytes (`secrets.token_urlsafe`), only their SHA-256 is stored.
- CSRF: SameSite=Lax cookie plus an `Origin` check on every non-GET request.
- Rate limits on login, register and reset (per email and per IP), generic error messages (no account enumeration).
  The counters are in memory (one uvicorn worker); move them to the database with the scan lock if workers are added.
- Without `SMTP_HOST` no mail is sent. Demo mode keeps mails in memory for the e2e tests (`/api/auth/dev-outbox`,
  demo mode only).
- `Secure` cookies and HTTPS only in production; admin routes need role `admin`.
- MFA (TOTP or passkeys) for admins first, optional for users later.
- Playwright e2e covers: register → verify → login → own watchlist isolated from a second user → logout; reset;
  plan limit hit; webhook upgrade (Stripe test events); export; delete.

---

## 10. Phases

```mermaid
flowchart LR
    P1["1. Accounts<br/>users, sessions, verify,<br/>reset, AUTH_MODE"] --> P2["2. Per-user data<br/>migration, isolation tests"]
    P2 --> P3["3. Plans and limits<br/>entitlements, admin list"]
    P3 --> P4["4. Stripe test mode<br/>checkout, webhooks, portal"]
    P4 --> P5["5. GDPR and legal<br/>export, delete, policies"]
    P5 --> P6["6. Live payments<br/>after lawyer + data licences"]
```

| Phase | Done when |
| :--- | :--- |
| 1. Accounts | e2e: register, verify, login, logout, reset; `AUTH_MODE=off` suite unchanged and green. **Done 2026-12-21** (`e2e/11-auth.spec.ts` on a second test server with `AUTH_MODE=on`) |
| 2. Per-user data | Two users never see each other's watchlist, positions or drawings (e2e). **Done 2026-12-22** (`e2e/12-per-user-data.spec.ts`) |
| 3. Plans and limits | Free user blocked at symbol 4 with an upgrade hint; admin user list. **Done 2026-12-22** (`e2e/13-plans.spec.ts`) |
| 4. Stripe test mode | Test checkout upgrades the plan; cancel and failed payment downgrade it; replayed webhooks are ignored |
| 5. GDPR and legal | Export and delete work end to end; privacy policy, Impressum, AGB, withdrawal and cancel buttons reviewed. **Built 2026-12-26** (`e2e/14-legal.spec.ts`); the lawyer review is still open |
| 6. Live payments | ROADMAP monetization steps 5 (legal check) and 6 (data licences) done |

Phases 1–5 can be built now; only phase 6 waits on the legal and data-licence steps in [ROADMAP.md](ROADMAP.md#monetization-path).

---

## 11. Open points

- Stripe approval for Managed Payments with this product (ask before phase 4 goes live). Access may still be
  invite or waitlist based: request it early.
- Transactional email provider (EU-hosted) and sender domain.
- Production hosting (EU region) for a multi-user install; the PC install stays private.
- Offer the Portfolio (positions) tab in the sold edition or not.
- Exchange-data display licences per paying user (MONETIZATION §2) decide whether Free can show live prices.

---

## Sources

- FastAPI security tutorial (PyJWT, `pwdlib[argon2]`): https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/
- fastapi-users maintenance-mode notice: https://pypi.org/project/fastapi-users/
- Open-source identity providers compared (vendor-written): https://www.authgear.com/post/best-open-source-identity-providers
- Django 6.1 release: https://www.djangoproject.com/weblog/2026/aug/05/django-61-released/
- Stripe Managed Payments, how it works: https://docs.stripe.com/payments/managed-payments/how-it-works
- Stripe Managed Payments eligibility (countries, tax codes): https://docs.stripe.com/payments/managed-payments/eligibility
- Stripe Managed Payments pricing: https://support.stripe.com/questions/managed-payments-pricing
- Stripe restricted businesses: https://stripe.com/legal/restricted-businesses
- Paddle acceptable use policy: https://paddle.com/support/aup/
- Lemon Squeezy shutdown: https://www.lemonsqueezy.com/blog/2026-update
