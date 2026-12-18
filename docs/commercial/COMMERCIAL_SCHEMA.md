# Fleet Forecast — Commercial Schema

The plan for turning Fleet Forecast into a product that airlines and lessors rent. It covers the
offer, pricing, AI usage and billing, hosting and certification, moving to Azure / AWS, and
automatic invoice intake.

This is separate from the technical master schema (`docs/data-platform/SCHEMA.md`), which records
every detail of how the app is built. This document records **business decisions**; when one
becomes code, the master schema describes the code.

Status: draft v0.1 — 2026-12-18. Figures are approximate list prices as known on this date. Check
them before deciding or quoting a customer.

---

## 1. The product

| Item | Decision / proposal |
|---|---|
| What it is | Fleet technical + financial forecasting for airlines and lessors: utilisation, shop-visit projection, maintenance reserves, EOL, rent, lease manager, cash flows, invoice controlling with Claude |
| Customer | An airline or lessor = one **workspace** (tenant). Users belong to a workspace with roles |
| Delivery | SaaS (hosted by us). Later, optional dedicated installation for large customers (§6) |
| Data separation | Already built: each workspace's rows carry a tenant id and database rules (row-level security) stop one workspace from seeing another's |

### Key differentiators
1. **Contract → lease in minutes**: upload a new lease or amendment; Claude, which knows how the
   app is filled, prepares the whole lease (asset, engines, rent, MR / EOL rates and matrices,
   escalation, adjustments, periods, terms); the user checks a full preview and saves (plan §15).
   Replaces days of manual set-up per lease — the headline of every demo.
2. **Invoice controlling with Claude**: lessor invoices read, matched to the lease, differences
   explained, month-close reminders.
3. **Technical + financial in one model**: utilisation → shop visits → reserves → cash flows.

### Roles (to build)
| Role | Can |
|---|---|
| Owner | Everything, billing, AI settings, erase workspace |
| Admin | Users, settings, all data |
| Editor | Edit data, upload, assign invoice lines |
| Approver | Approve / reject invoices (separate from Editor = four-eyes control) |
| Viewer | Read and export only |

---

## 2. Plans and pricing (proposal — to validate with first customers)

Market reference: fleet / lease management software for airlines typically sells around
$1k–5k+ per month per customer depending on fleet size.

| Plan | For | Proposed price | Included |
|---|---|---|---|
| Pilot | First 1–3 airlines, 3–6 months | Free or reduced, in exchange for feedback | Full app, up to 30 aircraft, 100 invoices / month |
| Standard | Airline up to ~30 aircraft | ~$1,500 / month | 5 users, 200 invoices read / month, email notifications |
| Professional | Up to ~100 aircraft | ~$3,500 / month | 15 users, 600 invoices / month, SSO, Copilot / Claude connector, own-AI option |
| Enterprise | Large airlines, lessors | Quote ($6k+ / month) | Unlimited users, dedicated installation option, data residency, SLA, own cloud |

Extras: invoices over the plan limit (e.g. $0.50 each — cost to us ~$0.02–0.05), onboarding
(data load from their Excel files), custom lease mechanisms.

Annual contracts preferred (airline procurement buys yearly).

---

## 3. AI usage and billing

### 3.1 What Claude costs us
- Invoice reading uses **Claude Sonnet 5.5**: $2 per million input tokens, $10 per million output
  tokens (Anthropic list price, Nov 2026).
- Typical 2-page lessor invoice ≈ 5–10k tokens in, 1–2k out → **≈ $0.02–0.05 per invoice**. Long
  or scanned invoices cost a few times more.
- Anthropic bills one monthly total per account; it does not split by our customer.

### 3.2 Usage counter (plan §11)
- Every Claude call saves: workspace, user, purpose (invoice reading / search question), document,
  tokens in / out, cost in $, time. A re-read of the same file is marked as a repeat.
- **Settings → Usage**: invoices read this month, Claude cost, chart by month, export.
- **Our admin page**: usage of every workspace, for billing and margin.
- Plan limits: bell note at 80 %; above 100 % either continue and bill extra, or pause until next
  month (policy per plan).
