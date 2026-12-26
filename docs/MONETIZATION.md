# Traderz — Monetization Plan

> Not legal advice. Regulatory notes are a research summary (checked 2026-12-22) to prepare a meeting with a
> lawyer specialised in banking and capital markets law (Fachanwalt für Bank- und Kapitalmarktrecht).
> Get that check **before** taking the first paying customer.

---

## Contents

1. [Recommendation](#1-recommendation)
2. [Regulatory map (EU / Germany)](#2-regulatory-map-eu--germany)
3. [Revenue streams](#3-revenue-streams-ranked-by-riskeffort)
4. [Pricing](#4-pricing-assumptions-validate-with-beta-users)
5. [Go-to-market](#5-go-to-market)
6. [MAR disclosure template](#6-mar-disclosure-template-per-published-signal)
7. [Sources](#sources)

---

## 1. Recommendation

Sell the **same rule-based recommendations to every customer**, with the MAR disclosures and a BaFin notification
(§ 86 WpHG) **before the first paying customer**. The app sets the rules and names a verdict per asset, so it is not a
tool where the user sets the rules, and "not investment advice" does not change that. Nothing personal: no licence is
expected as long as no output depends on the customer's situation. Never run copy trading or execute trades for
customers. The lawyer has to confirm this reading.

Order: build and use privately (3–6 months) → public track record → legal check and BaFin notification → licensed data →
closed beta → paid product.

```mermaid
flowchart LR
    A["Private use<br/>3–6 months"] --> B["Public track record"] --> C["Legal check<br/>BaFin notification"] --> D["Licensed data<br/>closed beta"] --> E["Paid product"]
```

---

## 2. Regulatory map (EU / Germany)

| What you offer | Likely classification | Consequence |
| :--- | :--- | :--- |
| Tool where the user sets own rules and gets computed results | Software / information tool | Lowest risk, but **not what the app does today** (fixed rules). Still needs disclaimers, consumer-law basics, data licences. |
| Same signals published to all subscribers (newsletter, Telegram channel, dashboard feed) naming specific stocks/ETFs | **Investment recommendation** under MAR Art. 20 | Disclosures per Delegated Reg. (EU) 2016/958 on every signal: who produced it, date/time, facts vs opinion, method, time horizon, risk warning, conflicts of interest (own positions). BaFin says signal providers must also **notify BaFin under § 86 WpHG**. |
| Signal tailored to the user's situation or presented as suitable for them (e.g. "buy 37 shares" computed from their account and risk profile) | **Investment advice** (Anlageberatung) | Needs a BaFin licence (§ 32 KWG / WpIG). Unlicensed advice is a criminal offence (§ 54 KWG, § 82 WpIG). |
| Auto-execution or copy trading on customer accounts | Portfolio management / investment brokerage | Licence required. BaFin attributes the signal provider's decisions to the platform. **Out of scope.** |
| Crypto signals | MiCA: "advice on crypto-assets" is a CASP service needing authorisation. Germany's transition ended 31 Dec 2025 (KMAG § 50). ESMA says MiCA advice is interpreted like MiFID II advice. | Public, non-personal crypto signals are probably not "advice", but this is **unverified** → part of the lawyer check. |

```mermaid
flowchart TD
    Q1{"Does the user set the rules<br/>and get computed results?"} -- yes --> T1["Software tool<br/>disclaimers, consumer law, data licences"]
    Q1 -- no --> Q2{"Same named-symbol signal<br/>for every subscriber?"}
    Q2 -- yes --> T2["Investment recommendation (MAR Art. 20)<br/>disclosures + BaFin notice § 86 WpHG"]
    Q2 -- no --> Q3{"Tailored to the user's account<br/>or presented as suitable?"}
    Q3 -- yes --> T3["Investment advice<br/>BaFin licence required"]
    Q3 -- no --> Q4{"Orders on customer accounts<br/>or copy trading?"}
    Q4 -- yes --> T4["Portfolio management / brokerage<br/>out of scope"]
```

### Design rules that follow from this

1. **No personalisation in the paid product** until licensed: same signal for everyone, no account-based share
   counts in signals. The position-size calculator stays a generic tool where the user enters their own numbers.
   Set `PERSONAL_ADVICE=false` in such an edition: it hides keep/sell advice, exit plans, rebalancing amounts and
   all alerts about the user's own holdings, and the
   spoken summary says "the rules say …" without the user's position. Ask the lawyer whether a spoken buy or sell on a
   named asset is an investment recommendation.
2. **MAR disclosure block** auto-appended to every published signal (template in section 6).
3. **Disclose own positions** in recommended symbols (conflict of interest). For crypto too: profiting from a published
   opinion on a coin you hold without disclosing it is market manipulation (MiCA Art. 91(3)(c)).
4. **No broker execution for users.** Alpaca paper trading stays a personal feature.
5. **No performance promises.** Show the full, unedited track record including losses. BaFin actively warns about
   "AI trading" scams, so radical transparency is also the main sales argument.

### Other obligations

- **Data licences:** yfinance, Kraken, Alpaca and Finnhub's self-serve plans may not be shown to customers, beta testers
  included. Best plan found (2026-12-22): **Twelve Data Venture, from $149/month**, external display with attribution, US
  stocks, funds and crypto. Open: US equities display add-on ($2,400/year), approval for Xetra prices. Alternative:
  Massive Stocks Business, $2,499/month, US only. Leave out Xetra funds, `^GSPC` (S&P licence) and headlines at first.
  The news-site feeds and company channels are for personal reading only and are off with `AUTH_MODE=on`; SEC filings may be shown.
- **Consumer law (B2C, EU):** Impressum, AGB, 14-day withdrawal right. A subscription is a digital service, so the right
  does **not** end when access starts (CJEU C-234/25, 2026-07-09): no waiver, but a pro-rata charge if the customer asked
  for an immediate start. Withdrawal button (§ 356a BGB, since 2026-06-19) and cancel button (§ 312k BGB), the latter
  usable without signing in. Both are built (2026-12-26, [USER_MANAGEMENT.md](USER_MANAGEMENT.md) §8), with draft
  imprint, terms, privacy policy and risk notice for the lawyer to check.
- **GDPR:** privacy policy, DPA with hosting/payment/LLM providers; don't send user data to the cloud LLM (it only needs public filings and news).
- **Tax:** business registration (Gewerbe), VAT; EU B2C digital services → VAT of the customer's country via OSS.
- **Trademark:** check "Traderz" availability before branding spend.

---

## 3. Revenue streams (ranked by risk/effort)

| # | Stream | Model | Regulatory risk |
| :--- | :--- | :--- | :--- |
| 1 | **Traderz Tool (SaaS)** | Monthly subscription for screener, playbook engine, alerts, narrative audits on user's own watchlist | Medium: its verdicts are recommendations (after legal check + BaFin notification) |
| 2 | **Narrative-audit reports** | Per-report or credit packs: "10-K / earnings call forensic audit" for any ticker | Low–medium (analysis, not a buy/sell call) |
| 3 | **Education** | Course/e-book on the playbook + backtest results | Low |
| 4 | **Published signal feed** | Premium tier with the same MAR disclosures | Medium (after legal check + BaFin notification) |
| 5 | **Affiliate** | Broker / data-vendor referral links | Low (disclose as conflict of interest) |
| — | Copy trading, managed accounts, personalised advice | — | Licence required → not offered |

---

## 4. Pricing (assumptions, validate with beta users)

| Tier | Price | Includes |
| :--- | :--- | :--- |
| Free | €0 | 3 symbols, end-of-day scans, public track record, 1 audit/month |
| Pro | €29/mo (€290/yr) | 30 symbols, intraday scans, Telegram alerts, 20 audits/month |
| Premium | €69/mo (€690/yr) | 100 symbols incl. crypto, 60 audits/month, signal feed (phase 4 only) |
| Audit credits | €3–5 per 10-K audit | Pay-as-you-go |

### Unit economics (verify)

- Default news check is rule-based (word lists + price/volume): no running cost. Optional cloud LLM audit (Opus 5.5): 10-K audit ≈ $0.38; news/8-K audit ≈ $0.10 → Pro worst case 20 × $0.38 ≈ $7.60/user/month
  (GPT-6.3 Astra roughly doubles this).
  Cache audits per filing and share them across users: one 10-K audit serves every subscriber → real cost per user falls with scale.
- Local model: electricity only, but a single RTX 5090 does not scale to many users. For >~50 active users, budget
  a hosted inference endpoint or route triage to a cheap cloud model.
- **Largest unknown: commercial data licences.** They can exceed all other costs. Price only after quotes.

Break-even example (assumption: €600/month fixed for data + hosting + tools): ~25 Pro subscribers.

---

## 5. Go-to-market

1. **Private phase (now → +3–6 months):** run shadow mode + paper trading; publish weekly results publicly (X/Reddit/blog) as education, no paid offer.
2. **Track record page:** every signal timestamped before the move, auto-graded by the outcome tracker. This is the moat.
3. **Legal check** (budget assumption: €1.5–4k for an initial opinion) → then the BaFin § 86 WpHG notification,
   before the beta if the lawyer says a free beta counts.
4. **Closed beta:** 20–50 users, free, collect feedback on pricing.
5. **Launch Pro**, add Premium signal feed only if track record holds.
6. **Channels:** content on the narrative-audit feature (unique angle: "what management said vs what the filing shows"), German-speaking trading communities, YouTube walkthroughs.

KPIs: free→paid conversion, monthly churn, audits per user, LLM cost per user, signal expectancy (R).

---

## 6. MAR disclosure template (per published signal)

```text
Investment recommendation by <Name/Company>, <role>, produced <YYYY-MM-DD HH:MM CET>, first published <...>.
Method: rule-based technical playbook (Traderz v<x>) + AI narrative audit (opinion, not fact). Facts and
opinions are marked separately. Time horizon: <intraday / swing, days>. Risk: you can lose your entire stake.
Past performance does not indicate future results. Conflicts of interest: author holds <no / long / short>
position in <TICKER>. This is not personal investment advice and does not consider your financial situation.
Update policy: <...>. Full methodology and track record: <URL>.
```

---

## Sources

- BaFin, robo-advice / signal and copy-trading models: https://bafin.de/EN/Aufsicht/FinTech/Geschaeftsmodelle/BeratungsHandelssysteme/BeratungsHandelssysteme_node_en.html
- BaFin investment-advice guidance incl. finfluencers (summary): https://www.gvw.com/aktuelles/blog/detail/aktualisiertes-merkblatt-der-bafin-zur-anlageberatung-und-einordnung-von-finfluencern
- ESMA, investment recommendations on social media (MAR): https://www.esma.europa.eu/node/207211
- ESMA MiCA Q&A on crypto advice vs MiFID II: https://www.esma.europa.eu/node/217075
- Germany MiCA transition end: https://cryptoticker.io/en/crypto-license-germany-mica-bafin/
- Finnhub terms summary: https://apicostcalc.com/finnhub.html (third-party; confirm on finnhub.io/pricing)
- § 86 WpHG notification: https://www.gesetze-im-internet.de/wphg/__86.html
- Delegated Regulation (EU) 2016/958, disclosures: https://eur-lex.europa.eu/eli/reg_del/2016/958/oj/eng
- MiCA Art. 91: https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-91-prohibition-market-manipulation
- CJEU C-234/25, withdrawal from streaming subscriptions: https://itmr-legal.de/urteile/eugh-2026-07-09-c-234-25
- Withdrawal button: https://www.ihk.de/osnabrueck/recht-und-fair-play/recht/internetrecht/widerrufsbutton-ab-juni-2026-6975440
- Twelve Data business plans and usage rules: https://twelvedata.com/pricing-business, https://support.twelvedata.com/en/articles/18932660-how-you-can-use-the-data
- Massive business plan: https://massive.com/business-stocks