- Monthly check: our total = Anthropic's cost report for the key (Usage and Cost API / Console).

### 3.3 Customer's own AI (plan §12)
Workspace setting, chosen by the Owner / Admin:

| Choice | Customer enters | Who pays the AI |
|---|---|---|
| App's AI (default) | nothing | us → billed through the plan |
| Own Anthropic key | API key | the customer, directly to Anthropic |
| Claude on Microsoft Azure (Foundry) | Azure endpoint + key | the customer, through Azure |
| Claude on Amazon Bedrock | AWS account access | the customer, through AWS |
| Claude on Google Cloud (Vertex) | Google project | the customer, through Google |

- Keys typed by the customer's admin in the app, stored encrypted, never shown again or sent to the
  browser; Test connection button. We never handle customer keys by hand.
- The usage counter keeps counting (customer sees its own volumes).
- GPT / Microsoft models for invoice reading: only on request, after a test set of real invoices
  proves equal accuracy (the matching logic is tuned on Claude).

### 3.4 Connector for Copilot and Claude (plan §13)
- A secure connector (MCP standard, supported by Copilot and Claude) so users can ask their own
  assistant about their data: balances, missing invoices, cash-flow exports.
- Uses the user's own login; sees only that workspace; read-only first, actions later with
  confirmation.

### 3.5 Customer tagging at Anthropic ("user profiles")
Before real customers: tag each Claude call with the customer (Anthropic user profiles). No billing
effect; if one customer misused the service, Anthropic can act on that customer alone instead of
the whole account.

---

## 4. Hosting phases and running cost

| Phase | Setup | Approx. cost / month |
|---|---|---|
| Today (development) | Vercel free/hobby, Render free, Supabase free | ~$0 — sleeps, outages (e.g. Render free-tier outage 2026-12-18) |
| 1. Pilot (1–3 airlines) | Vercel Pro, Render Standard ×2, Supabase Pro + backups, Resend, Sentry, EU region (Frankfurt) | ~$150–400 + Claude usage |
| 2. Commercial (~10+ airlines) | Supabase Team (SOC 2 report, SSO), Render Pro or containers on AWS/Azure, Redis | ~$1–2k |
| 3. Enterprise | AWS or Azure, optional dedicated installation per customer | ~$3–10k+ and part-time DevOps |

Technical must-do before more than one backend server: move each user's open data out of the
server's memory into a shared cache (Redis) or make the backend stateless; run heavy fleet
calculations as background jobs. ~1–2 weeks.

---

## 5. Trust, security, certification

| Item | Why | Approx. cost |
|---|---|---|
| SOC 2 Type II (or ISO 27001) | Airline procurement asks for it | Compliance tool (Vanta / Drata) $10–25k / yr + audit $15–40k |
| Penetration test | Yearly, and before first enterprise deal | $5–20k |
| GDPR: EU hosting, data processing agreement, sub-processor list | EU airlines | Legal template ~$2–5k |
| SSO (Microsoft Entra / Okta) for customer users | Airlines use company accounts | Supabase Team / or build on Entra |
| Backups with point-in-time restore, audit log, uptime SLA (99.5–99.9 %) | Contract terms | In hosting cost |
| Insurance (cyber / professional liability) | Contract terms | ~$2–6k / yr |

First-year certification budget: ~$40–80k. Start SOC 2 preparation during the pilot.

---

## 6. Moving to Azure or AWS

### 6.1 When
Only when a customer requires it (own-cloud policy, Microsoft / AWS contract, data residency), or
when Phase 2 volumes justify it. Nothing in the product changes for the user.

### 6.2 What maps where

| Today | Azure | AWS |
|---|---|---|
| Website (Vercel) | Azure Static Web Apps | CloudFront + S3 (or Amplify) |
| Backend (Render, FastAPI) | Azure Container Apps | ECS Fargate or App Runner |
| Database (Supabase Postgres) | Azure Database for PostgreSQL – Flexible Server | RDS / Aurora PostgreSQL |
| Sign-in (Supabase Auth) | Microsoft Entra ID (External ID) | Cognito |
| Files (Supabase Storage) | Blob Storage | S3 |
| Secrets | Key Vault | Secrets Manager |
| Claude | Claude in Microsoft Foundry | Amazon Bedrock or Claude Platform on AWS |
| Email | Azure Communication Services | SES |
| Scheduled jobs | Container Apps jobs | EventBridge Scheduler |
| Monitoring | Application Insights | CloudWatch |

### 6.3 Complexity
- **Easy parts:** website, backend container, files, secrets, email, Claude (same code, different
  client class).
- **Hard part: leaving Supabase.** The app relies on Supabase sign-in and on Supabase database rules
  that use the signed-in user (row-level security). Moving means re-doing sign-in (Entra / Cognito)
  and re-creating the tenant rules on plain Postgres. Data itself moves with a standard Postgres
  dump / restore.
- **Middle path:** Supabase itself runs on AWS; it can be placed in the EU (Frankfurt) region, and
  Supabase offers dedicated / enterprise setups. This covers many "must be on AWS in the EU"
  requests without a rebuild. Azure-only customers need the full move.

| Target | Effort (engineering) | Monthly running cost (small production) |
|---|---|---|
| Supabase EU + Render/containers (middle path) | days | ~$300–1,000 |
| AWS full move | ~4–8 weeks | ~$400–1,500 |
| Azure full move | ~5–9 weeks (Entra sign-in is the larger change) | ~$400–1,500 |
| Dedicated installation per enterprise customer | +1–2 weeks each once automated | ~$500–2,000 per customer (usually charged to them) |

### 6.4 Could Claude run the migration?
- **Yes for most of the engineering:** Claude (Claude Code) can write the infrastructure as code
  (Terraform for AWS, Bicep or Terraform for Azure), the Dockerfiles, the deployment pipelines, the
  sign-in rewrite, the database rules, the data migration scripts and the runbook, and test them
  against a staging copy.
- **A person must:** open the cloud accounts and set billing; create and hold the credentials (Claude
  never handles passwords or keys); approve each production step; do the final switch-over with
  Claude guiding; be reachable if something fails at night (on-call). For enterprise customers, a
  part-time DevOps engineer or a cloud partner is advisable.
- Realistic split: Claude ~70–80 % of the build work; a person for accounts, approvals, cutover and
  operations.

---

## 7. Automatic invoice intake from an inbox (later)

Today: upload by hand (global "Upload invoice" or per lease). Later, two ways, both ending in the
same Invoice Controlling review — **never auto-approved**:

| Way | How it works | Effort |
|---|---|---|
| A. Forwarding address (recommended first) | Each workspace gets its own address (e.g. `invoices-<workspace>@in.fleetforecast…`). The airline forwards lessor invoices, or sets a mailbox rule to forward them. An email service (Resend / Postmark / SendGrid inbound) passes the email to the app | ~1–2 weeks |
| B. Connect a mailbox | The airline's admin connects a shared mailbox (Microsoft 365 via Microsoft Graph, or Gmail) with sign-in consent; the app reads only one folder or chosen senders | ~3–4 weeks + Microsoft / Google app review |

Rules for both:
- Only PDF / image attachments; allow-list of sender domains per workspace (lessors); everything
  else goes to a quarantine list.
- Same file twice → recognised by its fingerprint, not read again (already built for uploads).
- Claude reads it → asset / lease recognised (plan §8) → lines matched (plan §7) → **To review**,
  bell note, and email summary.
- The original email (sender, subject, date) is kept with the invoice in Documents → Invoices.
- Counts in the usage counter like an upload.

---

## 7a. Data levels and onboarding

Many airlines cannot give full maintenance status on day one. The product must sell at every level:

| Level | Customer provides | Value |
|---|---|---|
| 1. Contracts | Lease PDFs (Claude reads them) | Rent / MR rates, escalation reminders, **invoice controlling**, actual cash flows, month-close estimates |
| 2. + Utilisation | Monthly FH / FC per aircraft (already reported to lessors) | MR estimates, invoice quantity checks, projected MR paid, reserve balances |
| 3. + Fleet status | TSN / CSN, last shop visits per engine / APU / LLP | Shop-visit projection, claims, event costs, EOL, full projected cash flow |

Sales message: **"Start with your contracts and invoices; the forecast grows as your data does."**
Level 1 alone justifies the subscription through invoice controlling.

Where missing data usually is: MR invoices (FH / FC per engine, sometimes TSN / CSN); monthly
utilisation and status reports sent to lessors; delivery / redelivery and shop-visit reports; the
airline's maintenance system (one-off export); the lessor's technical status report.

Product support (plan §14): data completeness checklist per aircraft, "Assumed status" entries
clearly marked, utilisation rebuilt from past MR invoices, Claude-read status documents with user
review.

**Onboarding service** (paid, separate from the subscription): we load contracts, invoices and
status documents with Claude, the customer reviews, then we reconcile 2–3 aircraft against their own
Excel model.

| Package | Scope | Proposed price |
|---|---|---|
| Starter | Up to 10 aircraft, Level 1–2 | €3–5k one-off |
| Full | Up to 30 aircraft, Level 1–3, reconciliation of 2–3 aircraft | €8–15k one-off |
| Large | 30+ aircraft | Quote |

In the pilot, onboarding is included (and is the accuracy proof).

## 7b. Vision: Fleet Planning (network → aircraft → engines → cash)

Long-term direction, after paying customers on the current product. Today the user types future
utilisation; in Fleet Planning the **network plan decides utilisation**, and the app helps decide how
many aircraft, which ones, and when to extend, return, add or send to the shop.

### Chain
Network plan → aircraft needed per season (incl. spares and maintenance downtime) → which aircraft
flies what (rotations / tail assignment) → FH, FC, FH/FC ratio, derate per aircraft per month →
existing engine (shop visits, LLPs, MR matrix rates, reserves, EOL, cash) → decisions.

### Modules and how each is built
| # | Module | How it would be built | Needs |
|---|---|---|---|
| 1 | Network plan | Import the airline's schedule (SSIM file, IATA standard) or a simple route list (origin, destination, weekly frequency, block time, season, aircraft type); store per scenario | SSIM parser; route / season tables; airport list |
| 2 | Utilisation forecast | Per type and month: FH = Σ frequency × block time, FC = Σ frequency; spread over the aircraft of that type (equal first, then by rotation); FH/FC ratio from stage length; derate from airport elevation / temperature / runway (rule table per airport, user-editable) | Block times; airport data (elevation, typical temperature); derate rules per airport and season |
| 3 | Fleet requirement | Aircraft needed = flying hours per day ÷ achievable utilisation per aircraft + spare ratio + aircraft in checks / shop visits that month (from the existing projection); gap / surplus per month | Turnaround times, curfews, utilisation limits, spare policy |
| 4 | Tail assignment & rotations | Optimisation (Google OR-Tools / MIP solver): assign rotations to tails respecting maintenance slots, base, ETOPS / range, and balancing engine life | Solver service (background jobs); maintenance slot calendar; constraints per tail |
| 5 | Scenarios | Copy of the plan + fleet + leases per scenario ("Summer 2028 + DXB 3×daily", "Return MSN 1234 in 2027"); results side by side: aircraft needed, shop visits, MR, EOL, rent, total cash | Scenario versioning in the database; comparison screen |
| 6 | Maintenance planning | Shop visits and checks moved into low season; engine swaps between aircraft to avoid two visits together; redelivery condition check at return | Shop-slot capacity / TAT, swap costs |
| 7 | Decision support | Extend vs return (EOL, return costs, replacement aircraft cost); best shop-visit timing; cost per FH per aircraft | Market lease rates (Market Intelligence section), return-condition costs |

### Who does what
- **Exact numbers**: deterministic calculation + solver (repeatable, auditable).
- **Claude**: builds scenarios from a plain question ("3 daily to Dubai from summer 2028"), reads
  schedule files / documents, explains results and differences between scenarios.
- **Existing engine**: turns utilisation into maintenance and money (unchanged).

### Data the airline provides / we license
- Network plan and block times — from its network / commercial planning department (SSIM).
- Fleet constraints — maintenance planning (check intervals, slots, bases).
- Optional licensed data: schedules and block times (OAG / Cirium), airport data, market lease rates.

### Team and effort (estimate)
| Phase | Scope | Effort |
|---|---|---|
| A | Route list → utilisation forecast per type / aircraft feeding the existing engine | ~4–6 weeks |
| B | Fleet requirement + scenarios + comparison | ~2–3 months |
| C | Tail assignment, maintenance timing, optimisation | ~3–6 months; an operations-research specialist (part-time) advisable |
Plus: background job runner (Phase 2 hosting), scenario storage, SSIM import, airport data.

### Running live (continuous, with new input)
The plan is not a one-off study: it re-runs by itself whenever new input arrives.

| Input (feed) | Source | Frequency | What it updates |
|---|---|---|---|
| Actual flights (block-off / on, FH, FC per tail) | Airline ops system (e.g. AIMS, Sabre, Lufthansa Systems NetLine) export / API; flight tracking data (ADS-B, licensed) as fallback | Daily or per flight | Actual utilisation, TSN / CSN per engine and APU, MR estimates, invoice checks |
| Engine / APU status, removals, installations, findings | Maintenance system (AMOS, TRAX, Ramco …) export / API | Daily | Components, Unit_Movements, status → shop-visit projection |
| Schedule changes (new routes, frequencies, aircraft swaps) | Network planning SSIM updates | Weekly / per season | Utilisation forecast, aircraft needed, scenarios |
| Engine health (EGT margin, trend) — later | OEM / engine monitoring | Weekly | Shop-visit timing (condition-based, not only life-based) |
| Lessor invoices, contracts | Inbox intake (§7) | As received | Rates, invoices, cash |

How it works:
- **Connectors** per source (file drop, SFTP, API) run as background jobs; each import is checked
  (unknown tail / serial, gaps, jumps) and lands in a review queue only when something is odd.
- **Event-driven recalculation**: new input → only the affected aircraft / engines are recalculated
  (projection, reserves, cash, aircraft needed), with a history of every run ("forecast as of").
- **Plan vs actual**: utilisation planned vs flown, shop-visit date drift, MR paid vs forecast,
  aircraft needed vs available — per day / month.
- **Alerts** (bell + daily email, §10 of the build plan): "ESN V13103 shop visit moved 4 months
  earlier", "Summer 2028: short 1 A321neo", "Utilisation 12 % above lease assumption — MR rate
  band changes", "Lease 3714 extension decision due in 90 days".
- **Live dashboard**: fleet now (where each aircraft and engine is, hours to next limit), next 24
  months of events, cash and reserves.

Needs: integration work per customer system (the main cost: ~1–4 weeks per source, standard
connectors reused across customers), background job platform and queue (Phase 2+ hosting),
data-quality rules, audit of every automatic update, customer IT approval for data access.

### Commercial
- New tier **Fleet Planning** (~2–3× Professional), sold to network / fleet planning as well as finance.
- Edge over specialist tools (e.g. Lufthansa Systems, Sabre): one model from network to engines to
  lease cash, in one product.
- Validate with a pilot airline's real summer / winter plan before building Phase C.

## 8. Open business decisions
1. Pilot customers and pilot terms.
2. Plan prices and invoice limits (§2).
3. Over-limit policy: bill extra or pause (§3.2).
4. Start SOC 2 preparation in the pilot: yes / no, and which tool.
5. Default hosting region: EU (Frankfurt) recommended.
6. Company entity, contracts (MSA, DPA, SLA), insurance.

## 9. Change log
| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-18 | First draft: product, plans, AI billing, own AI, connector, hosting, certification, Azure / AWS, inbox intake |
| 0.2 | 2026-12-18 | §7a data levels and paid onboarding service |
| 0.3 | 2026-12-18 | Key differentiators: contract → lease with Claude |
| 0.4 | 2026-12-18 | §7b Vision: Fleet Planning |
| 0.5 | 2026-12-18 | §7b running live with feeds |
