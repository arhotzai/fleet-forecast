# FLEET FORECAST — MASTER SCHEMA (rebuild-grade specification)

Version: v1.18 (2026-12-18). v1.0 was the first full write; v1.1 added turnaround time (TAT) and
downtime, the once-a-year LLP catalogue escalation and the ⓘ hover help; v1.2 added the TAT
round-2 rules (claims at redelivery, one downtime per visit, LLP TAT, calendar from release,
overlaps counted once), the hover help on the My Database upload tabs, Special provisions and
Reserves & claims, and the open findings of the product review (§B11); v1.3 added the claim checks
(F10: Max claimable, warnings C1–C8, §B5.12, `GET /db/claims/check`, the Add a claim check box),
combined-rate visits back after redelivery claimed at redelivery, and the "Provision" hover fix;
v1.4 adds the rent schedule (rent steps from a date, `POST/DELETE /db/leases/{id}/rent-steps`,
§B5.8.1, Lease overview "Edit" and "Rent schedule"), rate-card years shown from their escalation
date (§B5.13), the "Amend" action on rates, engine / APU serials on the maintenance chips, the
claim-form Currency field and the in-month balance fix of the claim check; v1.5 adds the rent
fallback to the Fleet record when the lease has no rent (Rent schedule, Overview header, Period 1
written by the first rent step), period-specific rates following rent steps, Fleet rent saved as
a number by Edit details, the Overview Status worked out from today, and the Lease Manager visual
polish (scoped `.lm` CSS); v1.6 adds the forecast's use of the Fleet record's rent when the
lease has none (loader, INFO issue), Rate_History rows of a removed rent step moving to the
period it joins (§B5.8.1), how an amended single rate escalates (§B5.3) and the Amend "Current
rate" hint; v1.7 adds the all-units rate of an event not projected on the aircraft (charged on
the installed engines / APU of the event's kind, §B5.4), the Reserves all-units item leaving out
units with their own item (§B6.3), the all-units row naming its serials (§B7.5) and the test of
the amended-rate escalation (§B5.3); v1.8 adds the reserve-balance form that edits the latest
entered balance, lists every entry ("used" / "history") with remove, and offers "Add as a newer
statement" (§B7.5); v1.9 adds the Event_Costs sheet (shop-visit cost per unit kind / type /
event with a yearly escalation, §B3.2, §B5.14, migration `20261217000100_event_costs.sql` not yet
run on the live database), its use in MR claims after Event_History and the lease's own cost
(§B5.4), the My Database Events tab with the sub-tabs "Events" / "Event costs" (§B7.4, §B7.6), the
Postgres table names written as the code builds them (§B3.1), and the planned Cash Flows rebuild
and Invoice Controlling tab (§B12, not built yet); v1.10 adds the backend of the cash flow by asset
(`financial/cashflow_asset.py`, routes `GET /finance/cashflows/assets`, `/finance/cashflows/asset`,
`/finance/cashflows/asset/export`, §B5.15, §B6.2) and the engine changes that apply to every run:
one shop visit per unit and date (projection and Event_History), claims in the return month of
every visit (Event_History too), visit cost priced at the visit start, entered balances that
reset the running balance from their own date (also after As_Of_Date, flag `balance_entered`),
a ledger that replaces only its own month and reserve, approved invoice lines applied in the
per-asset runs, the Gap line and the `no_utilisation` flag (§B5.1, §B5.4, §B5.5, §B5.14); v1.11
adds the rebuilt Cash Flows page (frontend 964445f, §B7.7): asset kind and asset picker, modes
Actual / Actual & projected / Projected, From / To with quick picks, Event / Asset / serial filters
and rate chips, KPI strip with "Checked: X of Y months", the cash, reserve-balance and utilisation
charts, the Monthly table with Approved / Estimate · not checked yet / Projected markers, Shop
visits, Notes, the filtered Lines table, Excel / CSV export, the Cash Flows hover texts (§B7.6) and
the on-screen wording rule (§B9); v1.12 adds the Lease Manager tabs Overview, Rates, Engines & APU,
Reserves & claims, Terms (was "Special provisions"), Documents, the "Replace engine / APU" form on
the Overview (`ReplaceUnit.tsx`, frontend 06a770d, §B7.5, §B7.6) and the planned Invoice
Controlling additions of plan §5–§8 (accounting close, credit notes and duplicates, Documents
Contracts / Invoices tabs, Find invoices placement; §B12, not built); v1.13 adds the **backend** of
Invoice Controlling (backend 8480c71: `financial/invoice_control.py`, `financial/accounting_close.py`,
routes `/db/invoice-control/*`, filters on `GET /documents`, the bell kinds `invoice_not_received` and
`month_close_due`, Config `Close_Working_Day` / `Close_Reminder_Working_Days`, sheet
`Accounting_Calendar` with migration `20261217000200_accounting_calendar.sql` not yet run on the
live database; §B3, §B5.16, §B5.17, §B6.3; the frontend is still in progress, §B12) and the
cash-flow review fixes (installed units fly with their aircraft in the technical projection too,
APU hours for APU_HR rates, shop days off inherited history, no "ratio undefined" on FLAT / APU_HR
rates, `missing_status.details`, totals before the rate filter, new keys `hidden_rates`,
`utilisation`, `end_of_lease`, `lines.period_no`, `visits.claim_date`, notes in screen words, the
four-sheet Excel export, the `GET /finance/methods` import fix; §B4.1, §B5.1, §B5.4, §B5.15);
v1.14 adds the **frontend** of Invoice Controlling (frontend 30c95bc, §B7.8): the Lease Manager
tab "Invoice Controlling" (`?tab=invoices`) with Monthly board / Find invoices / Estimates for
close, the review drawer with the PDF, the header button "Upload invoice", Documents → Contracts |
Invoices, the bell texts and links of `invoice_not_received` / `month_close_due` /
`invoice_pending_approval`, My Database → Config → Settings | Accounting calendar, the hover texts
`IC_HINTS` / `SETTING_HINTS` (§B7.6); the Cash Flows update of the same commit (utilisation chart
from the API `utilisation`, own share per visit, month total columns Rent / MR paid / End of lease
/ Event costs / Claims / Total, End of lease panel and KPI tiles, visit dates, missing-status
details, Lines Flags / Note, quick picks from the status month, `CF_TIPS`, claims negative
everywhere; §B7.6, §B7.7); and backend 7f1f4e0 (month-close wording "1 invoice" / "2 invoices"
with the day without a leading zero, the claim basis "claim worked out for the shop visit <id>",
the migrations README; §B3.6, §B5.17); v1.15 adds the invoice-reading schema with plain-string
text fields (backend 092c3ba, §B5.16), the Invoice Controlling review fixes (backend fd2fa77:
claim guard, line checks and confirmations, currency check, "To pay" / "To receive" in Estimates
for close, lease found from MSN / ESN / S/N and from the invoice a note refers to, typed months,
reopen, split, position words, due-date rules and `Control_From`, same-file refusal, manual entry,
inbox, one notice per invoice, `claim_balance_at`; §B3, §B5.4, §B5.16, §B5.17, §B6.3), the
Engines & APU on-wing cards, Status column and TSN / CSN at installation, "Rent charged from",
the rate delete with its confirm list and the day format "7 Dec 2026" everywhere (frontend
1077b95, §B7.5, §B7.6, §B9), and the alignment round of 18 Dec 2026 in progress (§B12); v1.16
adds the Invoice Controlling screens of the fd2fa77 review fixes (frontend 44d3b98, §B7.2, §B7.8):
check chips and "Needs …" chips, the claim-check box, "Currency differs (EUR vs USD)", the decide
flows (confirm, approve over limit with a reason, blocked), skipped lines after Approve all,
Reopen, Split, the "Enter invoice by hand" form, the "already uploaded" notice, "Waiting for a
lease" in Find invoices, "Controlled from" on the board, To pay / To receive / Approved with
difference in Estimates for close, backend notification titles with "Claim not sent" / "Waiting
for a lease", `ApiError.body` and months sent as YYYY-MM (`toYm`); v1.17 adds the alignment
backend e87ecfa (annual adjustment `ANNUAL_ADJUSTMENT` with the rate charged, §B5.6; one rate and
label rule `labels.py`, §B5.13, §B5.18; Reserves orphans and move; rate delete in one write;
charges from the start dates; no projection without status and `GET /forecast/missing-status`,
§B4.3; unit type inference, §B4.10; samples with every column and installations TSN / CSN, §B8),
backend 16f440f (Components follow Fleet and installations, `POST /db/components/sync`; other
invoice names, taught names and line order; rate in force beside a rate difference, §B5.16),
frontend cd88304 and b9afc5f (§B7.5, §B7.7, §B7.8), the live run of migrations 20261217000100 /
20261217000200 (§B3.6) and the approved roadmap `PLAN_20261218_FULL.md` (§B12); v1.18 adds plan
step 1 (backend 379c565, frontend 5c40a3b; spec `docs/finance/unit_replacement_and_payment_type.md`,
§B5.19): engine / APU replacement in one change (`POST /db/leases/{id}/replace-unit`, same or new
rate, the old balance stays unless carried, close, opening balance, dry-run summary), "Carry balance
to…" (`POST /db/reserves/{id}/carry`), balances and claims only on a rate of the lease, the new
columns `Leases.Record_From`, `Lease_Events.Charge_From_Date` / `Rate_End_Date`, the Params keys
`paused`, `type_change_date` / `type_change_to`, `eol_to_reserve`, `eol_paid_amount` /
`eol_paid_date` (§B3.4, §B3.7), "Record from", rent periods (`/db/leases/{id}/periods`,
`/record-from`), MR ↔ EOL from a date and "EOL paid becomes MR reserve"
(`POST /db/rates/{id}/payment-type`), the store's `apply_rows`, the guided "Add an asset" form and
the on-screen word filter `plainText` (§B6.3, §B7.5, §B7.6, §B9); and the contract-reading schema
sent with optional fields as strings (backend 86031b5, §B6.3).
It covers both repositories up to backend `abc6ccd` (`~/fleet-erp`, 2026-10-20 → 2026-12-18; the
commits after 86031b5 change only `docs/finance/PLAN_20261218_FULL.md` and
`docs/commercial/COMMERCIAL_SCHEMA.md`) and frontend `5c40a3b` (`~/fleet-forecast-ui`,
2026-12-18). Uncommitted working-tree edits are not described.

The business side (product, plans and pricing, AI usage and billing, hosting phases, trust,
moving to Azure / AWS, invoice intake, data levels and onboarding) is a separate document,
`docs/commercial/COMMERCIAL_SCHEMA.md` (v0.3 at backend 8875af2). It is a reference only and is not
copied here.

How this document is built:
- **Part A** is the approved data-platform schema v0.2 of 2026-12-07, kept word for word. It holds
  the user's decisions.
- **Part B** is the full specification of the app as it is today: purpose, architecture, every
  table, the engine rules with formulas, every API route, every screen, the upload formats, the
  conventions and the change log.
- Where today's code differs from Part A, Part B describes the code and marks the difference
  with **[code ≠ doc]**.

The document contains no secrets, keys, e-mail addresses or personal data. The backend database
is called "the app's own Supabase project" throughout.

---

# PART A — Data platform schema v0.2 (verbatim, user decisions)

# Fleet Forecast — Hybrid data platform: schema v0.2 (2026-12-07)

Status: APPROVED DIRECTION (user decisions below). Build LOCAL only — do not push,
do not apply migrations to the live Supabase project until the user says so.

## 0. User decisions (2026-12-07)

1. Workspace = one person for now, model ready for airline teams (tenant + members).
2. The app ALWAYS starts empty, for new and existing users, unless that user has a
   saved database — then it opens on their database.
3. No snapshot history. If nothing is saved, nothing is kept. If a database exists it
   holds ONE current state + the date of the latest update. (History tables — rates,
   utilisation, lease periods, events, invoices — do accumulate; that is the point.)
4. History to support first: maintenance (MR) rate history, leases that change from
   period to period (Period 1 → Period 2 with a different rent/rates), utilisation
   history in the EXISTING `Historic_Utilization` layout (unchanged; same page/UI).
5. Everything stored is also representable in ONE Excel. TEST_DATABASE.xlsx gets
   fake sample rows for every sheet and every financial rule, to show how to fill it.
6. Event history: load each event's date + TSN/CSN at the event; counters since the
   event are DERIVED from current TSN/CSN. One source of truth; every inconsistency
   (inside a file, or between Excel and database) is FLAGGED, never silently resolved.
7. New app pages: **Cash Flows**, **Data editor** (add/edit assets, contracts, rates,
   periods → "Add to database"), **Documents** (contracts + invoices stored per user;
   invoices read into their month and reconciled against our calculation).

### 0.1 Decisions on the finance CONFIRM points (user, 2026-12-07)

- Boundary month rent prorated by calendar days — YES.
- Each period's rent escalation restarts from its own Period_Start — YES.
- MR balance carries across periods unchanged — YES.
- **MR rate escalation:** first escalation on `Escalation_Date` (normally the next
  anniversary coming after the rate start), then repeating per a new column
  **`Escalation_Frequency`** = Annual (default) / Semi-annual / Quarterly / Monthly /
  Once / None. Applies to Lease_Events, Lease_Periods (rent) and Rate_History rows.
- Gap between periods = off-lease → warning AND a **notification** for that lease.
- EOL settled once at final redelivery — YES.
- Reserves build on INVOICED amounts (Accrual), not cash received — YES, for now.
- Invoice vs calculation: **flag every difference** (any |Δ| ≥ 0.01 in amount, quantity
  or rate) — no tolerance band for now; keep the tolerance as one setting for later.
- Invoices NEVER change utilisation. Approving an invoice only posts its MR amounts
  to the MR balance of each component (section 7.1). An invoice approved with a
  difference keeps that difference flagged permanently.

## 1. Principle

The engine keeps consuming ONE thing: the in-memory workbook (sheet → DataFrame).
Excel and the database are two SOURCES of the same workbook. Every table maps 1:1 to
an Excel sheet; "Download as Excel" and "Upload into my database" use the same format.

```
 Excel upload ─┐                                     ┌─► projection (SV, LLP, …)
               ├─► validate ─► workbook ─► engine ───┤
 My database ──┘      │                              └─► cash flows ─► reconcile ◄─ invoices
                      └─► consistency report (flags)
```

## 2. Modes

| | Session only (no saved database) | My database |
|---|---|---|
| On open | Empty | Loads the user's database automatically |
| Upload Excel | Runs immediately, nothing kept | Shows a **change preview** (new / changed / conflicts) → "Save to my database" or "Run without saving" |
| Edit in app | Session only, lost on refresh | Data editor → "Add to database" |
| Documents | Can be read/extracted, not kept | Stored in the user's private bucket, linked to lease/asset/month |
| Erase | Automatic on refresh / sign-out | **Erase everything**: typed confirmation ("ERASE"), deletes all rows + all files, irreversible |
| Export | Download workbook | Download full database as the same Excel |

`clearData()` on app open/sign-out keeps clearing SESSION memory only — it must never
touch a saved database.

### 2.1 Two equal ways to update the database (user, 2026-12-07)

Every table can be updated BOTH ways, and both go through the SAME validation,
consistency checks and merge code (one write path in the store layer):
- **Excel** — upload the full or a partial workbook → preview → save (merge by key).
- **In the app, one item at a time** — Data editor: add / edit / delete a single row in
  ANY sheet (assets, components, unit status, leases, periods, contract events, rate
  history, rate tables, opening balances, MR ledger lines, event history, historic
  utilisation, derate, invoice lines, …). Generic editor driven by the sheet's columns
  + key + dropdown lists, so new sheets/columns appear automatically.
Normal day-to-day use is expected to be one-by-one in the app; Excel is for the first
load and bulk changes. A later Excel upload shows any rows edited in the app as
conflicts (X01) — never silently overwritten. "Download everything" always reflects
the in-app edits.

## 3. Isolation & security

- `tenant_id` on every data table. `tenant_members(tenant_id, user_id, role)`; v1 = owner only.
- Postgres Row Level Security on every tenant table:
  `tenant_id in (select tenant_id from tenant_members where user_id = auth.uid())`.
- Backend talks to Supabase via PostgREST/Storage **with the caller's own JWT** — no
  service key in the request path, so Postgres itself refuses cross-tenant access.
- Storage bucket `fleet-docs` (private), path `<tenant_id>/<kind>/<doc_id>/<file>`, same rule.
- `audit_log` append-only (upload, save, edit, erase, document added). Erase leaves only
  "tenant erased at <time>".
- Shared method library (section 9) has no tenant_id and no data.
- Tests MUST prove: user A can neither read nor write user B's rows or files, via the
  API and via direct table access.

## 4. Single source of truth & consistency checks

**Rule:** primary facts are stored once; anything derivable is computed, not stored.
- Primary: current `TSN`, `CSN` per unit (Unit_Status) + per event: `Event_Date`,
  `TSN_At_Event`, `CSN_At_Event` (Event_History).
- Derived: `SLSV_FH = TSN − TSN_At_Event`, `SLSV_FC = CSN − CSN_At_Event`,
  `SLSV_Months = months(As_Of_Date − Event_Date)`.
  Example: PR at TSN 30,019 / CSN 28,000, current TSN 40,000 → FH since PR = 9,981.
- Legacy: if a file still gives `SLSV_*` directly (no event row), use it, tagged
  `source = stated`. If BOTH are given → compare.

**Checks (severity):**
| code | check | severity |
|---|---|---|
| C01 | stated SLSV ≠ derived SLSV (tolerance: 1 FH, 1 FC, 0.5 month) | warning, derived wins |
| C02 | TSN_At_Event > current TSN (or CSN) | error |
| C03 | Event_Date after As_Of_Date | error |
| C04 | events of same unit+event out of order (later date, lower TSN) | error |
| C05 | driver needs a value that is missing (FH driver, no TSN_At_Event and no SLSV_FH) | error |
| C06 | lease periods overlap or leave a gap | error / warning |
| C07 | rate history date outside its lease period | warning |
| C08 | historic utilisation month after As_Of_Date | info (ignored, as today) |
| C09 | invoice line ≠ calculated (section 7) | warning |
| X01 | **Excel vs database**: same key, different value | conflict — user picks per row (keep database / take file / take all from file) |
| X02 | row in database not in file | info — kept (a partial upload never deletes) |

Output: `consistency_report` = list of {code, severity, sheet, key, field, file_value,
db_value/derived_value, message}. Shown on upload, on the Data editor, and downloadable.
Errors block "Save to my database" until resolved; warnings don't.

## 5. Tables / Excel sheets

`*` = key. Every tenant table also has `tenant_id` (part of the key) and `updated_at`.
Status tables hold the CURRENT state only (`tenants.last_updated_at` = date of latest update).

### 5.1 Workspace (database only)
| table | columns |
|---|---|
| `tenants` | id*, name, created_at, last_updated_at, as_of_date |
| `tenant_members` | tenant_id*, user_id*, role |
| `audit_log` | id*, tenant_id, user_id, at, action, detail |

### 5.2 Current status (existing sheets, unchanged layouts)
`Config`, `Unit_Types`, `Events`, `Event_Links`, `Fleet`, `Components`, `Utilization`,
`LLP_Registry`, `Unit_Status`, `Settings`, `_Lists`.
Unit_Status: `TSN`, `CSN` are primary; `SLSV_*`, `Last_SV_Date`, `TSN_At_LSV`,
`CSN_At_LSV` stay accepted for backward compatibility (checked against Event_History).

### 5.3 History
| sheet / table | key | columns | notes |
|---|---|---|---|
| `Historic_Utilization` | Tail, Year, Month | FHs, FCs | **UNCHANGED layout** (same page as today) |
| **`Event_History`** NEW | Unit_ID, Event_ID, Event_Date | TSN_At_Event, CSN_At_Event, Workscope, Shop, Cost, Currency, Notes | all past shop visits; the latest per unit+event is the "last SV" |
| `Derate` | Unit_ID, Year, Month | Derate_Pct, Assumed_Derate_Pct | existing |

### 5.4 Contracts (periods + rate history)
| sheet / table | key | columns | notes |
|---|---|---|---|
| `Leases` | Lease_ID | Asset_Kind, Asset_ID, Asset_Type, Lessor, Leased_Owned, Delivery_Date, Redelivery_Date, Currency, Notes | header; Redelivery = end of last period. Rent columns move to Lease_Periods (still read here if no periods given = one implicit Period 1) |
| **`Lease_Periods`** NEW | Lease_ID, Period_No | Period_Start, Period_End, Monthly_Rent, Currency, Rent_Escalation_Pct, Rent_Escalation_Date, Reason (Original / Extension / Amendment), Notes | Period 2 = extension or changed contract with its own rent |
| `Lease_Events` | Lease_ID, Event_ID, Unit_ID, **Period_No** | existing columns | Period_No blank = applies to all periods; a row per period when terms change |
| **`Rate_History`** NEW | Lease_ID, Event_ID, Unit_ID, Effective_From | Period_No, Rate, Rate_Table_ID, Basis, Currency, Reason (Contract / Escalation / True-up / Amendment), Source (Invoice / Letter / Calculated), Notes | the MR rates that actually applied. Precedence for a month: latest Rate_History row with Effective_From ≤ month; after the last row, contract escalation continues from that rate |
| `Rate_Tables` | Rate_Table_ID, Ratio, Derate | Derate_To, Rate | existing |
| **`MR_Opening_Balances`** NEW | Lease_ID, Event_ID, Unit_ID, As_Of_Date | Balance, Currency, Notes | starting reserve per aircraft/component |
| **`MR_Ledger`** NEW (optional) | Lease_ID, Event_ID, Unit_ID, Date, Type, Reference | Amount, Currency, Notes | Type = Accrual / Payment / Claim / Reimbursement / Adjustment; actuals override computed history |

### 5.5 Documents & invoices
| sheet / table | key | columns | notes |
|---|---|---|---|
| `documents` (DB) | doc_id | kind (Contract / Invoice / Statement / Other), file_path, file_name, lease_id, asset_id, year, month, uploaded_at, extraction_status (none / extracted / reviewed), notes | files in Storage; in Excel listed as sheet `Documents` (metadata only) |
| **`Invoice_Lines`** NEW | Doc_ID / Invoice_No, Line_No | Lease_ID, Event_ID, Unit_ID, Year, Month, Line_Type (Rent / MR / EOL / Adjustment / Other), Quantity, Quantity_Unit (FH / FC / Month), Rate, Amount, Currency, Notes | extracted by AI from the invoice PDF, user reviews before saving; can also be typed into Excel |

Retired: `Financial_Scenarios`, `Financial_Rules`, `MR_Rates`, `SV_Cost_Matrix`,
`EOL_Terms`, `Financial_Params` (dormant placeholders; loader ignores them if present).

## 6. Cash flows

Per lease event, monthly:
1. Start = `MR_Opening_Balances` (or delivery date with 0).
2. Start → As_Of_Date (**history**): MR_Ledger if present; else Historic_Utilization
   (+ Derate) × rate from Rate_History. Tag `actual` (ledger) / `computed`.
3. After As_Of_Date (**projection**): engine utilisation × current rate × escalation,
   claims at projected shop visits, EOL at redelivery. Tag `projected`.
4. Rent per `Lease_Periods` (period boundaries switch rent/terms).
Output columns: Lease_ID, Asset_ID, Event_ID, Period_No, Year, Month, Line_Type,
Quantity, Rate, Amount, Currency, Balance_After, Tag.

## 7. Invoice reconciliation

For each invoice line, match the cash-flow line on (Lease_ID, Event_ID, Unit_ID, Year,
Month, Line_Type). Report: invoiced vs calculated quantity, rate, amount, difference,
% difference; flag C09 if |Δamount| > max(1 currency unit, 0.5%) or rate differs.
Unmatched invoice lines and calculated lines with no invoice are listed too.
(Tolerance per 0.1: flag every difference ≥ 0.01 for now.)

### 7.1 Invoice workflow (automatic read + approval)

1. User uploads the invoice PDF → stored at once in the private bucket (database mode).
2. The app reads it automatically (AI extraction, no button needed): invoice number,
   date, lessor, currency, lines (Rent / MR per event / EOL / Adjustment), utilisation
   reported per unit and month.
3. **Auto-allocation:** match lessor + asset (tail / ESN / APU SN) + month → Lease_ID,
   Unit_ID, Event_ID, Year, Month. Each line gets `allocation_confidence` and, if unsure,
   is left `unallocated` for the user to pick.
4. Reconcile vs calculation immediately; every difference flagged.
5. Status: `uploaded → read → pending_approval → approved | approved_with_difference | rejected`.
   Nothing from the invoice touches calculations before approval.
6. **Approve (per invoice):** saves Invoice_Lines as approved and posts the invoiced MR
   amounts to `MR_Ledger` (Type = Accrual, per Lease/Event/Unit/month) → the MR balance
   of each component moves. **Utilisation is NEVER changed** — lessor-reported FH/FC
   are stored on the lines for comparison only. The approval dialog previews the
   ledger rows / balance change per component first. Approving with differences is
   allowed; the status becomes `approved_with_difference` and every difference stays
   flagged permanently (reconciliation view + notification), never auto-cleared.
   Reject keeps the file + reason.
7. Session mode: read + reconcile work, nothing stored, no approval.

`documents` gains: status, invoice_no, invoice_date, lessor, currency, total_amount,
approved_by, approved_at, reject_reason. `Invoice_Lines` gains: allocation_confidence,
Reported_FH, Reported_FC, Approved (bool).

### 7.2 Notifications

`notifications` (tenant table; in session mode computed on the fly, not stored):
id, kind, severity, lease_id, asset_id, due_date, title, message, created_at, read_at,
dismissed_at. Kinds: off_lease_gap, escalation_due, adjustment_due, redelivery_due,
period_ending, invoice_pending_approval, invoice_difference, consistency_error.
Generated on load/save/approval (reuses /finance/reminders). UI: bell with unread count
in the header + a Notifications page (filter, mark read, dismiss, jump to the item).
API: GET /notifications, POST /notifications/{id}/read, POST /notifications/{id}/dismiss.
Email/push later.

## 8. API (backend contract for the frontend)

| method | path | purpose |
|---|---|---|
| GET | /db/status | {has_database, last_updated_at, as_of_date, counts per table} |
| POST | /db/preview | (multipart Excel) → {changes: per sheet new/changed/unchanged counts, conflicts[X01], report[C..]} |
| POST | /db/save | body {resolutions: [{sheet,key,choice}]} → apply last preview; creates tenant if none |
| POST | /db/load | load database into the session workbook (also automatic on open when has_database) |
| POST | /db/erase | body {confirm: "ERASE"} → delete all rows + files |
| GET | /db/export | full database as Excel |
| GET | /db/table/{sheet} · POST/PUT/DELETE /db/table/{sheet}/row | Data editor CRUD (validated, returns report) |
| GET | /consistency | current consistency report |
| GET | /finance/cashflows | existing; gains Tag, Period_No, Balance_After, filters lease/asset/from/to |
| POST | /documents | upload (kind, lease_id, asset_id, year, month) |
| GET | /documents · GET /documents/{id}/file · DELETE /documents/{id} | |
| POST | /documents/{id}/extract | AI reads invoice → proposed Invoice_Lines (not saved) |
| POST | /documents/{id}/lines | save reviewed lines |
| GET | /reconciliation | invoice vs calculated per month (section 7) |

Session mode: /db/* except /db/status return 409 "no database"; /documents works
without storage (extract only).

## 9. Shared method library (later — shape reserved)

`method_library` (global, no tenant): category, name, description, parameter_schema,
formula_definition, version, status (proposed / approved), times_used. A tenant's
custom method stays private; an opt-in sanitised copy (structure only — no numbers,
names, ids or tenant link) can be proposed; approval before others see it.

## 10. Build plan (agents)

| track | owner | scope |
|---|---|---|
| S | lease-contracts-analyst | specs + worked examples: lease periods, rate history precedence, opening balances/ledger, event-history derivation + checks, invoice reconciliation; fake sample rows per rule |
| A | finance-backend-dev | Excel side: new sheets in loader, consistency checks C01–C08, cash-flow history/periods/rate history, reconciliation engine, TEST_DATABASE.xlsx sample rows (with backup) |
| B | general-purpose (backend) | store layer: SQL migrations + RLS, repository (Supabase PostgREST with user JWT + local SQLite stand-in for tests), preview/diff/conflicts, save/load/erase/export, documents + AI extraction, `/db/*` `/documents` `/reconciliation` routes in a separate router |
| C | finance-frontend-dev | Cash Flows page, Data editor page, database mode UI (status, preview + conflicts, save, erase, export), Documents page + reconciliation view |

Live Supabase migration + pushing: only after user approval.


---

# PART B — The app as it is today (2026-12-18)

## B1. Purpose, users, deployment

**What it is.** Fleet Forecast is a web app for an airline's fleet / technical / maintenance-planning
team and its finance / fleet-management leadership. It has two halves:
- **Technical.** A month-by-month projection of every serialized unit (airframe, engines, APUs,
  propellers, landing gear, life-limited parts). It shows when each shop visit, check or LLP
  replacement falls due, applying hard / soft links and the redelivery condition.
- **Finance.** Lease cash flows for rent, maintenance reserves (MR), end-of-lease compensation (EOL),
  annual reconciliations (true-ups) and special provisions. Reserve balances and claims, invoice
  reconciliation, notifications and reminders.

It also has:
- **Market Intelligence**: lessor-market analysis from an uploaded asset report.
- **Claude**, the AI assistant: Ask Claude, a side panel on every page, management reports, reading
  contracts / invoices / claim invoices.

**Users.**
- Accounts are created by an administrator. Sign-up is disabled, and users are invited from the
  Supabase Auth dashboard.
- Each user has their own private workspace (tenant). The model is ready for airline teams
  (tenant + members, roles owner / admin / member).

**Deployment.**

| Part | Where | Notes |
|---|---|---|
| Frontend `fleet-forecast-ui` | Vercel, auto-deploy from GitHub `main` | API base: `VITE_API_BASE_URL`, default the Render backend URL. `VITE_USE_MOCKS` defaults to `"false"`. |
| Backend `fleet-erp` | Render | `Procfile`: `web: python -m uvicorn api.main:app --host 0.0.0.0 --port $PORT`; runtime python-3.11. The `RENDER` env var switches the store to Supabase. |
| Auth + database + files | the app's own Supabase project | Auth (email + password), Postgres with RLS, private storage bucket `fleet-docs`. Moved off the Lovable-owned project on 2026-12-08 (commit 4d34c45). |
| AI | Anthropic API | Key in the backend environment only. `/health` reports `ai_configured` without revealing anything. |

Environment variables (names only):
- `SUPABASE_URL`, `SUPABASE_ANON_KEY` (public anon key). [code note: `api/main.py` carries
  defaults for both; they are deliberately not reproduced here.]
- `ANTHROPIC_API_KEY`
- `FLEET_STORE` (`sqlite` | `supabase`) and `FLEET_STORE_PATH`
- `RENDER`
- `ALLOWED_ORIGINS` (comma-separated CORS origins). Default: the production frontend domain,
  `http://localhost:8080` and `http://127.0.0.1:8080` (the last added in 032e516 so the local UI
  opened as 127.0.0.1 can call the API).

**Release rule (from Part A, still in force for new migrations).** The user decides when backend
work is pushed and when migrations run on the live database. The live database has the tenancy,
workbook, documents, erase and storage migrations. These later migrations must be run by the user:
- `20261213000100_provisions.sql`: Unit_Movements, Lease_Provisions
- `20261215000100_llp_catalog.sql`: LLP_Catalog, Thrust_Map
- `20261217000100_event_costs.sql`: Event_Costs (added 2026-12-17, backend d33fa97; run on the
  live database on 2026-12-18)
- `20261217000200_accounting_calendar.sql`: Accounting_Calendar, notification kinds
  invoice_not_received / month_close_due (backend 8480c71; run on the live database on
  2026-12-18)

Until a migration has run, those tables read as empty, and saving to them returns a message that
names the migration file: "<Sheet> needs a one-time database update: run
supabase/migrations/<file> in the Supabase SQL editor." (`supabase_store.py`, `schema.LATER_TABLES`).

## B2. Architecture, repositories, running locally, tests

```
fleet-forecast-ui (React SPA, Vercel)  ──HTTPS + user's Supabase JWT──►  fleet-erp (FastAPI, Render)
        │ Supabase Auth                                                   │  per-user in-memory session
        ▼                                                                 ├─ store: SQLite (local) | Supabase PostgREST (RLS, user's JWT)
  the app's own Supabase project  ◄───────────────────────────────────────┘  └─ Anthropic API (Claude)
```

**Backend `~/fleet-erp`** (Python 3.11, FastAPI, pandas, numpy, openpyxl, xlsxwriter, anthropic):
- `api/main.py`: session model, fleet / forecast / finance / market / AI / export routes.
- `api/db_routes.py`: the saved database (`/db/*`), documents, contracts, claims and every upload
  tab.
- `src/fleet_erp/ingestion/loader.py`: reads and validates the workbook (the only code that knows
  sheet names).
- `src/fleet_erp/technical/engine.py`: the projection engine, plus the LLP catalogue, thrust and
  proration helpers.
- `src/fleet_erp/financial/`:
  - `loader.py`: contract sheets → model
  - `engine.py`: the cash-flow engine
  - `provisions.py`
  - `rates_view.py`: rate cards by year (each year's rate from its escalation date, §B5.13)
  - `event_costs.py`: the Event_Costs lookup (row active in the visit year, escalation to the
    cent; §B5.14)
  - `reconcile.py`: invoice reconciliation
  - `cashflow_asset.py`: the cash flow by asset (modes, visits, EVENT_COST / GAP lines,
    utilisation, end of lease, export; §B5.15)
  - `invoice_control.py` (backend 8480c71): Invoice Controlling — the estimates of one lease
    (`Control`), rate candidates for the model, the matching post-check, the grid with board
    statuses, the roles of several documents, the lease found from an invoice, the invoice list
    (§B5.16); since fd2fa77 also `parse_month` / `MONTH_HELP`, `claim_guard`, `line_checks` /
    `open_checks`, `is_other_charge`, `control_from`, `asset_ref_keys`, `doc_meta` hash / manual
    flags
  - `accounting_close.py` (backend 8480c71): close date, invoice reminders, "Estimates for close"
    and its export (§B5.17); since fd2fa77 `due_rules` / `due_dates` (`DUE_DEFAULTS`) and the
    To pay / To receive split
  - `claim_check.py`: claim checks (Max claimable, warnings C1–C8; reads only, §B5.12)
  - `methods/`: the self-registering method registry ("puzzle pieces")
- `src/fleet_erp/consistency.py`: checks C01–C12, X01, X02 and derived counters
  (`apply_derived`).
- `src/fleet_erp/notifications.py`
- `src/fleet_erp/store/`:
  - `schema.py`: one spec per sheet (columns, key, group, Postgres table)
  - `base.py`: the shared store logic (merge, preview, audit, rates, rename, escalation, erase;
    since 8480c71 also `all_invoice_lines`, `update_invoice_lines`, `decide_invoice_lines`)
  - `invoices.py`: invoice allocation, approval ledger rows and, since 8480c71, the per-line
    states (`line_state`, `is_assigned`, `doc_status`) and `reversal_rows`
  - `extract.py`: Claude reads an invoice (structured output); since 8480c71 also the rate
    candidates, document type / category / asset, and the invoice search parser; since 092c3ba
    text fields are plain strings and "" is read back as None (`_blank_to_none`, §B5.16)
  - the SQLite store and the Supabase store
- `src/fleet_erp/market/`: Market Intelligence.
- `src/fleet_erp/export/`: Excel exports.
- `supabase/migrations/`: SQL migrations (§B3.6).
- `scripts/build_test_database.py` and `scripts/build_release_files.py`: these write
  `assets/FLEET_FORECAST_TEST_DATABASE.xlsx`, `assets/FLEET_FORECAST_TEMPLATE.xlsx` and
  `assets/FLEET_FORECAST_OVERVIEW.pptx` (the deck comes from `docs/guide/build_deck.js`).
  `assets/SAMPLE_fleet_database.xlsx` is a pytest fixture only. Since d33fa97 both scripts know
  the Event_Costs sheet (template tab "1 · Set-up" after Events; test-database rows §B5.14), but
  the committed `.xlsx` files (last built 2026-12-08) do not have it yet: they get it when the
  scripts are run again.
- `docs/finance/*.md`: the analyst specs. Each one's worked example is a test.
  `docs/finance/CASHFLOW_INVOICE_PLAN.md` and `docs/finance/specs/cashflow_by_asset.md` are the
  approved plan and spec of the Cash Flows rebuild (built: backend e82fdb1, frontend 964445f) and
  of Invoice Controlling (backend built in 8480c71, frontend in 30c95bc, §B7.8, §B12).
  `docs/finance/specs/cashflow_by_asset_IMPLEMENTED.md` lists what was built (since 8480c71 also
  the Invoice Controlling and product-review sections); `docs/finance/specs/FIX_QUEUE.md` holds
  small open items (since 7f1f4e0 one item, since fd2fa77 eight, §B12); `docs/qa/PRODUCT_REVIEW_CASHFLOWS_20261217_1657.md` is the Cash Flows product
  review the 8480c71 fixes come from; `docs/qa/PRODUCT_REVIEW_INVOICES_20261218_0834.md` (backend
  fd2fa77) is the Invoice Controlling product review the fd2fa77 fixes come from (items P1-1 …
  P1-10, P2-1 … P2-13); `docs/finance/ALIGNMENT_ROUND_20261218.md` (fd2fa77) lists the user's
  alignment requests of 18 Dec 2026 (§B12).

**Frontend `~/fleet-forecast-ui`** (TypeScript, React 19, TanStack Start / Router, TanStack Query,
Tailwind, shadcn/ui; first generated with Lovable, now edited directly):
- `src/lib/api.ts`: every API call.
- `src/routes/_authenticated/*.tsx`: one file per page.
- `src/components/`: shared components, including `SheetEditor`, the Lease Manager parts, the
  `RateTableWizard` ("Add a rate"), `ExportMenu` (CSV / Excel / PNG on every table), the assistant
  panel and `DatabaseSettings`. `src/components/db/LeaseDetails.tsx` holds the Lease overview's
  `EditDetails`, `RentSchedule`, `useRentPeriods` and `rentOn` (§B7.5).
  `src/components/db/SheetParts.tsx` holds `SheetParts` (sub-tabs over SheetEditors) and
  `PART_NOTE` (§B7.4).
  `src/components/db/SpecialProvisions.tsx` holds `SpecialProvisions` (the Terms tab) and
  `EnginesApu` (the Engines & APU tab, wrapping the `Installations` panel);
  `src/components/db/ReplaceUnit.tsx` holds `ReplaceUnit` (the Overview's "Replace engine / APU"
  form) and the helpers `dayBefore`, `posLabel`, `clashOf`, `replaceProblem` (frontend 06a770d,
  §B7.5); since frontend 1077b95 also `parseLife` and the prop `initialPos`; since frontend
  5c40a3b also `posCode`, `unitEvents` and the prop `leaseId` (the form calls the replace route).
  Frontend 5c40a3b adds `src/lib/step1.ts` (types of the step 1 routes, `parseAmount`, `isDay`,
  `plainText`), `src/components/db/AddAssetGuided.tsx` (`AddAssetGuided`, `assetProblem`,
  `assetWrites`; Lease Manager "Add an asset"), `RecordFrom`, `periodProblem`, `periodBody` in
  `LeaseDetails.tsx`, `CarryForm`, `rateName`, `unitsOf`, `carryTargets` in `ReservesClaims.tsx`,
  `PaymentTypeChange`, `keptParams`, `WIZARD_PARAMS` in `RateTableWizard.tsx` and `windowNotes` in
  `RatesByAsset.tsx` (§B7.5).
  `src/components/db/OnWingCards.tsx` (1077b95) holds `onWing`, `OnWingCards`, `numOrNull`,
  `lifeTxt` (the on-wing cards of Engines & APU). `src/lib/rateDelete.ts` (1077b95) holds
  `rateDeletePlan`, `deleteRate`, `sameRate` (deleting a rate, §B7.5). `src/lib/format.ts` holds
  `dayLabel` / `dayOrDash`, the one day format of the app since 1077b95 ("7 Dec 2026").
  `src/routes/_authenticated/data-editor.tsx` exports `ASSET_TABS` and `AssetView`.
- `src/components/cashflow/` (frontend 964445f): the Cash Flows page — `AssetCashFlow.tsx` (page,
  filter bar, KPI strip, missing status, Notes), `CashFlowCharts.tsx` (cash, reserve-balance and
  utilisation charts), `CashFlowTable.tsx` (Monthly table, Shop visits, source markers),
  `CashFlowLines.tsx` (Lines table); pure helpers in `src/lib/cashflow-asset.ts` (§B7.7). Since
  frontend 30c95bc `CashFlowTable.tsx` also holds `EndOfLeaseTable` and exports `FlagBadge`, and
  `cashflow-asset.ts` holds the page's hover texts `CF_TIPS`.
- `src/components/invoices/` (frontend 30c95bc): Invoice Controlling (§B7.8) —
  `InvoiceControl.tsx` (the tab: view switch, `IC_VIEWS`, `IcState`), `MonthlyBoard.tsx`
  (`MonthlyBoard`, `BoardCell`, "Lines without a rate" / "Invoices on this lease"),
  `ReviewDrawer.tsx` (`ReviewDrawer`, `ReviewPanel`), `FindInvoices.tsx`, `CloseEstimates.tsx`,
  `UploadInvoice.tsx` (`GlobalUploadInvoice` in the header, `UploadInvoiceDialog`,
  `reviewSearch`), `InvoiceDocuments.tsx` (Documents → Invoices), `parts.tsx` (`StatusChip`,
  `DocTypeChip`, `DuplicateBadge`, `Field`, `LeasePicker`, `Segmented`, `selCls`, `inputCls`;
  since frontend 44d3b98 also `CheckChips`, `ClaimCheckBox`, `DuplicateFileNotice`); since
  44d3b98 `ManualEntry.tsx` (`ManualEntryDialog`, `manualBody`), `ReviewDrawer.tsx` also holds
  `ActionPanel` and `SplitDialog`, `FindInvoices.tsx` the inbox (`Inbox`, `InboxRow`),
  `CloseEstimates.tsx` `CloseSection`;
  types and pure helpers in `src/lib/invoice-control.ts` (since 44d3b98 also `toYm`,
  `currencyDiffText`, `NEEDS_LABEL`, `limitLabel`, `decideConflict`, `needsOf`, `duplicateFile`,
  `duplicateFileText`, `readingUnavailable`, `splitProblem`, `DIRECTION_LABEL`, `directionOf`);
  hover texts `IC_HINTS` and `SETTING_HINTS` in `src/lib/hints.ts`; notification words and links
  in `src/lib/db.ts` (`notificationText`, `notificationTarget`, since 44d3b98 `notificationKind`).

**Run locally.**
- Backend:
  ```
  cd ~/fleet-erp
  python -m uvicorn api.main:app --port 8000
  ```
  The store is SQLite at `data/store/fleet_store.sqlite3`, unless `FLEET_STORE_PATH` is set.
- Frontend:
  ```
  cd ~/fleet-forecast-ui
  VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
  ```
  It is served on port 8080.
- After a backend change, restart the local backend: sessions and routes are loaded at start.

**Tests.**
- Backend: `cd ~/fleet-erp && python -m pytest`. Suites:
  - `tests/finance/test_engine.py`: worked examples (MR, EOL, true-up, combined / currency /
    per-engine / LLP rates, turnaround: claim month and no flight-based MR in the shop, LLP
    catalogue escalation once a year, rent from Lease_Periods `test_rent_steps_from_lease_periods`,
    rate-card years `test_rate_card_year_shows_the_rate_from_its_escalation_date`, blank lease
    rent from the Fleet record `test_blank_lease_rent_uses_the_fleet_record`, all-engines rate on
    the installed engines `test_all_engines_rate_without_projection_uses_installed_engines_minus_own_rate`,
    amended-rate escalation `test_amended_rate_escalates_with_the_contract_from_its_date`)
  - `tests/finance/test_plan_20261218.py` (backend 379c565, 13 tests): replacement r1–r5,
    Record_From rf1–rf3, EOL ↔ MR e1–e5 (§B5.19 worked examples);
    `tests/store/test_plan_20261218_routes.py` (379c565, 9 tests: replace dry run then one change,
    default stays then carry later, all-units rate with new rate / close / opening, refusals, unit
    back, balances only on a rate, rent periods, record-from, payment type; §B6.3);
    `tests/store/test_extraction_schema_limits.py` (86031b5, 3 tests: ≤ 16 union types in the
    contract and invoice schemas, contract decode)
  - `tests/finance/test_platform_engine.py`: lease periods, rate history, opening balances,
    reimbursement, lessor contribution (since e82fdb1 `test_ob_example1_opening_balance_and_ledger`
    and `test_ob_example3_mid_month_opening_balance` assert the entered-balance rules of §B5.4)
  - `tests/finance/test_cashflow_by_asset.py` (backend e82fdb1, 19 tests; 29 since 8480c71): the
    cash flow by asset (§B5.15) — T1 and its variants, Gap G1 / G2, entered balances B1 / B1-mid,
    approved invoices B2, the difference threshold, filters, engine selection and missing status,
    Performed with a recorded visit, idle, owned asset, export, visit dates equal to the technical
    projection (a built fixture and the sample workbook) and the API routes; since 8480c71 the
    product-review cases P1-1, P1-2, P1-3, P1-4, P1-6 / P1-7, P1-8, P2 end of lease, P3 and the two
    FIX_QUEUE cases
  - `tests/finance/test_invoice_control.py` (8480c71, 23 test functions, two parametrised): the I1
    grid, flags and explanations, matching, candidates, claims, lease resolution, invoice list and
    search, credit / debit notes, duplicates, replacements, ledger rows (§B5.16)
  - `tests/finance/test_accounting_close.py` (8480c71, 4 tests): close dates, reminders,
    Estimates for close (§B5.17); since 7f1f4e0 it asserts the plural wording ("2 invoices not
    received", "1 invoice to review"), the close day "7 Dec 2026" and the claim basis; since
    fd2fa77 the due-date rules, the control start, To pay / To receive and the basis "PRSV visit
    900111, 10 Jun – 9 Aug 2026"
  - `tests/store/test_invoice_control_api.py` (8480c71, 15 tests; SQLite + fake Supabase, the
    extraction always stubbed): the `/db/invoice-control` routes, `/documents` filters and the
    reminders (§B6.3); since fd2fa77 each upload sends distinct bytes (`_pdf()`, the same file is
    refused) and the CL-0001 claim of 250,000.00 needs `approve_over_limit` with a reason
  - `tests/store/test_invoice_review_fixes.py` (fd2fa77, 21 test functions, three parametrised —
    32 cases, all pass): the Invoice Controlling review fixes on the fictional lease L-QIC (§B5.16 "Review
    fixes", §B5.17)
  - `tests/technical/test_inherit_utilisation.py` (8480c71, 3 tests): installed units fly with
    their aircraft (§B4.1)
  - `tests/finance/test_provisions.py`
  - `tests/finance/test_claim_check.py`: the claim checks (review worked example, C4–C8)
  - `tests/finance/test_event_costs.py`: the Event_Costs lookup and the claim-cost order
    (examples in §B5.14); since e82fdb1 also E1 a–e, E2 and the claim priced in the visit year
  - `tests/store/test_event_costs_store.py`: Event_Costs as a stored table (Excel round trip on
    SQLite and Supabase, registry, pick-list, numbers typed as text, missing-table rule)
  - `tests/store/test_db_routes.py`: 60 route tests, including the uploads, the LLP
    catalogue / registry / thrust / proration, deleting a rate, the claim check route
    (`test_claim_check_route`) and the rent steps (`test_rent_steps_keep_history_and_shift_periods`,
    `test_rent_step_keeps_the_fleet_rent_when_the_lease_has_none`,
    `test_period_rates_follow_rent_steps`) and the cash flow by asset in database mode
    (`test_cashflow_by_asset_in_database_mode`)
  - technical tests: APU hours (`tests/technical/test_apu_hours.py`, also the TAT downtime and
    `downtime_fraction` tests), interpolation, consistency, and others
- Frontend: `npm run test` (vitest), `npm run lint`, `npm run build`. Among the suites:
  `src/components/db/ReservesClaims.test.tsx` (claim check box; reserve balance: "Update balance"
  opens with Balance date "2026-06-30" (the latest entry), after changing it to "2026-12-01" and
  Balance to "410,000" the list still shows "used", and "Add as a newer statement" calls
  `dbAddRow` with `{sheet: "MR_Opening_Balances", row: {Event_ID: "PRSV", As_Of_Date:
  "2026-12-01", Balance: 410000}}`),
  `src/components/db/LlpRegistry.test.ts` (hover lookup),
  `src/components/db/ReplaceUnit.test.tsx` (frontend 06a770d, 9 tests, fake data, today fixed at
  2026-12-18: `dayBefore("2027-03-01")` = "2027-02-28", `dayBefore("2028-01-01")` =
  "2027-12-31", `posLabel` LH / RHENG / apu → LHENG / RHENG / APU; position options "LHENG ·
  ESN-A1", "RHENG · ESN-A2", "APU · APU-A3"; on 2027-03-01 the suggestions are only ESN-S1
  (ESN-S2 is on TEST-02 until 2027-06-30, APU-S9 is not an engine); RHENG → ESN-S1 on 2027-03-01
  with notes "Lessor replacement" closes ESN-A2 with Removed_Date "2027-02-28" first, then adds
  the ESN-S1 row, no Fleet update, and shows "Fleet shows the new unit from …"; on 2026-06-01 it
  closes with "2026-05-31" and updates Fleet `{Tail: "TEST-01", RHENG_ESN: "ESN-S1"}`; with no
  installation rows the Fleet serials are offered ("LHENG · ESN-F1", "APU · APU-F1") and APU-S9 on
  2026-03-01 only adds the row and updates Fleet `APU_SN`; a typed serial not in Components
  (APU-NEW7) is accepted; the three refusals of §B7.5),
  `src/components/db/SpecialProvisions.test.tsx` (Terms heading without the installations panel;
  `EnginesApu` shows "Engine & APU installations · SX-DVS", "Upload file", "Add installation";
  removal date of a spare saved from the Engines & APU tab; since 1077b95 the table heads "Unit,
  Position, Installed, Status, TSN at install, CSN at install", rows ["V99001 spare", "LH", "20 Nov
  2026", "On wing", "45,210.5", "20,110"] and ["V99000", "LH", "2 Mar 2015", "Removed 19 Nov
  2026", "—", "—"], the on-wing cards (LH V99001 V2527-A5 "On wing since 20 Nov 2026", "45,210.5 /
  20,110", "TSN / CSN now 45,300 / 20,150"; RH V99002 "Installation date not recorded"; APU
  APU-7131-9A), Replace on a card opens the form on RHENG, the edit form saves Installed_TSN
  12345.6 / Installed_CSN 6789, a TSN that is not a number disables Save),
  `src/lib/rateDelete.test.ts` (1077b95: `rateDeletePlan` lists both period rows, the history
  2026-01-01 / 2027-01-01 and the tables TL1-PRSV-E1-2026 / -2027 (2 rows each); a table another
  rate uses is kept; the 404 fallback),
  `src/components/db/RatesByAsset.test.tsx` (since 1077b95: the confirm reads "Delete PRSV?
  Removed:", "Rate (2 lease periods)", "Rate history (1): $240.00 from 1 Jan 2025", "Rate table
  3714-PRSV-2025 (2 rows)", then `dbRatesDelete("3714", "PRSV", null)` and two Rate_Tables row
  deletes; `cardKey` → "PRSV|E1", "PRSV|E1#1", "PRSV|"),
  `src/test/lease-manager-tabs.test.tsx` (frontend 06a770d, 4 tests; 6 since 30c95bc: tab labels
  in order incl. "Invoice Controlling" with id `invoices`, the Engines & APU tab shows the
  installations panel, Terms does not, the Overview has the "Replace engine / APU" button with
  its ⓘ and opens the form, `?tab=invoices` renders the control for the lease, Documents has the
  tabs Contracts | Invoices and Contracts leaves invoices out),
  `src/components/cashflow/AssetCashFlow.test.tsx` (frontend 964445f, 13 tests; 23 since
  30c95bc: the Cash Flows page and its helpers, §B7.7),
  `src/components/invoices/InvoiceControl.test.tsx` (frontend 30c95bc, 20 tests: views, board,
  review drawer, decisions, assign, duplicates, lease pick, header upload, Find invoices,
  describe-to-Claude chips, Estimates for close, Documents → Invoices, tip rules; §B7.8),
  `src/test/invoice-control-api.test.ts` (30c95bc, 6 tests: exact paths, form fields and bodies
  of every Invoice Controlling call, §B7.8; 9 since 44d3b98: months sent as YYYY-MM, decide with
  reason / confirm, split, manual, inbox, 409 detail kept on the error),
  `src/test/invoice-reminders-config.test.tsx` (30c95bc, 5 tests: notification texts and links,
  the Config setting tips, Accounting calendar as a Config sub-tab; §B7.2, §B7.4; 6 since 44d3b98:
  backend titles, "Claim not sent", "Waiting for a lease"),
  `src/components/invoices/InvoiceReviewFixes.test.tsx` (new in 44d3b98, 21 tests: the screens of
  the fd2fa77 review fixes, §B7.8),
  `src/test/db.test.ts` (the `invoice_pending_approval` target is now the review in Lease
  Manager; 24 tests). The six suites of 30c95bc run 84 tests, all pass,
  `src/components/db/SheetParts.test.tsx` (Events sub-tabs: opens on "Events", "Event costs"
  shows its note and rows, a load error shows the backend's message as an alert, Event_Costs is
  never its own chip; every Event_Costs hint has "Example:", is under 160 characters and avoids
  the banned word of §B9; the hints show in the table header) and
  `src/components/db/LeaseDetails.test.tsx` (rent schedule: lists $200,000 and $180,000; "Rent
  changes from a date" → Rent from 2029-01-01, New monthly rent "210,000" → Save calls
  `api.rentStep("3714", {date: "2029-01-01", rent: 210000, reason: "Amendment", …})`; with no
  Lease_Periods rows, a lease with `Monthly_Rent` null and a Fleet row with `Monthly_Rent_USD`
  200000 shows "$200,000" and the reason "Fleet record"; `rentOn` finds period 2 on 2027-05-01 and
  none on 2031-01-01; since 1077b95 "Rent charged from" shows "4 Dec 2008", the line "Nothing is
  charged before this date. Later changes: 'Rent changes from a date'.", a date after Period 1
  ends gives "Must be on or before 28 Feb 2027 (end of the first rent period)", Save updates
  `{sheet: "Lease_Periods", key: {Lease_ID: "3714", Period_No: 1}, row: {Lease_ID: "3714",
  Period_No: 1, Period_Start: "2025-01-01"}}`; with no Lease_Periods rows it adds Period 1 from
  the lease (Period_Start 2026-01-01, Period_End 2031-02-28); `chargedFromProblem("")` = "Pick a
  date"). `src/components/db/ReplaceUnit.test.tsx` also (1077b95): opened for APU the position
  is "APU"; "TSN / CSN must be numbers"; the new row carries Installed_TSN 30120.5 /
  Installed_CSN 15200; `parseLife` "" / "45,210.5" / "45 210,5" / "1,5" → null / 45210.5 /
  45210.5 / 1.5, "abc" → NaN. **Since frontend 5c40a3b** (fake data): `ReplaceUnit.test.tsx`
  rewritten for the route (`posCode` LHENG / RH / APU → LH / RH / APU; `unitEvents` ESN-A2 RHENG →
  ["LLP", "PRSV"], ESN-A1 LHENG → ["PRSV"], APU-A3 → ["APU"]; the Removed cell "ESN-A1", Removal
  date shown "2027-02-28" for an installation on 2027-03-01, "Old engine's balance stays with
  ESN-A1"; Check sends `{position: "RH", old_unit: "ESN-A2", new_unit: "ESN-S1", date:
  "2027-03-15", …, dry_run: true}` and Save the same with `dry_run: false`; a change after Check
  needs a new Check; carry line "PRSV: 2,180,057.35 from ESN-A1 → ESN-S1 on 15 Mar 2027"; Close
  date default "2027-03-14"; "Fill in the new rate"; a backend 400 inline);
  `ReservesCarry.test.tsx` (`unitsOf`, `carryTargets`; preview "450,280.00 from ESN-A1 → ESN-S1 on
  14 Mar 2027 · ESN-S1: 0.00 → 450,280.00 on 14 Mar 2027"; "Nothing to carry: …" inline; balance
  and claim rate dropdowns "PRSV LH ESN-A1", "PRSV LH ESN-S1", "LLP LH ESN-A1");
  `RentPeriods.test.tsx` (`periodProblem`, `periodBody` → `{start: "2029-10-01", end:
  "2030-09-30", rent: 240000, esc_pct: null, esc_date: null, esc_freq: "Annual", reason:
  "Extension", notes: null}`; edit prefilled 270000 / 2.5 / 2025-10-01; delete list "Rate PRSV ·
  ESN-A1", "Rate change PRSV · ESN-A1 from 1 Jan 2028"; Record from "Delivery" → 2026-03-15 with
  "Balances dated before 15 Mar 2026: PRSV · ESN-A1 31 Dec 2025 (50,000.00)", and back to
  delivery); `RateWizardStep1.test.tsx` (`keptParams` keeps paused and the type change; the
  payment-type call `{event_id: "PRSV", unit_id: null, change_date: "2027-01-01", to: "MR",
  eol_to_reserve: true, eol_paid_amount: 375000, eol_paid_date: "2027-01-01"}`; no call without a
  change; a 400 inline; `onBuild` hands the body back); `AddAssetGuided.test.tsx` (aircraft
  TEST-02: Fleet with MSN 9002, Components type V2527-A5, one installation per unit, reload only on
  the last write, "Lease and rates" → `{asset: "TEST-02", tab: "rates"}`; spare engine ESN-S7;
  problems "TEST-01 is already in the fleet", "ESN-BUSY is on TEST-01 on that date", "e1 is
  entered twice"); `src/lib/step1.test.ts` (`parseAmount` "" / "2,180,057.35" / "450 280,5" /
  "$1,000" → null / 2180057.35 / 450280.5 / 1000; `plainText`: "Close note: computed 0.00" →
  "Close note: Balance 0.00; difference 0.00", "A correction was performed on the accrual" → "A
  change was done on the MR").

## B3. Data model

### B3.1 Storage rules
- One spec per sheet in `store/schema.py`. A sheet's Postgres table is `wb_` + its name in lower
  case with leading / trailing underscores stripped (`"wb_" + name.strip("_").lower()`); inner
  underscores stay. For example, `Lease_Events` → `wb_lease_events`, `_Lists` → `wb_lists`,
  `Event_Costs` → `wb_event_costs`. (Before v1.9 this document wrote the names without the inner
  underscores, e.g. `wb_leaseevents`; the code and the migrations have always kept them.)
- Each `wb_*` row has `tenant_id`, then one text column `k_<col>` per key column (the primary key is
  `tenant_id` + the keys), then `row_no` (keeps the Excel order), `data jsonb` (every column,
  including user-added ones) and `updated_at`.
- Keys are canonicalised to text. Dates become `YYYY-MM-DD`, and numbers have no trailing `.0`.
- Saving merges rows by key. A file row with the same key updates the row, and a new key inserts a
  row. Nothing is deleted unless the user asks (delete row, Erase this tab, replace-the-list for
  the LLP registry).
- Every change writes one `audit_log` entry with an action name.
- **Several sheets in one change** (`Store.apply_rows(ctx, upserts, deletes, action, dry_run)`,
  backend 379c565): `upserts` = {sheet: [rows]} merged by key (columns sent win, also blanks;
  columns not sent keep their value), `deletes` = {sheet: [key dicts]} (a missing key is skipped);
  nothing to save → "Nothing to save.". Used by the engine / APU replacement ("replace unit") and
  the balance carry ("carry balance"): one audit entry, `dry_run` writes nothing (§B6.3).
- `tenant_sheets` stores each sheet's column order and row count, so an export rebuilds the same
  layout.
- `tenants.last_updated_at` is "the date of the latest update" shown in the app.
- Positional sheets (`Settings`, `_Lists`) are keyed by `_Row`.
- **Numeric columns** (`schema.NUMERIC_COLUMNS`, backend d33fa97; today only Event_Costs: Cost,
  Cost_Year, Escalation_Pct, Active_From_Year). A value typed as text in the Data editor (add /
  edit row) is stored as a number: commas removed, `float(...)`, kept as an integer when whole
  (`"2027"` → 2027, `"1,250,000.50"` → 1250000.5); text that is not a number stays text. Other
  sheets take the type from their existing cells. `GET /db/table/{sheet}` returns
  `numeric: [sorted column names]` for such sheets.
- Ignored on upload: `Instructions`, `Financial_Scenarios`, `Financial_Rules`, `MR_Rates`,
  `SV_Cost_Matrix`, `EOL_Terms`, `Financial_Params`. The `Documents` sheet is listing-only (the
  files live in storage).

### B3.2 Status sheets (current state)

| Sheet (table) | Key | Columns | Meaning / allowed values |
|---|---|---|---|
| Config (wb_config) | Setting | Setting, Value, Notes | One setting per row. `As_Of_Date`: the snapshot date. Blank means today; the engine uses its month end. `LLP_Prorate_By_Aircraft`: Yes/No, default off (§B4.6). `MR_Without_Utilisation`: Yes keeps MONTH-basis MR accruing in months without utilisation; default off. `Project_Without_Status` (backend e87ecfa): Yes / Y / True / 1 / On projects a unit × event with no status from 0 (the earlier rule); default: not projected and listed as missing status (§B4.3). `Invoice_Alias: <wording>` (backend 16f440f; one row per wording, Value = Event_ID, Notes "Invoice wording '<line text>' taught as <Event_ID>"): another name of an event on lessor invoices, written when a line is assigned to a rate (§B5.16 "Other names"). `Close_Working_Day` (backend 8480c71): the close of month M = working day N of month M+1 (Saturday / Sunday are not working days; no holidays), default 5, minimum 1 (§B5.17). `Close_Reminder_Working_Days` (8480c71): the month-close reminder starts this many working days before the close date, default 3. A value that is not a number ≥ 0 is ignored (default used). Since backend fd2fa77 (§B5.17): `Rent_Grace_Days` (default 5; rent is due the 1st of its month and reminded after these days), `Reserve_Due_Working_Day` (default 10, minimum 1; reserves of month M are due on this working day of M+1), `Claim_Reminder_Days` (default 0; "Claim not sent" this many days after the claim month ends), `Control_From` (YYYY-MM or any month `parse_month` reads; Invoice Controlling starts here — earlier months are never "awaiting invoice" nor reminded; blank = the first month an uploaded invoice covers, else the status month − 3). The three due-date keys can be overridden per lease in the Leases `Params` (§B3.4). No hover texts for these four keys in the frontend yet (§B7.6). |
| Accounting_Calendar (wb_accounting_calendar) — migration 20261217000200 (backend 8480c71; run on the live database on 2026-12-18) | Month | Month, Close_Date, Notes | Optional per-month close date. `Month` YYYY-MM (the first 10 characters are read, so a date also works); `Close_Date` a date. A row wins over `Close_Working_Day` for its month; rows with an unreadable Month or Close_Date are ignored. Group "status". No upload tab; typed in the workbook or, since frontend 30c95bc, in My Database → Config → "Accounting calendar" (§B7.4). |
| Unit_Types (wb_unit_types) | Unit_Kind, Unit_Type | Unit_Kind, Unit_Type, LLP_Driver, LLP_Link_To_Event, LLP_Soft_Threshold_Years, Notes | `LLP_Driver` FC / FH / NONE. `LLP_Link_To_Event` is chosen from that unit type's events, and together with `LLP_Soft_Threshold_Years` it soft-bundles LLPs with that event. |
| Events (wb_events) | Unit_Kind, Unit_Type, Event_ID | Unit_Kind, Unit_Type, Event_ID, Event_Name, Driver, Hard_Limit, Soft_Threshold_Years, Workscope_Class, TAT_Days (+ read: Redelivery_Min_Remaining, legacy Redelivery_Min_Life_Years) | `Driver` FH / FC / CALENDAR_MONTHS / APU hours (`APUH`, `APU_HR`, `APU_HOURS`, `APU_HRS`), always a pick-list. `_Lists.Driver` replaces the built-in list. `Hard_Limit` is in the driver's unit. `TAT_Days`: turnaround time in days, from the start of the shop visit until the unit is back in service; blank (or negative) = none; rounded to whole days (§B4.9). No migration needed: the column lives in `data jsonb`. |
| Event_Costs (wb_event_costs) — migration 20261217000100 (run on the live database on 2026-12-18) | Unit_Kind, Unit_Type, Event_ID, Active_From_Year | Unit_Kind, Unit_Type, Event_ID, Cost, Currency, Cost_Year, Escalation_Pct, Active_From_Year, Notes | Cost of one shop visit per unit kind / type / event, with a yearly escalation. Group "status". For a visit in year Y the row with the largest `Active_From_Year` ≤ Y applies (older rows are the history; none active = no cost). Cost in Y = `Cost` × (1 + `Escalation_Pct`/100)^(Y − `Cost_Year`), exact, rounded half-up to the cent; `Cost_Year` blank = `Active_From_Year`. Blank `Unit_Type` = every type of that kind; an active row for the exact type wins. MR claims take the visit cost from Event_History, else the lease's Params `event_cost`, else this table (§B5.4, §B5.14). Numeric columns (§B3.1): Cost, Cost_Year, Escalation_Pct, Active_From_Year. Field details below the table. |
| Event_Links (wb_event_links) | Unit_Type, Source_Event, Target_Event | Unit_Type, Source_Event, Target_Event, Link_Type | `Link_Type` HARD (default) / SOFT. |
| Fleet (wb_fleet) | Tail | Tail, Aircraft_Family, MSN, Manufacture_Date, Operator, Owner, Leased_Owned, Status, Delivery_Date, Redelivery_Date, Extension_Date, LHENG_ESN, RHENG_ESN, APU_SN, Rent_Type, Monthly_Rent_USD, Monthly_Rent_EUR, Lease_Category, Asset_Kind | One row per asset. `Asset_Kind` is Aircraft / Spare Engine / APU; any spelling is accepted (AIRCRAFT, ENGINE…). A spare engine / APU row uses `Tail` = its serial. `Status` ACTIVE / SPARE, for spares only. `Leased_Owned` Leased / Owned. `Rent_Type` is FIXED / POWER BY FH / POWER BY DAY / POWER BY FC; owned assets have none. `Lease_Category` is never an entity name. `Monthly_Rent_USD`, else `Monthly_Rent_EUR`, is the lease rent when the lease's `Monthly_Rent` is blank (forecast RENT lines §B5.8; Rent schedule and Overview header §B7.5; Period 1 written by the first rent step §B5.8.1). |
| Components (wb_components) | Component_ID | Component_ID, Unit_Kind, Unit_Type, Installed_On_Tail, Position | Propellers, landing gear and spare units. `Position` SPARE means a spare. Since backend 16f440f (`sync_components`, §B6.3) the database keeps a row for every engine / APU serial named on a Fleet row (LHENG_ESN / RHENG_ESN / APU_SN) or a Unit_Movements row: a missing row is added (Unit_Kind ENGINE / APU, Unit_Type = the inferred type of §B4.10, else blank; Installed_On_Tail / Position from the Fleet record, LH / RH / APU); an existing row gets a blank Unit_Kind / Unit_Type filled, and Installed_On_Tail / Position set to the installation open today (Installed_Date ≤ today, Removed_Date blank or ≥ today; Position "LHENG" → "LH"), else to the Fleet record, when they differ. A typed Unit_Type is never changed; nothing is deleted. A blank Unit_Type of an installed engine / APU is inferred by the forecast (§B4.10). |
| Utilization (wb_utilization) | Unit_ID | Unit_ID, Unit_Kind, Annual_FH, Annual_FC, FH_FC_Ratio, Annual_Evolution_Pct, Min_Annual_FH, Max_Annual_FH, AOG_Lead_In_Months, Annual_APU_Hours, APU_Hours_Per_FH, Jan…Dec | Forward utilisation assumptions. The month columns hold the seasonal split. |
| LLP_Registry (wb_llp_registry) | Unit_ID, LLP_PN, LLP_SN | Unit_ID, Unit_Kind, LLP_PN, LLP_SN, Description, Counter, Limit_Cycles, ToGo, SLSV, Expected_Date | Installed LLPs per engine / APU. `SLSV` = cycles used (CSN). `Limit_Cycles` blank means the limit comes from the LLP catalogue. |
| LLP_Catalog (wb_llp_catalog) — migration 20261215000100 | Engine_Type, LLP_PN, Thrust | Engine_Type, LLP_PN, Thrust, Description, Life_Limit_Cycles, Catalog_Price, Currency, Price_Year, Price_History, Manufacturer, Notes | Manufacturer limits and prices. `Thrust` is normalised (27K, 33K, 24.5K); blank means any thrust. `Price_History` is JSON `{"2025": 500000, "2026": 520000}`. `Price_Year` / `Catalog_Price` hold the latest year. |
| Thrust_Map (wb_thrust_map) — migration 20261215000100 | Aircraft_Type, Engine_Type | Aircraft_Type, Engine_Type, Thrust, Notes | Aircraft type → thrust its engines run at. Blank `Engine_Type` means any engine. |
| Unit_Status (wb_unit_status) | Unit_ID, Event_ID | Unit_ID, Event_ID, Driver, SLSV_FH, SLSV_FC, SLSV_Months, SLSV_APUH, TSN, CSN, TSN_CSN_As_Of, Last_SV_Date, TSN_At_LSV, CSN_At_LSV, WS_Type, Redelivery_Min_Remaining, Redelivery_Min_Life_Years | Since-last-shop-visit counters per unit and event. A per-unit `Driver` overrides the Events driver. Can be derived from Event_History (§B4.8). |
| Settings, _Lists | _Row (positional) | free | `_Lists` columns feed the dropdowns: UnitKind, Driver, LinkType, WorkscopeClass, AircraftStatus, LeasedOwned, Position, RentType. Dropdowns always take the user's own values first; the built-in lists are fallbacks only. |

**Event_Costs fields** (as the code reads them, `financial/event_costs.py`; the planned spec
`cashflow_by_asset.md` §1.1 differs in places, noted in §B5.14):

| Column | Type / unit | Blank means | Rule |
|---|---|---|---|
| Unit_Kind | text, pick-list `_Lists.UnitKind` when set | row never matches | Compared trimmed, upper case, spaces → `_`; `AIRCRAFT` is read as `AIRFRAME`. Key. |
| Unit_Type | text | every type of that kind | Compared trimmed, upper case. Key (stored as `''` when blank). |
| Event_ID | text, pick-list = the tenant's Events `Event_ID` values (unique, in sheet order) | row never matches | Compared trimmed, upper case. Key. |
| Cost | number, money in `Currency`, in `Cost_Year` money | row skipped | Text with thousands commas is read (`"5,000,000"`). |
| Currency | text (ISO) | no currency (`''`): taken as the reserve's own, no warning | Upper-cased. |
| Cost_Year | integer year | = `Active_From_Year`; both blank = no escalation | Float values are truncated to int. |
| Escalation_Pct | % per year, compounding by whole calendar years | 0 | −100 % with a negative exponent gives no cost. |
| Active_From_Year | integer year | applies from the start (oldest possible row) | Key (stored as `''` when blank). |
| Notes | free text | — | e.g. the quote it comes from. |

### B3.3 History sheets

| Sheet (table) | Key | Columns | Meaning |
|---|---|---|---|
| Historic_Utilization (wb_historic_utilization) | Tail, Year, Month | Tail, Month, Year, FHs, FCs, Unit_Kind, Period_From, Period_To, TSN, CSN | Actual FH/FC per month. `Tail` = aircraft tail or unit serial. TSN/CSN are at the end of the reported period. |
| Event_History (wb_event_history) | Unit_ID, Event_ID, Event_Date | Unit_ID, Event_ID, Event_Date, TSN_At_Event, CSN_At_Event, Workscope, Shop, Cost, Currency, Notes | Past shop visits. `Cost` is the actual cost, used for lesser-of-cost and LLP claims. |
| Derate (wb_derate) | Unit_ID, Year, Month | Unit_ID, Year, Month, Derate_Pct, Assumed_Derate_Pct | Engine derate % per month (actual, or assumed). |
| Unit_Movements (wb_unit_movements) — migration 20261213000100 | Unit_ID, Installed_Date | Unit_ID, Tail, Position, Installed_Date, Removed_Date, Notes, Part_No, Installed_TSN, Installed_CSN, Removed_TSN, Removed_CSN | On-wing periods of engines / APUs. `Position` is LH / RH / APU (1/L/Left → LH, 2/R/Right → RH). A blank `Removed_Date` means still on wing. Edited on the Lease Manager Engines & APU tab and written by "Replace engine / APU" (§B7.5). `Installed_TSN` / `Installed_CSN` (existing columns, numbers) = the unit's TSN / CSN when it was installed: read by the technical engine's cycles per aircraft type (`cycles_by_application`, with `Removed_CSN`) and, since frontend 1077b95, written by the Engines & APU form and by "Replace engine / APU" (blank = null). Since backend e87ecfa the installations upload (`POST /db/movements/read`) reads them too, with `Removed_TSN` / `Removed_CSN` (§B8). Since backend 16f440f every save of a Unit_Movements row (row insert / update, `POST /db/movements/save`) also aligns Components (§B3.2 Components). |

### B3.4 Contract sheets

| Sheet (table) | Key | Columns | Meaning / allowed values |
|---|---|---|---|
| Leases (wb_leases) | Lease_ID | Lease_ID, Asset_Kind, Asset_ID, Asset_Type, Lessor, Leased_Owned, Delivery_Date, Redelivery_Date, Currency, Monthly_Rent, Rent_Escalation_Pct, Rent_Escalation_Date, Escalation_Frequency, Notes, Record_From | One lease per asset. `Asset_Kind` AIRCRAFT / ENGINE / APU. `Asset_ID` = tail for aircraft, serial for engine / APU. New aircraft leases get `Lease_ID` = the tail code after the dash (SX-DVS → DVS), and engines / APUs get the serial. Owned leases produce no lines. `Monthly_Rent` blank (or not a number) = no rent entered: the forecast, the Rent schedule and the Overview use the Fleet record's rent (`Tail` = Asset_ID; Monthly_Rent_USD, else Monthly_Rent_EUR), else none (§B5.8). `Currency` blank = that Fleet column's currency, else USD. Since backend fd2fa77 an optional column `Params` (JSON object; no migration, rows are JSON; not in the sheet's column list) holds lease-wide settings: `claim_balance_at` (return / induction, §B5.4; a rate's own Params win), `rent_grace_days`, `reserve_due_working_day`, `claim_reminder_days` (§B5.17). Text that is not a JSON object → WARNING "Lease <id>: Params is not a valid JSON object — ignored.". **`Record_From`** (date, backend 379c565; no migration, rows are JSON; in `financial/loader.py` `SHEET_COLUMNS` and `DATE_COLUMNS`): nothing (rent, MR, ledger rows, claims, balances, invoice checks, Cash Flows) is recorded before it; blank = from delivery. A balance dated on or before it is the opening balance the reserve starts from. A date outside [Delivery_Date, Redelivery_Date] → WARNING "Lease <id>: Record_From <YYYY-MM-DD> is outside the lease (<delivery> to <redelivery>) — ignored.". The loader keeps `record_from` and `record_start` = Record_From when it is after delivery, else Delivery_Date (§B5.19). Set by `POST /db/leases/{id}/record-from` (§B6.3) and the Overview "Record from" (§B7.5); Edit details does not offer it. |
| Lease_Periods (wb_lease_periods) | Lease_ID, Period_No | Lease_ID, Period_No, Period_Start, Period_End, Monthly_Rent, Currency, Rent_Escalation_Pct, Rent_Escalation_Date, Escalation_Frequency, Reason, Notes | `Reason` Original / Extension / Amendment. With no rows, one implicit period runs from Delivery_Date to Redelivery_Date with the lease's rent (blank lease rent: the Fleet record's Monthly_Rent_USD, else Monthly_Rent_EUR — in the forecast §B5.8, the Rent schedule and when a rent step writes Period 1). A blank Monthly_Rent is "no rent" (null), never 0; in the forecast a period row with a blank rent takes the lease's rent (after the Fleet fallback). The rows drive the RENT lines (§B5.8). The Lease overview's Rent schedule writes them through the rent-step routes (§B5.8.1): the first step writes the implicit period out as Period 1 (Reason "Original"), each step splits the period containing its date, and periods are renumbered 1…n in date order. `Rent_Escalation_Pct` blank = no escalation in that period. Rent lines start at Period 1's `Period_Start` (the implicit period: Delivery_Date); since frontend 1077b95 the Rent schedule's "Rent charged from" edits Period 1's `Period_Start` (or writes Period 1 when there are no rows, §B7.5). |
| Lease_Events (wb_lease_events) | Lease_ID, Event_ID, Unit_ID, Period_No | Lease_ID, Event_ID, Unit_ID, Payment_Type, Method, Basis, Rate, Rate_Table_ID, Rate_Start_Date, Escalation_Pct, Escalation_Date, Escalation_Frequency, Reimbursable, Reimbursement_Cap, Delivery_Condition, EOL_Direction, Adjustment_Method, Adjustment_Date, Params, Period_No, Currency, Charge_From_Date, Rate_End_Date | One rate. `Payment_Type` MR / EOL. `Method`: §B5.2. `Basis` FH / FC / MONTH / APU_HR. Blank `Unit_ID` means every unit carrying the event on the asset. `Currency` is the rate's own currency (blank = the lease currency). `Reimbursable` Yes (blank = Yes) / No. `EOL_Direction` MIRROR / ONE_WAY. `Adjustment_Method` ANNUAL_TRUE_UP or blank. `Params`: JSON, §B3.7. `Period_No` blank = the row governs every lease period; a number = only that period (its own row first, else the blank row; a period with neither gets no MR / EOL). Rent steps shift these numbers, copy a split period's rows to its new part and move a removed period's rows to the period it joins (§B5.8.1). **`Charge_From_Date` / `Rate_End_Date`** (dates, backend 379c565; no migration; in `SHEET_COLUMNS` / `DATE_COLUMNS`): the rate is charged only on days inside [Charge_From_Date, Rate_End_Date], both inclusive; blank = the rate start / the lease end. The escalation still runs from `Rate_Start_Date` (a copied rate continues at the same level). Written by an engine / APU replacement (removed unit: Rate_End_Date = removal date; installed unit: Charge_From_Date = installation date, §B5.19) and editable through `POST /db/rates/{lease}/event`. Rate_End_Date before Charge_From_Date → WARNING "<where>: Rate_End_Date before Charge_From_Date — the rate is never charged.". |
| Rate_History (wb_rate_history) | Lease_ID, Event_ID, Unit_ID, Effective_From | Lease_ID, Event_ID, Unit_ID, Effective_From, Period_No, Rate, Rate_Table_ID, Basis, Currency, Escalation_Frequency, Reason, Source, Notes | Dated rates and tables. `Reason` Contract / Escalation / True-up / Amendment. `Source` Invoice / Letter / Calculated. Notes "Applied rate" marks the applied (billed) rate of a reconciliation year. `Period_No` blank = every period; a row numbered for a period follows the rent steps (§B5.8.1). `Escalation_Frequency` blank = the Lease_Events row's. An Amend row (§B7.5) has blank Period_No and Escalation_Frequency, so it escalates with the Lease_Events row's %, frequency and anniversary dates (§B5.3). |
| Rate_Tables (wb_rate_tables) | Rate_Table_ID, Ratio, Derate | Rate_Table_ID, Ratio, Derate, Derate_To, Rate | Rate matrices. `Ratio` = FH/FC. `Derate` % (and `Derate_To` for bands). Table IDs written by the app: `<Lease_ID>-<Event_ID>[-<Unit_ID>]-<year>`. |
| MR_Opening_Balances (wb_mr_opening_balances) | Lease_ID, Event_ID, Unit_ID, As_Of_Date | Lease_ID, Event_ID, Unit_ID, As_Of_Date, Balance, Currency, Notes | Reserve balance at the close of a date (e.g. a lessor statement). Every row resets the running balance from its date, also rows dated after Config As_Of_Date; older rows stay in force for their own date (§B5.4, backend e82fdb1). A row dated before delivery stands at delivery; a row dated after redelivery is not used; a row in another currency than the reserve's is left out (C11). Rows entered with a rate carry Notes "Entered with the rate". Since backend 379c565: a row dated on or before the lease's Record_From is the opening balance (note "(record start)"); a row added or edited in the app (`POST`/`PUT /db/table/MR_Opening_Balances/row`) must name a rate of the lease (§B5.19 "Balances belong to a rate"); a carry writes two rows on the date (Notes "Carried to <unit> on <D Mon YYYY>" / "Carried from <unit> on <D Mon YYYY>" at a replacement, "<amount> carried from <unit> on <D Mon YYYY>" from Reserves & claims), a close writes Balance 0 (Notes "Balance of <unit> closed (<amount> paid on <D Mon YYYY>)"), an opening balance at a replacement Notes "Opening balance of <unit> at installation". Rows written straight to the store (uploaded workbook) are not checked. |
| MR_Ledger (wb_mr_ledger) | Lease_ID, Event_ID, Unit_ID, Date, Type, Reference | Lease_ID, Event_ID, Unit_ID, Date, Type, Reference, Amount, Currency, Notes | `Type` Accrual / Payment / Claim / Reimbursement / Adjustment. Each row replaces the computed line of its own month and reserve only, in any month (§B5.4, backend e82fdb1). Claims entered on Reserves & claims are `Claim` rows with a positive `Amount`, `Reference` (typed, else `CLAIM-<date>`) and `Currency` = the form's Currency field upper-cased (blank = null = the lease currency; frontend 1051b48). Invoice Controlling posts `Reference` "<invoice no.>/<line no.>"; since backend fd2fa77 a reopened line adds the reversal "<ref> reopened" (Notes "reopened: <reason>") and a later approval "<ref> (2)", "(3)" …; the engine drops a "<ref> reopened" row together with the rows it takes back (§B5.4, §B5.16). Since backend 379c565: rows dated before the lease's Record_From are not recorded (INFO "Lease <id> <event> <unit>: <n> MR_Ledger row(s) before Record_From <date> — not recorded (the opening balance holds them)."); a row added or edited in the app must name a rate of the lease ("claim" for Type Claim, else "ledger entry"; §B5.19); closing a balance at a replacement writes Type "Claim", Reference `CLOSE-<unit>-<YYYY-MM-DD>`, Notes "Balance of <unit> closed at the replacement". |
| Lease_Provisions (wb_lease_provisions) — migration 20261213000100 | Lease_ID, Provision_ID | Lease_ID, Provision_ID, Type, Start_Date, End_Date, Params, Notes | `Type` RENT_REDUCTION ("Rent reduction — spare engine / APU installed") / OTHER ("Other provision"). `Provision_ID` = `RR-` or `SP-` + a base-36 time stamp. `Params`: §B3.7. Shown and edited on the Lease Manager Terms tab (§B7.5). |

### B3.5 Documents, invoices, notifications, workspace
- **Invoice_Lines (table `invoice_lines`):**
  - Key: Doc_ID, Invoice_No, Line_No.
  - Columns: Lease_ID, Event_ID, Unit_ID, Year, Month, Line_Type, Quantity, Quantity_Unit, Rate,
    Amount, Currency, Notes, Reported_FH, Reported_FC, Allocation_Confidence, Approved, Asset_Ref,
    Allocation.
  - `Line_Type` Rent / MR / EOL / Adjustment / Other. `Quantity_Unit` FH / FC / Month.
  - `Approved` Yes (yes / true) marks an approved line. Since backend e82fdb1 the per-asset cash
    flow (§B5.15) applies approved MR / Adjustment lines not yet in MR_Ledger as ledger rows and
    lets approved Rent lines replace the rent estimate of their month; rejected or pending lines
    leave the estimate.
  - **Since backend 8480c71** (Invoice Controlling, §B5.16) `INVOICE_LINE_COLUMNS` also has
    `Description` (the line's wording as printed), `Rate_Label` (the lease rate the line is matched
    to, e.g. "PRSV ESN 900111", "Rent"), `Doc_Type` (invoice / credit_note / debit_note), `Refers_To`
    (the earlier invoice number the document refers to or replaces), `Category` (maintenance /
    claims on MR lines) and `Additional` (TRUE = approved as an additional charge). They live in
    the row's `data jsonb`: no migration.
  - **Since backend fd2fa77** also `Confirmed` (the check ids the user confirmed, joined ","),
    `Decision_Note` ("Approved over limit: <reason>", "Confirmed: <check texts joined "; ">",
    "Reopened: <reason>") and `Split_From` (the line number a split part came from; parts are
    numbered "<n>-1", "<n>-2" …). Line_Type Other lines get Category "other". JSON row data: no
    migration.
  - **Line state** (`store/invoices.line_state`): `approved` when Approved is yes / true / y / 1;
    `rejected` when Notes starts with "Rejected:" (case-insensitive); else `pending`. A line
    "needs a decision" unless its Line_Type is Other; it is "assigned" (may be approved) when it
    needs a decision, has a Lease_ID, Allocation is not "unallocated" and it is Rent or has an
    Event_ID.
  - **Sign** (`invoice_control.tag_lines`, + = cash out for the lessee): a claims document's MR
    lines are stored negative (invoice / debit note) or positive (credit note, it reduces the
    claim); rent / maintenance credit notes are stored negative; invoices and debit notes as
    printed.
- **documents:** one row per stored file.
  - Fields: Doc_ID, Kind, File_Name, Lease_ID, Asset_ID, Year, Month, Uploaded_At,
    Extraction_Status, Notes, Status, Invoice_No, Invoice_Date, Lessor, Currency, Total_Amount,
    Approved_By, Approved_At, Reject_Reason.
  - Kinds: Contract / Invoice / Statement / Other.
  - Statuses: uploaded → read → pending_approval → approved / approved_with_difference / rejected.
  - Files are in the private bucket `fleet-docs` at `<tenant_id>/…`.
  - Invoice Controlling (backend 8480c71) keeps its facts in `Notes`, no extra column:
    "Invoice Controlling[ (<rent | maintenance | claims>)][ · <credit_note | debit_note>][ · refers
    to <invoice no.>]" (written by `doc_notes`, read back by `doc_meta`; example "Invoice
    Controlling (claims) · credit_note · refers to CL-0001"). Since backend fd2fa77 also "· entered
    by hand" (manual entry) and "· sha256 <the first 32 hex characters of the file's SHA-256>"
    (same-file check); `doc_meta` returns `{category, doc_type, refers_to, hash, manual,
    controlled (Notes starts with "Invoice Controlling")}`. A hand-entered invoice is stored as
    the file "<invoice no.> (entered by hand).json" (the header and lines as JSON).
  - Board status of a document (`BOARD_DOC_STATUS`): pending_approval / read / uploaded →
    `to_review`; approved, approved_with_difference, rejected unchanged.
- **notifications:** stored per tenant, with read / dismissed flags. Kinds (`NOTIFICATION_KINDS`):
  off_lease_gap, escalation_due, adjustment_due, redelivery_due, period_ending,
  invoice_pending_approval, invoice_difference, consistency_error and, since backend 8480c71,
  invoice_not_received and month_close_due (the check constraint is widened by migration
  20261217000200). Since backend fd2fa77 no new kind: "Claim not sent" is an
  `invoice_not_received` item with `reason` claim_not_sent, and "Invoices waiting for a lease (n)"
  is a computed `invoice_pending_approval` item with id `invoice_waiting_for_lease` (§B5.17).
- **tenants:** id, name (default "My workspace"), created_at, last_updated_at, as_of_date,
  updated_at.
- **tenant_members:** role owner / admin / member.
- **audit_log** and **tenant_sheets**: as described in §B3.1.

### B3.6 Migrations (`supabase/migrations/`, applied in the Supabase SQL editor or with the CLI)

| File | Creates |
|---|---|
| 20261207000100_tenancy.sql | tenants, tenant_members, audit_log, tenant_sheets, `set_updated_at()`, `create_tenant()`, RLS (member of the tenant) |
| 20261207000200_workbook_tables.sql | one `wb_*` table per sheet (generated from schema.py), RLS |
| 20261207000300_documents.sql | documents, invoice_lines, notifications |
| 20261207000400_erase.sql | `erase_tenant()`: deletes every row of the tenant |
| 20261207000500_storage.sql | private bucket `fleet-docs` and its per-tenant policies |
| 20261213000100_provisions.sql | wb_lease_provisions, wb_unit_movements; replaces `erase_tenant()` to include them |
| 20261215000100_llp_catalog.sql | wb_llp_catalog, wb_thrust_map; replaces `erase_tenant()` to include them |
| 20261217000100_event_costs.sql | wb_event_costs; replaces `erase_tenant()` to include it (backend d33fa97; run on the live database on 2026-12-18) |
| 20261217000200_accounting_calendar.sql | wb_accounting_calendar; widens `notifications_kind_check` with invoice_not_received and month_close_due; replaces `erase_tenant()` to include the table (backend 8480c71; run on the live database on 2026-12-18) |

**`20261217000100_event_costs.sql`** (idempotent: `if not exists` / `drop … if exists` / `create
or replace`; safe to run again):
- `public.wb_event_costs`: `tenant_id uuid not null references public.tenants(id) on delete
  cascade`, `k_unit_kind`, `k_unit_type`, `k_event_id`, `k_active_from_year` (all `text not null
  default ''`), `row_no integer not null default 0`, `data jsonb not null default '{}'::jsonb`,
  `updated_at timestamptz not null default now()`; primary key (tenant_id, k_unit_kind,
  k_unit_type, k_event_id, k_active_from_year).
- Index `wb_event_costs_order_idx` on (tenant_id, row_no); trigger `wb_event_costs_updated_at`
  (before insert or update, `public.set_updated_at()`).
- RLS on; policies `wb_event_costs_select` / `_insert` / `_update` / `_delete` for
  `authenticated`, each `tenant_id in (select tenant_id from public.tenant_members where user_id =
  auth.uid())` (update: both using and with check); `revoke all … from anon`; `grant select,
  insert, update, delete … to authenticated`.
- `public.erase_tenant(p_tenant uuid)` (security definer, `search_path = public`): raises
  `'not the owner of this workspace'` (errcode 42501) unless the caller is the tenant's `owner`;
  deletes the tenant's rows from wb_config, wb_unit_types, wb_events, wb_event_links, wb_fleet,
  wb_components, wb_utilization, wb_llp_registry, wb_unit_status, wb_settings, wb_lists,
  wb_historic_utilization, wb_event_history, wb_derate, wb_leases, wb_lease_periods,
  wb_lease_events, wb_rate_history, wb_rate_tables, wb_mr_opening_balances, wb_mr_ledger,
  wb_lease_provisions, wb_unit_movements, wb_llp_catalog, wb_thrust_map, wb_event_costs,
  invoice_lines, tenant_sheets, documents, notifications, audit_log; then writes one audit_log
  row (action `erase`, detail `tenant erased at <UTC YYYY-MM-DDTHH:MM:SSZ>`) and sets
  `tenants.last_updated_at` and `as_of_date` to null. Execute revoked from public / anon, granted
  to authenticated. Because this function deletes from wb_lease_provisions, wb_unit_movements,
  wb_llp_catalog and wb_thrust_map too, the two earlier later-migrations should be run first
  (in date order); otherwise "Erase everything" fails on the missing table.
- `supabase/migrations/README.md` lists it with "Until it runs, Event_Costs reads as empty and
  saving to it says to run it" (its row sits above the `20261207000500_storage.sql` row there,
  out of date order).

**`20261217000200_accounting_calendar.sql`** (backend 8480c71; idempotent, safe to run again; run
on the live database on 2026-12-18, see below; `schema.LATER_TABLES` maps Accounting_Calendar to it, so until it
runs the sheet reads as empty and saving to it says to run it):
- `public.wb_accounting_calendar`: `tenant_id uuid not null references public.tenants(id) on
  delete cascade`, `k_month text not null default ''`, `row_no integer not null default 0`, `data
  jsonb not null default '{}'::jsonb`, `updated_at timestamptz not null default now()`; primary key
  (tenant_id, k_month). Index `wb_accounting_calendar_order_idx` (tenant_id, row_no); trigger
  `wb_accounting_calendar_updated_at`; RLS and the four member policies
  `wb_accounting_calendar_select` / `_insert` / `_update` / `_delete`, revoke from anon, grant to
  authenticated — the same pattern as wb_event_costs above.
- `notifications`: `drop constraint if exists notifications_kind_check`, then `add constraint
  notifications_kind_check check (kind in ('off_lease_gap', 'escalation_due', 'adjustment_due',
  'redelivery_due', 'period_ending', 'invoice_pending_approval', 'invoice_difference',
  'consistency_error', 'invoice_not_received', 'month_close_due'))`.
- `erase_tenant()`: as in 20261217000100 plus `delete from public.wb_accounting_calendar` (after
  wb_event_costs, before invoice_lines); same owner check, audit row and grants.
- `supabase/migrations/README.md` lists this file since backend 7f1f4e0 ("`wb_accounting_calendar`
  (month close dates), notification kinds `invoice_not_received` and `month_close_due`,
  `erase_tenant()` covering it. Until it runs, Accounting_Calendar reads as empty") and also
  `20261215000100_llp_catalog.sql` ("`wb_llp_catalog`, `wb_thrust_map` (LLP catalogue, thrust
  map) + `erase_tenant()` covering them"). Both rows sit above the `20261207000500_storage.sql`
  row, out of date order, like the Event_Costs row.
- `tests/store/test_migrations.py` now accepts a notification kind found either in the
  `notifications` create statement or in a later `add constraint notifications_kind_check`.

**Live database, 2026-12-18.** `20261217000100_event_costs.sql` and
`20261217000200_accounting_calendar.sql` were run on the live database on 2026-12-18 (with the
user's approval) and checked afterwards: both tables (`wb_event_costs`, `wb_accounting_calendar`)
exist with their 8 row-level policies, `notifications_kind_check` accepts every kind including
`invoice_not_received` and `month_close_due`, and `erase_tenant()` deletes from both tables. Event
costs and the accounting calendar therefore save and load on the live database.

### B3.7 Params JSON (Lease_Events and Lease_Provisions)

**Lease_Events.Params keys:**

| Key | Values | Meaning |
|---|---|---|
| escalation_schedule | `{"2027": 4.2, "2028+": 3.0}` | Escalation % by year. A single-year entry wins over `YYYY+` ("from that year on, until the next YYYY+"). Years not covered use Escalation_Pct. |
| covers | list or ";"/","-separated string of Event_IDs | Combined rate: one reserve on the asset; a visit of any covered event is claimed from it. |
| ratio_lookup | interpolate (default) / bands | FH/FC lookup in the matrix. |
| initial_ratio, initial_derate | number | First-year provisional inputs for ANNUAL_TRUE_UP. |
| reimbursement | full (default) / lesser_of_cost | Claim basis. |
| claim_balance_at | return (default) / induction (also read: removal, induction_date, shop_entry) | Which reserve balance a claim draws on (backend fd2fa77, §B5.4). The rate's Params first, then the lease's (Leases `Params`). |
| event_cost, event_cost_date, event_cost_escalation_pct | number, date, % | Estimated shop-visit cost, and how it escalates. |
| lessor_contribution, lessor_contribution_escalated | number, bool (default escalated) | Lessor contribution paid at the first shop visit. |
| running_rate, running_rate_date | number, date | Rate running now as entered (shown, not used in the maths). |
| llp_source | catalog / direct | LLP rate from catalogue prices, or a typed rate. |
| stub_pct | % | Stub life % for the catalogue LLP rate. |
| llp_reserve | per_llp / pooled | How an LLP reserve pays claims. |
| llp_escalation | catalog (default) / pct | Escalation of a catalogue LLP rate. |
| opening_balance | number (legacy) | Still read. New balances go to MR_Opening_Balances. |
| paused | `[{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD"}]` | Backend 379c565. Days not charged (both inclusive): the unit was off this lease and came back (written by a replacement that puts a unit back, §B5.19). Entries with a missing / unreadable date or `to` < `from` are skipped. |
| type_change_date, type_change_to | date, MR / EOL | Backend 379c565. From that date the rate is paid the other way ("Changes from <D Mon YYYY> to MR / EOL"). Incomplete (one of the two missing or `to` not MR / EOL) → WARNING "<where>: type_change_date / type_change_to (MR or EOL) incomplete — ignored."; `to` = the row's own Payment_Type → WARNING "<where>: changes to <to> but is already <to> — ignored."; to EOL without Delivery_Condition → WARNING "<where>: changes to EOL from <date> but has no Delivery_Condition — the change is ignored." (§B5.19) |
| eol_to_reserve | yes / no (also true / 1 / on / y; default no) | Backend 379c565. "EOL paid becomes MR reserve": the rate's EOL payment is added to its MR reserve on the payment date (claimable) instead of a one-off cash item. |
| eol_paid_amount, eol_paid_date | number, date | Backend 379c565. The EOL amount actually paid and its date; both needed, then it replaces the computed EOL (§B5.19). |

The five keys above are written by `POST /db/rates/{lease}/payment-type` (type change, eol_*) and
by `POST /db/leases/{lease}/replace-unit` (paused) and are also editable through `POST
/db/rates/{lease}/event` (§B6.3). The rate wizard keeps them on Edit (`keptParams`, §B7.5).

**Lease_Provisions.Params keys (RENT_REDUCTION):**
- `positions`: subset of LH, RH, APU.
- `basis`: amount | percent, with `amount` or `percent` (percent of the month's rent).
- `start_rule`: install | days_after, with `days`.
- `spares`: list of serials. Empty means any known engine / APU that is not the aircraft's own.
- `settlement`: monthly | end_of_lease.
- `periods`: `[{from, to, amount|percent, note}]`.
- `replacement`: `{on, positions}`.
- `excerpts`: references to the contract excerpts kept in Documents.
- `title`: for OTHER.

## B4. Technical engine rules (`technical/engine.py`)

### B4.1 Horizon and utilisation
- `as_of` is the month end of Config `As_Of_Date` (blank → today).
- Months are month ends from `as_of` to the later of `as_of` + 144 months
  (`DEFAULT_HORIZON_MONTHS`) and the latest Redelivery_Date / Extension_Date in Fleet.
- Utilisation for month m in year y after as_of:
  - `growth = (1 + Annual_Evolution_Pct/100)^y`
  - `FH_m = clamp(Annual_FH × growth, Min_Annual_FH, Max_Annual_FH) × share_m`
  - `FC_m = Annual_FC × growth × share_m` (no clamp)
  - `share_m` = that month's column ÷ the sum of the month columns. If there are none, or they sum
    to 0, it is 1/12.
  - `APUH_m = Annual_APU_Hours × growth × share_m`, else `FH_m × APU_Hours_Per_FH` (default 1).
  - `AOG_Lead_In_Months` = n sets the first n months to zero.
- An engine or APU installed on an aircraft uses the aircraft's utilisation unless it has its own
  row. In `run()` this holds since backend 8480c71 (`unit_utilisation(util_map, uid, tail)`: the
  unit's own Utilization row, else the host tail's), for installed engines / APUs and for
  propellers; before it `run()` passed only the unit's own row, so a unit without one had no
  flying and no projected shop visits while finance billed MR on the tail's flying (review P1-1).
  Spares are unchanged; a unit with no row anywhere still gets no flying. The finance engine uses
  the same rule (`_Ctx.util`, §B5.1). Tests (`tests/technical/test_inherit_utilisation.py`,
  fictional TS-INH with EN-1 and AP-1, As_Of 30 Nov 2026, PRSV FH limit 1,000 TAT 30 and APU_SV
  APUH limit 1,000 TAT 20, both at SLSV 700): aircraft row 1,200 FH / 600 FC / 600 APU h a year →
  EN-1 due 2027-02-28 (300 FH at 100 a month), AP-1 due 2027-05-31 (300 h at 50 a month); an own
  EN-1 row of 3,600 FH wins → 2026-12-31; no Utilization rows → no visit for either.

### B4.2 Starting counters
- Taken from Unit_Status. The per-unit `Driver` beats the Events driver.
- FC prefers the counter difference `CSN − CSN_At_LSV`.
- APU hours fall back to `SLSV_FH`.
- Any SLSV column present is used (tolerant pick-up).

### B4.3 Monthly loop (per unit, per event)
- Month 0 has no increment. Each later month adds the driver's utilisation; a calendar event adds 1
  per month.
- **Limit reached** (`slsv ≥ Hard_Limit`): a visit with trigger `LIMIT`.
  - FH / FC events keep the overshoot: `slsv = slsv − limit`.
  - Calendar and linked events reset to 0.
- **Links:**
  - A HARD target always resets with its source (trigger `HARD_LINK`).
  - A SOFT target resets only if `limit − slsv ≤ Soft_Threshold_Years × annual utilisation of the
    next 12 months` (calendar: × 12), trigger `SOFT_BUNDLE`.
  - Reason text example: "Performed earlier with X — soft link (within N months of its limit)".
- **LLPs:**
  - Each registry part becomes event `LLP_<serial>`, FC-driven.
  - The limit is `Limit_Cycles`, else the catalogue (§B4.6). SLSV = the registry SLSV.
  - At the limit: trigger `LLP_REPLACEMENT`.
  - When Unit_Types has `LLP_Link_To_Event` + `LLP_Soft_Threshold_Years`, LLPs within that many
    years of their limit are replaced at that event's visit (soft bundle). With no threshold there
    is no bundling.
- **Redelivery condition:**
  - In the redelivery month (Extension_Date, else Redelivery_Date), if
    `limit − slsv < Redelivery_Min_Remaining` (in the driver's own unit), a visit is added with
    trigger `REDELIVERY`.
  - It cascades HARD links only.
  - The per-unit Unit_Status value beats the Events value. Legacy `Redelivery_Min_Life_Years` is
    still read.
- **No status, no projection** (backend e87ecfa, alignment item 2; `has_status`,
  `project_without_status`). A unit × event has a status when its Unit_Status row has a
  `Last_SV_Date` or any counter (SLSV FH / FC / months / APU h, FC counter; TSN, CSN, CSN_At_LSV,
  TSN_At_LSV), or an Event_History row exists for it (`consistency.event_history`). Without one
  the event is flagged `no_status`: it is never projected — no counting, no shop visit, no reset,
  no HARD / SOFT link from or to it, no redelivery check — for every unit kind (airframe 24MT /
  36MT / 48MT included). It is listed in `Projection.missing_status`
  `{unit_id, tail (else "SPARE"), kind, unit_type, event_id, event_name, text}` with text
  "<unit>: no status for <Event_ID> (no Unit_Status, Event_History or last shop visit date) — not
  projected."; its Unit Status row gets `Final_SLSV` null and `Status` "missing", its unit series
  `no_status: true`. Config `Project_Without_Status` = Yes / Y / True / 1 / On keeps the earlier
  rule (projected from 0, `missing_status` []). The finance side's `has_status` (§B5.15) counts a
  `Last_SV_Date` too since e87ecfa. Test `test_no_status_no_projection_and_listed` (TS-NOS,
  AIRFRAME 24MT / 36MT / 48MT CALENDAR_MONTHS, no Unit_Status): no events, missing 24MT / 36MT /
  48MT with "not projected"; a 24MT row SLSV_Months 20 → only 24MT projected; a 36MT row with only
  Last_SV_Date 1 Jun 2025 → 36MT not missing; an Event_History 48MT row → not missing; Config Yes →
  all three projected, missing [].
- **Units projected:**
  - Airframe, LH/RH engines and APU from Fleet.
  - Installed propellers and landing gear from Components (landing gear belongs to the tail).
  - Spare units: Position SPARE, or Fleet spare-engine / APU rows (family "Spares").

### B4.4 Outputs
- **Event log:** one row per visit, with Date, Tail, Position, TAT_Days, Return_Date, Unit_ID,
  Unit_Kind, Unit_Type, Event_ID, Event, Driver, SLSV_at_SV, Trigger, Reason, Est_Cost,
  Cost_Currency. `TAT_Days` = the event's own `_tat` (0 when blank; LLP events always 0);
  `Return_Date = Date + TAT_Days` days (§B4.9).
- **Unit series:** the monthly counters, for the Excel export and the EOL calculation.
- **Powerplant units:** the next date, next event and reason per engine / APU.
- **LLP projected date:** the soonest projected replacement among all `LLP_<sn>` events, including
  bundles.
- **Missing status** (e87ecfa): `Projection.missing_status` (§B4.3), served by
  `GET /forecast/missing-status`.

### B4.5 Interpolation (shared helpers)
- `interp_1d` interpolates linearly. `step_1d` uses from–to bands, without interpolation.
- Both clamp at the table edges and never extrapolate.
- Derate bands are `[Derate, Derate_To)`, with the top band inclusive:
  - Below the lowest band → the lowest band. Above the highest → the highest.
  - A value in a gap uses the band with the nearest bound (a tie goes to the lower band).
- A grid of points (FH/FC × derate) is interpolated bilinearly.

### B4.6 Thrust, LLP catalogue and proration
- **`norm_thrust`:** "27,000 lbf" / "27k" / 27000 → "27K"; 24500 → "24.5K".
- **`thrust_map`:** (aircraft type, engine type or "") → thrust.
- **`unit_application(serial)`:** the thrust mapped for the aircraft type the engine is on, else
  that aircraft type.
- **`catalog_entry(engine type, P/N, application)`** picks, in order:
  1. the row for that application;
  2. the row with no application;
  3. the only row with that P/N in any type;
  4. a loose match;
  5. the lowest limit.

  When the thrust is unknown, it takes the lowest limit. Tests:
  - P/N ambiguous across types → none.
  - "thrust unknown: the lowest limit" (15,000 vs 20,000).
- **Proration** (Config `LLP_Prorate_By_Aircraft` = Yes; off by default):
  - Cycles flown per application come from Unit_Movements (`Installed_CSN` → `Removed_CSN`); an
    open period runs to the current CSN.
  - `life used = Σ cycles_a ÷ limit_a`. Cycles at an unknown application count at the lowest
    limit.
  - Equivalent cycles = `life used × the current limit`. Used only when the registry has no limit.
  - Worked test: 6,000 FC at limit 25,000 + 4,000 FC at limit 20,000 → 24 % + 20 % = 44 %
    → remaining ≈ 11,200 of 20,000.
- **`llp_rate(parts, stub, year)`:**
  - `rate_part = price_in(year) ÷ (limit × (1 − stub%/100))`
  - `total = Σ rate_part`
  - `weight_part = rate_part ÷ total`
  - It returns the parts, their years and the missing parts (parts with no price or limit).
  - `price_in(year)` = that year's price, else the latest earlier year, else the earliest year.

### B4.7 Consistency (`consistency.py`)
- C01–C09, X01, X02: as in Part A §4.
- Codes added since:
  - **C10**: a ledger claim is greater than the reserve balance.
  - **C11**: an opening balance or ledger row in a currency other than the lease / rate currency.
    It is an error, and the row is excluded.
  - **C12**: TSN/CSN differ across a unit's rows (info).
  - **C00**: the check itself failed.
- Derived counters: `SLSV_Months = days ÷ 30.4375`.

### B4.8 Event_History → counters
- Event_History (date + TSN/CSN at the event) derives the since-visit counters (one source of
  truth).
- Every inconsistency is flagged, both within the file and between the Excel file and the
  database (Part A §4).

### B4.9 Turnaround time (TAT) and downtime
Source: `Events.TAT_Days` (backend ea73f74, fc04fc8, 07e7b1a; frontend e7a4faf). The round-2
rules (07e7b1a) answer findings T1, T2, T3, T4 and T6 of `docs/qa/PRODUCT_REVIEW_20261217_0119.md`;
its other findings are listed in §B11.

- **Reading.** `_events_by_type` reads `TAT_Days` into the event as `tat`. `_tat(e)` turns it into
  whole days: `int(round(tat))`; blank, text, NaN or negative → 0. Tests: blank / NaN → 0, 45.0 → 45,
  −3 → 0.
- **Event log.** Every projected visit (LIMIT, HARD_LINK, SOFT_BUNDLE, LLP_REPLACEMENT, REDELIVERY)
  carries `TAT_Days = _tat(event)` and `Return_Date = Date + TAT_Days` days. `Date` is the
  projection month end.
- **LLP events take the engine visit's TAT (T3).** When the unit type has an `LLP_Link_To_Event`
  (Unit_Types) and that event is on the unit, every LLP event (`LLP_<sn>`) of the unit gets
  `tat` = the link event's `tat` (whether or not `LLP_Soft_Threshold_Years` is set). An LLP that
  reaches its limit on its own therefore grounds the engine for that TAT. Without a link event,
  LLP events have no `tat` (0).
- **`downtime_fraction(dates, start, days)`.** For each projection month (month-end dates), the
  share of the calendar month inside `[start, start + days)`:
  `share = min(1, overlap_days ÷ days_in_month)`; 0 when `days` ≤ 0. Test: months Jan–Mar 2027,
  start 31 Jan 2027, 29 days (→ 1 Mar exclusive) → Jan 1/31, Feb 1.0, Mar 0.
- **`off_union(ms, me, intervals)` (T6).** Share of the period `[ms, me)` covered by the union of
  `[start, end)` intervals: each interval is clipped to the period, the clipped intervals are
  sorted and merged (overlaps counted once), and
  `share = min(1, merged_days ÷ max(days of the period, 1))`. Test
  (`test_overlapping_downtimes_count_once`): June 2027, intervals 1–16 Jun and 10–26 Jun → 25/30.
- **`downtime_union(dates, intervals)`.** For each projection month (month start of each date to
  one month later), `off_union` of all the intervals.
- **Downtime intervals per unit.** `_project_unit` keeps the unit's original monthly FH, FC and
  APU hours (`fh0`, `fc0`, `apuh0`) and a list `off` of downtime intervals
  `(start, start + TAT_Days days)`: the airframe groundings of its tail (below) and its own visits.
  The flying used is always `original × (1 − downtime_union(dates, off))`, so overlapping
  downtimes (an engine visit while the aircraft is in a check) are counted once.
- **The unit's own downtime (technical engine).** When events reset in month i (limit reached):
  - **One downtime per visit (T2):** `tat` = the largest `TAT_Days` among all events of this unit
    written to the event log in that step: the events that reached their limit, the HARD- and
    SOFT-linked events done with them, and LLPs replaced with them. The longest workscope sets
    the downtime.
  - The interval `(month-end date, + tat days)` is added to `off`, and months i+1 onward are
    recomputed as `original × (1 − downtime_union)`; month i itself and earlier months are left
    unchanged. FH / FC / APU-hour counters stand still while the unit is in the shop, and its next
    FH / FC visit moves later.
  - **Calendar checks count from release (T4):** for each event done in that visit whose driver
    starts with `CALENDAR`, after the reset `slsv = slsv − tat ÷ (365.25 ÷ 12)` (months), so its
    next due date counts from `Return_Date`, not from the visit start. Calendar events still add
    1 per month.
  - Redelivery visits carry TAT_Days / Return_Date but add no downtime.
  - Test (`test_tat_freezes_the_unit_and_moves_the_next_visit`): 300 FH / 100 FC a month, limit
    3,000 FH, SLSV 2,900. Without TAT: TAT_Days 0. With 92 days: TAT_Days 92,
    Return_Date = Date + 92 days, and the next visit is at least 85 days later than without TAT.
  - Test (`test_linked_event_tat_sets_the_downtime`): engine E1, 300 FH a month from 31 Dec 2026;
    event A (FH limit 3,000, SLSV 2,900, TAT 30) HARD-linked to B (FH limit 20,000, SLSV 1,000,
    TAT 90). A is due in January 2027 and B goes with it; the downtime is 90 days, so A's
    since-visit series for Feb–May 2027 is 200.0, 200.0, 200.0, 200.0 (no FH Feb–Apr).
  - Test (`test_calendar_check_counts_from_release`): airframe C-check, CALENDAR_MONTHS limit 24,
    23 months used, TAT 61, 300 FH a month from 31 Dec 2026. The check is done in January 2027
    and the unit is back early April 2027; the next check is on or after 31 Mar 2029 (24 months
    after release, not January 2029).
- **Aircraft on the ground (airframe events).** Airframes are projected first, then each tail's
  engines / APU, propellers and landing gear. For every unit that is not an AIRFRAME and has a
  tail, each AIRFRAME event of that tail with TAT_Days multiplies the unit's FH, FC and APU hours by
  `1 − downtime_union(dates, intervals)` where each AIRFRAME visit gives the interval
  `(airframe Date, + TAT_Days days)` (this includes the visit month). The unit's own visits are
  added to the same interval list later (union, above).
  [code note: the commit message says "engines / APU"; the code applies it to every non-airframe
  unit on the tail, so installed propellers and landing gear too.]
- **Soft-link look-ahead.** The forward 12-month sums (annual FH / FC / APU hours for
  Soft_Threshold_Years tests) are computed once, before the monthly loop: they include the airframe
  grounding but not the unit's own later TAT downtime.
- **Finance effects** (§B5.1, §B5.4):
  - MR claims fall in the month the unit is back in service, not the visit month (§B5.4): a
    projected visit in the month of its return (the latest `Return_Date` of the visit, else Date +
    the longest TAT_Days); since backend e82fdb1 an Event_History visit too, in the month of
    Event_Date + the visit's longest TAT from the Events sheet. A visit that starts inside the
    lease and returns after redelivery is claimed in the redelivery month (T1, §B5.4).
  - Per-asset cash flow (§B5.15): each MR_ACCRUAL line carries `in_shop_days` (days of the month
    the unit is in the shop: its own visits plus its tail's airframe visits, overlaps once; after
    the status month from projected visits, up to it from recorded ones) and flag `in_shop`.
  - Projected months: utilisation is reduced by the share of the month in the shop
    (`_Ctx.off_share` = `off_union` of the unit's own visit intervals plus its tail's AIRFRAME
    intervals, overlaps counted once), so flight-based MR (FH / FC / APU hours) stops during TAT.
    MONTH-basis MR and rent continue.
  - [code note: the projection leaves the visit month itself at full flying (months ≤ i are not
    recomputed), while finance takes the shop days of that month off (e.g. 1/31 for a visit
    dated 31 Jan). This is open finding T7, §B11.]
- **API.** `/forecast/events` returns `tatDays` (integer, 0 = none) and `returnDate`
  (`Return_Date`, else the due date).
- **Screens.** "Back in service" column in event tables and in the Event Log export (§B7.2).

### B4.10 Unit type of an engine / APU without one (`infer_unit_types`, backend e87ecfa, alignment item 10)
`infer_unit_types(ds)` → {serial: {type, kind, source, family}} for each Fleet LHENG_ESN /
RHENG_ESN (ENGINE) and APU_SN (APU) with no Components Unit_Type (blank / "nan" / "none"). A
unit with a type is never changed. Never raises. In this order:
1. **Thrust_Map** (engines only): the Engine_Type values of the Thrust_Map rows whose
   Aircraft_Type equals the aircraft's `Aircraft_Family` (upper case; else one that contains it or
   is contained in it), each matched to an Events Unit_Type of kind ENGINE — same text; else the
   longest Events type that starts the Engine_Type or starts with it; else the one Events type
   sharing the longest leading text (≥ 3 characters, no tie; V2527-A5 → V2500). Exactly one
   matched type → `source` "thrust_map".
2. **Aircraft family**: the types of the units of that kind with a known type on aircraft of the
   same family; exactly one → `source` "aircraft_family".
3. else type "" (`source` "").
Used by `technical.run` (the unit's type for the projection), the finance `unit_info` (a blank
Components type keeps the earlier type found) and the Cash Flows missing-status texts (§B5.15
`no_unit_type`, `not_in_events`). Tests: TS-TYP (A320ceo, V71003 / V71005 without a type; Events
V2500 and CFM56; Thrust_Map A320ceo → V2527-A5) → V2500 from thrust_map, PRSV projected on both;
no Thrust_Map and another A320ceo engine V72001 of type V2500 → `{type V2500, kind ENGINE, source
aircraft_family, family A320ceo}`.

## B5. Finance engine rules (`financial/engine.py`, `provisions.py`, `rates_view.py`)

### B5.1 General rules
- **Months.** Keyed by their first day.
- **Proration.** Rent and MR in the delivery and redelivery months are prorated by days.
- **Rounding.** Amounts are rounded to 2 dp, half-up.
- **Sign.** The lessee pays = positive. Claims, credits and reductions are negative.
- **Line columns:** month, lease_id, asset_id, unit_id, event_id, type, amount, currency, units,
  rate, ratio, derate, source, note, period_no, line_type, balance_after, tag.
  - `tag` is actual / computed / projected.
  - `source` is HISTORICAL / PROJECTED.
  - `line_type` (engine `LINE_TYPE`, what an invoice line is matched on): RENT / RENT_REDUCTION →
    Rent, MR_ACCRUAL → MR, GAP → MR, MR_PAYMENT → Payment, MR_CLAIM → Claim, MR_REIMBURSEMENT →
    Reimbursement, LESSOR_CONTRIBUTION → Contribution, MR_BALANCE → Balance, ADJ_DEBIT /
    ADJ_CREDIT / ANNUAL_ADJUSTMENT (e87ecfa) → Adjustment, EOL_COMP → EOL, EVENT_COST → "Event cost" (GAP and EVENT_COST added
    in e82fdb1).
  - **Detailed runs** (`opts.detail`, used by the per-asset cash flow, §B5.15) add the columns
    `DETAIL_COLUMNS` = flags, in_shop_days, visit_id, estimate_amount, cf_source, quantity_unit,
    claim_basis (fd2fa77).
    The classic run keeps LINE_COLUMNS only.
- **Order of lines within a month** (`_TYPE_ORDER`): RENT 0, RENT_REDUCTION 0.5, MR_ACCRUAL 1,
  GAP 1.5, ADJ_DEBIT / ADJ_CREDIT / ANNUAL_ADJUSTMENT 2, EVENT_COST 2.5, LESSOR_CONTRIBUTION 2.9, MR_CLAIM 3,
  MR_REIMBURSEMENT / MR_PAYMENT 3.5, MR_BALANCE 4, EOL_COMP 5.
- **`run_full(ds, proj, use_ledger=True, opts=None)`** (e82fdb1). `opts` None = the classic run
  (`/finance/cashflows`, Reserves, reconciliation). Options, used only by the per-asset runs:
  - `strict_history`: a month ≤ the As_Of month without Historic_Utilization (unit or tail) gets
    an MR_ACCRUAL of 0.00 with `units` blank, note "no utilisation" and flag `no_utilisation`
    instead of the projected-utilisation fallback (MONTH basis with Config
    `MR_Without_Utilisation` = Yes still accrues); such rows take no part in ANNUAL_TRUE_UP;
  - `gap`: the GAP line in the status month (§B5.15);
  - `projected_visits` (default True): False = Event_History visits only;
  - `require_status`: a projected visit of an event with no current status gives no claim
    (single-unit reserves only, not combined rates);
  - `invoices`: approved Invoice_Lines not yet in MR_Ledger are added as ledger rows (§B5.4
    Ledger);
  - `detail`: the extra columns above and `in_shop_days`.
  The result also carries `.ctx` (the run's context) since e82fdb1.
- **Utilisation:**
  - Months ≤ the As_Of month use Historic_Utilization: the unit's own row, else its tail's.
  - Later months use the projection.
  - **Shop downtime (TAT, fc04fc8).** In projected months after the As_Of month,
    `FH = FH × (1 − off)` and `FC = FC × (1 − off)`, where `off = _Ctx.off_share(unit, month)`:
    - Built once from the projected events with `TAT_Days > 0` (any trigger, linked events
      included): each gives the interval `[Date, Date + TAT_Days)`, kept under its Unit_ID; an
      AIRFRAME event is also kept under its tail (aircraft on the ground).
    - `off = min(1, max over the unit's intervals and its tail's airframe intervals of
      overlap_days ÷ days_in_month)` (the largest single overlap, not a sum).
    - Months up to the As_Of month (backend 8480c71, review P1-3; `_Ctx.hist_off_share`): a
      unit's **own** Historic_Utilization row is taken as reported (never reduced). A row
      **inherited** from the tail, or a projected fallback in such a month, is reduced by
      `off = off_union(month, the unit's recorded visits [Event_Date, Event_Date + TAT))` — the
      recorded visits (`_Ctx.visits()` source actual_visit with return > start) of that unit,
      overlaps counted once. Before 8480c71 months ≤ As_Of were never reduced.
    - Effect: FH / FC / APU_HR-basis MR stops while the unit is in the shop. MONTH-basis MR
      (`units` = the month fraction) and rent are not reduced. The FH/FC ratio is unchanged.
    - Test (`test_performed_mode_uses_recorded_visits_claimed_at_their_return`, §B5.15): engine
      900111 inheriting TS-EXA's 310 FH a month, recorded PRSV 20 Jun 2026 with TAT 60 (back 19 Aug)
      → Jun 196.333 FH (19/30 × 310) = 23,560.00, Jul 0 = 0.00, Aug 130 FH (13/31 × 310) =
      15,600.00 at 120.00. `test_p1_3_shop_months_in_history_reduce_inherited_flying_only`: own
      rows 200 / 0 / 140 FH for Jun–Aug stay 200 / 0 / 140.
    - Test (`test_no_flight_mr_while_the_unit_is_in_the_shop`): engine E1, 3,650 FH / 1,825 FC a
      year, FLAT FH 100, visit 28 Feb 2025 with TAT 32 days (back 1 Apr 2025) → the March accrual
      has 0.0 units; April accrues again.
  - A unit without its own figures flies with the aircraft it is installed on (`_Ctx.util`: own
    row, else the tail's; result flagged `inherited`) — the same rule as the technical projection
    since 8480c71 (§B4.1).
  - Ratio = FH/FC. When FC = 0 it is the previous ratio, else the default / lowest ratio. The note
    "ratio undefined (FC = 0)" (and so the `ratio_undefined` flag of §B5.15) is set only when FH > 0
    and the rate uses the ratio: since 8480c71 a FLAT method or an APU_HR basis never gets it; an
    APU_HR reserve instead gets one INFO issue per (lease, event, unit): "Lease <Lease_ID>
    <Event_ID> <unit>: no cycles (FC = 0) in <n> month(s) — the FH/FC ratio is undefined there;
    this per-APU-hour rate does not use it." (review P2-11).
- **Derate:**
  - Order: actual → assumed → the mean of the last 12 months → the method default.
  - An aircraft uses the mean of its engines.
- **Owned and contract-only assets.**
  - Owned leases produce nothing.
  - A contract-only asset (not in Fleet) gets rent and MONTH-basis MR only.

### B5.2 Methods (registry, "puzzle pieces")
- Categories: RATE / ADJUSTMENT / EOL / RENT.
- Parameter types: number / text / date / choice / table / bool.
- `GET /finance/methods` lists the methods, and the frontend builds its forms from it.

| Method | Rate for a month |
|---|---|
| FLAT | `Rate` |
| RATIO_CURVE | the Rate_Tables curve at that month's FH/FC (interpolate, or bands by `ratio_lookup`) |
| RATIO_DERATE_POINTS | bilinear on the FH/FC × derate grid |
| RATIO_DERATE_BANDS | FH/FC (interpolate) within derate bands `[Derate, Derate_To)` |
| ANNUAL_TRUE_UP (adjustment) | §B5.6 |

### B5.3 Escalation
- `rate_m = base × Π (1 + pct_k/100)` over the escalation dates k with
  `rate_start < date_k ≤ month start`.
- The first date is `Escalation_Date`. If it is blank: `Rate_Start_Date + one frequency step`.
- The step is `Escalation_Frequency`: Annual 12 months, Semi-annual 6, Quarterly 3, Monthly 1,
  Once 0 (one step only), None = no escalation. Blank = Annual.
- `pct_k` comes from `escalation_schedule` for that date's year (single year beats `YYYY+`), else
  `Escalation_Pct`.
- **Rent** escalates per lease period from `Period_Start`, using that period's
  Rent_Escalation_Pct / Date / Frequency.
- **Rate_History:**
  - The latest usable row with `Effective_From ≤ date` sets the base. Escalation continues from
    Effective_From.
  - A rate-only row on a table event is used only while the event has ANNUAL_TRUE_UP; it expires at
    the next adjustment date (`_next_adjustment`: the first Adjustment_Date + n years after its
    Effective_From). Since backend e87ecfa such a row is "provisional" also without an
    Adjustment_Date (before: only with one), and the month's rate is the row's **Rate as entered**
    (the RATE CHARGED, not escalated: held flat until the next adjustment date, §B5.6).
  - A row that holds Rate + Rate_Table_ID with Notes "Applied rate" is split by the loader into an
    applied-rate row and a table row.
  - **How a dated (amended) rate escalates** (`financial/engine.py` `_rh_at` / `_rh_rate`,
    `interp.escalate`). For a month starting `at`:
    - Row choice (`_rh_at`): the rows with `Effective_From ≤ at` whose Period_No is blank or equals
      the month's period; among the usable ones the latest (Effective_From, then a Unit_ID row over
      a blank one, then the later sheet row) wins.
    - `base` = the row's Rate (a single rate), or the row's table priced by the event's method
      (Rate_Table_ID).
    - `freq` = the row's Escalation_Frequency, else the Lease_Events row's; `step` = its months.
    - Escalation dates = the Lease_Events row's: `Escalation_Date`, else `Rate_Start_Date` (else
      Delivery_Date) + one step (12 months for Once), then every step (the anniversary dates).
    - `pct` = the Lease_Events row's Escalation_Pct (per-year % from Params
      `escalation_schedule` when set).
    - `rate = base × (1 + pct/100)^k`, `k` = the escalation dates `D` with
      `Effective_From < D ≤ at`. Only dates after Effective_From count; the escalations before it
      are already in the amended rate.
    - Worked example (test `test_amended_rate_escalates_with_the_contract_from_its_date`,
      `tests/finance/test_engine.py`; all data fictional). Lease_Events: FLAT, MONTH,
      Rate 6,000, Rate_Start_Date 1 Jul 2026, Escalation_Pct 3.5, Annual, no Escalation_Date →
      anniversaries 1 Jul 2027, 1 Jul 2028, 1 Jul 2029. Without an amendment: Jul 2026 – Jun 2027
      6,000; Jul 2027 6,210; Jul 2028 6,427.35; Jul 2029 6,652.31. With an Amend row
      Effective_From 1 Mar 2027, Rate 6,500 (blank Period_No / frequency): Feb 2027 6,000;
      Mar – Jun 2027 6,500; Jul 2027 6,727.50 (= 6,500 × 1.035); Jul 2028 6,962.96 (× 1.035²);
      Jul 2029 7,206.67 (× 1.035³). The test (Config as_of 30 Jun 2026, lease 1 Jul 2026 – 31 Dec
      2029, Rate_History Reason "Amendment") asserts the MR_ACCRUAL amounts Feb 2027 = 6,000,
      Mar 2027 = 6,500, Jul 2027 = 6,727.50 and Jul 2028 = 6,962.96; the Jul 2029 figure is not
      asserted.

### B5.4 MR accrual, reserve, claims
- **When a rate accrues** (since backend 379c565): only inside its MR window — Charge_From_Date /
  Rate_End_Date, minus `paused` days, and a change of payment type (MR → EOL stops the day before;
  EOL → MR starts on the change date); nothing before the lease's Record_From; the unit's flying in
  a month follows its Unit_Movements installation that month. Formulas and examples: §B5.19.
- **Accrual:**
  - `accrual = units × rate`, where units = FH / FC / APU hours / 1 (MONTH), prorated in boundary
    months.
  - **APU hours (APU_HR basis; `_Ctx.apu_hours(unit, month, k)`, backend 8480c71, review P1-2).**
    `k` = the rate's Params `apu_hr_per_fh` (blank = none). Months ≤ the As_Of month: the unit's
    own Historic_Utilization row = its hours as reported (`FHs` read as APU hours); a row
    inherited from the tail (or a projected fallback) = FH × (`k`, else the APU's Utilization
    hours per FH, else the tail's, else 1), with the shop share of §B5.1. Hours per FH of a
    Utilization row = Annual_APU_Hours ÷ Annual_FH when both > 0, else APU_Hours_Per_FH. Later
    months: the technical projection's APU hours (`Utilisation.apuh`: own Annual_APU_Hours /
    APU_Hours_Per_FH, the tail's when inherited — the same hours its APU shop visits are projected
    on); inherited with `k` set → the tail's projected FH × `k`; reduced by the shop share.
    No data → the month's FH. Before 8480c71: the APU row's FH (× `k`, default 1, only when
    inherited). Test `test_p1_2_apu_mr_counts_apu_hours` (T1 + APU_SV FLAT APU_HR 25.00 on 7001,
    Utilization 7001 Annual_FH 3,720 / Annual_APU_Hours 2,400, history TS-EXA Sep–Oct 2026 310 FH,
    7001 Nov 2026 180): Dec 2026 200 APUH × 25 = 5,000.00 (not 310); Sep 2026 310 × 2,400 / 3,720
    = 200; Nov 2026 180 as reported; no `ratio_undefined` flag or ratio note on its lines, one INFO
    issue; with APU_SV APUH limit 6,000, TAT 30 and SLSV_APUH 5,600 the technical projection puts
    the visit on 2027-01-31 (400 h at 200 a month).
  - **Start** (`_charge_from`, backend e87ecfa, alignment item 4): the first day charged is the
    rate's `Rate_Start_Date`, else the earliest Rate_History `Effective_From` of the reserve
    (`_rh_rows` for lease, event, unit), else delivery. No accrual in months before it; when it
    falls inside a month, only the days from it are charged: `frac = (end_day − start.day + 1) ÷
    days_in_month` with `end_day = slice start day − 1 + round(frac × days_in_month)` (0 → no line).
    Before e87ecfa only `Rate_Start_Date` counted, from the start of its month. The MR start is not
    tied to the rent start: lease months before Period 1's `Period_Start` belong to Period 1 for
    the rates (`_period_at` / `_slices`: Period 1's slices run from Delivery_Date). Test
    `test_rent_from_period_one_start_and_rates_not_tied_to_it` (Period 1 from 1 Mar 2026, FLAT FH
    100, Rate_Start_Date 16 Jan 2026, 240 FH in January): first RENT March 2026; first MR_ACCRUAL
    January 2026 = 240 × 16/31 × 100 = 12,387.10, then February 2026.
  - Accrual only in months with utilisation. MONTH basis also accrues without utilisation when
    Config `MR_Without_Utilisation` = Yes.
- **Units** (`_units_for(lev, lease, proj, issues, ctx)`, in this order):
  - A row with `Unit_ID` → that unit only. A non-aircraft lease → its Asset_ID. A combined rate
    (Params covers) → the aircraft (below).
  - A blank `Unit_ID` on an aircraft lease gives every unit carrying the event its own reserve:
    the projected unit series on the tail (`tail` = Asset_ID) whose Event_ID equals the row's
    (Event_ID `LLP` matches `LLP_*`), in projection order, each once.
  - **No projected unit carries the event (backend 5376249).** The units of the event's kind
    installed on the aircraft are used. The kind = `_event_kind(ctx, eid)`: Events.`Unit_Kind`
    (trimmed, upper case) of the first Events row whose Event_ID matches (case-insensitive);
    '' when there is no Events sheet / column or no row.
    - ENGINE → `ctx.engines_on[tail]`: the Fleet row(s) with that `Tail`, non-blank `LHENG_ESN`
      then `RHENG_ESN` (trimmed), in sheet order.
    - APU → the first non-blank `APU_SN` (trimmed) of the Fleet rows with that `Tail`.
    - Any other kind (e.g. AIRFRAME, blank) → nothing here.
    - When units are found: INFO "Lease <Lease_ID> event <Event_ID>: not projected on <tail> —
      charged on the installed <kind lower case> unit(s) <units joined by ", ">." This also
      applies when there is no projection at all.
  - Only when still none: the airframe (`[tail]`), with INFO "Lease <id> event <eid>: no projected
    unit on <tail> carries this event — charged against the airframe." (only when a projection
    exists).
  - Units with their own rate for the event (below) are removed afterwards, also from the
    installed-units list.
  - Test `test_all_engines_rate_without_projection_uses_installed_engines_minus_own_rate`: Fleet
    SX-T1 with LHENG_ESN E1, RHENG_ESN E2; Events PRSV Unit_Kind ENGINE; an empty projection;
    Lease_Events PRSV MR FLAT FH all-engines Rate 100 and PRSV Unit_ID E1 Rate 120 → MR_ACCRUAL
    lines only on E1 (rate 120) and E2 (rate 100), never on the airframe.
  - A per-unit row replaces the all-engines row for that unit. The engine issues the INFO "has its
    own rate — the all-engines rate does not apply to it" (no double accrual).
- **Combined rate (Params covers):**
  - One reserve on the aircraft (event_id = the combined name).
  - A visit of any covered event is claimed from it: projected or Event_History, on any unit of
    that tail.
- **Currency.** A rate's own `Currency` sets the reserve, claim and check currency. There is no
  conversion; a mismatch gives a warning.
- **Shop visits** (`_Ctx.visits()`, backend e82fdb1; cached per run). One visit = the events of
  one unit with the same date:
  - **projected** (source `projected`, only when `projected_visits` is on): the projection's
    events grouped by (Unit_ID, Date). `tat_days` = max TAT_Days of the group; return = the
    latest `Return_Date` of the group, else Date + that TAT (never before Date); kind / type from
    the rows, else `unit_info`; tail = the rows' Tail (blank / SPARE → the unit's tail, an
    AIRFRAME unit is its own tail); costs per event = `Est_Cost` (currency `Cost_Currency`);
    names = `Event`.
  - **recorded** (source `actual_visit`): Event_History rows dated up to the **end of the As_Of
    month** (`status_end`; before e82fdb1: up to As_Of_Date) grouped by (Unit_ID, Event_Date).
    Cost per event = the sum of the rows' `Cost`, currency = the row's `Currency` (upper case).
    `tat_days` = the longest TAT of its events (`event_tat`: Events `TAT_Days` > 0 for (the
    unit's Unit_Type, Event_ID), else the largest TAT of that Event_ID on any type; an `LLP_*`
    part takes the TAT of the event named in Unit_Types `LLP_Link_To_Event` for the unit's type,
    0 when none); return = Event_Date + tat_days.
  - `visit_id` = `<Unit_ID>|<YYYY-MM-DD of the start>`. Sorted by start, then unit.
  - `unit_info(uid)` = (Unit_Kind, Unit_Type): projection events, projection unit series,
    Components (Component_ID, else Unit_ID; overrides), Fleet (Tail → AIRFRAME + Aircraft_Family;
    LHENG_ESN / RHENG_ESN → ENGINE, APU_SN → APU, type blank).
- **Claim at a shop visit** (`_reserve_visits(ctx, lease, uid, eid, pool)`):
  - Visits of the reserve: single rate → visits of the reserve's unit holding the event (Event_ID
    `LLP` → its `LLP_*` parts); combined rate (pool) → visits on the lease's asset (visit tail =
    Asset_ID, or unit = the reserve's unit / the tail / a unit projected on the tail) with a
    covered event.
  - A visit starting before Delivery_Date or after Redelivery_Date gives no claim.
  - With `require_status` (per-asset runs) a projected visit of a single-rate event without
    current status gives no claim.
  - **Claim month** = the month of the visit's return; claim date = the return date. **Back
    after redelivery**: `month(start) ≤ redelivery month < return month` → claimed in the
    redelivery month, claim date = Redelivery_Date, flag `claimed_at_redelivery`, note suffix
    " — back after redelivery". This applies to projected and, since e82fdb1, recorded
    (Event_History) visits alike (spec §13a); before e82fdb1 an Event_History visit was claimed
    in its own Event_Date month.
  - Provision `replacement` (projected visits with claim month after the As_Of month): no claim,
    INFO "Lease <id>: <eid> shop visit of <uid> (<YYYY-MM>) not claimed — engine replaced by the
    lessor (provision <Provision_ID>); MR keeps accruing." (tested on the claim month, finding T9).
  - Combined rate: visits whose claims fall in the same month form one claim (claim date = the
    latest).
  - A claim is computed in its claim month even when that month has no accrual slice (no
    utilisation, after the reserve's last accrual inside the lease); the governing rate is the
    month's period row (`_variant`), else the first row.
  - **Ledger claim wins** (no double claim): a computed claim is skipped when MR_Ledger holds a
    Claim / Reimbursement of the reserve dated in a month from the visit's start month up to (not
    including) the start month of the reserve's next visit, or in the claim month.
  - Tests: `test_visit_started_in_the_lease_and_finished_after_redelivery_is_claimed` (lease
    SX-T1 1 Jan – 31 Dec 2025, E1 3,650 FH / 1,825 FC a year, PRSV FLAT FH 100, visit 30 Nov
    2025, TAT 45, back 14 Jan 2026 → one MR_CLAIM in December 2025 below −300,000);
    `test_tat_claim_falls_when_the_unit_is_back` (LLP visit 15 Jun 2025, back 5 Aug 2025,
    pooled LLP reserve 10,000 a month, cost 100,000 → one MR_CLAIM −80,000.00 in August 2025);
    `test_performed_mode_uses_recorded_visits_claimed_at_their_return` (Event_History PRSV 20 Jun
    2026, TAT 60 → claim in August 2026, back 19 Aug; §B5.15).
  - **Balance the claim draws on** (Params `claim_balance_at`, backend fd2fa77; `engine.claim_balance_at`:
    the rate's Params, else the lease's Params, else "return"):
    - `return` (default, the engine as before): the balance in the claim month `cur`.
    - `induction`: `after_ind` = Σ of what accrued into the balance in the months after the
      induction month (the month of the earliest visit start) up to and including the claim
      month; `balance_induction = cur − min(max(after_ind, 0), max(cur, 0))`; the claim uses
      `cur − excl` with `excl = cur − balance_induction` (also in the cap room and the LLP
      share / pooled formulas); the excluded MR stays in the reserve after the claim.
    - Every MR_CLAIM line carries the detail column `claim_basis` = `{balance_at, balance,
      balance_return, balance_induction, induction_date, claim_date, cost, cost_left, cap,
      lessor_contribution, reimbursable, lesser_of_cost}` (LLP claims: cost = cost_left = the
      part cost).
    - Test (`test_claim_balance_at_induction_matches_the_lessor_and_the_cash_flow`, L-QIC, PRSV
      QE202 visit 10 Mar 2026, TAT 60, back 9 May): induction → claim 1,010,197.00 (balance_return
      1,036,256.00), May 2026 MR_CLAIM −1,010,197.00 and MR_BALANCE 26,059.00 (May's MR stays);
      default return → 1,036,256.00.
  - **Reopened ledger rows** (backend fd2fa77, `_drop_reopened`): an MR_Ledger row "<ref> reopened"
    and the rows "<ref>" of the same lease / event / unit it takes back are both left out of the
    run (they stay in MR_Ledger as the trail), so the month shows its estimate again.
  - `claim = min(balance at the claim date, Reimbursement_Cap)`, and the balance resets to 0 (the
    excess is forfeited to the lessor: note "<x> above cap forfeited", flag
    `above_cap_forfeited`). Flag `cap_binding` when the cap is below the balance and is the claim.
  - `reimbursement = lesser_of_cost`: `claim = min(claim, cost left after the lessor
    contribution)`, and the rest stays in the reserve.
  - **Visit cost, in this order** (one cost per computed claim; all priced at the **visit
    start**, backend e82fdb1 — before it, at the claim month):
    1. the recorded visit's Event_History `Cost` (sum over the visit's events of that reserve;
       combined rate: over the covered events of the merged visits; currency = the first row
       currency) — note "actual cost (Event_History)";
    2. else the rate's Params `event_cost`, `_lease_event_cost`: `escalate(event_cost,
       event_cost_date (else Rate_Start_Date, else Delivery_Date), Annual,
       event_cost_escalation_pct (else the rate's Escalation_Pct), month of the first visit's
       start)` — note "estimated event cost";
    3. else (not for LLP reserves) the Event_Costs table (§B5.14): per (visit, event) `_ec_lookup`
       for the visit's unit (combined rate: also the tail and the units on it) and the visit
       start year; summed, rounded to 2 dp; currency = the first non-blank — note "event cost
       (Event_Costs)";
    4. else no cost: with lesser_of_cost, WARNING "Lease <id> <eid> <uid>: reimbursement is the
       lesser of the event cost and the reserve, but no event cost is known — full balance used."
    - A cost currency set and different from the lease currency: flag `cost_currency_differs` on
      the claim and WARNING "Lease <id> <Event_ID> <Unit_ID>: <Event_Costs cost | actual cost
      (Event_History) | estimated event cost> in <ccy>, the reserve is in <lease ccy> — no
      conversion made."; the amount is used as it is (no switch to the full balance — spec §13
      #12 differs, [code ≠ doc]).
    - The cost is used only by lesser_of_cost and by the lessor-contribution cap; with `full`
      reimbursement Event_Costs changes nothing (test `test_no_event_costs_keeps_the_old_behaviour`).
    - Test `test_claim_cost_priced_in_the_visit_year_not_the_claim_month`: MONTH 300,000,
      lesser_of_cost, Event_Costs ENGINE CFM56-5B4 PRSV 5,000,000 (2025, 4 %); visit 20 Dec 2027,
      TAT 30, back 19 Jan 2028 → MR_CLAIM January 2028 −5,408,000.00 (the 2027 price; 2028's
      would be 5,624,320.00).
    - Claim note: "claim at shop visit[ of <covered events>] (projected|Event_History)[ — back
      after redelivery]; lesser of <cost source> <cost 2 dp>[ (after lessor contribution)] and
      reserve <balance 2 dp>; <rest 2 dp> stays in the reserve".
  - Claim lines carry (detailed runs) `visit_id` of the first visit, `cf_source` actual_visit
    (all visits recorded) or projected, and the flags above.
  - `Reimbursable` = No: no claim. Balance ≤ 0: no claim.
- **Lessor contribution.**
  - Paid once, at the first claimed shop visit, as line type `LESSOR_CONTRIBUTION` (negative),
    `balance_after` = the balance at the claim date (it does not change the reserve).
  - It is escalated (default) or fixed, and capped at the visit cost (the cost of the order
    above, so an Event_Costs cost also caps it). With a cost, the rest after the contribution is
    what lesser_of_cost compares with the reserve.
- **Ledger** (MR_Ledger, backend e82fdb1 — spec §8):
  - Each row replaces the computed line of **its own month and reserve** only, in any month (also
    after the As_Of month). Rows in another currency than the reserve's are left out (C11).
  - Accrual → MR_ACCRUAL (tag actual, `cf_source` invoiced); the first ledger accrual of the month
    keeps our quantity, rate, ratio and derate; when the ledger total differs from the computed
    estimate by ≥ 0.005, `estimate_amount` = the estimate, and flag `invoice_difference` when
    `flag_difference(total, estimate)` (§B5.10). A negative Accrual gives WARNING "MR_Ledger
    <key> <ref>: negative Accrual (credit note)."
  - Payment → MR_PAYMENT (cash only, no balance change). Claim → MR_CLAIM −|amount|
    (`cf_source` actual_visit, invoiced when the row came from an approved invoice).
    Reimbursement with a matching Claim reference → MR_REIMBURSEMENT "matches claim — cash only";
    without one → INFO "… Reimbursement without a matching Claim — treated as Claim +
    Reimbursement." and an MR_CLAIM. Adjustment → ADJ_DEBIT (≥ 0) / ADJ_CREDIT (< 0) (MR_Ledger
    adjustments keep these two types); a computed ANNUAL_ADJUSTMENT of that month is then
    replaced (INFO).
  - Computed claims at recorded / projected visits stay unless the ledger holds a claim for that
    visit (rule above). Months without ledger rows keep the computed estimate; there is no
    "ledger gap" warning any more, and a ledger Accrual no longer makes the ledger the whole
    history.
  - Rows dated on or before the latest entered balance date: INFO "Lease <id> <eid> <uid>: <n>
    MR_Ledger row(s) on/before the opening balance date (already in the entered balance)."; they
    are still shown, inside the entered figure.
  - C10 flags a claim greater than the balance.
  - With `opts.invoices` (per-asset runs) the approved Invoice_Lines not yet in MR_Ledger (same
    Lease_ID, Event_ID and Reference `<Invoice_No or Doc_ID>/<Line_No>`) are added as ledger rows
    (`reconcile.approved_invoice_effects`: MR ≥ 0 → Accrual, MR < 0 → Claim |amount|, Adjustment
    with an Event_ID → Adjustment; Date = first day of Year / Month; Notes "from approved
    invoice"). Lines need Lease_ID, Event_ID, Year, Month and Amount.
- **Entered balances** (MR_Opening_Balances, backend e82fdb1 — spec §7). The reserve is computed
  from its start (delivery / Rate_Start_Date) and **every** row resets the running balance at the
  close of its date, also rows dated after Config As_Of_Date (before e82fdb1 only the latest row
  ≤ As_Of_Date was used and later rows were ignored with a WARNING; months before it had no
  lines).
  - Rows in another currency than the lease's are left out (C11). A row dated before delivery
    stands at delivery (INFO "MR_Opening_Balances <key>: dated before delivery — balance stands at
    delivery."; the first month's MR_BALANCE gets flag `balance_entered` and note "opening balance
    <X> entered on <YYYY-MM-DD> (before delivery)"). Rows after Redelivery_Date are not used. Two
    rows in one month: the later date wins.
  - In the month of a row dated D (days in month `dim`, `before = D.day ÷ dim`): `computed` = the
    balance before the month + `before ×` each accrual + every movement dated ≤ D (ledger
    adjustments and claims by their date, computed adjustments, claims with claim date ≤ D, a GAP
    line, which is dated at month end); the balance becomes the entered Balance + `(1 − before) ×`
    each accrual + the movements dated after D. Each accrual keeps its **full amount** as cash;
    only the share after D builds the balance (the old "accrual resumes after the date"
    proration is gone).
  - That month's MR_BALANCE: tag actual, flag `balance_entered`, note "entered <X> on
    <YYYY-MM-DD>; computed <Y>; difference <X − Y>" (amounts with thousands separators, 2 dp).
  - Legacy Params `opening_balance` (no rows): the reserve starts at it in the As_Of month.
  - Tests: `test_ob_example1_opening_balance_and_ledger` (24MT MONTH 2,100 from 1 Nov 2023, 3 %
    from 1 Nov 2024; entered 61,250.00 on 30 Jun 2026; ledger accruals Jun 2,227.89, Jul
    2,227.89, Aug 2,228.00, claim 20 Aug 40,000.00, reimbursement 15 Sep, payment 20 Sep, Oct
    accrual 2,227.89; As_Of 14 Oct 2026) → June 2025 accrual 2,163.00 (history from the start);
    June 2026 ledger accrual 2,227.89 with balance after 61,250.00 (month end: all inside the
    entered figure); balances Jun–Nov 61,250.00 / 63,477.89 / 25,705.89 / 27,933.78 / 30,161.67 /
    32,456.40; Sep computed 2,227.89, Nov projected 2,294.73; no "ledger gap" warning;
    `test_ob_example3_mid_month_opening_balance` (APU FH 40.00, 124 FH in October 2026, entered
    41,870.00 on 14 Oct) → October MR_ACCRUAL 124 FH × 40.00 = 4,960.00 with balance after
    44,590.00 (= 41,870.00 + 4,960.00 × 17/31), one MR_BALANCE 44,590.00. B1 / B1-mid: §B5.15.
- **End of lease.** The balance left at redelivery is shown as "end-of-lease balance — retained by
  lessor".
- **Lease periods and gaps:**
  - The MR balance carries across lease periods.
  - A gap between periods is off lease: no rent and no MR, plus a warning and a notification.
  - Overlapping periods are an ERROR, and that lease produces no lines.

### B5.5 LLP reserve
- **Catalogue rate** (`Params.llp_source = catalog`):
  - The rate is `llp_rate(...).total` for the start year (Rate_Start_Date, else delivery), from the
    engine's registry parts with the catalogue prices and limits, and `stub_pct`. The method
    becomes FLAT.
  - `llp_escalation = catalog` (default): `escalation_schedule[y] = (total_y ÷ total_{y−1} − 1) × 100`
    for every catalogue year. After the last catalogue year, Escalation_Pct applies.
  - **Once a year on 1 January (032e516).** With `llp_escalation = catalog` the rate's
    Escalation_Frequency is set to Annual and its first escalation date to 1 January of the start
    year + 1, whatever Escalation_Frequency / Escalation_Date say (catalogue prices are
    calendar-year lists). With `pct` the entered frequency and date apply.
    Test (`test_llp_catalogue_escalation_steps_once_a_year_whatever_the_frequency`, run for Annual,
    Semi-annual, Quarterly and None; Escalation_Date 2025-10-24, 3 %): PA 2025 400,000 / 2026
    422,000 at 20,000 cycles, PB 100,000 at 10,000 cycles, start 24 Apr 2025 → Dec 2025 rate 30.0;
    Jan 2026 31.1 (422k/20k + 100k/10k); Dec 2026 31.1.
  - `pct`: Escalation_Pct only.
- **Claims:**
  - `llp_reserve = per_llp`:
    `share = weight × (balance + claimed so far) − claimed for that part`, and
    `claim = min(cost, share, room under the cap, balance)`.
  - `pooled`: `claim = min(cost, room, balance)`.
- **Replacement cost** (per `LLP_<sn>` part of the visit, priced at the **visit start**, backend
  e82fdb1 — before it, at the claim month):
  1. the visit's own cost for the part (Event_History `Cost`, or the projection's `Est_Cost`),
     else the registry price of the part;
  2. for a projected visit: the catalogue price of the visit-start year (after the last year:
     `last × (1 + esc%)^(years after)`), else the price × the escalation factor at the visit
     start month;
  3. no cost at all → WARNING "Lease <id> LLP <uid>: no cost for <part> (<YYYY-MM>) — not
     claimed."
  - Claims are posted at the visit's claim date (return, or redelivery when back after it); each
    MR_CLAIM carries the part's `visit_id`; note "claim at replacement of <part> (Event_History |
    projected); cost <x>, from <its own share x | engine LLP reserve x>".
- **Warnings:** no price or limit for a part; catalogue currency ≠ rate currency.

### B5.6 ANNUAL_TRUE_UP — the annual adjustment (`methods/annual_true_up.py`; rewritten in backend e87ecfa, alignment item 8)
A matrix rate (RATIO_CURVE / RATIO_DERATE_*) whose adjustment is "Annually": Lease_Events
`Adjustment_Method = ANNUAL_TRUE_UP` (written by `POST /db/rates/{lease}/setting` mode
`annual_reconciliation`; mode `monthly` clears it). Monthly mode (no Adjustment_Method) is
unchanged: each month's rate is the matrix interpolated at that month's ratio, escalated.
- **Adjustment dates** Rₙ = `Adjustment_Date + n years` (n ≥ 0). **Blank Adjustment_Date**
  (e87ecfa; before: WARNING "Adjustment_Method needs an Adjustment_Date — ignored." and no
  adjustment): the loader sets 1 January of (the Rate_Start_Date year, else 2000) + 1, so the
  adjustment is made at each year end and posted in January for the year before, with INFO
  "<where>: no Adjustment_Date — the annual adjustment is made at each year end (posted in
  January for the year before).". [code note: the method registry still declares
  `adjustment_date` required=True with help "Lease_Events Adjustment_Date; repeats every year."]
- **Contract year** Yₙ = the lease months on / after Rₙ₋₁'s month and before Rₙ's month (lease
  months before the first year join the first year); months after the last Rₙ form a stub year
  posted in the last lease month. Only months charged (from `_charge_from`, §B5.4) and with
  utilisation take part.
- **Rate charged each month** (MR = rate charged × FH, or the basis):
  1. a Rate_History rate-only row (no Rate_Table_ID) with Effective_From ≤ the month: its Rate as
     entered, held flat (not escalated) until the next adjustment date after its Effective_From
     (then it expires);
  2. else the provisional rate × the month's escalation factor: provisional = the matrix at the
     previous year's actual ratio (+ derate) — i.e. the previous year's **adjusted rate**,
     escalated to this year. The first year uses the 12 historical months before it, else Params
     `initial_ratio` / `initial_derate`, else the first month's ratio.
  The accrual note reads "<method> per <basis> (rate charged, adjusted annually)" (before e87ecfa
  "… (provisional)").
- **Year ratio** = Σ FH ÷ Σ FC of the year's months; derate = the simple mean. Σ FC = 0 → no
  adjustment, the previous ratio carries forward.
- **Adjustment** = `round2(Σ_m (R_adj × factor_m − charged_m) × units_m)` with R_adj = the matrix at
  the year ratio. One line **`ANNUAL_ADJUSTMENT`** (Line_Type Adjustment, Cash Flows word "Annual
  adjustment") in Rₙ's month: > 0 debit to the lessee, < 0 credit; 0 → no line. `units` = Σ units,
  `rate` = adjusted rate − rate charged of the year's last month (per unit), `ratio` / `derate` =
  the year's, `source` = the last month's, extra keys `adjusted_rate`, `charged_rate`; note
  "Annual adjustment YYYY-MM..YYYY-MM: FH/FC r → adjusted rate a vs rate charged c × q — debit to
  the lessee | credit to the lessee" (r, a, c with 2 dp, q with thousands separators). It moves
  the reserve balance (`balance_after`). Projected years are adjusted the same way on projected
  utilisation. It replaces the earlier ADJ_DEBIT / ADJ_CREDIT of this method (before e87ecfa:
  type by sign, `rate` = R_act − R_prov, note "Annual true-up …: actual x vs provisional y per
  unit"); the earlier true-up tests give the same amounts.
- **Next year's rate charged** = this year's adjusted rate × the next year's escalation, unless a
  newer Rate_History row exists.
- **Worked example** (`tests/finance/test_alignment_20261218.py`, fictional): lease L-ADJ
  (TS-ADJ, delivery 1 Jan 2025 – 31 Dec 2028), PRSV on E-901 RATIO_CURVE FH, matrix T-ADJ 1.0 →
  300.00, 2.0 → 260.00, 3.0 → 240.00, 3.5 % every 1 January from 2026, no Adjustment_Date;
  Rate_History 251.00 from 1 Jan 2026; 2026 flying Jan–Oct 240 FH / 120 FC, Nov–Dec 200 FH /
  100 FC; Utilization 3,000 FH / 1,000 FC a year; As_Of 31 Dec 2026.
  - No MR before January 2026; 2026 accruals at 251.00: 60,240.00 × 10 and 50,200.00 × 2.
  - 2026: Σ FH 2,800 / Σ FC 1,400 → ratio 2.00 → 260.00 × 1.035 = 269.10 → (269.10 − 251.00) ×
    2,800 = **50,680.00** debit in January 2027 (`units` 2,800, `rate` 18.10, note contains
    "adjusted rate 269.10 vs rate charged 251.00" and "debit"); Jan 2027 balance = Dec 2026
    balance + Jan accrual + 50,680.00.
  - 2027 rate charged = 269.10 × 1.035 = **278.5185**.
  - 2027 projected: 3,000 FH / 1,000 FC → ratio 3.0 → 240.00 × 1.035² = 257.0940 vs 278.5185 →
    (257.0940 − 278.5185) × 3,000 = **−64,273.50** credit in January 2028, source PROJECTED.
  - Charged 280.00 with a 2027 row 275.00: −30,520.00 credit ((269.10 − 280.00) × 2,800), March
    2027 rate 275.00 (the newer row wins).
  - Adjustment_Date 1 Jul 2026: first year Jan–Jun 2026 (6 × 240 FH / 6 × 120 FC) →
    (269.10 − 251.00) × 1,440 = 26,064.00 in July 2026.
  - Monthly mode (no Adjustment_Method, no Rate_History): 2026 rate 269.10 every month, no
    ANNUAL_ADJUSTMENT line.
- **Applied rates.** In the database they are Rate_History rows with Notes "Applied rate". "Rates
  applied per year" shows them.

### B5.7 EOL compensation
- Used at return = the counter at redelivery − `Delivery_Condition`.
- The rate is taken at the average ratio / derate since the last shop visit, escalated to the
  redelivery date.
- `EOL = used × rate`, once, at final redelivery.
- MIRROR pays both ways. ONE_WAY floors at 0.
- An event the projection marks `no_status` (§B4.3, backend e87ecfa): no EOL, WARNING "Lease <id>
  EOL <eid> <uid>: no status for this event (no Unit_Status, Event_History or last shop visit
  date) — EOL not computed.".
- Since backend 379c565 an EOL rate can change to MR (settled on the change date), an MR rate can
  change to EOL (only the use since the change is compensated), the amount actually paid can be
  entered, and the payment can go into the MR reserve (§B5.19).

### B5.8 Rent and provisions
- **Record_From** (backend 379c565): rent starts at max(period start, Record_From) and the
  provisions' rent reductions before the Record_From month are dropped; the escalation still counts
  from the period's own start (§B5.19).
- **Rent** per period: `Monthly_Rent × escalation`, prorated by days in the boundary months
  (§B5.3).
  - Periods = the lease's Lease_Periods rows; with none, one implicit period from Delivery_Date to
    Redelivery_Date with the Leases header's Monthly_Rent, Currency, Rent_Escalation_Pct /
    Date / Escalation_Frequency.
  - **Lease with no rent → the Fleet record's rent** (`financial/loader.py`, backend 0136536).
    The loader first maps each Fleet row with a `Tail` to its rent: `Monthly_Rent_USD` when it is
    a number (currency USD), else `Monthly_Rent_EUR` (currency EUR); a later row with the same
    Tail replaces an earlier one. For a Leases row whose `Monthly_Rent` is blank or not a number,
    the rent is that of the Fleet row with `Tail` = the lease's `Asset_ID` (any Asset_Kind), and
    the currency is the lease's Currency, else that Fleet column's currency. The loader adds the
    INFO issue `Lease <Lease_ID>: no Monthly_Rent — the Fleet record's <rent> <ccy> is used.`
    (rent formatted with thousands separators and no decimals, e.g. "200,000 USD"). With no
    Fleet rent either, the rent is 0 (no RENT lines) and the currency the lease's, else USD.
    The fallback becomes the lease's rent, so it is the implicit period's rent and also the
    rent of any Lease_Periods row with a blank Monthly_Rent (blank period fields take the Leases
    header's). The INFO issue is added whenever the fallback is used, even when every
    Lease_Periods row has its own rent. The Leases row itself is not changed. Test `test_blank_lease_rent_uses_the_fleet_record`
    (`tests/finance/test_engine.py`): Fleet `SX-T1` with Monthly_Rent_USD 200,000; lease L1,
    AIRCRAFT, SX-T1, 1 Jan – 31 Dec 2025, Monthly_Rent and Currency blank → 12 RENT lines of
    200,000 USD.
  - For each period with a non-zero rent and each month it touches (`_span_months(Period_Start,
    Period_End)`, fraction = period days in the month ÷ days in the month):
    `rate = escalate(Monthly_Rent, base, Rent_Escalation_Date, Rent_Escalation_Pct, month,
    Escalation_Frequency)` with `base` = Delivery_Date for the implicit period, else
    Period_Start; one RENT line `amount = round2(rate × fraction)`, `units` = fraction, currency =
    the period's Currency, else the lease's; `period_no`; note "prorated part month" when the
    fraction < 1. A month split between two periods gets one RENT line per period.
  - **Rent charged from** (alignment item 4): no RENT before Period 1's `Period_Start` (the
    Lease Manager "Rent charged from"; the implicit period: Delivery_Date). Since backend e87ecfa
    the lease months before it still belong to Period 1 for the rates (§B5.4 Start), so MR is not
    tied to the rent start.
  - Test `test_rent_steps_from_lease_periods`: lease 1 Jan – 31 Dec 2025, header rent 200,000;
    Period 1 1 Jan – 31 May 2025 200,000 USD, Period 2 1 Jun – 31 Dec 2025 180,000 USD → May RENT
    200,000, June RENT 180,000, exactly 12 RENT lines.
- **RENT_REDUCTION** (`provisions.py`):
  - **Segments.** For each Unit_Movements row on the leased tail, in a covered position, of a
    counting spare, the segment runs from `max(install + days if days_after, provision start,
    delivery)` to `min(removal, provision end, redelivery)`.
  - **Unknown install date.** Notes "Installed before …" mean the install date is unknown, so the
    segment runs from the provision start.
  - **Monthly amount** = the amount, or the percent × that month's rent. It is taken from the
    period in force; an earlier open period stops when an amendment starts. The amount is prorated
    by days.
  - **Line type** `Rent` (nets the rent invoice). Settlement monthly, or one sum in the redelivery
    month (`end_of_lease`).
  - **Notification:** an open installation gives the warning `rent_reduction` ("applies since
    <date>").

#### B5.8.1 Rent steps (rent changes from a date; `api/db_routes.py`, backend 6358bfd, 259bb3e, 0136536)
An amendment, a step-up / step-down or the end of a reduced-rent period is entered as "the rent
changes from date D". The period containing D is split at D; the earlier rent stays as it was
(history and past invoices), and the later part gets the new rent.

**Reading the periods** (`_lease_periods`): the Leases row (404 `Lease <id> not found.` if none)
and its Lease_Periods rows sorted by Period_No. With no rows the lease header is written out as
one period: `{Period_No 1, Period_Start = Delivery_Date, Period_End = Redelivery_Date,
Monthly_Rent, Currency, Rent_Escalation_Pct, Rent_Escalation_Date, Escalation_Frequency` (from
the Leases row)`, Reason "Original"}`; both dates are required, else 400 `Set the lease's delivery
and redelivery dates first.` The Leases header itself is never changed.

**Rent when the lease has none** (backend 259bb3e): if the Leases `Monthly_Rent` is blank (None /
"") or not a number, Period 1 takes the rent of the Fleet row whose `Tail` = the lease's
`Asset_ID`: `Monthly_Rent_USD` when it is filled and a number, else `Monthly_Rent_EUR`. The
Currency is the lease's Currency, else that column's currency (USD / EUR). With neither, the rent
stays blank (null, never 0). Only the written-out Period 1 changes; the Leases row keeps its blank
rent.

**Adding a step** (`POST /db/leases/{lease_id}/rent-steps`, body `RentStep`):

| Field | Type / default | Use |
|---|---|---|
| date | text, required | D, read as a date and written `YYYY-MM-DD`; unreadable → 400 `date must be a date (YYYY-MM-DD).` |
| rent | number, required | the new Monthly_Rent; < 0 → 400 `The rent cannot be negative.` |
| currency | text / null | Currency; blank → the split period's Currency, else the lease's |
| esc_pct | number / null | Rent_Escalation_Pct of the new part (null = no escalation; not inherited) |
| esc_date | date / null | Rent_Escalation_Date of the new part (null = blank → first step one frequency after the period start, §B5.3) |
| esc_freq | text / null | Escalation_Frequency; blank → the split period's |
| reason | text, default "Amendment" | Reason (blank → "Amendment") |
| notes | text / null | Notes |

1. Find the period with `Period_Start ≤ D ≤ Period_End` (ISO compare). None (before delivery,
   after redelivery, or in a gap) → 400 `<D> is outside the lease (<first Period_Start> to <last
   Period_End>).`
2. **D is that period's first day:** the period keeps its dates and Period_No; every other field
   is replaced by the new values (Monthly_Rent, Currency, escalation, Reason, Notes). No renumbering.
3. **Otherwise:** the period ends on D − 1 day; a new period `[D, old Period_End]` with the new
   values is inserted after it.
4. **Write** (`_write_periods`): periods are renumbered 1…n in order; every Lease_Periods row of
   the lease is deleted and the new list upserted (audit action "rent-schedule"). On a split, the
   Lease_Events and Rate_History rows of the lease with a numeric `Period_No` greater than the split
   period's number are moved up by 1 (deleted and re-upserted with Period_No + 1), so later
   periods keep their own rates. Rows with blank Period_No are untouched.
5. **Period-specific rates follow the split** (`_period_rates(split=k)`, backend 259bb3e; k = the
   split period's number): after the write, every Lease_Events row of the lease with `Period_No`
   = k is copied (all columns) with `Period_No` = k + 1 and upserted (audit "rent-schedule"), so
   the new part keeps the same rate. Rate_History rows are only renumbered (step 4), not copied:
   a rate change dated in the split period keeps that period's number. A step on a period's first
   day does not split, so nothing is copied or renumbered.
6. The response is the store result with, when `reload` (query, default true), `session` (the
   database reloaded into the session so the forecast uses the new rent) or `session_error`.

**Removing a step** (`DELETE /db/leases/{lease_id}/rent-steps/{period_no}`): the period joins the
one before it (that rent carries on): `period_no` must be 2…n, else 400 `Only a later step can be
removed (the first period has no step before it).` Period `period_no − 1` takes the removed
period's Period_End and the period is dropped. Then, in this order:
1. **Period-specific rates move to the period it joins** (`_period_rates(removed=p)`, backend
   259bb3e; p = `period_no`): the lease's Lease_Events rows with `Period_No` = p are deleted; each
   is re-upserted with `Period_No` = p − 1 unless period p − 1 already has a row with the same
   (Event_ID, Unit_ID) — then period p − 1's own row applies and the removed period's row is
   dropped.
   Then the lease's Rate_History rows with `Period_No` = p are re-upserted with `Period_No` =
   p − 1 (backend 0136536): rate changes recorded for the removed period now belong to the
   period it joins. All of them move (the Rate_History key has no Period_No, so each row is
   updated in place; there is no "own row" check as for Lease_Events). This runs whether or not
   the period had Lease_Events rows.
2. The periods are renumbered and written (as step 4 above), and Lease_Events / Rate_History rows
   with Period_No greater than p move down by 1.

Same response and `reload` as above. Period numbers are read with `_pno` (blank or not a number =
no period).

Test `test_rent_steps_keep_history_and_shift_periods` (lease L1, aircraft SX-DVS, 1 Jan 2020 – 31
Dec 2030, USD, header rent 200,000, no periods):
- step 1 Mar 2027 at 180,000, then step 1 Jan 2029 at 210,000 (Reason "Amendment") →
  `(1, 2020-01-01, 2027-02-28, 200,000)`, `(2, 2027-03-01, 2028-12-31, 180,000)`,
  `(3, 2029-01-01, 2030-12-31, 210,000)`;
- step 1 Mar 2027 at 185,000 (a first day) → still 3 periods, period 2 = 185,000;
- delete step 2 → `(1, …, 2028-12-31, 200,000)`, `(2, …, 2030-12-31, 210,000)`;
- step on 1 Jan 2035 → 400; delete step 1 → 400.

Test `test_rent_step_keeps_the_fleet_rent_when_the_lease_has_none` (Fleet row SX-ZZZ with
`Monthly_Rent_USD` 200,000; lease L9, AIRCRAFT, SX-ZZZ, Leased, 4 Dec 2008 – 28 Feb 2031, no rent,
no currency): step 1 Jan 2027 at 210,000 → periods `(200,000, USD)`, `(210,000, USD)`.

Test `test_period_rates_follow_rent_steps` (lease L1, SX-DVS, 1 Jan 2020 – 31 Dec 2030, USD,
200,000): step 1 Jan 2025 at 180,000; a Lease_Events row 6Y, MR, FLAT, MONTH, Rate 1,000,
Period_No 2; step 1 Jan 2028 at 190,000 splits period 2 → the 6Y rows are on periods [2, 3];
delete step 3 → [2] (joined back: period 2's own row applies). [code note: no test covers the
Rate_History move on a removal.]

### B5.9 Reminders and notifications
- `reminders(model, from, days)` returns the kinds RENT_ESCALATION, RATE_ESCALATION, ADJUSTMENT,
  PERIOD_END, REDELIVERY.
- Notification kinds: `escalation_due`, `adjustment_due`, `redelivery_due`, `off_lease_gap`,
  `rent_reduction`, plus invoice and approval notices (Part A §7.2).
- Since backend 8480c71 `GET /notifications` also adds the Invoice Controlling reminders
  `invoice_not_received` and `month_close_due` (`accounting_close.invoice_notifications`, rules and
  texts in §B5.17), computed on every call when the session has finance data (else none).

### B5.10 Invoice reconciliation (`reconcile.py`)
- **Type mapping:**
  - Rent → RENT.
  - MR ≥ 0 → MR_ACCRUAL; MR < 0 → MR_CLAIM.
  - EOL → EOL_COMP.
  - Adjustment → ADJ.
  - Other is never matched.
- **Aggregation.** Both sides are aggregated per (Lease, Event, Unit, Year, Month, type).
- **Differences:**
  - `ΔA = A_invoice − A_calc`. Flag C09 when |Δ| ≥ 0.01 in amount, quantity or rate
    (`FLAG_MIN_DIFF = 0.01`; the tolerance band is kept but off).
  - Split: utilisation part `(Q_i − Q_c)·R_c`, rate part `(R_i − R_c)·Q_i`, residual.
- **Status per row:** matched / invoice_only / calculated_only.
- **Invoice difference flag** (`engine.flag_difference(invoiced, estimate)`, backend e82fdb1,
  spec §9.3; used by the per-asset cash flow, not by the C09 reconciliation above):
  `d = round(|invoiced − estimate|, 2)`; flagged when `d > round(max(0.005 × |estimate|, 1.00), 2)`.
  Test `test_difference_flag_threshold`: (1.00, 0.00) not flagged, (1.01, 0.00) flagged;
  (37,386.00, 37,200.00) not flagged (0.5 % = 186.00), (37,386.01, 37,200.00) flagged.
  Invoice Controlling (§B5.16) uses this flag and its own explanation (`invoice_control.explain`),
  not the C09 reconciliation.

### B5.11 Worked examples (all in tests; all data fictional)

| Test | Inputs | Result |
|---|---|---|
| MR example 1 (`test_mr_example1_fourteen_months_one_claim`) | Engine lease 2025-03-16 → 2026-04-20, FLAT FH 200, +3 % from 2026-01-01, cap 800,000; 300 FH / 150 FC a month; visit 2026-02-28 | 14 accruals. The first is 30,967.74 (154.8387 FH, prorated). Claim −694,567.74 in Feb 2026. Accruals total 797,567.74. Final balance 103,000.00, "retained by lessor". February order: MR_ACCRUAL → MR_CLAIM → MR_BALANCE. |
| MR example 2 (cap binding) | APU, MONTH 15,000, cap 100,000, visit 2025-08-31 | Claim −100,000.00, final balance 60,000.00 (blank Reimbursable = Yes) |
| MR example 3 | Same, visit 2026-02-28 (after redelivery) | No claim, final balance 180,000.00 |
| Rent escalation / owned | 10,000/month, +5 % from 2026-01-01 | 15 rent lines, 10,000.00 → 10,500.00; the owned lease has none |
| EOL | Delivery condition 2,000 FC, FLAT 90, +3 %/yr from 2023 | 5,500 used, MIRROR or ONE_WAY → 365,171.33. 1,200 used, MIRROR → −83,467.73; ONE_WAY → 0.00. RATIO_CURVE (1.0→100, 2.0→80) → 348,941.50, or 324,596.74 at 2.6 FH/FC. |
| True-up example 1 | Curve 1.0→320, 1.5→280, 2.0→250; FH basis | 2025 accrual 82,200.00/month. ANNUAL_ADJUSTMENT −43,200.00 (credit) on 2026-01-01 (ADJ_CREDIT before e87ecfa). 2026 provisional rate 262.00. |
| True-up example 2 | With +2 % from 2025-07-01 | ANNUAL_ADJUSTMENT 163,620.00 (debit) on 2026-01-01 (ADJ_DEBIT before e87ecfa) |
| Lease periods 1 | Two periods meeting in March 2027 | March: 128,108.47 (P1) + 139,838.71 (P2) = 267,947.18 |
| Lease periods 2 | MR 18.00 → 20.00 from 2027-03-15; opening balance 52,400 | March accruals 1,323.79 + 1,700.00 (70 + 85 FC). Rate 18.91125. Balance 55,423.79. |
| Lease periods 3 (implicit period) | 285,000, +2 % from 2024-11-01 | Nov 2026 302,444.28; Oct 2030 258,835.72 (prorated) |
| Lease periods 4 (extension) | 18,000 +3 % → period 2 16,500 +2 % | Dec 2028 19,669.09; Jan 2029 16,500.00; Jan 2030 16,830.00 |
| Rent steps from Lease_Periods (`test_rent_steps_from_lease_periods`) | Lease 2025; P1 1 Jan – 31 May 200,000, P2 1 Jun – 31 Dec 180,000 | May 200,000; Jun 180,000; 12 RENT lines |
| Rent-step routes (`test_rent_steps_keep_history_and_shift_periods`) | 2020–2030, 200,000; steps 1 Mar 2027 180,000 and 1 Jan 2029 210,000 | Periods to 28 Feb 2027 / to 31 Dec 2028 / to 31 Dec 2030; same-day step → 185,000 in place; removing step 2 → 200,000 to 31 Dec 2028 (§B5.8.1) |
| Rate card year from its escalation date (`test_rate_card_year_shows_the_rate_from_its_escalation_date`) | LG FLAT FH 6,000 from 1 Jul 2026, +3.5 % Annual, no Escalation_Date | 2026 6,000 (from 1 Jan 2026); 2027 6,210 (from 1 Jul 2027); 2028 6,427.35 (§B5.13) |
| Rate history 1 | FLAT history then escalation | 38.00 → 39.20 → 40.00 → 41.20 (Feb 2027 accrual 6,180.00) → 42.436 → 43.70908 (Feb 2029, 5,245.09, period 2) |
| Rate history 3 | Billed provisional 275.00 + true-up | 2025 accruals 82,500.00 × 12 = 990,000.00; ANNUAL_ADJUSTMENT −46,800.00 (ADJ_CREDIT before e87ecfa) |
| Annual adjustment (`test_annual_adjustment_worked_example`) | Rate charged 251.00, matrix 2.0 → 260.00, +3.5 % | 50,680.00 Jan 2027; 2027 rate 278.5185; −64,273.50 Jan 2028 (§B5.6) |
| Combined rate | LANDING GEAR covers NOSE_LG, MLG_LH, MLG_RH, MONTH 10,000 | Claims −60,000 (Jun) and −40,000 (Oct). A visit on another tail and a PRSV are ignored. |
| Rate currency | MONTH 1,000, Currency "eur" | 3 accruals in EUR |
| Per-engine rate | All engines 100 + E1 300, 3 months | E1 900, E2 300 |
| LLP catalogue rate | PA 400k / 20,000 cyc, PB 100k / 10,000 cyc, stub 20 % | 37.5 per cycle |
| LLP per-LLP reserve | Rate 10,000/month, visit of part PA in June | Claim −40,000 (2/3 of the 60,000 collected) |
| LLP pooled reserve | Cost 50,000 | Claim −50,000, June balance 10,000 |
| LLP catalogue years | Price_History 2024–2026, +5 % | 2025: 30.0; 2026: 33.0; 2027: 34.65 (no 2027 price → Escalation %) |
| LLP catalogue escalation once a year | PA 400k (2025) / 422k (2026), 20,000 cyc; PB 100k, 10,000 cyc; frequency Annual / Semi-annual / Quarterly / None, Escalation_Date 2025-10-24, 3 % | Dec 2025 30.0; Jan 2026 31.1; Dec 2026 31.1 (steps on 1 January only) |
| TAT claim month | LLP visit 15 Jun 2025, back 5 Aug 2025; pooled, 10,000/month, cost 100,000 | One claim −80,000.00 in Aug 2025 |
| TAT, no flight MR in the shop | E1 3,650 FH/yr, FLAT FH 100; visit 28 Feb 2025, TAT 32 days | March accrual 0.0 units; April accrues |
| TAT downtime (technical) | 300 FH/month, limit 3,000, SLSV 2,900, TAT 92 days | Return_Date = Date + 92 d; next visit ≥ 85 days later than without TAT |
| `downtime_fraction` | Start 31 Jan 2027, 29 days | Jan 1/31, Feb 1.0, Mar 0 |
| TAT visit back after redelivery | Lease 1 Jan – 31 Dec 2025; PRSV FLAT FH 100; 3,650 FH/yr; visit 30 Nov 2025, TAT 45, back 14 Jan 2026 | One MR_CLAIM, in Dec 2025, below −300,000 (not "retained by lessor") |
| TAT, one downtime per visit | A (FH 3,000, SLSV 2,900, TAT 30) HARD-linked to B (TAT 90); 300 FH/month | 90 days off; A series Feb–May 2027 = 200, 200, 200, 200 |
| TAT, calendar from release | C-check 24 months, 23 used, TAT 61, done Jan 2027 | Next check ≥ 31 Mar 2029 (from release, not Jan 2029) |
| `off_union` | June 2027, 1–16 Jun and 10–26 Jun | 25/30 (overlap counted once) |
| Rent reduction | 31,000/month, spare on wing 16 Mar – 10 May 2026 | Mar −16,000.00 (16/31), Apr −31,000, May −10,000.00 (10/31); rent itself unchanged |
| Rent reduction, amendment | 31,000 to 31 Mar 2026, then 40,000 | Mar −16,000, Apr −40,000, May −12,903.23 |
| Rent reduction, end of lease | Same movement | Nothing monthly; one total (−57,000.00) in Feb 2031 |
| Claim check (`test_review_example_lesser_of_binds`) | Claim on 10 May 2027; reserve 2,850,000; cap 2,500,000; invoice 2,900,000; lessor contribution 600,000; visit 1 Apr – 15 Jun 2027; lease 2025–2030 | Claim 3,100,000 → Max claimable 2,300,000 (binding "invoice less lessor contribution"), warnings C1, C2, C3, balance after −250,000. Claim 2,300,000 → no warnings, balance after 550,000. |

### B5.12 Claim checks (`financial/claim_check.py`, backend a45e236)

Why: product review F10 (`docs/qa/PRODUCT_REVIEW_20261217_0119.md` §6). The checks only read;
they never change data and never change the engine's claims. Warnings do not block saving,
except C7.

**`check_claim(*, lease, rate, date, amount, currency=None, invoice=None, contribution=None,
reference="", balance=None, claims=(), visits=())`**
- `lease`: the Leases row (`Currency`, default "USD", upper-cased; `Delivery_Date`,
  `Redelivery_Date`).
- `rate`: the Lease_Events row (`Reimbursable`, `Reimbursement_Cap`, `Params`); may be none.
- `balance`: the reserve at the claim date (None = unknown).
- `claims`: the other claims of the same lease / event / unit `[{date, amount, reference}]`.
- `visits`: shop visits of the unit / event `[{start, back}]` (`back` blank → `start`).
- Numbers accept "1,234" text; blank / invalid = none.

**Max claimable** = the smallest of the limits that apply:

| Limit name (returned as `binding`) | Value | Applies when |
|---|---|---|
| `reserve balance` | `balance` | balance known |
| `cap left for this shop visit` | `max(Reimbursement_Cap − Σ|amount| of claims dated within ±180 days of the claim date, 0)` | cap set |
| `invoice less lessor contribution` (or `invoice` when there is no contribution) | `max(invoice − contribution, 0)`; contribution = the `contribution` argument, else `Params.lessor_contribution` (not escalated) | invoice given |

- No limit → `max_claimable` and `binding` are null.
- Output: `{max_claimable, binding, limits: [{name, value}], balance_before, balance_after =
  balance − amount, currency (the lease currency), warnings: [{id, text}], blocking}`; values
  rounded to 2 decimals.
- When the amount or date is missing, only the limits and balances are returned (no warnings).

**Warnings** (`<n>` formatted with thousands separators, no decimals when whole; `<on>` =
`DD Mon YYYY`):

| id | Rule | Text |
|---|---|---|
| C1 | balance known and amount > balance + 0.005 | `Claim <amount> is above the reserve <balance> on <on>.` |
| C2 | amount > cap left + 0.005 | `Above the <cap> cap for this shop visit (<left> left).` |
| C3 | amount > invoice limit + 0.005 | `Above the invoice less lessor contribution (<value>).` / `Above the invoice (<value>).` |
| C4 | `Reimbursable` in no / n / false / 0 | `This reserve is not reimbursable under the lease.` |
| C5 | no visit with `start − 30 days ≤ claim date ≤ back + 180 days` | `No shop visit of this event near this date.` |
| C6 | matching visits exist, the lease has both dates, and none started within [Delivery_Date, Redelivery_Date] | `The shop visit started outside the lease.` |
| C7 | `currency` given and ≠ lease currency → `blocking = true` | `Currency differs from the lease (<CCY>).` |
| C8 | another claim with the same reference (case-insensitive), or the same absolute amount ± 1 within 30 days (first match only) | `Looks like a duplicate of <reference>.` (no reference: `a claim on <date>`) |

- [code ≠ doc: the review spec's C5 window is start ≤ date (code: start − 30 days); "already
  claimed for this SV" is approximated by claims within ±180 days; the per-LLP limit B_i, the F7
  limit E_i, C9 (choose the LLP S/N) and the claim Status column are not built; the checks show
  on the Add a claim form only, not on each ledger row.]
- C7 fires from the Add a claim form when its Currency field differs from the lease currency
  (compared upper-cased; frontend 1051b48).
- Test `test_other_checks`: Reimbursable No, claim 100 EUR on 10 Jan 2028, reference "REF-1",
  earlier claim "ref-1" on 1 Dec 2027 → C4, C5, C7, C8, blocking. Lease delivered 1 May 2027,
  visit from 1 Apr 2027, claim 10 May 2027 → only C6.

### B5.13 Rate cards by year (`financial/rates_view.py`, `GET /db/rates/{lease}`)
One card per Lease_Events row of the lease. Per card:
- `start` = Rate_Start_Date, else the lease's Delivery_Date. `esc` (first escalation) =
  Escalation_Date, else `start + 1 year`. `pct` = Escalation_Pct (blank = 0), `freq` =
  Escalation_Frequency (blank = Annual), `sched` = `Params.escalation_schedule`.
- **Years** = `first_year … min(last_year, first_year + 30)`, where `first_year` = start's year
  (else this year) and `last_year` = the largest of `until` (the `until_year` argument, else
  max(this year + 1, the Redelivery_Date year)), the years of dated table revisions in
  Rate_History, and the years named in the escalation schedule.
- **Date a year's rate is read at** (`at_of(y)`, backend 6358bfd): when there is an escalation
  (`pct` ≠ 0 or a schedule) and `y ≥ esc.year`, the escalation anniversary in that year
  (`esc` month and day in year `y`; 29 Feb → 28 Feb); otherwise 1 January of `y` (the start year
  before its first step, or no escalation). Before 6358bfd every year was read at 1 January.
- `rate_from` = `{ "<year>": at_of(year) as YYYY-MM-DD }`, returned on the card.
- **Table rates:** for each year, the latest Rate_History row with a Rate_Table_ID and
  `Effective_From ≤ at_of(y)` gives the table and base date, else the rate's own Rate_Table_ID
  and `start`; each cell (Ratio, Derate, Derate_To) = `escalate(Rate, base date, esc, pct,
  at_of(y), freq, sched)`, rounded to 2 dp.
- **Single rate** (no table cells, `Rate` set): base = the latest rate-only Rate_History row with
  `Effective_From ≤ at_of(y)` (ignored when Adjustment_Method = ANNUAL_TRUE_UP), else `Rate` from
  `start`; the year's rate = `escalate(...)` at `at_of(y)`, rounded to 2 dp.
- `escalation_by_year[y]` = the schedule's % for y, else `pct`, when `y ≥ esc.year`; else null.
- Test `test_rate_card_year_shows_the_rate_from_its_escalation_date`: delivery 1 Jul 2026, LG
  FLAT FH 6,000 from 1 Jul 2026, 3.5 % Annual, no Escalation_Date (→ first step 1 Jul 2027),
  `until_year` 2028 → rates 2026 = 6,000, 2027 = 6,210, 2028 = 6,427.35; `rate_from` 2026 =
  "2026-01-01", 2027 = "2027-07-01".
- The card's "Current" year on screen is the last year whose `rate_from` ≤ today (§B7.5).
- **One rate, one label** (backend e87ecfa, alignment items 6, 8, 12). `rates_view(lease_id,
  leases, lease_events, rate_tables, rate_history, until_year=None, fleet=None, components=None,
  events=None)`; each card adds:
  - `label` = `labels.label_for_row(row, lease, the lease's Lease_Events, Fleet, Components,
    Events)` (§B5.18), the same text as Reserves, Cash Flows and Invoice Controlling;
  - `adjustment` = `{method, date, mode}` with `mode` "annual" (Adjustment_Method ANNUAL_TRUE_UP)
    or "monthly";
  - `rate_charged_now` (annual only: the Rate rows of `applied` with Effective_From ≤ today, the
    last one's rate; else null), `charged_by_year` {year: the last applied rate with
    Effective_From ≤ `at_of(y)` in year y} (annual only), `charged_source` "applied" when
    `rate_charged_now` is set, else null.
- **Overlay from the forecast** (`charged_from_lines(card, lines, today=None, own_units=None)`,
  called by `GET /db/rates/{lease}` on the session's finance lines when the database is what the
  session shows): the lease's MR_ACCRUAL lines of the card's event (the card's unit; an all-units
  card leaves out `own_units` = units with their own card of that event). Per unit: `running` =
  `{unit_id, month YYYY-MM, rate, ratio, derate, source, note}` of the latest month ≤ the first of
  this month; `history` = per unit and past year `{unit_id, year, rate (the year's last), min,
  max}` (2 dp); `charged_by_unit_year` {unit: {year: the rate of the last month ≤ the year's
  `rate_from` month inside that year, else the year's first month}} (2 dp). `rate_charged_now` =
  the running rate when every unit has the same (rounded 2 dp; `charged_source` "forecast");
  `charged_by_year` = the years whose units all agree. Current year = the rate charged now; later
  years = the projected rates charged.
- **Consistency test** `test_consistency_rate_charged_and_label_everywhere` (L-ADJ of §B5.6, today
  15 Dec 2026): card `adjustment.mode` "annual", `rate_charged_now` 251.00, `charged_by_year`
  2026 = 251.00, 2027 = 278.52; Cash Flows MR_ACCRUAL of Dec 2026 on E-901 rate 251.00, label
  "PRSV · LH E-901" = the card label = `label_for_row` (Reserves); Cash Flows ANNUAL_ADJUSTMENT
  amounts [50,680.00, −64,273.50]; Invoice Controlling candidate `rate_in_force` 251.00 for
  2026-12.

### B5.14 Event costs (`financial/event_costs.py`, sheet Event_Costs, backend d33fa97)
Fields: §B3.2. The module never raises: a missing / empty sheet or bad rows give no cost.

**`rows(ds_or_rows)`** accepts a Dataset (`.get("Event_Costs")`), a `{sheet: DataFrame}` workbook,
a DataFrame or a list of row dicts; anything else, or no sheet → `[]`. Column names are trimmed.

**`lookup(ds_or_rows, unit_kind, unit_type, event_id, year)`** → `{amount, currency, cost,
cost_year, escalation_pct, active_from_year, unit_type}` or None:
1. `Y` = `year.year` for a date / Timestamp, else `int(float(year))`; unreadable → None. Kind and
   Event_ID blank → None.
2. Keep rows with the same kind (normalised, AIRCRAFT → AIRFRAME) and Event_ID (trimmed, upper
   case), a readable `Cost`, and `Active_From_Year` blank or ≤ Y.
3. Split them: **exact** (row Unit_Type = the asked type, when a type is asked) and **generic**
   (row Unit_Type blank). Exact first; if no exact row is active, the generic ones. Rows of
   another type are never used.
4. In the chosen group the row with the largest `Active_From_Year` wins (blank = −∞, i.e. the
   oldest); same year → the later row in the sheet.
5. `cy` = Cost_Year, else Active_From_Year; `pct` = Escalation_Pct, else 0;
   `amount = Cost × (1 + pct/100)^(Y − cy)` with Python `Decimal` (inputs via `repr(float)`),
   integer exponent (a negative exponent discounts), quantized to 0.01 with ROUND_HALF_UP; both
   years blank → exponent 0. An arithmetic error (e.g. −100 % discounted) → None.
6. `currency` = the row's Currency trimmed, upper case, `''` when blank.

**`event_cost(...)`** → `(amount, currency)` or None.

**Which unit kind / type a unit has** (engine `_unit_kinds_types(ctx, lease, uid, eid)`; candidate
pairs tried in this order, the first with an active row wins; duplicates and blank kinds
dropped). `ek` = the event's kind from Events (`_event_kind`, §B5.4):
1. the Components row of the unit (`Component_ID`, else a `Unit_ID` column): (Unit_Kind,
   Unit_Type), then (ek, that Unit_Type);
2. the projection's events of the unit (first (Unit_Kind, Unit_Type) seen): that pair, then (ek,
   that type);
3. type candidates: the Fleet row with `Tail` = the unit → its `Aircraft_Family`; and, when the
   unit is the lease's Asset_ID, the lease's `Asset_Type`. For each: (ek, type), then
   (`AIRFRAME`, type).

**Cost of a visit in the claim engine** (`_ec_lookup(ctx, lease, uid, event, year, pool)` per
event, summed in `_mr_lines`; `_table_cost(ctx, lease, uid, eids, month, pool)` is kept and uses
`_ec_lookup`): since backend e82fdb1 the year is the **visit start** year (before it, the claim
month's year). `LLP_*` parts never use Event_Costs (they use the LLP catalogue). Units tried: the reserve's unit; for a combined rate (pool) also
the tail (lease Asset_ID) and then the units projected on it (sorted). For each event of the visit
(sorted; one event for a single rate, the covered events of the visit for a combined rate) the
first unit with an active row gives that event's cost; the visit cost = the sum, rounded to 2 dp;
currency = the first non-blank currency found. No event found → None (the order in §B5.4 goes on
to "no cost"). The rows are read once per run (cached on the context).

**Currency.** No conversion. A set currency different from the lease currency gives the WARNING of
§B5.4 and the amount is used as it is (test `test_event_costs_in_another_currency_is_flagged`: an
EUR 100,000 row on a USD lease → MR_CLAIM −100,000.00 and the warning).

**Session sheets.** `GET /data/sheets` returns Event_Costs cells like the contract sheets: a blank
stays blank and numbers keep full precision (3.5, 600000.5), whole numbers as integers.

**Worked examples** (all fictional; `tests/finance/test_event_costs.py` rows: ENGINE V2600 PRSV
4,500,000 USD Cost_Year 2024 3.0 % from 2024 ("old estimate"); ENGINE V2600 PRSV 5,000,000 USD
2026 3.5 % from 2026; ENGINE blank-type PRSV 3,800,000 EUR 2025 2.0 % from 2025; APU blank-type FH
600,000 USD, Cost_Year blank, 4.0 % from 2026; AIRFRAME A321X 6Y 1,234,567.89 USD 2025 2.5 % from
2025):

| Lookup | Result |
|---|---|
| ENGINE V2600 PRSV 2023 | None (nothing active yet; the blank-type row starts 2025) |
| … 2024 | 4,500,000.00 USD |
| … 2025 | 4,635,000.00 USD (4.5 M × 1.03) |
| … 2026 | 5,000,000.00 USD (the newer row) |
| … 2029 | 5,543,589.38 USD (5 M × 1.035³ = 5,543,589.375, half-up; float would give …374999) |
| AIRFRAME A321X 6Y 2029 | 1,362,731.95 USD (× 1.025⁴) |
| APU APU131 FH 2028 | 648,960.00 USD (Cost_Year blank → 2026; × 1.04²) |
| ENGINE CFM-X PRSV 2027 | 3,953,520.00 EUR (blank-type row; × 1.02²) |
| ENGINE V2600 PRSV 2027 | USD (the exact-type row wins over the active blank-type row) |
| " engine " / "v2600" / "prsv" 2026 | 5,000,000.00 USD (case and spaces ignored) |
| AIRCRAFT A321X 6Y 2025 | 1,234,567.89 USD (AIRCRAFT = AIRFRAME) |
| unknown event / kind, empty list, None, sheet missing, empty sheet, row with blank Cost | None |
| text values "5,000,000" / "2026" / "3.5" / "2026", year "2029" | 5,543,589.38 USD |

Store tests (`tests/store/test_event_costs_store.py`, rows ENGINE V2600 PRSV 4,500,000 (2024,
3.0 %, from 2024) / 5,000,000 (2026, 3.5 %, from 2026); APU blank-type FH 600,000.5, Cost_Year
blank, 4.25 % from 2026): 2025 → 4,635,000.00; 2028 → 5,356,125.00 (5 M × 1.035²); APU APU131 FH
2027 → 625,500.52 (600,000.5 × 1.0425); a row typed in the Data editor as "1,250,000.50" /
"2027" / "2.75" / "2027" is stored as 1250000.5 / 2027 / 2.75 / 2027 and gives 1,284,375.51 in
2028 (1,284,375.51375). The Excel round trip (SQLite and Supabase) gives the same frames back and a
re-upload changes nothing.

**Claim examples** (lease L-ECX-01, AIRCRAFT TS-ECX (Fleet Aircraft_Family A320X), 2023-11-01 →
2030-10-25, USD; 48MT MR FLAT MONTH 3,400 from 2023-11-01, 3 % from 2024-11-01, Reimbursable
Yes; Events AIRFRAME A320X 48MT CALENDAR_MONTHS 48; Config As_Of 2026-10-14,
MR_Without_Utilisation Yes; opening balance 140,000.00 on 2026-09-30; projected 48MT visit
2027-01-20; Event_Costs AIRFRAME A320X 48MT 90,000 (2024, 2.0 %, from 2024, "history") and
100,000 (2026, 2.5 %, from 2026)):

| Case | January 2027 claim |
|---|---|
| Params `{"reimbursement": "lesser_of_cost"}` | −102,500.00 (100,000 × 1.025), note contains "lesser of event cost (Event_Costs) 102500.00"; the rest stays in the reserve |
| + `event_cost` 80,000, `event_cost_escalation_pct` 0 | −80,000.00, "estimated event cost" |
| Event_History visit 2026-08-10 with Cost 95,000.00 (opening balance 2026-06-30) | August 2026 claim −95,000.00, "actual cost (Event_History)" (48MT has no TAT_Days, so the visit returns the same day) |
| Event_History visit 2026-08-10 without Cost | August 2026 claim −100,000.00 (2026 row, no escalation), "event cost (Event_Costs)" |
| no Event_Costs sheet, or an empty one | full balance claimed (MR_BALANCE 0.00) and the "no event cost is known" warning; same lines either way |
| `full` reimbursement | identical lines with or without Event_Costs |

**Test database** (`scripts/build_test_database.py`, sheet inserted after Events): ENGINE V2500
PRSV 4,500,000 USD 2024 3.0 % from 2024 "older estimate (history)"; ENGINE V2500 PRSV 5,000,000
USD 2026 3.5 % from 2026 "current estimate"; ENGINE PW127 HSI 350,000 USD 2026 3.0 % from 2026;
APU blank-type FH 600,000 USD 2026 3.0 % from 2026 "blank type = every APU type". Instructions
row: "NEW. Cost of a shop visit per Unit_Kind / Unit_Type / Event_ID: Cost in Cost_Year,
escalated by Escalation_Pct a year. The row with the latest Active_From_Year on or before the
visit year applies (older rows are the history); blank Unit_Type = every type of that kind. Used
for MR claims when there is no actual cost (Event_History) and no lease event cost." Template tab
(`scripts/build_release_files.py`, group "1 · Set-up", after Events): "Cost of a shop visit per
unit kind / type / event, with a yearly escalation %. The row with the latest Active_From_Year on
or before the visit year applies; blank Unit_Type = every type of that kind. A lease's own event
cost still wins for that lease."

**Code vs the spec** (`docs/finance/specs/cashflow_by_asset.md` §1; the cash flow by asset is
built in the backend since e82fdb1, §B5.15): [code ≠ doc]
- table name: spec `wb_eventcosts`, code / migration `wb_event_costs`;
- blank Currency: spec default USD, code `''` (taken as the reserve's currency; on an EVENT_COST
  line the lease currency, else Config `Base_Currency`, else USD) — kept as the code had it
  (implementation note (c));
- blank Active_From_Year: spec = Cost_Year, code = applies from the start; spec has Cost_Year
  required, code accepts it blank (→ Active_From_Year) — kept (c);
- cost in another currency than the reserve: spec = no conversion and a lesser-of-cost claim
  falls back to the full balance (flag `cost_currency_differs`); code = WARNING, flag
  `cost_currency_differs`, and the amount is still used for the lesser-of claim — kept (d);
- cost-source notes: the spec's "actual cost" / "lease event cost" / "Event Costs <year>" are used
  on the EVENT_COST lines (§B5.15); the claim notes keep "actual cost (Event_History)" /
  "estimated event cost" / "event cost (Event_Costs)";
- year: since e82fdb1 both the lease `event_cost` (escalated to the visit start month) and
  Event_Costs (visit start year) are priced at the visit start, as the spec says (before: the
  claim month).

### B5.15 Cash flow by asset (`financial/cashflow_asset.py`, backend e82fdb1)
Spec `docs/finance/specs/cashflow_by_asset.md` §1–§8, §10, §11 and the §13a decision; what was built
is listed in `docs/finance/specs/cashflow_by_asset_IMPLEMENTED.md`. Invoice Controlling (§9 routes,
matching, approve / reject) has its own backend since 8480c71 (§B5.16); it runs this cash flow
without MR_Ledger and Invoice_Lines for its estimates. The frontend page that shows the cash flow
is §B7.7 (frontend 964445f). Never raises on finance data. The product-review fixes of backend
8480c71 (review `docs/qa/PRODUCT_REVIEW_CASHFLOWS_20261217_1657.md`, items P1-1 … P3) are
written into the rules below.

**Modes** (`MODES` = performed, projection, combined; default combined). `S` = the status month =
the month of Config `As_Of_Date`. Each mode is one detailed engine run over the whole lease
(`run_full(ds, proj, opts)` with `strict_history`, `detail`, `invoices`, `require_status` always
on, `gap` = combined, `projected_visits` = not performed), cached per mode on the session's finance
result (`_asset_modes`; any data change resets it):
- **performed**: lines with month ≤ S; Historic_Utilization only (months without it: MR_ACCRUAL
  0.00, flag `no_utilisation`); Event_History visits only; no Gap; no missing-status names.
- **projection**: lines with month > S; projected utilisation and the projection's visits. The
  first line of each reserve gets flag `opening_from_history` (the reserve has a non-zero
  accrual / GAP / adjustment / claim up to S, so it opens from the Performed balance at the end
  of S) or `no_opening_balance` — no flag when an entered balance dated ≤ the end of S exists.
- **combined**: both, with the GAP line in S. Balances carry across S.
`from` / `to` (YYYY-MM) and hidden rates only filter what is returned; amounts and balances
never change.

**Asset and units** (`_Fleet`):
- Aircraft = Fleet rows with a Tail and Asset_Kind blank / "aircraft". Its units: `LHENG_ESN`
  (LH), `RHENG_ESN` (RH), `APU_SN` (APU), Components with `Installed_On_Tail` = the tail
  (position = Position, else Unit_Kind), then units projected on the tail. Order: the aircraft,
  then LH, RH, APU, others, each by id.
- `kind` blank: an aircraft id → AIRCRAFT; else the unit's kind (ENGINE / APU / AIRFRAME →
  AIRCRAFT). An engine / APU shows only itself. Unknown asset → the empty answer with issue
  `["WARNING", "<asset>: unknown <kind lower case | asset>."]`.
- Lines of the asset: every line of a lease whose Asset_ID is one of the units, plus non-rent
  lines whose unit is one of them (an engine on a leased aircraft shows its reserves from the
  aircraft lease, never the aircraft rent).
- `rate_label` (since backend e87ecfa the one label rule of `financial/labels.py`, §B5.18; before
  it an ENGINE unit gave "<Event_ID> ESN <unit>" and any other unit "<Event_ID> S/N <unit>"): rent
  lines "Rent"; an event on the airframe / no unit → the Event_ID; a unit → `_Fleet.label(uid,
  eid, lease)`: an engine / APU lease, or a lease with a Lease_Events row of that event for the
  unit → "<Event_ID> · <position> <unit>"; a unit charged by an all-units row (blank Unit_ID, not
  a combined rate) → "<Event_ID> · <position> <unit>" + " (other units)" when another row of the
  event has its own Unit_ID (examples "PRSV · LH 900111", "LLP · LH 900111", "APU_SV · APU 7001",
  "LLP · RH E-902 (other units)", "6Y"). `serial`: an aircraft → its MSN (else the tail); else the
  unit id. Rent lines show `unit_id` = the lease's Asset_ID. The frontend tests of frontend
  44d3b98 (§B7.7, §B7.8) still mock the earlier wording.

**Inclusion** (spec §4). Events of a unit: the projection's unit series (`LLP_*` grouped as
`LLP`), Events rows of the unit's Unit_Type (kind matching or blank), events of its visits, its
Unit_Status events, and `LLP` when it has LLP registry parts. An event is "known" when a rate
applies (a Lease_Events row of a lease on the unit or its tail: a combined rate covering it, or
the event with the unit's own row or a blank Unit_ID) or a cost exists (LLP prices; a lease
`event_cost`; an Event_Costs row of its kind / type / event with a Cost). Current status
(`has_status`): a Unit_Status row of (unit, event) with any of SLSV_FH, SLSV_FC, SLSV_Months,
SLSV_APUH, TSN, CSN, CSN_At_LSV, TSN_At_LSV or (since e87ecfa) a dated Last_SV_Date, or any
Event_History row of (unit, event); `LLP` =
the unit is in LLP_Registry.
- a unit with events but no status and nothing known → `skipped` `{unit_id, event_id: null,
  reason: "no status, no rate, no cost"}`;
- an unknown event → `skipped` `{unit_id, event_id, reason: "no rate or cost"}` (its downtime still
  counts);
- since 8480c71 (review P1-4) every event with an MR reserve of its own on the unit in the run
  (`_reserves`: MR_ACCRUAL lines by unit; events of a combined rate left out) is added to the
  unit's events, so a rate the projection cannot trigger is named, never left with the lessor in
  silence;
- not in performed, one `missing_status` entry per unit `{unit_id, serial, unit_kind, event_ids,
  text, details}` when any known event falls in one of the reasons below (`details` = `[{event_ids,
  reason, text}]` in this order, `event_ids` = all of them, `text` = the detail texts joined by a
  space); `<who>` = "ESN u" (ENGINE), "APU S/N u" (APU), "u" (AIRFRAME), "S/N u" (other kind):
  - `no_status` — an event defined for the unit (projection series or Events rows of its
    Unit_Type) without current status: "<who>: no current status for <events joined ", "> — shop
    visits not projected.";
  - `no_llp_list` — `LLP` without status (the unit is not in LLP_Registry), event_ids ["LLP"]:
    "<who>: no LLP list — LLP replacements not projected.";
  - `no_unit_type` (backend e87ecfa) — an ENGINE / APU unit whose events are not defined and that
    has no Unit_Type (Components, else inferred by `infer_unit_types`, §B4.10): "<Engine | APU> <u>
    has no <engine | APU> type — set Unit_Type in My Database → Fleet → Engines & APUs<hint>; shop
    visits not projected." — hint " (<Thrust_Map Engine_Type values of the aircraft's family joined
    " or ">) expected for <family>)" (engines with Thrust_Map rows), else " (aircraft <family>)",
    else none. Test `test_unit_type_from_the_aircraft_family_and_clear_text_without_one` (Thrust_Map
    A320ceo → V2500 and CFM56, ambiguous): "Engine V71003 has no engine type — set Unit_Type in My
    Database → Fleet → Engines & APUs (V2500 or CFM56 expected for A320ceo)";
  - `not_in_events` — an event not defined for the unit: "<who>: <events> not in the Events sheet
    for <Unit_Type><how> — shop visits not projected." (no type known: "… not in the Events sheet
    (no unit type known) — …"); `<how>` (e87ecfa) = " (type <T> taken from the <Thrust_Map |
    aircraft family>[ for <family>])" when the type was inferred.
  Its accrual still runs; its projected visits give no cost and no claim. Before 8480c71 only the
  first reason existed and the entry had no `details`. Test
  `test_p1_4_every_rate_without_a_trigger_is_named` (T1 + LLP rate and an HSI rate on 900111 with a
  Unit_Status HSI row, no LLP registry, HSI not in Events): event_ids ["LLP", "HSI"], reasons
  ["no_llp_list", "not_in_events"], text "ESN 900111: no LLP list — LLP replacements not projected.
  ESN 900111: HSI not in the Events sheet for CFM56-5B4 — shop visits not projected."; the LLP
  reserve shows `retained_by_lessor` > 0 and `claims_paid` 0.00 in `end_of_lease`.

**Visits and EVENT_COST lines** (spec §5). From `_Ctx.visits()` (§B5.4) of the asset's units,
keeping the included events (recorded visits always; projected only with status). A leased unit
whose visit start lies in no lease → the visit is left out. The covering lease: the unit's own
lease first, else the tail's. One EVENT_COST line per event with a cost (`_event_cost`), in the
**visit start month**, `in_shop_days` = the visit's TAT days, `visit_id`, `source` actual_visit /
projected, note "<cost note>; <event name>". Cost order (currency default cur0 = the lease
currency, else Config `Base_Currency`, else USD):
1. recorded visit with a Cost → "actual cost" (its currency);
2. `LLP_<sn>`: the catalogue price of the visit-start year × (1 + the LLP rate's Escalation_Pct
   /100)^(years after the last catalogue year), currency = the part's; else the visit's cost →
   "LLP catalogue" — since 8480c71 (FIX_QUEUE) a projected visit's part price without a catalogue
   price list is multiplied by the LLP rate's escalation factor at the visit start month
   (`engine._factor`, the covering lease's LLP row, else the first), as the claim is; else none.
   Test `test_fix_queue_llp_part_without_catalogue_escalates_like_the_claim`: pooled LLP rate 3 %,
   part P-X1 / S1 `Est_Cost` 100,000.00, visit 15 Mar 2028 → EVENT_COST 106,090.00 (× 1.03², the
   anniversaries 1 Jan 2027 and 1 Jan 2028), MR_CLAIM May 2028 −106,090.00, note contains "cost
   106,090.00";
3. the covering lease's Lease_Events row of that event (the unit's row first, else blank
   Unit_ID), then (since 8480c71) the lease's combined rates whose `covers` hold the event, with
   Params `event_cost`, escalated to the visit start month (§B5.4) → "lease event cost" (currency
   = the rate's, else cur0). A combined rate's cost is the claim's cost: it is taken **once per
   (lease, combined rate, claim month)** — the claim month = the return month, or the redelivery
   month when the visit starts by redelivery and returns after it; later covered events of the
   same claim add no line. Test `test_fix_queue_combined_rate_event_cost_is_the_claim_cost`: LG
   combined rate FLAT MONTH 5,000.00 covering NLG_OH and MLG_OH, `event_cost` 300,000,
   lesser_of_cost; visits of LG-N1 and LG-M1 on 10 Jun 2027 (TAT 30) → one EVENT_COST "LG"
   300,000.00 in Jun 2027 (note starts "lease event cost"), one MR_CLAIM Jul 2027 −40,000.00 (8 ×
   5,000.00, Dec 2026 – Jul 2027; the history months had no utilisation), note contains
   "300,000.00", no `no_event_cost` flag;
4. Event_Costs at the visit start year → "Event Costs <Active_From_Year>" (row currency, else
   cur0); when the event is covered by a combined rate of the lease the lookup also tries the
   tail and the units on it (`_ec_lookup(…, pool=True)`, as the pooled claim does);
5. none → visit flag `no_event_cost`.
Flag `cost_currency_differs` on the line and the visit when the cost currency differs from the
currency of that rate's MR_ACCRUAL lines. Owned or unleased assets with Event_Costs show only
EVENT_COST lines (`lease_id` null).

**Gap** (spec §6, combined only; `_gap_info`; FH / FC / APU_HR reserves with an accrual slice in S).
Counter = CSN for FC basis, else TSN (APU_HR uses TSN; unit word FC / FH / APUH).
- status = Unit_Status TSN / CSN of the reserve's unit (the row of that event first, else any row
  of the unit); none → no Gap and no flag. Flag `status_date_differs` (on the accrual and GAP
  lines) when `TSN_CSN_As_Of` is in another month than S.
- B = the latest Historic_Utilization month ≤ S (the unit's own rows, else its tail's); R = the
  latest month ≤ B whose Historic_Utilization row of the unit carries TSN / CSN (new columns read
  in `hist_counters`); none → flag `gap_unknown` on the S accrual line(s).
- `expected = counter at R + flown in months R+1 … B` (FC or FH, the unit's own row else the
  tail's); `gap = status − expected`.
- `gap ≥ 1.0` → one GAP line in S after the accrual: quantity = gap, rate = the S rate in force,
  amount = gap × rate, source estimate, note "status TSN 45,820.0 − expected 45,660.0 (TSN
  45,050.0 at 2026-09 + flown to 2026-11) = 160.0 FH not yet billed" (TSN with 1 dp, CSN with 0
  dp); it is posted at the month end.
- `gap ≤ −1.0` → no line; flag `gap_negative` on the S accrual line(s) and the note "status TSN
  45,600.0 is 60.0 FH below 45,660.0 — not credited" appended.
- otherwise nothing.

**Approved invoices** (spec §8; Invoice_Lines `Approved` = yes / true). MR / Adjustment lines:
applied as ledger rows by the engine (§B5.4 Ledger) → MR_ACCRUAL source invoiced with our
quantity / rate and `estimate_amount`. Rent lines (`Line_Type` Rent, same lease, Year / Month,
Amount; only months of the mode): replace RENT + RENT_REDUCTION of that lease month with one RENT
line: amount = Σ invoiced, currency = the first line's (else the lease's), quantity = the
months' summed units, rate = the last rent rate, source invoiced, `estimate_amount` = the net
estimate when different (≥ 0.005), flag `invoice_difference` when `flag_difference`, note
"approved invoice <Invoice_No or Doc_ID>/<Line_No>[, …]" (returned as "Approved invoice INV-0007
line 1" since 8480c71, below), `period_no` = the replaced rent line's. Rejected / pending lines →
estimate.

**Screen words in notes and issues** (`_words`, backend 8480c71, review P3-9; applied to every
returned line `note` and issue message, also in the exports):
- "MR_Ledger <Type>; <ref>/<n>; from approved invoice" → "Approved invoice <ref> line <n>" (+ "
  (<claim | adjustment | payment | reimbursement>)" when the type is not Accrual); "approved
  invoice A/1, B/2" → "Approved invoice A line 1, B line 2"; any other "MR_Ledger <Type>" → "MR
  ledger: <MR paid | claim | adjustment | payment | reimbursement>".
- "<FLAT | RATIO_CURVE | RATIO_DERATE_BANDS | RATIO_DERATE_POINTS> per <FH | FC | APU_HR | MONTH>"
  → "<Flat rate | Rate by FH:FC ratio | Rate by ratio, derate bands | Rate by ratio and derate>
  per <FH | FC | APU hour | month>" (e.g. "Flat rate per FH").
- "; computed " → "; our figure "; "EOL not computed" → "no end-of-lease figure"; "computed
  adjustment" → "our adjustment"; "negative Accrual" → "negative MR amount"; any other "computed"
  → "calculated"; "performed" → "actual"; "accrued" → "billed"; "accrual(s)" → "MR paid";
  Event_Costs / Event_History / Rate_History / MR_Opening_Balances → "Event Costs" / "Event
  History" / "Rate history" / "Entered balances".
- Numbers with 4+ digits and 2 decimals get thousands separators; dates YYYY-MM-DD → "30 Jun
  2026" (day without a leading zero).
- Example (B1): "entered 1,000,000.00 on 31 Aug 2026; our figure 297,600.00; difference
  702,400.00". Test `test_p3_period_no_claim_date_words_and_month_totals`: no line note and no issue
  contains "computed", "performed" or "accrual"; the Mar 2027 accrual note is "Flat rate per FH";
  the May 2027 claim note contains "5,408,000.00" and "1,538,400.00".

**Response of `GET /finance/cashflows/asset`** — keys exactly: `asset`, `kind` (AIRCRAFT /
ENGINE / APU), `mode`, `status_month` (YYYY-MM-DD, first day of S), `last_utilisation_month`
(latest Historic_Utilization month ≤ S of the aircraft; an engine / APU: its own, else its
tail's; null when none), `lease_ids` (sorted: the lines' leases after the window, before the rate
filter, ∪ the leases of the units), `rates`, `hidden_rates` (8480c71), `lines`, `visits`,
`totals`, `utilisation` (8480c71), `end_of_lease` (8480c71), `missing_status`, `skipped`,
`issues` (the run's `[level, message]` pairs whose message names one of the units or lease ids,
messages in screen words). Empty answer (no Leases and no Event_Costs, no dataset): the same keys
with `status_month` / `last_utilisation_month` null and empty lists.
- **`hidden_rates`**: the labels of `rates` left out by the `rates` filter (in `rates` order; []
  without a filter).
- **`lines[]`** keys (`LINE_KEYS`, also the CSV column order): `month` (YYYY-MM-DD), `asset`,
  `lease_id`, `period_no` (8480c71), `unit_id`, `serial`, `event_id`, `rate_label`, `line_type`,
  `quantity`, `quantity_unit`, `rate`, `amount`, `currency`, `balance_after`, `source`,
  `estimate_amount`, `in_shop_days`, `visit_id`, `flags` (list), `note`. Sorted by month, type
  order (§B5.1), unit, label.
  - `period_no` (integer or null; review P3): the engine line's lease period; EVENT_COST = the
    period of the visit start; an approved rent line = the replaced rent line's. Test: on T1 every
    line has period 1, the Mar 2027 EVENT_COST too.
  - `line_type` = the engine `type`: RENT, RENT_REDUCTION, MR_ACCRUAL, GAP, ADJ_DEBIT, ADJ_CREDIT,
    ANNUAL_ADJUSTMENT (e87ecfa), EVENT_COST, LESSOR_CONTRIBUTION, MR_CLAIM, MR_REIMBURSEMENT, MR_PAYMENT, MR_BALANCE, EOL_COMP.
  - `quantity` (rounded to 6 dp) null for EVENT_COST, MR_CLAIM, MR_BALANCE, LESSOR_CONTRIBUTION,
    MR_PAYMENT, MR_REIMBURSEMENT, ADJ_DEBIT, ADJ_CREDIT, ANNUAL_ADJUSTMENT; `quantity_unit` FH / FC / APUH / MONTH
    (only with a quantity). `rate` only on MR_ACCRUAL, GAP, RENT, RENT_REDUCTION, EOL_COMP.
    `balance_after` only on reserve lines (MR_ACCRUAL, GAP, ADJ_*, ANNUAL_ADJUSTMENT, MR_CLAIM,
    LESSOR_CONTRIBUTION, MR_BALANCE, MR_PAYMENT, MR_REIMBURSEMENT).
  - Sign: + = cash out for the lessee (rent, MR, event cost), − = cash in (claims, contribution,
    rent reduction).
  - `source`: `estimate` (computed, month ≤ S), `projected` (month > S, projected visits, EOL),
    `invoiced` (MR_Ledger rows and approved invoices; MR_BALANCE keeps estimate / projected),
    `actual_visit` (EVENT_COST / MR_CLAIM / LESSOR_CONTRIBUTION of recorded visits, MR_Ledger
    claims not from an approved invoice). Lines without one (rent reductions, provisions): month
    ≤ S → estimate, else projected; tag actual → invoiced.
  - `flags`: `part_month` (RENT, MR_ACCRUAL), `no_utilisation`, `ratio_undefined`, `in_shop`,
    `invoice_difference`, `gap_unknown`, `gap_negative`, `status_date_differs` (MR_ACCRUAL /
    GAP), `balance_entered` (MR_BALANCE), `claimed_at_redelivery`, `cap_binding`,
    `above_cap_forfeited`, `cost_currency_differs` (MR_CLAIM / LESSOR_CONTRIBUTION / EVENT_COST),
    `opening_from_history` / `no_opening_balance` (projection's first reserve line). Since
    8480c71 a line other than RENT with `quantity_unit` MONTH never carries `in_shop` (a per-month
    rate keeps its amount in the shop; `in_shop_days` stays). Test: 6Y FLAT MONTH 10,000.00 with a
    12Y airframe visit 15 Mar 2027 TAT 60 → Apr 2027 6Y line in_shop_days 30, no `in_shop`, amount
    10,000.00.
- **`rates[]`**: `{rate_label, unit_id, serial, event_id, currency}`, Rent first, then by unit
  order, then label (computed before the rate filter).
- **`visits[]`**: `{visit_id, unit_id, serial, event_ids, start, tat_days, return, visit_month,
  return_month, claim_month, claim_date, cost, claim, lessor_contribution, own_share, currency,
  source, flags}`. `claim_date` (8480c71, YYYY-MM-DD; null when there is no claim month) = the
  return date, or the lease's redelivery date when the claim carries `claimed_at_redelivery` (T1:
  2027-05-14). `cost` = Σ its EVENT_COST lines (null when none); `claim` = Σ its MR_CLAIM (negative);
  `own_share = cost − |claim| − |lessor_contribution|` (null without cost); flags = the visit's
  (`no_event_cost`, `cost_currency_differs`) ∪ its claim's (`claimed_at_redelivery`,
  `cap_binding`, `above_cap_forfeited`, `cost_currency_differs`) ∪ `own_share_negative`. Kept
  when the start month or the claim month (else the return month) lies in [from, to];
  performed drops visits starting after S unless claimed by S; projection keeps projected visits
  and recorded ones claimed after S.
- **`totals[]`** per (month, currency) of the lines after the window and **before** the rate
  filter (since 8480c71, review P1-7: hiding a rate never changes a month total; before it the
  totals followed the filter; currencies never mixed): `{month, currency, rent (RENT +
  RENT_REDUCTION), mr (MR_ACCRUAL + GAP + ADJ_* + ANNUAL_ADJUSTMENT), eol, event_costs, claims (MR_CLAIM +
  LESSOR_CONTRIBUTION), own_share = event_costs + claims, total = rent + mr + eol + event_costs +
  claims}` (tested on every month of T1).
- **`utilisation[]`** (8480c71, review P1-8): one entry per month from the first to the last month
  of the lines after the window and before the rate filter (contiguous; [] without lines; not
  affected by `rates`): `{month, fh, fc, apu_hours, in_shop_days_by_unit}`. `fh` / `fc` = `_Ctx.util` of the
  host unit (an aircraft: the tail — reported up to S, projected after it, reduced only by airframe
  checks; an engine / APU: its own flying, inherited from its aircraft when it has no figures, off
  in the shop), rounded to 2 dp, null without data. `apu_hours` = `_Ctx.apu_hours` of the
  aircraft's APU (an APU asset: itself; an engine: null), with `k` = the first `apu_hr_per_fh` of
  an APU_HR rate on it. `in_shop_days_by_unit` = {unit: days in the shop that month} for the
  asset's units with > 0 days. Test `test_p1_8_utilisation_is_the_aircraft_flying` (T1, PRSV visit
  + 12Y airframe visit 10 Aug 2027 back 31 Aug, TAT 21): Mar and Apr 2027 fh 310.0 / fc 155.0 (the
  engine in the shop does not ground the aircraft), in shop {"900111": 17} / {"900111": 30}; Aug
  2027 fh 100.0 (310 × 10/31), in shop TS-EXA 21 and 900111 21; Jan 2026 fh null (no history); 48
  months 2026-01 … 2029-12; with from 2027-03, to 2027-04 → two entries.
- **`end_of_lease[]`** (8480c71, review P2-1): per (lease, rate_label) of a reserve or EOL_COMP
  line whose lease's redelivery month lies in the mode (performed: ≤ S; projection: > S; combined:
  any), over all the mode's months (before the window and the rate filter): `{lease_id,
  rate_label, unit_id, serial, event_id, currency, redelivery (YYYY-MM-DD), mr_paid (Σ MR_ACCRUAL
  + GAP + ADJ_DEBIT + ADJ_CREDIT + ANNUAL_ADJUSTMENT), claims_paid (− Σ MR_CLAIM + LESSOR_CONTRIBUTION, so positive),
  balance_at_redelivery (the last balance_after in a month ≤ the redelivery month), retained_by_lessor
  = max(balance_at_redelivery, 0), eol (Σ EOL_COMP or null)}`; entries with neither a balance nor
  an EOL are left out; sorted by redelivery, lease, label. Test `test_p2_end_of_lease_position_per_rate`
  (T1): `{L-EXA, PRSV · LH 900111, 900111, 900111, PRSV, USD, 2029-12-31, mr_paid 1,303,200.00
  (Dec 2026 – Feb 2027 3 × 37,200 + Mar 16,800 + May 21,600 + Jun 2027 – Dec 2029 31 × 37,200),
  claims_paid 1,538,400.00, balance 1,153,200.00, retained 1,153,200.00, eol null}`; performed → []
  (redelivery after S); from 2027-01 to 2027-02 → the same list.
- **`missing_status[]`** and **`skipped[]`**: above.

**`GET /finance/cashflows/assets`** (`list_assets`, combined run): `[{kind, id, label, lease_ids,
first_month, last_month, has_status}]` for the Fleet aircraft, their ENGINE / APU units,
Components with Unit_Kind ENGINE / APU and every lease asset of kind AIRCRAFT / ENGINE / APU.
Label: aircraft "<tail> (<Aircraft_Family>)", engine "ESN <id> (<Unit_Type>)", APU "APU <id>
(<Unit_Type>)" (type part left out when blank). first / last month = the earliest / latest line
or visit start month. `has_status` = any unit has a current status. Sorted AIRCRAFT, ENGINE, APU,
then id. `[]` when no Leases and no Event_Costs.

**Export** (`GET /finance/cashflows/asset/export?format=xlsx|csv`, same filters). Since backend
8480c71 (review P1-6, P1-7, P3-8) the xlsx has four sheets in screen words; before it two sheets
("Cash flow" with Quantity / Rate / Amount / Balance / Source per rate and totals Rent / Reserves /
EOL / Event costs / Claims / Own share / Total, months "YYYY-MM"; "Lines" with `LINE_KEYS` headers).
- xlsx, sheet **"Cash flow"**: A1 "<asset> — <Actual | Projected | Actual & projected>" (bold;
  `MODE_LABEL` performed / projection / combined); when `hidden_rates` is not empty D1 (italic)
  "Hidden rates: <labels joined ", ">. Month totals still include every rate."; row 2 = one merged,
  centred, bold header per rate label (those with lines, in `rates` order) over its columns, then
  "Month total <currency>" per currency over seven columns; row 3 (bold) = "Month", then per rate:
  - Rent: "Rate", "Rent", "Source";
  - a reserve: "Quantity (<FH | FC | APU h | months>)" (the unit of its MR_ACCRUAL lines; plain
    "Quantity" when none), "Rate", "MR paid", ["End of lease" only when the label has EOL_COMP
    lines], "Event cost", "Claim", "Balance", "Source";
  - per currency: "Rent", "MR paid", "End of lease", "Event costs", "Claims", "Shop net (cost −
    claims)", "Total".
  From row 4 one row per month (a date shown "mmm yyyy"): rate = the MR_ACCRUAL / RENT line's
  (else the first line's); Rent = Σ RENT + RENT_REDUCTION; Quantity = Σ MR_ACCRUAL + GAP
  quantities; MR paid = Σ MR_ACCRUAL + GAP + ADJ_DEBIT + ADJ_CREDIT + ANNUAL_ADJUSTMENT; End of lease = Σ EOL_COMP;
  Event cost = Σ EVENT_COST; Claim = Σ MR_CLAIM + LESSOR_CONTRIBUTION; Balance = the last
  balance_after; Source = "Gap" for a GAP main line, else "Approved" / "Estimate · not checked
  yet" / "Projected" / "Recorded visit" (invoiced / estimate / projected / actual_visit); empty
  sums stay blank. The month totals are the response `totals` (every rate, also hidden ones).
  Every number cell `#,##0.00`. Panes frozen at B4; column A width 11.
- Sheet **"Visits"**: header (bold) "Shop visit", "Serial", "Events", "Start", "TAT days",
  "Return", "Claim month", "Claim date", "Event cost", "Claim", "Lessor contribution", "Own
  share", "Currency", "Source", "Flags"; one row per visit (events joined ", "; dates "d mmm
  yyyy", claim month "mmm yyyy", money `#,##0.00`; flags as `FLAG_LABEL` words joined "; ").
- Sheet **"End of lease"**: header "Lease", "Rate", "Serial", "Redelivery", "MR paid", "Claims
  paid", "Balance at redelivery", "Retained by lessor", "End of lease", "Currency"; one row per
  `end_of_lease` entry.
- Sheet **"Lines"**: header = `LINE_HEADERS` in `LINE_KEYS` order — Month, Asset, Lease, Period,
  Unit, Serial, Event, Rate, Line, Quantity, Per, Rate per unit, Amount, Currency, Balance after,
  Source, Our estimate, In-shop days, Shop visit, Flags, Note; Line = `TYPE_LABEL` (RENT "Rent",
  RENT_REDUCTION "Rent reduction", MR_ACCRUAL "MR paid", GAP "Gap", MR_BALANCE "MR balance",
  MR_CLAIM "Claim", LESSOR_CONTRIBUTION "Lessor contribution", EVENT_COST "Event cost", ADJ_DEBIT /
  ADJ_CREDIT "Adjustment", ANNUAL_ADJUSTMENT "Annual adjustment" (e87ecfa), EOL_COMP "End of lease", MR_PAYMENT "MR payment", MR_REIMBURSEMENT
  "Reimbursement"); Per = FH / FC / "APU h" / "months"; Source as above; Flags = `FLAG_LABEL`
  words: no_utilisation "No utilisation reported", ratio_undefined "No cycles: previous FH/FC ratio
  used", in_shop "In the shop part of the month", part_month "Part month", invoice_difference
  "Invoice differs from our estimate", gap_unknown "Gap unknown (no TSN/CSN reading)",
  gap_negative "Status below the reported flying (not credited)", status_date_differs "Status
  date not in the status month", balance_entered "Entered balance", claimed_at_redelivery "Back
  after redelivery: claimed at redelivery", cap_binding "Claim limited by the cap",
  above_cap_forfeited "Balance above the cap forfeited", cost_currency_differs "Event cost in
  another currency", no_event_cost "No event cost found", opening_from_history "Opening balance
  from the actual history", no_opening_balance "No opening balance: starts at 0",
  own_share_negative "Claim above the cost" (others: the code with "_" → " "). Month cells "mmm
  yyyy"; quantity, rate, amount, balance, estimate `#,##0.00`; header bold, panes frozen at A2.
- csv: header `LINE_KEYS` (codes), one row per line, blanks empty, flags joined with ";" (notes in
  screen words).
- File name `cashflow_<asset>_<mode>` (characters other than letters, digits, "-", "_" → "_")
  + `.xlsx` / `.csv`, sent as an attachment.

**Worked examples** (`tests/finance/test_cashflow_by_asset.py`; all fictional). Base fixture T1:
Config As_Of 30 Nov 2026 (S = Nov 2026); Fleet TS-EXA (A320X, MSN 9001, LH 900111, RH 900222, APU
7001); Components 900111 ENGINE CFM56-5B4; lease L-EXA AIRCRAFT TS-EXA 1 Jan 2026 – 31 Dec 2029,
USD, rent 300,000; Utilization TS-EXA 3,720 FH / 1,860 FC a year (310 FH a month); PRSV MR FLAT FH
120.00 on 900111 from 1 Jan 2026, Reimbursable Yes, Params `{"reimbursement": "lesser_of_cost"}`;
Events ENGINE CFM56-5B4 PRSV TAT 60, AIRFRAME A320X 12Y TAT 60, 6Y; Event_Costs ENGINE CFM56-5B4
PRSV 5,000,000 USD (2025, 4 %, from 2025); Unit_Status 900111 PRSV SLSV_FH 20,000, TSN 45,820,
CSN 22,915; entered PRSV balance 1,500,000.00 on 28 Feb 2027; projected PRSV visit 15 Mar 2027,
TAT 60, back 14 May 2027.

| Case | Result |
|---|---|
| T1 (`test_prsv_60_day_tat_from_15_march`) | PRSV · LH 900111 accruals (quantity, amount, balance, in-shop days): Mar 2027 140 FH, 16,800.00, 1,516,800.00, 17; Apr 0, 0.00, 1,516,800.00, 30; May 180 FH, 21,600.00, (1,538,400.00 before the claim), 13; Jun 310 FH, 37,200.00, 37,200.00, 0; source projected, flag `in_shop` when days > 0. RENT 300,000.00 each month. EVENT_COST Mar 2027 5,408,000.00 (5 M × 1.04²), in_shop_days 60, visit_id "900111\|2027-03-15", quantity null. MR_CLAIM May 2027 −1,538,400.00, balance 0.00. MR_BALANCE Jun 37,200.00; Feb 2027 1,500,000.00 with `balance_entered`. Month totals Mar 5,724,800.00 (rent 300,000, mr 16,800, event_costs 5,408,000, claims 0, own_share 5,408,000), Apr 300,000.00, May −1,216,800.00, Jun 337,200.00. Visit: start 2027-03-15, tat 60, return 2027-05-14, visit_month 2027-03-01, return / claim month 2027-05-01, cost 5,408,000.00, claim −1,538,400.00, contribution 0.00, own_share 3,869,600.00, USD, projected, no flags; `claim_date` 2027-05-14 (8480c71). status_month 2026-11-01. |
| T1-b lease cost (`…_lease_cost`) | Params + `event_cost` 5,200,000, `event_cost_date` 2026-07-01, 3 % → EVENT_COST 5,200,000.00 (no anniversary by March 2027), note contains "lease event cost"; claim −1,538,400.00; own share 3,661,600.00 |
| T1-c back after redelivery (`…_back_after_redelivery`) | Redelivery 30 Apr 2027 → Mar accrual 16,800.00; Apr accrual 0.00, rent 300,000.00; MR_CLAIM Apr 2027 −1,516,800.00, balance 0.00, flag `claimed_at_redelivery`; no lines from May 2027; visit claim month 2027-04-01, own share 3,891,200.00 |
| T1-d airframe visit (`test_airframe_visit_grounds_the_engines`) | + 6Y MONTH 10,000; a 12Y visit of TS-EXA (15 Mar 2027, TAT 60) instead of the PRSV visit → PRSV accruals 16,800.00 / 0.00 / 21,600.00 (Mar–May); no claim; 6Y 10,000.00 and rent 300,000.00 each month; 12Y skipped "no rate or cost"; no visits |
| G1 positive gap (`test_positive_gap_one_line_in_status_month`) | Historic_Utilization 900111: Sep 2026 310 FH / 155 FC with TSN 45,050 / CSN 22,530; Oct 310 / 155; Nov 300 / 150; + LLP MR FLAT FC 85.50; entered PRSV 800,000.00 and LLP 400,000.00 on 31 Oct 2026; no visits → Nov 2026 PRSV accrual 300 FH × 120 = 36,000.00 (balance 836,000.00, estimate), GAP 160 FH × 120 = 19,200.00 (855,200.00); LLP accrual 150 FC = 12,825.00 (412,825.00), GAP 80 FC × 85.50 = 6,840.00 (419,665.00); Dec PRSV balance 892,400.00; Dec LLP 13,252.50 → 432,917.50 (projected); Nov mr total 74,865.00. Performed: no GAP, Nov PRSV balance 836,000.00. Projection: no lines ≤ Nov; Dec PRSV balance 873,200.00 (836,000 + 37,200) |
| G2 negative gap (`test_negative_gap_flag_only`) | Status TSN 45,600, CSN 22,835 → no GAP line; PRSV Nov accrual flag `gap_negative`, note contains "status TSN 45,600.0 is 60.0 FH below 45,660.0 — not credited", balance 836,000.00; LLP (gap 0) balance 412,825.00, no flag |
| B1 (`test_entered_balance_resets_also_after_as_of`) | Historic_Utilization TS-EXA 310 FH Jan–Nov 2026; entered 1,000,000.00 on 31 Aug 2026 and 1,200,000.00 on 31 Jan 2027; no visits → Jul 2026 260,400.00 (7 × 37,200); Aug MR_BALANCE 1,000,000.00, `balance_entered`, note exactly "entered 1,000,000.00 on 31 Aug 2026; our figure 297,600.00; difference 702,400.00" (8480c71; before: "… computed 297,600.00 …"); Sep–Dec 1,037,200.00 / 1,074,400.00 / 1,111,600.00 / 1,148,800.00; Jan 2027 1,200,000.00 ("our figure 1,186,000.00", "difference 14,000.00"); Feb 1,237,200.00; Nov accrual flag `gap_unknown` (no TSN in the history rows) |
| B1-mid (`test_entered_balance_mid_month`) | Second row 1,250,000.00 on 15 Feb 2027 → Jan 2027 1,186,000.00; Feb accrual 37,200.00 (full cash), balance after 1,267,271.43 (= 1,250,000 + 37,200 × 13/28), `balance_entered`; Mar 1,304,471.43 |
| B2 (`test_approved_invoice_replaces_the_estimate`) | B1 rows + approved INV-0007: line 1 Rent Oct 2026 300,000.00; line 2 MR PRSV 900111 Oct 2026 quantity 315, rate 120, 37,800.00 → RENT 300,000.00 source invoiced, estimate_amount null; MR_ACCRUAL quantity 310, rate 120, 37,800.00, invoiced, estimate_amount 37,200.00, `invoice_difference`; balances Oct 2026 – Feb 2027 1,075,000.00 / 1,112,200.00 / 1,149,400.00 / 1,200,000.00 ("our figure 1,186,600.00") / 1,237,200.00; notes "Approved invoice INV-0007 line 2" (MR) and "Approved invoice INV-0007 line 1" (rent); Sep stays estimate. The same row already in MR_Ledger (Reference "INV-0007/2") → one accrual 37,800.00, Nov 1,112,200.00. Approved "No" → 37,200.00 estimate, rent estimate, Oct 1,074,400.00 |
| Filters (`test_window_and_hidden_rates_never_change_amounts`) | from 2027-04, to 2027-05, rates "PRSV · LH 900111" → only those months and that label, amounts and balances as unfiltered; May total (since 8480c71 equal to the unfiltered one) {rent 300,000.00, mr 21,600.00, eol 0.00, event_costs 0.00, claims −1,538,400.00, own_share −1,538,400.00, total −1,216,800.00} (before 8480c71: rent 0.00, total −1,516,800.00); `hidden_rates` ["Rent"] (unfiltered []); visits ["900111\|2027-03-15"] (claimed inside the window) |
| Engine selection (`test_engine_shows_its_own_rates_and_missing_status_is_named`) | + PRSV on 900222 (no status) → engine 900111: only "PRSV · LH 900111"; aircraft: Rent, PRSV · LH 900111, PRSV · RH 900222; missing_status [{unit_id 900222, serial 900222, unit_kind ENGINE, event_ids [PRSV], text "ESN 900222: no current status for PRSV — shop visits not projected.", details [{event_ids [PRSV], reason no_status, the same text}]}]; performed → []; 900222 Mar 2027 accrual 37,200.00; asset "NOPE" → no lines |
| Performed, recorded visit (`test_performed_mode_uses_recorded_visits_claimed_at_their_return`) | Historic_Utilization 310 FH Jan–Nov 2026, no entered balance, Event_History 900111 PRSV 20 Jun 2026 Cost 1,000,000.00 USD → EVENT_COST Jun 2026 1,000,000.00, actual_visit, in_shop_days 60; since 8480c71 the inherited flying is off in the shop (§B5.1): May 37,200.00; Jun 196.333 FH, 23,560.00, in_shop_days 11; Jul 0.0, 0.00, 31; Aug 130.0 FH, 15,600.00, 18; MR_CLAIM Aug 2026 −225,160.00 (5 × 37,200 + 23,560 + 15,600; before 8480c71 −297,600.00 = 8 × 37,200), actual_visit; no June claim; visit return 2026-08-19, own share 774,840.00; no line after Nov 2026 |
| Idle (`test_idle_without_finance_sheets`) | No Leases / Lease_Events / Event_Costs / MR_Opening_Balances → lines, visits, totals empty; assets [] |
| Owned asset (`test_owned_asset_with_event_costs_shows_cost_only`) | Event_Costs only → one line EVENT_COST 5,408,000.00, lease_id null, Mar 2027; own share 5,408,000.00 |
| Export (`test_export_xlsx_and_csv`) | from 2027-02 to 2027-06 → sheets ["Cash flow", "Visits", "End of lease", "Lines"] (8480c71; before ["Cash flow", "Lines"]); row 2 holds "PRSV · LH 900111" and "Rent"; "Lines" columns = `LINE_HEADERS` in LINE_KEYS order, one row per line; CSV header = LINE_KEYS joined by ",", one row per line |
| Export = screen (`test_p1_6_p1_7_excel_cash_flow_equals_the_screen`, 8480c71) | T1 combined: sheets as above; A1 "TS-EXA — Actual & projected"; PRSV group columns Quantity (FH), Rate, MR paid, Event cost, Claim, Balance, Source; Mar 2027 MR paid 16,800.00, Event cost 5,408,000.00, Source "Projected", format `#,##0.00`; May 2027 MR paid 21,600.00, Claim −1,538,400.00; "Month total USD" columns Rent, MR paid, End of lease, Event costs, Claims, Shop net (cost − claims), Total; Mar Total 5,724,800.00; Lines header starts Month, Asset, Lease, Period; Line words ("MR paid", never MR_ACCRUAL); sources ⊆ {Approved, Estimate, Projected, Recorded visit, Gap}; no cell of any sheet contains "computed", "performed" or "accrual"; Visits header starts Shop visit … Claim date, row 2 cost 5,408,000.00, claim −1,538,400.00; End of lease row 2 "PRSV · LH 900111", Retained by lessor 1,153,200.00. With rates "PRSV · LH 900111": D1 contains "Hidden rates: Rent", Mar Total still 5,724,800.00, no Rent group |
| P1-1 (`test_p1_1_units_inherit_the_aircraft_utilisation_and_visits_equal_the_projection`) | TS-CON fixture with no Utilization rows for E-R and A-1: the technical projection now has events for both; the §10 check (visits equal the projection) holds for TS-CON, E-L, E-R, A-1, LG-N; no missing status for E-R PRSV / A-1 APU_SV; E-R PRSV accruals after Nov 2026 in months without shop days = 300.0 FH; an E-R visit with a claim |
| E1 (`test_event_cost_row_active_in_visit_year`, test_event_costs.py) | Rows 4.2 M (2020, 3 %, from 2020), 5 M (2025, 4 %, from 2025) → 2024 4,727,137.00; 2027 5,408,000.00; 2031 6,326,595.09; 2019 none; + 5.8 M (2029, 4 %, from 2028): 2028 5,576,923.08 (× 1.04⁻¹). Owned spare 900333 visits 30 Jun 2024 / 15 Mar 2027 / 31 May 2031 → those EVENT_COST amounts; visit 31 Oct 2019 cost null, own share null, flag `no_event_cost`; the 2031 note starts "Event Costs 2025" |
| E2 (`test_lease_event_cost_wins`) | PRSV MONTH 10,000 on 900111 with `event_cost` 5,200,000 from 1 Jul 2026, 3 % → 900111 visit 15 Mar 2027 5,200,000.00; 31 Aug 2027 5,356,000.00 (one anniversary); 900222 (no lease cost) 5,408,000.00; owned spare 900333 5,408,000.00 |
| §10 (`test_visit_dates_equal_the_technical_projection`, `…_on_the_sample_workbook`) | Projection and Combined visits (unit, event, start) equal the technical projection's events of the asset's units inside the lease (less missing-status / skipped events); `tat_days` = the max TAT of the date's events; EVENT_COST month = visit month; MR_CLAIM month = start + TAT, or the redelivery month when back after it; `in_shop_days` = `off_union` of the projection's intervals (own + tail airframe); HARD pair C4 + CORR → one visit, TAT 90; a visit back after redelivery 30 Jun 2031 → claim month 2031-06-01; the API's projection visits ⊆ `/forecast/events`. Same check on `assets/SAMPLE_fleet_database.xlsx` (DEMO-02, lease TL2) |
| API (`test_api_asset_routes`) | Response keys = asset, kind, mode, status_month, last_utilisation_month, lease_ids, rates, hidden_rates, lines, visits, totals, utilisation, end_of_lease, missing_status, skipped, issues; the xlsx export has the four sheets. Empty session → assets [], lines []. Fixture TS-CON → assets include (AIRCRAFT TS-CON), (ENGINE E-L), (ENGINE E-R), (APU A-1); TS-CON label "TS-CON (A320X)", lease_ids ["L-CON"], has_status true, first_month 2026-01-01, last_month ≥ 2031-06-01; E-L "ESN E-L (CFMX)". 400 for mode=bad, kind=SHIP, from=bad, format=pdf; csv header starts "month,asset,lease_id"; `/finance/cashflows` unchanged |
| Database mode (`test_cashflow_by_asset_in_database_mode`, test_db_routes.py) | Opened database (lease TLDB DEMO-02, 50,000 rent, 6Y FLAT MONTH 1,000) → asset DEMO-02 with lease_ids ["TLDB"]; Jan–Mar 2027 RENT 50,000.00 ×3; labels ⊇ {Rent, 6Y}; user B sees [] |

### B5.16 Invoice Controlling (`financial/invoice_control.py`, store additions; backend 8480c71)
Plan `docs/finance/CASHFLOW_INVOICE_PLAN.md` §3, §5, §8 and spec `cashflow_by_asset.md` §9. A
lessor invoice is read by Claude, matched line by line to the lease's rates and checked against our
estimate; the user approves or rejects per line or per invoice. It reuses the documents pipeline
(store the file → `extract.extract_invoice_lines` → `_process_invoice` → Invoice_Lines →
`approval_ledger_rows` → MR_Ledger); there is no second pipeline. Database mode only for writing
(routes §B6.3). Utilisation is never changed by an approval. Pure functions; never raises on
absent finance data (`Control.ok` False → an idle grid). The screens are built in frontend
30c95bc (§B7.8).

**Estimates of one lease** (`Control(ds, proj, lease_id)`):
- The per-asset cash flow (§B5.15), mode **combined**, on a copy of the dataset **without
  Invoice_Lines and MR_Ledger** — so an invoiced or approved amount never becomes its own estimate
  (past months = utilisation × the rate in force; the status month includes the Gap). Only the
  lines of this lease are used; the asset is the lease's Asset_ID with its Asset_Kind.
- **Columns** = one per `rate_label` of the lease's MR_ACCRUAL / GAP lines: `{key = rate_label,
  rate_label, label (the rate_label itself when it is the event alone or its rest starts with "·" —
  since e87ecfa always, e.g. "PRSV · LH 900111"; else "<Event_ID> · <rest>"), event_id, event_name (Events `Event_Name`, else Event, else Description,
  else the id), unit_id, serial, unit_kind (AIRFRAME / ENGINE / APU / …, null when unknown),
  position (LH / RH / APU from the Fleet record), basis (the lines' quantity unit FH / FC / APUH /
  MONTH), currency, covers (the combined rate's covered events, else [])}`. Order: the airframe /
  the asset itself, engine LH, engine RH, other engines, APU, other units, combined rates; then
  unit id, then label (I1: 6Y, LLP · LH 900111, PRSV · LH 900111, PRSV · RH 900222, APU · APU 7001).
- **Rent column** (when the lease has RENT / RENT_REDUCTION lines): `{key "Rent", label "Rent",
  basis MONTH, unit_id = Asset_ID, serial = the MSN / serial, currency = the RENT lines'}`.
- **Estimate per (month, column)**: `estimate` = Σ amounts (rent: RENT + RENT_REDUCTION, i.e.
  net of rent reductions; a rate: MR_ACCRUAL + GAP), `quantity` = Σ quantities (6 dp),
  `quantity_unit`, `rate` = the MR_ACCRUAL / RENT line's, `source` (estimate / projected /
  invoiced), `reduction` = Σ RENT_REDUCTION.
- **Claim estimate per (claim month, column)** = Σ |MR_CLAIM| of the visits claimed that month
  from that reserve, with the visit ids.
- `months(last_invoiced)`: the delivery month → min(status month, redelivery month), extended to
  the last invoiced month when later (rent invoiced in advance). `closed(month)`: the month's end ≤
  As_Of_Date. `position(unit, month)`: the Unit_Movements row on wing in that month (LH / RH /
  APU; the latest Installed_Date), else the Fleet position. `prev_rate(month, column)`: the rate
  before the latest escalation step ≤ the month (rent: the latest earlier month with another
  rate; a rate: rate × factor(earlier month) ÷ factor(month), looking back up to 600 months).

**Candidates for the model** (`Control.candidates(month)`, default the status month): Rent (when
any) then the columns, each `{candidate_id = rate_label, rate_label, event_id, event_name,
unit_id, serial, unit_kind, position (in that month; engines / APU only), basis, covers, currency,
rate_in_force, estimate_quantity, estimate_amount}`. I1 test (Oct 2026): PRSV · RH 900222 →
position RH, basis FH, rate_in_force 104.0, estimate_quantity 290.0, estimate_amount 30,160.00;
APU · APU 7001 basis APUH; a combined LG rate lists covers ["NOSE_LG", "MLG_LH", "MLG_RH"].
Without a known lease the upload sends `global_candidates(ds, month)`: every leased (not owned)
lease in force that month, `{lease_id, asset_id, lessor, rate_label, event_id, unit_id, serial,
position, basis}` with the same label rules (Rent when the lease or a period has rent; a blank
Unit_ID rate on an aircraft lease → its installed engines (ENGINE event) or APU (APU event) that
have no rate row of their own for the event, else the aircraft; label (since e87ecfa, §B5.18)
"<event>" on the airframe, `rate_label(event, u)` = "<event> · <position> <u>" for a row with a
Unit_ID or a non-aircraft lease, else (one unit of an all-units row) "<event> · <position> <u>" +
" (other units)" when the lease has a row of that event with a Unit_ID; before e87ecfa "<event>
ESN <u>" for an engine, else "<event> S/N <u>"). No engine run.
**Stored labels in the earlier wording** (e87ecfa): `Control.column(label)`, `match_line` and
`_rate_label_of` resolve a Rate_Label not found as such through `labels.legacy_key` (event +
serial; "PRSV ESN 900111", "APU_SV S/N 7001", "PRSV · LH 900111", "LLP · RH V1005 (other units)")
to the one column with that event and unit id / serial (none or several → not resolved);
`invoice_list` takes the serial of a Rate_Label from `legacy_key` too. The candidates JSON in the
reading prompt is written with `ensure_ascii=False` (the "·" stays as it is).

**Extraction additions** (`store/extract.py`, model `claude-sonnet-5-5`, structured output):
- Header keys now required: invoice_no, invoice_date, issuer, currency, **asset_ref** (tail / MSN
  / ESN / APU S/N the invoice is for), **lease_id** (a candidate's, else null), **category** (rent
  | maintenance | claims, else null), **doc_type** (invoice | credit_note | debit_note; anything
  else → invoice; spaces → "_"), **refers_to_invoice_no** (the earlier invoice it refers to or
  replaces), lines, warnings. Line keys add **Description** (the wording exactly as printed) and
  **Rate_Label** (the ONE candidate's rate_label the line charges, "Rent" for rent, null when
  unsure, when several fit, or for interest, fees and other charges). Credit notes: amounts
  negative. With `candidates` the prompt appends "Candidate rates of this lease (set Rate_Label to
  one rate_label, or 'Rent', or null):" and the JSON (first 20,000 characters).
- Errors as before (503 without `ANTHROPIC_API_KEY`, rate limit, refusal, too long, unreadable
  answer); the shared call is `_ask(client, key, system, content, schema, max_tokens, too_long)`.
- **Plain-string text fields** (backend 092c3ba). The API allows at most 16 union-typed
  (nullable) parameters per structured-output schema, so only number fields stay
  `{"type": ["number", "null"]}`; every text field is `{"type": "string"}` and the prompt says
  "use null when a number is not printed and an empty string when a text is not printed".
  `_ask` passes the parsed answer through `_blank_to_none` (recursively over dicts and lists): a
  string that is empty or only spaces becomes None, so the rest of the code still sees None for
  "not stated". The search schema (`SEARCH_SCHEMA`) uses the same `_STR`. Before 092c3ba an upload
  failed with API 400 "too many union-type parameters" (alignment round item 1, §B12).

**Matching post-check** (`match_line`, `match_lines`; deterministic, after the model's pick):
- Month of a line: its own Year / Month, else the upload month, else the invoice date's month.
- Line_Type Other → not matched ("other charge (no rate)"). Rent → "Rent", confidence 1.0, note
  "rent" (no rent on the lease → not matched, "the lease has no rent").
- Other types: the model's Rate_Label (compared ignoring case, spaces and "·"), else a unique
  column with the line's Event_ID (and Unit_ID / serial when given); none → not matched, "not
  recognised — assign it".
- Checks on the text (Description, else Notes, plus Quantity_Unit):
  1. **serial**: serials of the database's engines / APU / Components / columns found in the text
     (optionally after ESN / SN / S/N) must all be the candidate's unit id or serial; any serial on
     an airframe / unknown-kind candidate fails;
  2. **position**: "#1", "No. 1", "Nr 1", "Pos 1", "Eng 1", "Engine #1" → LH; … 2 → RH; 3 / 4 →
     "#3" / "#4"; "LH" / "Left" → LH; "RH" / "Right" → RH — the found set must equal the
     candidate's position;
  3. **quantity unit**: "APU HRS / APU H / APUH / APU_HR" → APUH; "EFH / FH / FHS / flight hours /
     FLT HRS" → FH; plain "HRS / hours" → FH or APUH (lenient on purpose); "CYC / cycles / FC / EFC"
     → FC; "month / monthly / months / MTH" → MONTH — the candidate's basis must be in the found set.
  A failed check → not matched with the reason (e.g. "position RH in the text is not PRSV · LH
  900111's (LH)", "quantity unit (FC) is not APU · APU 7001's basis (APUH)").
- Confidence: a serial found 1.0 ("serial <s>"); a position found 0.95 ("position <p>");
  otherwise, when more than one column of the event fits the found units → not matched
  ("ambiguous: <labels>"); else 0.9 ("the lease's only <event> rate").
- The line gets Lease_ID = the lease, Event_ID / Unit_ID of the column (Rent: none), Rate_Label,
  Allocation "allocated" when (matched or Other) and a month is known, else "unallocated",
  Allocation_Confidence, and `match` {rate_label, confidence, note} (not stored).
- Tests: the six wordings "Eng #2 Perf. Restoration" → PRSV · RH 900222; "No. 1 Engine Restoration
  Reserve – 300.0 EFH" → PRSV · LH 900111; "ENGINE LLP RESERVE – ESN 900111 (158 CYC)" → LLP · LH
  900111; "APU Hourly Reserve 250.0 APU HRS" → APU · APU 7001; "Airframe 6 Year Check Reserve" → 6Y;
  "Landing Gear Overhaul Reserve (NLG/MLG)" → LG (all ≥ 0.9). Not assigned: "Engine Reserves – Oct
  2026" (two engine candidates), "Eng #2 Perf. Restoration" proposed as 900111, "… ESN 900222 (158
  CYC)" proposed as LLP · LH 900111, "APU reserve 250 CYC", "Engine reserve ESN 900111 / ESN 900222",
  "Something unclear" (no proposal), "Late payment interest" (Other).

**Other names for a rate** (backend 16f440f; `match_lines`). Lessors word the same reserve
differently ("Engine Refurbishment" = PRSV). For a line of a type other than Rent / Other with no
Rate_Label and an Event_ID that is not one of the lease's rate events, `alias_event` picks the
event from the wording, in this order (the first that gives exactly one event of the lease's
candidates):
1. **taught names** (`learned_aliases(ds)`: Config rows whose Setting starts with
   "Invoice_Alias:" → {alias_key(rest): Value}) — note "'<text>' = <EVENT> (taught)";
2. **industry wording** (`_industry_events`) — note "'<text>' = <EVENT>": "llp" / "life limited" →
   events starting LLP or named "LIFE LIMITED"; "apu" / "auxiliary power" → APU*; "landing gear" /
   "ldg" / "lg" / "undercarriage" → LANDING* / LG / LDG; "<n> year" → events "<n>Y", "C<n>Y",
   "<n>YR", "<n> YEAR(S)" or a name with "<n> Y / YR / YEAR"; "engine" / "eng" or an engine
   shop-visit word (refurb…, overhaul…, restoration, performance, perf, shop visit, sv, prsv, epr,
   esv) with such a word or "reserve" → PRSV / EPR / ESV / ENG_SV / ENGINE_SV or a name with
   RESTORATION / PERFORMANCE / ENGINE + SHOP; "airframe" / "heavy check / maintenance" → AF /
   AIRFRAME or a name with AIRFRAME; else a word of the wording that is an event id.
The line's Event_ID becomes that event and the usual `match_line` runs; the how-note is put before
its note ("<how>; <note>"). `alias_key(text)` = the wording in lower case without serials,
numbers, dates, positions (esn, sn, s/n, msn, serial, no., nr., pos, position, lh, rh, left,
right), month names and punctuation, keeping "<n> year" ("12Y" → "12 year"): "Engine
Refurbishment #2 ESN V13105 Nov-26" → "engine refurbishment", "12 Year Structural" → "12 year
structural", "12Y check" → "12 year check".
**Line order** (`_by_order`, after all lines): lines left unmatched with a note containing "pick
one", no Rate_Label and the same Event_ID and month, whose count (≥ 2) equals the number of the
lease's candidates of that event, are given those rates in line order — LH first, then RH, then
the rest by serial — with Allocation_Confidence **0.6** and note "by line order (<position, else
serial>) — check". Tests (`tests/finance/test_invoice_aliases.py`, I1, Oct 2026): "Engine
Refurbishment" twice → PRSV · LH then PRSV · RH ("line order", 0.6); "APU Refurbishment" → APU;
"6 Year Structural" → 6Y; Config "Invoice_Alias: special engine fund" = PRSV → "Special Engine Fund
ESN 900111" → PRSV · LH … with "taught" in the note.

**Line category** (`line_category`): Rent → rent; MR → its `Category` (maintenance / claims) when
set at upload, else claims when Amount < 0, else maintenance; Adjustment / EOL → maintenance; Other
→ none. **Grid cell of a line** (`cell_key`): only lines on this lease, assigned, with a month;
rent → (rent, month, "Rent") when the lease has rent; MR lines only: the column by Rate_Label, else
by Event_ID + Unit_ID (or the event's only column); maintenance → (maintenance, month, column);
claims → (claims, the claim month of the latest visit of that reserve started on or before the
line month, column) — none before any visit. Other lines are listed under the grid as
`other_lines` (the line view + `reason`: other, not_assigned, no_visit (a claim with no visit),
eol, adjustment).

**Several documents in one cell** (`roles`, plan §8), lines in arrival order (the documents'
`uploaded_at`, then list order):
- a rejected line → `rejected`; a credit / debit note line → `credit_note` / `debit_note`
  (counted: nets against the original);
- the first invoice → `original`; a later invoice whose Refers_To is an earlier counted invoice's
  number → `replacement` ("replaces <no.>") and the earlier one → `replaced` ("replaced by
  <no.>", not counted); a later invoice approved as Additional, or of the opposite sign to the
  counted ones → `additional`; any other later invoice → `possible_duplicate`, why = "same
  invoice number as <first no.>", else "same amount as …" (within 0.005), else "same period and
  lessor as …" (not counted until decided). An earlier invoice that was rejected lets the next
  one be the `original`.
- Counted roles: original, replacement, additional, credit_note, debit_note.

**Cell** (`_cell`): `{estimate, estimate_source, quantity, quantity_unit, rate, invoiced,
difference, difference_pct, flagged, status, explanation, doc_ids, lines, possible_duplicate}` +
`parts` when it has lines + `visit` on the claims tab (`{visit_id, unit_id, serial, event_ids,
start, return, claim_month, cost, claim, own_share, source}` of the first visit, else null).
- No lines: status `awaiting_invoice` when |estimate| ≥ 0.005, the month is closed and (since
  backend fd2fa77) the month is on or after the control start (`control_from`, §B5.16 "Review
  fixes"), else `none` (future month, before the control start, or nothing due).
- With lines: used = the counted lines, else the rejected ones, else all; `invoiced` = Σ their
  Amount (claims: |Σ|); `difference = invoiced − estimate` (no estimate = 0);
  `difference_pct = difference ÷ |estimate| × 100` (2 dp; null when |estimate| < 0.005);
  `flagged = flag_difference(invoiced, estimate)` (§B5.10); status `to_review` when a used line is
  pending or a possible duplicate exists, else `rejected` when nothing is counted, else
  `approved_with_difference` when flagged, else `approved`.
- `lines` = `[{doc_id, invoice_no, line_no, status (pending / approved / rejected), amount,
  doc_type, role, counted, why}]`; `parts` = `{invoices (original + replacement + additional),
  debit_notes, credit_notes, not_counted (possible duplicates)}`, signed as the cell shows them
  (claims: money back positive).
- **Explanation** (only when flagged; claims and rent fall back to `{category "unknown", text
  "Unknown", utilisation_part null, rate_part null, residual = difference}`). `Q_i` = Σ invoiced
  quantities (all given), `R_i` = the invoiced rate when all lines agree, `Q_c` / `R_c` = our
  quantity / rate:
  - a rate: `utilisation_part = (Q_i − Q_c) × R_c`; `rate_part = (R_i − R_c) × (Q_i, else Q_c)`;
    `residual = difference − utilisation_part − rate_part`. Utilisation differs when |Q_i − Q_c| >
    max(1.0, 0.5 % × |Q_c|). Rate category: `escalation_not_applied` when R_i equals the
    previous rate (±0.005) and differs from R_c; else `wrong_rate` when |R_i − R_c| > 0.005. Texts:
    "Escalation not applied (rate <rate_part>)", "Wrong rate (<rate_part>)", "Utilisation differs
    (<utilisation_part>)"; both → the larger part first: "Escalation not applied (rate −1,200.00);
    utilisation differs (+1,040.00); residual 0.00" or "Utilisation differs (+x); wrong rate (y);
    residual z"; neither → "Unknown". Numbers: 2 dp with thousands separators, "+" for positive,
    "−" (U+2212) for negative; the residual without "+".
  - rent: escalation not applied when the invoice equals (within the flag) the previous rate ×
    the month fraction + the reduction → rate_part = that − estimate; else `wrong_rate` when the
    invoiced rate differs by > 0.005 (rate_part = (R_i − R_c) × fraction); else Unknown.
  - **Rate in force beside the difference** (backend 16f440f; `explain` wraps `_explain`): the
    answer also carries `rate_invoiced` (R_i, the lines' common Rate, else null) and
    `rate_in_force` (the estimate's rate, else null); when both are set, differ by > 0.005 and the
    text names a rate or escalation, the text ends with " · invoiced <R_i>, rate in force <R_c>"
    (2 dp, thousands separators). Tests (I1): "Escalation not applied (rate −1,200.00) · invoiced
    100.00, rate in force 104.00"; "… residual 0.00 · invoiced 100.00, rate in force 104.00"; "Wrong
    rate (+625.00) · invoiced 32.50, rate in force 30.00"; a claim → `rate_invoiced` null,
    `rate_in_force` 309,000.0.
- Row totals (maintenance and claims): per currency `{currency, estimate (all cells), invoiced
  (cells with an invoice; null when none), difference (invoiced − the estimate of those cells)}`.

**Grid** (`grid(control, category, lines, docs, from, to)`, category rent / maintenance / claims):
`{lease_id, category, idle, asset_id, currency, status_month, control_from (YYYY-MM-DD, since
fd2fa77), threshold "max(0.5 %, 1.00)", columns, rows: [{month, cells: {rate_label: cell},
totals, before_control (true for months before control_from)}], other_lines, documents, issues}`
(rent rows have no `totals`). Rows: rent and maintenance = `months(last invoiced month)`; claims =
the claim months up to the status month (or the last invoiced one) ∪ the invoiced claim months,
columns = the reserves with a computed claim or an invoice. `from` / `to` (YYYY-MM) cut the rows.
`documents` = the documents of the lease's lines `{doc_id, invoice_no, status, board_status,
file_name, month}`. A line counts for the lease when its Lease_ID is the lease, or it has none and
its document's lease_id is the lease.

**Statuses.** Cell board statuses: none, awaiting_invoice, to_review, approved,
approved_with_difference, rejected. Invoice status (`store/invoices.doc_status`): pending_approval
while an assigned line needing a decision is pending (or nothing is decided yet); rejected when
every decided line is rejected; approved_with_difference when a line is rejected or an approved
line's cell is flagged; else approved. Test: (pending, approved) → pending_approval; (approved,
approved, pending Other) → approved; flagged line 2 → approved_with_difference; (approved, rejected
Rent) → approved_with_difference; (rejected, rejected) → rejected; (approved, pending unassigned)
→ approved; (pending unassigned) → pending_approval.

**Lease found from the invoice** (`resolve_lease(ds, detected, lines, month)`; deterministic):
assets from `asset_ref`, each line's Asset_Ref / Unit_ID (tail, MSN, ESN, APU S/N via Leases, Fleet,
Components) and a named lease id; none → tokens of ≥ 4 characters in the line wording ("asset in
the wording"). Leases in force in the invoice's months (any line month, or the upload month);
narrowed by the lessor (a distinctive word in common, generic company words such as lessor,
leasing, aviation, capital, holdings, ltd, dac, gmbh ignored, or one name inside the other; leases
without a lessor stay). A lease on the asset itself wins over one on the aircraft the unit is
installed on ("<how> (installed on the aircraft)"). One left → `{lease_id, candidates, reason}`;
several → lease_id null, reason "several leases fit"; none → "asset not identified" with up to 20
candidates in force (lessor-narrowed when a lessor is read); no leases → "no leases". Candidate
`{lease_id, asset, label "<lease> · <asset> (<lessor>, YYYY-MM–YYYY-MM)"}`. Owned leases never
count. Tests (`_two_leases`: L-INV TS-INV 2026–2030, L-ENG engine 900333, L-OLD TS-INV 2020–2025):
TS-INV + "Fictional Lessor One Ltd" in Oct 2026 → L-INV ("asset"); MSN 9301 in 2024 → L-OLD; "Eng
#2 Perf. Restoration ESN 900222" → L-INV ("… installed …"); 900333 → L-ENG; lessor "Engine Lessor
Two" only → none, candidates [L-ENG]; nothing → candidates [L-ENG, L-INV]; L-OLD running to 31 Dec
2026 → "several leases fit", [L-INV, L-OLD].

**Upload** (`_ic_ingest`, routes §B6.3): checks (empty file 400; > 25 MB 413; no database 409;
given lease without rates or rent 409 "Lease <id>: no rates or rent to check an invoice
against."), stores the document (Kind Invoice, Notes "Invoice Controlling[ (<category>)]", lease /
asset / year / month when given; not PDF / PNG / JPEG → deleted, 415), reads it with the
candidates, tags the lines (`tag_lines`: Doc_Type, Refers_To, Category on MR lines, the sign of
§B3.5), finds the lease when not given, matches the lines (or leaves them unassigned with note
"lease not identified[; no month]"), saves them pending (Approved FALSE; the document →
pending_approval), and writes lease / asset / Notes (`doc_notes`) on the document. Reading fails →
the document is deleted and the route answers the extraction error (503 / 502). The category =
the one given, else the model's.

**Decisions** (`store.decide_invoice_lines`; route `…/decide`): `decision` approve | reject |
approve_additional | reject_duplicate (since backend fd2fa77 also approve_over_limit and reopen,
plus `confirm`; see "Review fixes" below); `line_nos` a list or "all".
- "all": approve → every pending, assigned line needing a decision that is not a possible
  duplicate; approve_additional / reject_duplicate → the pending assigned possible duplicates;
  reject → every pending line needing a decision.
- Refusals: unknown decision 400; reject without a reason 400 "A reason is required to reject."
  (reject_duplicate defaults to "duplicate"); no lines 422 "The invoice has no lines: read it or
  enter its lines first."; unknown line 404; an approved line 409 "Line <n> is already
  approved."; approve of an unassigned line 422 "Line <n> is not assigned to a rate: assign it
  first."; plain approve of a possible duplicate 409 "Line <n> is a possible duplicate (<why>):
  approve it as additional or reject it as a duplicate."; duplicate decision on a line that is
  not one 422 "Line <n> is not flagged as a possible duplicate."; nothing selected 422 "No pending
  lines to decide.".
- Approve: Approved TRUE (+ Additional TRUE for approve_additional; a previously rejected line's
  Notes cleared) and the MR_Ledger rows of `approval_ledger_rows` (Accrual for MR > 0, Claim for MR
  < 0). A replacement line also rejects the earlier invoice line(s) it replaces (Notes "Rejected:
  replaced by <this invoice no. or doc id>") and, when they were approved, posts `reversal_rows`
  of their ledger rows: Accrual / Adjustment → the same type with the opposite amount; Claim → an
  Adjustment of +|amount|; Reference "<ref> replaced", Notes "replaced by <no.>". The earlier
  document's status is re-derived.
- Reject: Approved FALSE, Notes "Rejected: <reason>" (reject_duplicate: "Rejected: duplicate
  (<why>)"), nothing posted.
- The invoice status is re-derived (`doc_status`, flagged = lines whose cell is flagged); approved
  statuses set approved_by / approved_at; a reject reason is stored; leaving pending_approval
  resolves the pending notice. When an approve leaves flagged approved lines, a stored notification
  `invoice_difference` ("Invoice <no. or file> approved with <n> difference(s)", message "Flagged
  line(s): <line nos>") stays permanently.
- **Ledger postings of notes** (`approval_ledger_rows`): a maintenance credit note (MR < 0, not
  claims, Doc_Type credit_note or Category maintenance) → a negative **Accrual** (the engine nets it
  in its month), never a Claim; a credit note against a claim (Category claims, MR > 0) → an
  **Adjustment** of +amount (a Claim row always reduces the reserve). Test: CN-1 −1,200.00
  maintenance → (Accrual, −1,200.00, "CN-1/1"); CL-1 −5,000.00 claims → (Claim, 5,000.00, "CL-1/1");
  CN-2 +500.00 claims credit note → (Adjustment, 500.00, "CN-2/1"); their reversals by INV-9 →
  (Accrual, 1,200.00), (Adjustment, −500.00), (Adjustment, 5,000.00), each "<ref> replaced",
  "replaced by INV-9".
- **Assign** (`store.update_invoice_lines`; route `…/assign`): sets Lease_ID, Line_Type (Rent for
  the Rent column; Other / Rent → MR for a rate; others kept), Event_ID / Unit_ID of the column,
  Rate_Label, Year / Month, Allocation "allocated", confidence 1.0; a rejected line becomes pending
  again (Notes cleared). Since backend 16f440f assigning a line to a rate (not Rent) also teaches
  its wording (`_learn_alias`, §B5.16 "Other names"): when `alias_key(Description)` is not empty
  and not already taught as that Event_ID, a Config row `Invoice_Alias: <key>` = Event_ID (Notes
  "Invoice wording '<Description>' taught as <Event_ID>") is upserted and the open session's
  Config sees it at once; the answer's `learned` = `{wording, event_id}` (else null). A failure
  never fails the assign. Approved lines cannot change (409). `save_invoice_lines` also refuses (409
  "Lines of this invoice are already approved.") once any line is approved.

**Invoice list** (`invoice_list(docs, lines, ds, filters)`, newest first by invoice date, else
upload time): only Kind Invoice documents; per document `{doc_id, invoice_no, invoice_date, lessor
(the document's, else the lease's), lease_ids, assets, categories (the lines' + the Notes
category), month_from, month_to (the lines' months, else the document month), status,
board_status, total_amount (the document's, else Σ lines), currency, lines (count), file_name,
uploaded_at, stored, doc_type, doc_type_label (Invoice / Credit note / Debit note), refers_to}`.
Filters (`extract.SEARCH_KEYS` + doc_type): category; doc_type; lease_id (exact, any case); asset
(normalised; the assets, the lines' Unit_ID / Asset_Ref and the serial at the end of an "ESN" /
"S/N" rate label); lessor (contains, or the lessor match above); from / to (YYYY-MM; the covered
months overlap); status (board or stored status); min / max_amount (|total|); invoice_no
(contains, any case); text (every word in invoice no., lessor, file name, leases, assets, units
and the lines' Description / Event_ID / Rate_Label / Notes). Tests (`test_invoice_list_filters`:
D1 INV-0001 maintenance pending, 2026-11-05, 102,105.00; D2 CL-0002 claims approved, 2026-09-20,
−250,000.00; D3 a Contract): no filter → [D1, D2]; category claims → [D2]; asset TS-INV or 900111 →
both; text "PRSV reimbursement" → [D2], "llp" → [D1]; from 2026-01 to 2026-09 → [D2]; status
to_review → [D1], approved → [D2]; min_amount 200,000 → [D2], max_amount 200,000 → [D1];
invoice_no "cl-" → [D2]; lessor "lessor one" → both; lease_id L-OTHER → [].

**Search description → filters** (`extract.parse_invoice_search`, route `…/search/parse`): Claude
(structured output with exactly the keys category, lease_id, asset, lessor, from, to, status,
min_amount, max_amount, invoice_no, text; max 1,000 tokens) gets "Today is <date>.", the
description (first 1,000 characters) and the known leases (Lease_ID, Asset_ID, Lessor; first 300
rows, 8,000 characters); the answer passes `validate_search` — never a query. `validate_search`
keeps only known keys with valid values: category lower case with aliases "maintenance reserves" /
"mr" → maintenance, "claim" → claims; status lower case, spaces → "_", one of to_review, approved,
approved_with_difference, rejected (`SEARCH_STATUSES`; `awaiting_invoice` dropped in backend
fd2fa77: it is a board cell status, never an invoice filter); from / to `YYYY-M[M][-DD]` → "YYYY-MM"
(month 1–12); amounts as numbers; other text trimmed to 120 characters. No key → 503 "AI search is
not configured on the server (no ANTHROPIC_API_KEY). Use the filters instead." Test: "PRSV claims
for TS-INV first half of 2026", the stubbed model answering to "2026-6" and status "bogus" →
category claims, asset TS-INV, from 2026-01, to 2026-06, status null, text PRSV, the rest null; `validate_search({"category": "Maintenance
reserves", "drop": "x", "min_amount": "12.5"})` → category maintenance, min_amount 12.5.

**Worked example I1** (`tests/finance/test_invoice_control.py`, all fictional). Lease L-INV on
TS-INV (MSN 9301, LH 900111, RH 900222, APU 7001), lessor "Fictional Lessor One", 1 Jan 2026 – 31
Dec 2030, USD, rent 300,000; As_Of 30 Nov 2026; Utilization TS-INV 3,600 FH / 1,800 FC; history
TS-INV 300 FH / 150 FC Jan–Nov 2026 and Oct 2026 own rows 900111 300 / 150, 900222 290 / 145, 7001
250 / 0; rates PRSV FLAT FH 100.00 all engines from 1 Jan 2025, 4 % annual from 1 Jan 2026 (so
104.00 in 2026); LLP FLAT FC 60.00 on 900111; APU FLAT APU_HR 30.00 on 7001; 6Y FLAT MONTH
12,480.00. INV-0001 for Oct 2026 (the model's picks): 1 "Eng #1 Perf. Restoration 300.0 EFH @
100.00" 30,000.00; 2 "Eng #2 …" 30,000.00; 3 "ENGINE LLP RESERVE – ESN 900111 158 CYC @ 60.00"
9,480.00; 4 "APU MR 250.0 APU HRS @ 32.50" 8,125.00; 5 "Airframe 6 Year Check Reserve" 12,500.00;
6 "Basic Rent October 2026" 302,000.00 (Rent); 7 "Late payment interest" 412.50 (Other).

| Column | Estimate | Invoiced | Difference | Flag | Explanation |
|---|---|---|---|---|---|
| PRSV · LH 900111 | 31,200.00 | 30,000.00 | −1,200.00 | yes | escalation_not_applied, "Escalation not applied (rate −1,200.00)", utilisation 0.00, rate −1,200.00, residual 0.00 |
| PRSV · RH 900222 | 30,160.00 | 30,000.00 | −160.00 (−0.53 %) | yes | escalation_not_applied, "Escalation not applied (rate −1,200.00); utilisation differs (+1,040.00); residual 0.00" |
| LLP · LH 900111 | 9,000.00 | 9,480.00 | 480.00 | yes | utilisation_differs, "Utilisation differs (+480.00)" |
| APU · APU 7001 | 7,500.00 | 8,125.00 | 625.00 | yes | wrong_rate, "Wrong rate (+625.00)" |
| 6Y | 12,480.00 | 12,500.00 | 20.00 | no (0.5 % = 62.40) | — |
| Rent (rent tab) | 300,000.00 | 302,000.00 | 2,000.00 | yes | unknown, "Unknown" |

Every cell `to_review`, doc_ids ["D-I1"], estimate_source estimate; row total {USD, estimate
90,340.00, invoiced 90,105.00, difference −235.00}; line 7 in other_lines (reason other). Further
tests: rent rows run 2026-01-01 … 2026-11-01, the first cell `{estimate 300,000.00, estimate_source
estimate, quantity 1.0, quantity_unit MONTH, rate 300,000.0, invoiced null, …, status
awaiting_invoice}`; rent invoiced for Feb 2027 extends the rows to 2027-02-01 (estimate_source
projected, 300,000.00, not flagged); 6Y at 12,542.40 not flagged, 12,542.41 flagged (unknown);
rent escalated 3 % from 1 Jul 2026 → estimate 309,000.00 and an invoice of 300,000.00 →
escalation_not_applied "Escalation not applied (rate −9,000.00)", rate_part −9,000.00, residual
0.00; an approved line and its MR_Ledger row leave the PRSV estimate at 31,200.00; position of
900222 from Unit_Movements: LH in Oct 2026, RH in Jun 2026. Claims (`claims_sheets`: PRSV
Reimbursable, TAT 60, recorded visit 10 Jun 2026 cost 2,000,000): the claims grid has one row Aug
2026 (estimate = |the visit's claim|, awaiting_invoice, visit 900111|2026-06-10); a September
invoice of claim + 400.00 → stored −(claim + 400.00), cell Aug 2026, invoiced claim + 400.00,
difference 400.00, to_review; not in the maintenance tab; a March claim line → other_lines
no_visit. Credit / debit notes: INV-0001 30,000.00 + CN-0001 (refers INV-0001, printed 1,200.00 →
stored −1,200.00) → invoiced 28,800.00, difference −2,400.00, flagged, parts {30,000.00, 0.0,
−1,200.00, 0.0}, roles original / credit_note; + DN-0001 1,200.00 → 30,000.00, debit_notes 1,200.00.
Duplicates: a second invoice INV-0001 29,000.00 / INV-0009 30,000.00 / INV-0009 500.00 → invoiced
stays 30,000.00, to_review, why "same invoice number as INV-0001" / "same amount as INV-0001" /
"same period and lessor as INV-0001"; approved as Additional 500.00 → 30,500.00; rejected as
duplicate → 30,000.00, approved_with_difference. Replacement: INV-0001R 31,200.00 refers INV-0001
→ invoiced 31,200.00, difference 0.0, not flagged, roles replaced ("replaced by INV-0001R") /
replacement ("replaces INV-0001").

**API flow tests** (`tests/store/test_invoice_control_api.py`): before any invoice every Oct 2026
cell is awaiting_invoice; upload I1 → lease L-INV found, status pending_approval, line 2
confidence 0.95, nothing in MR_Ledger; approve lines 1–5 → ledger Accrual rows INV-0001/1 30,000.00
(PRSV 900111), /2 30,000.00 (PRSV 900222), /3 9,480.00 (LLP), /4 8,125.00 (APU 7001), /5 12,500.00
(6Y on TS-INV), all dated 2026-10-01, status still pending_approval; reject 6 without a reason →
400; with "Rent amount not agreed" → approved_with_difference, Notes "Rejected: Rent amount not
agreed"; Historic_Utilization unchanged; the per-asset cash flow then shows those five as invoiced
with estimate_amount 31,200.00 / 30,160.00 / 9,000.00 / 7,500.00 / 12,480.00 and the rent as
estimate 300,000.00. A claims upload (CL-0001, 250,000.00, category claims, month 2026-09) lands
in Aug 2026 and its approval posts (Claim, 250,000.00, PRSV, 900111, "CL-0001/1"). Credit note
CN-0001 → ledger (Accrual −1,200.00 "CN-0001/1"), (Accrual 30,000.00 "INV-0001/1"). Duplicate
INV-0002 → role note "same amount as INV-0001"; plain approve 409; "all" approve 422;
reject_duplicate → "Rejected: duplicate (same amount as INV-0001)"; INV-0003 1,200.00 approved as
additional → cell 31,200.00 approved; decision "keep" → 400. Replacement INV-0001R → `replaced`
[{doc_id of INV-0001, line_no "1"}], ledger adds (Accrual −30,000.00 "INV-0001/1 replaced") and
(Accrual 31,200.00 "INV-0001R/1"), INV-0001's document rejected, the cash flow shows 31,200.00
invoiced.

**Review fixes** (backend fd2fa77; product review `docs/qa/PRODUCT_REVIEW_INVOICES_20261218_0834.md`;
spec `cashflow_by_asset_IMPLEMENTED.md` § "Invoice Controlling review fixes"; tests
`tests/store/test_invoice_review_fixes.py`). No DB migration: the new Invoice_Lines fields are JSON
row data (§B3.5), the file hash and "entered by hand" live in the document Notes, lease settings
in the optional Leases `Params` or the rate's Lease_Events `Params`, no new notification kind.
Screens of these fixes: frontend 44d3b98 (§B7.8).

*Test workbook* (`sheets()`, all fictional): lease L-QIC on TS-QIC (MSN 9911, LH QE201, RH QE202,
APU QA801; family A320X), lessor "Fictional Aero Lessor DAC", 1 Jul 2025 – 31 Dec 2029, USD, rent
250,000 escalating 2 % annually from 1 Jul 2026; As_Of 30 Nov 2026; Config Close_Working_Day 4,
Close_Reminder_Working_Days 3; Accounting_Calendar 2026-11 → 9 Dec 2026; TS-QIC flies 310 FH /
155 FC a month (Jul 2025 – Nov 2026), Oct 2026 own rows QE201 305 / 150, QE202 310 / 155, QA801
200 APU h; rates PRSV FLAT FH 110.00 all engines, 3 % annual from 1 Jan 2026, reimbursable,
lesser_of_cost; LLP FLAT FC 60.00 on QE201 and on QE202; APU_SV FLAT APU_HR 25.00 on QA801; 6Y
FLAT MONTH 8,000.00 with cap 400,000; Event_Costs PRSV CFM56-5B4 5,000,000 (2025, 4 %), APU_SV
450,000 (2026, 3 %), 6Y 700,000 (2026, 3 %); QE202 PRSV visit 10 Mar 2026 (Event_History, cost
4,800,000, TAT 60 → back 9 May 2026); opening balance PRSV QE202 1,000,000 on 28 Feb 2026.

- **Claim guard** (P1-1, `claim_guard(control, month, label, amount, currency)`): for a claims cell
  with a computed claim, the claim check of §B5.12 (`check_claim`) runs with the lease currency,
  delivery / redelivery, the rate's Reimbursable / cap, the claim date, the cost, the lessor
  contribution, the balance the claim draws on (`claim_basis.balance`) and the visit(s). Limits
  exceeded by the invoiced amount (> limit + 0.005) form `over` = [{limit, value, excess, category,
  text "Over <short> (+<excess>)"}], sorted by value. Limit names → (short, words, category):
  "reserve balance" → (balance, reserve balance, over_balance); "cap left for this shop visit" →
  (cap, cap left for this shop visit, over_cap); "invoice less lessor contribution" → (cost less
  lessor share, shop cost less the lessor's share, over_lessor_share); "invoice" → (cost, shop
  cost, over_cost). The cell gets `claim_check` = the check + `claim_balance_at`,
  `balance_return`, `balance_induction`, `cost`, `lessor_contribution`, `cap`, `over`,
  `over_limit`, `why` (the `over` texts joined "; ", later ones starting lower case) and `message`
  "Claim <amount> is over the <words> <value> — approve the balance only, or approve anyway with a
  reason." (first limit).
  - Claim explanation (`_claim_why`): over a limit → category of the first, text = `why`; else, when
    the other balance date (induction ↔ return, limited by cost left and cap) equals the invoice
    within the flag: `balance_date_differs`, "Balance date differs (<other − estimate, signed>)",
    residual = difference − that; else "Unknown".
  - Test (CLM-QIC-002, 5,200,000.00, claim month May 2026): estimate 1,036,256.00, max_claimable
    1,036,256.00, binding "reserve balance", why "Over balance (+4,163,744.00); over cost
    (+400,000.00)", category over_balance; line `needs` approve_over_limit, check
    `claim_over_limit` with the message "Claim 5,200,000.00 is over the reserve balance
    1,036,256.00 — approve the balance only, or approve anyway with a reason."; plain approve →
    409 with that message; "all" → 409 with `skipped` [line 1]; approve_over_limit without a reason
    → 400 "A reason is required to approve over the limit."; with "Lessor agreed to pay the full
    shop cost" → MR_Ledger (CLM-QIC-002/1, Claim, 5,200,000.00) and Decision_Note "Approved over
    limit: Lessor agreed to pay the full shop cost". CLM-QIC-001 1,010,197.00 → no checks, why
    "Balance date differs (−26,059.00)", "all" approve → 200.
- **Line checks** (`line_checks(control, line, all_lines, docs)`; only for assigned lines with a
  cell; each `{id, severity, needs, text, confirmed, why?}`; `confirmed` = id in the line's
  Confirmed):
  - `currency_differs` — line currency (the line's, else the document's) ≠ the column's (else the
    lease's): claims → severity blocking, "Currency differs: invoice in <L>, lease in <C> — a claim
    is never approved in another currency."; rent / maintenance → warning, needs confirm,
    "Currency differs: invoice in <L>, lease in <C> — no difference worked out; approve only with
    an explicit confirmation."
  - `implausible_amount` (rent / maintenance) — the month total as it would count (this line
    included) ÷ |estimate| < 0.1 or > 10 (both ≥ 0.005): warning, confirm, "Line is <|amount|>
    against an estimate of <|estimate|> for <label> — check the rate it is assigned to."
  - `unit_mismatch` (rent / maintenance) — the Quantity_Unit words (§B5.16 quantity unit) do not
    include the column's basis: warning, confirm, "Quantity unit <unit> does not fit <label>
    (billed per <basis>)."
  - `claim_over_limit` (claims) — the claim guard is over a limit: warning, needs
    approve_over_limit, text = its message, why = its why.
  - `claim_not_reimbursable` (claims, claim-check warning C4): warning, approve_over_limit, "This
    reserve is not reimbursable under the lease — approve only with a reason."
  - `visit_outside_lease` (claims, warning C6): warning, confirm, "The shop visit started outside
    the lease."
  - Line view `needs` (`_needs`, over the unconfirmed checks): "blocked" (any blocking) |
    "approve_over_limit" | "confirm" | null.
  - `open_checks(checks, decision, confirm)`: blocking always stays; confirmed ones go;
    approve_over_limit ones stay unless the decision is approve_over_limit; confirm ones stay
    unless `confirm` is true or the decision is approve_over_limit.
  - On approve / approve_additional / approve_over_limit each pending line with open checks is
    held: a named line → 409 `{message (the first open check's text), line_no, checks}`; "all"
    approves the others and lists the held ones in `skipped` [{line_no, message, checks,
    needs}]; when nothing else is left → 409 "<n> line(s) needs / need a decision one by one:
    line <no>: <message>; …" with `skipped`. Approved lines store `Confirmed` (the passed check
    ids, sorted, joined ",") and `Decision_Note` ("Approved over limit: <reason>" for an
    approve_over_limit line with such a check, else "Confirmed: <texts joined "; ">").
    approve_over_limit is posted like approve.
- **Currency** (P1-2): a line in another currency than the lease / column is never summed into
  the cell: `invoiced` = the lease-currency lines only (null when none), `difference` null,
  `flagged` true, `currency_differs` true, `invoiced_other_currency` [{currency, amount}],
  explanation category currency_differs, text "Currency differs: invoice in <list>, lease in
  <C>". An approved rent line in another currency, or of category other, never becomes the
  cash-flow rent (`cashflow_asset._rent_from_invoices`). Test (RNT-EUR-1, 255,000.00 EUR): cell
  flagged, invoiced null, `invoiced_other_currency` [{EUR, 255,000.0}], needs confirm; plain
  approve 409; approve with confirm → approved_with_difference; the cash flow keeps the rent
  (255,000.00 USD) as its own figure, not "invoiced".
- **Estimates for close** (P1-3, P1-4): §B5.17.
- **Lease found** (P1-5): `asset_ref_keys(ref)` strips the prefixes APU S/N, ENGINE S/N, ESN, SN,
  MSN, S/N, SER / SERIAL [NO / NR / NUMBER], TAIL [NO], REG / REGISTRATION [NO / MARK], A/C,
  AIRCRAFT, ENGINE, APU (optionally followed by ":", "#", ".", "-"; up to three times) and keeps
  the reference as printed, the stripped part and each token of ≥ 3 characters, all normalised.
  Test: "MSN 9911", "ESN QE202", "S/N QA801", "Tail TS-QIC", "Reg. TS-QIC", "MSN: 9911" → L-QIC.
  A note / replacement whose `refers_to_invoice_no` is an invoice already uploaded with a lease
  takes that lease, reason "refers to invoice <no.>", and its month when the lines have none
  (checked before the asset). Test: CN-QIC-0007 (asset reference unreadable, refers to
  INV-QIC-2610) → L-QIC, "refers to invoice INV-QIC-2610", line cell {maintenance, 2026-10-01,
  LLP · RH QE202}.
- **Typed months** (P1-6, `parse_month`): accepted YYYY-MM, YYYY-MM-DD (time allowed), YYYY/MM,
  MM/YYYY, MM-YYYY, MM.YYYY, "Oct 2026", "October 2026", "Oct-2026", "Oct-26", "Oct 26" (two-digit
  year = 20yy; "sept" also read); year 1900–2200, month 1–12. Anything else ("26-10", "10/26",
  "Oct", "2026-13") → 400 "<name>: '<value>' is not a month — use YYYY-MM (e.g. 2026-10); also
  accepted: Oct 2026, October 2026, 10/2026, Oct-26." (`MONTH_HELP`), on the upload, grid from /
  to, close-estimates, assign, set-lease, split and manual entry. Test: "2026-10", "Oct 2026",
  "10/2026", "Oct-26" → 2026-10-01.
- **Decide balances** (P1-7): `balances[].before / after` = the finance run's MR_BALANCE of the
  reserve at the status month (before / after the reload), `source` "cash flow"; else the ledger
  figure (`source` "ledger"). `store.invoices.balances` keeps the sign of Accrual / Adjustment (a
  credit note lowers the balance); Claim / Reimbursement always lower it. Test: CN-QIC-0007 −600.00
  → change −600.00, after = before − 600.00, source "cash flow", before > 100,000;
  `balances([{Type Accrual, Amount −600}])` → before 0.0, after −600.0.
- **claim_balance_at** (P1-8): §B5.4. The Invoice Controlling claim estimate uses the same value.
- **One notice per invoice** (P1-9, `_ic_filter` in `GET /notifications`): a computed "waits for
  approval" item of a document the database already notifies is dropped (dedupe by doc_id); a
  title still holding a UUID becomes "Invoice waiting for approval"; a per-line `invoice_difference`
  item (key "lease|event|unit|YYYY-MM") of a month covered by an Invoice Controlling document is
  dropped, the others are titled "Invoice differs from calculation: <lease> <event> <unit> <Mon
  YYYY>" (blank parts left out). The stored "approved with <n> difference(s)" notice comes only
  once the invoice is decided (approved / approved_with_difference). Test: after approving lines
  1–2 of INV-QIC-2610 the only notice of that document is `invoice_pending_approval`, no
  `invoice_difference`, no title with a UUID or "|"; after all lines are decided one
  `invoice_difference` "… approved with …".
- **Other charges** (P1-10): `is_other_charge(text)` = interest, late payment / fee / charge(s),
  penalty / penalties, bank charge / fee(s), admin / administration / administrative fee / charge(s),
  handling fee / charge(s), legal fee / cost(s), VAT, sales tax, withholding tax, default interest
  (whole words, any case). Such a line (Description, else Notes) is never assigned to rent or a
  reserve: assign → 422 "Line <n> is an other charge ('<description>'): interest, fees and taxes
  never count as rent or maintenance reserves — leave it as other or reject it."; it never posts
  and never becomes the cash-flow rent. Assign answers `checks` and `needs_confirmation` (true when
  `needs` is set); `confirm: true` on assign stores the confirm-type check ids in Confirmed. Test:
  line 7 "Late payment interest Sep 2026" has category other and assign to Rent → 422; line 3
  (LLP, 9,000.00, Cycles) assigned to Rent → checks {implausible_amount, unit_mismatch}, text
  "Line is 9,000.00 against an estimate of 255,000.00 …"; approve → 409; "all" leaves line 3 in
  `skipped`; approve with confirm → 200.
- **Reopen** (P2-1): decision `reopen` with a reason (else 400 "A reason is required to reopen a
  line."); only approved lines ("all" = every approved line; a named line that is not approved →
  409 "Line <n> is not approved: only an approved line can be reopened."; none → 422 "No approved
  lines to reopen."). The lines go back to pending (Approved FALSE, Decision_Note "Reopened:
  <reason>"), their postings still in force (`posted_rows`: Reference "<ref>" or "<ref> (n)" not yet
  taken back) get `reversal_rows(…, reason, "reopened")` — Accrual / Adjustment → opposite amount,
  Claim → Adjustment +|amount|, Reference "<ref> reopened", Notes "reopened: <reason>"; the pending
  notice comes back, the difference notice is dismissed; audit "invoice_lines_reopened". A later
  approval posts a fresh Reference (`unique_refs`: "<ref> (2)", …). Test: INV-QIC-2610 line 1
  approved → (INV-QIC-2610/1, Accrual, 33,550.00); reopen without a reason 400; with "approved on
  the wrong rate" → status pending_approval, ledger adds (INV-QIC-2610/1 reopened, Accrual,
  −33,550.00), the cash flow for Oct 2026 shows PRSV · LH QE201 MR_ACCRUAL 34,556.50 source
  estimate; approved again → (INV-QIC-2610/1 (2), Accrual, 33,550.00) and the month sums to
  33,550.00; reopen of pending line 2 → 409.
- **Split** (P2-2, `POST /db/invoice-control/{lease_id}/split`): {doc_id, line_no, parts:
  [{rate_label, amount, quantity?, month?}]} — at least two parts; each rate_label must exist on
  the lease; amounts must add up to the line's (sign of the line kept): else 400 "The parts add up
  to <sum>; the line is <|amount|>."; a part needs a month when the line has none. The pending line
  is replaced by "<n>-1", "<n>-2" … (Split_From n), each matched and decided on its own; an
  approved line → 409 "Line <n> is already approved: reopen it before splitting.". Answer {doc_id,
  status, split_from, lines, cells}. Test: INV-QIC-2611 line 1 "Engine Reserves - Nov 2026 (2 x 310 EFH)"
  70,246.00 split 35,123.00 / 35,000.00 → 400 "The parts add up to 70,123.00; the line is
  70,246.00."; parts
  PRSV · LH QE201 35,123.00 (quantity 310) and PRSV · RH QE202 35,123.00 → lines ("1-1", PRSV · LH
  QE201, 35,123.0, "1") and ("1-2", PRSV · RH QE202, 35,123.0, "1"); "1-1" approved alone.
- **Position words** (P2-3): when the line's Event_ID fits two or more rates and there is no
  usable Rate_Label, the rates are narrowed by serials, position words (§B5.16 position check) and
  quantity unit in the wording: one left with a serial → confidence 1.0 "serial <s>", with a
  position → 0.95 "position <p>"; else not matched, "<n> <Event_ID> rates fit (<positions, else
  serials, else labels>) — pick one". Test: "LLP Reserve Eng #1 150 Cycles @ 60.00" → LLP · LH QE201
  "position LH"; "LLP reserves both engines" → none, "2 LLP rates fit (LH, RH) — pick one".
- **Due dates, control start** (P2-4, P2-5): §B5.17 and `control_from` — Config `Control_From`
  (read with `parse_month`), else the earliest month of any uploaded invoice line, else the status
  month − 3 months. The grid sets `control_from` and `before_control`; earlier cells are never
  awaiting_invoice. Test: no invoices, status Nov 2026 → control_from 2026-08-01; Jul 2026 rent
  `before_control` true and status none; Aug 2026 awaiting_invoice.
- **Same file** (P2-8): the upload hashes the bytes (`sha256(...).hexdigest()[:32]`), compares with
  every Invoice document's Notes hash (older uploads of the same size without a hash and not
  entered by hand: hashed from the stored file); identical → 409 {message "Already uploaded on <D
  Mon YYYY> as <invoice no., else file name>.", doc_id, invoice_no, uploaded_at, duplicate_file
  true}; the file is not read again (no AI cost).
- **Manual entry** (P2-9, `POST /db/invoice-control/documents/manual`): {header: {invoice_no
  (required, else 400 "header.invoice_no is required."), invoice_date?, lessor?, currency?,
  lease_id?, month?, category?, doc_type? (invoice / credit_note / debit_note, else 400), refers_to?,
  asset_ref?, total_amount?}, lines: [{description, amount (number, else 400 "Line <i>: amount
  must be a number."), line_type?, rate_label?, month?, quantity?, quantity_unit?, rate?,
  currency?}] (non-empty, else 400 "lines must be a non-empty list of {description, amount,
  …}.")}. Line_Type default: Rent when rate_label is "rent", MR when a rate_label is given, else
  Other (must be one of `INVOICE_LINE_TYPES`). Stored as "<invoice no.> (entered by hand).json",
  Notes with "· entered by hand"; total = the header's, else Σ lines; then the same lease finding,
  matching and review answer as an upload, plus `entered_by_hand: true`. A failed AI read now
  answers its error + " — or enter the lines by hand (POST
  /db/invoice-control/documents/manual)." Test: RNT-QIC-2611 rent 255,000.00 "Nov 2026" MSN 9911
  → L-QIC, rate_label Rent, cell to_review with difference 0.0; empty header and lines → 400.
- **Month override** (P2-10): assign accepts `month` alone (rate_label optional when the line has
  one; Rent lines default to "Rent"). Test: RNT-QIC-2610 line 1 month "Nov 2026" → cell month
  2026-11-01.
- **Inbox** (P2-13, `GET /db/invoice-control/inbox`): {invoices: [invoice row + lease_candidates,
  lease_reason, review_url "/db/invoice-control/documents/<doc_id>"], total}; the bell adds the
  computed item {id `invoice_waiting_for_lease`, kind invoice_pending_approval, severity info,
  reason waiting_for_lease, count n, title "Invoices waiting for a lease (n)", message "<n>
  uploaded invoice(s) not filed to a lease yet: choose the lease to check it / them."}. Test: a
  hand-entered invoice with an unknown asset and lessor → needs_lease, the inbox lists it, the
  bell shows "Invoices waiting for a lease (1)".
- **awaiting_invoice filter** (FIX_QUEUE): `GET /db/invoice-control/invoices?status=awaiting_invoice`
  and `GET /documents?status=awaiting_invoice` → 400 "status awaiting_invoice is a board cell status
  (a month with no invoice yet), not an invoice: open Invoice Controlling to see the awaiting
  months."
- **Line view** (upload, review, assign answers) adds `category` (the line's, "other" for an
  Other line), `split_from`, `decision_note`, `checks`, `needs`.

### B5.17 Accounting close and invoice reminders (`financial/accounting_close.py`, backend 8480c71)
Plan §6. Words: "Estimate", "Not received", "To review" (never the reserve-build-up word, §B9).

- **Close date** of month M: the Accounting_Calendar row of M (§B3.2), else working day
  `Close_Working_Day` (Config, default 5, minimum 1) of month M+1; Saturday and Sunday are not
  working days (no holiday list). Tests: Nov 2026 → 7 Dec 2026 (Tue 1 … Fri 4, Mon 7 = day 5); Feb
  2027 → 5 Mar 2027; Aug 2026 → 7 Sep 2026; Close_Working_Day 3 → 3 Dec 2026; an override row
  2026-11 → 10 Dec 2026 (Oct 2026 stays 6 Nov 2026).
- **Month closing next** (`month_closing_next(today)`): starting two months before today's month,
  the first month whose close date ≥ today (up to six months). Tests: 3 Dec and 7 Dec 2026 → Nov
  2026; 8 Dec 2026 → Dec 2026 (with the 10 Dec override → Nov 2026). `minus_working_days(7 Dec
  2026, 3)` = 2 Dec 2026.
- **Due dates** (backend fd2fa77, `due_rules(ds, lease_params)` / `due_dates(month, category,
  rules)`): `DUE_DEFAULTS` = rent_grace_days ← Config `Rent_Grace_Days` (5),
  reserve_due_working_day ← `Reserve_Due_Working_Day` (10, minimum 1), claim_reminder_days ←
  `Claim_Reminder_Days` (0); the lease's `Params` keys of the same names (numbers ≥ 0) override.
  Rent is billed in advance: due the 1st of the month, reminded after the grace days (due + grace).
  Reserves are billed in arrears: due (and reminded) on working day N of the next month (Saturday /
  Sunday skipped). Claims are sent BY the airline: due (and reminded) at the claim month's end +
  N days. Test: `due_dates("2026-11", "maintenance", …)` → 14 Dec 2026.
- **Bell `invoice_not_received`** (per lease + category + month): for every (lease, category,
  month) with an estimate from the finance run's lines (RENT / RENT_REDUCTION → rent, MR_ACCRUAL /
  GAP → maintenance, MR_CLAIM → claims as |amount|; |Σ| ≥ 0.005), on or after the control start
  (`control_from`, §B5.16), with no Invoice_Lines row of that lease, category and month (any
  state), shown when today is after the "remind after" date and the due date lies within the last
  `days` (90): `{id "invoice_not_received:<lease>:<category>:<YYYY-MM>", kind, severity warning,
  lease_id, asset_id, due_date = the due date, category, month (YYYY-MM-01), reason
  (invoice_not_received | claim_not_sent), title, message}`. Rent / maintenance: title "Invoice not
  received: <Rent | Maintenance reserves> <Mon YYYY> · <lease>", message "No <rent | maintenance
  reserves> invoice for <Mon YYYY> (estimate <amount, 2 dp with separators> <currency>; due <D Mon
  YYYY>)." Claims: title "Claim not sent: Maintenance claims <Mon YYYY> · <lease>", message "No
  claim sent to the lessor for <Mon YYYY> (estimate <amount> <currency>)." Before fd2fa77 the item
  came once the month had ended, due_date = month end, and the message had no "due" part.
- **Bell `month_close_due`**: from `Close_Reminder_Working_Days` (default 3) working days before
  the close date of the month closing next up to the close date (inclusive), when that month has
  any not-received item or any document with a pending line needing a decision: `{id
  "month_close_due:<YYYY-MM>", severity warning, due_date = close date, title "Month close <Mon
  YYYY> on <D Mon YYYY>: <n> invoice[s] not received", message "<n> invoice[s] not received[; <m>
  invoice[s] to review]." , month, close_date, not_received, to_review}`. Since backend 7f1f4e0
  the day has no leading zero (`cd.day`, "7 Dec 2026") and the noun follows the number: "invoice"
  when n = 1, else "invoices" (also for 0); before it the text read "<n> invoice(s) …" with
  "07 Dec 2026".
- Tests (I1, today 3 Dec 2026, INV-0001 lines in Oct; since fd2fa77 control starts at Oct, the
  first invoiced month): not received = rent Nov only (Sep never reminded; Nov reserves due 14
  Dec; Dec rent still in its grace); rent Nov: title "Invoice not received: Rent Nov 2026 ·
  L-INV", due 2026-11-01, asset TS-INV, message "No rent invoice for Nov 2026 (estimate 300,000.00
  USD; due 1 Nov 2026)."; on 15 Dec 2026: maintenance Nov, rent Nov, rent Dec. L-QIC
  (`test_due_dates_and_control_from`, Control_From 2026-10, lease Params rent_grace_days 2) on 4 Dec
  2026: maintenance Oct, rent Oct, Nov, Dec (Dec rent: 1 Dec + 2 days), not Dec rent on 3 Dec;
  maintenance Nov not on 14 Dec, shown on 15 Dec; with Control_From 2026-01 on 10 Jun 2026 one
  claims item "Claim not sent: Maintenance claims May 2026 · L-QIC", reason claim_not_sent. Before
  fd2fa77 the I1 list was maintenance Sep / Nov, rent Sep / Nov with due 2026-11-30. Close: "Month close Nov 2026 on 7 Dec 2026: 2 invoices not received", not_received 2,
  to_review 0; none on 1 Dec or 8 Dec; reserves of a month not ended never "not received" (rent,
  billed in advance, is after its grace: on 15 Dec only rent Dec of December); pending Nov
  lines → not_received 0, to_review 1, title "Month close Nov 2026 on 7 Dec 2026: 0 invoices not
  received", message "0 invoices not received; 1 invoice to review.". The Notifications page
  shows its own one-line text for this kind instead of the title (§B7.2).
- In the API (`GET /notifications`) both kinds are computed when the session has an active finance
  result, keep the extra keys category, month, close_date, not_received, to_review, are
  de-duplicated by id, and are stored only when marked read / dismissed. They work in database
  and in session (Excel) mode. Tests (`GET /notifications?today=2026-12-03`): month_close_due
  {month 2026-11-01, close_date 2026-12-07, not_received 2 (L-INV rent + maintenance reserves),
  to_review 0}; `invoice_not_received:L-INV:rent:2026-11` with category rent and `stored` false;
  dismissing it hides it; after a November rent invoice is uploaded it is no longer computed and
  an `invoice_pending_approval` notice shows instead. Since fd2fa77 the list also passes
  `_ic_filter` (one notice per invoice, §B5.16) and ends with the inbox item
  `invoice_waiting_for_lease` when invoices wait for a lease; `reason` and `count` are kept as
  extra keys.
- **Estimates for close** (`close_estimates(ds, proj, month, invoice_lines, docs)`): for every
  leased lease in force in the month and each category, the grid cells of that month (§B5.16)
  except approved ones and empty ones: `{lease_id, asset_id, serial (the column's, else Asset_ID),
  category, direction (to_pay for rent and reserves, to_receive for claims; since fd2fa77),
  rate_label, quantity, quantity_unit, rate, estimate, currency, status (not_received | to_review |
  approved_with_difference; awaiting / none / rejected → not_received), invoiced, difference (null
  when not_received), doc_ids, note}` (`CLOSE_KEYS` in that order); note (basis) of a claim =
  "<event ids joined "/" (else the column's event)> visit <serial, else unit id>, <D Mon> – <D Mon
  YYYY of the return, else the start>" (since fd2fa77, e.g. "PRSV visit QE202, 10 Mar – 9 May
  2026"; "claim of the shop visit" when the visit is unknown; 7f1f4e0 – fd2fa77 "claim worked out
  for the shop visit <visit id>", before it "computed claim of the shop visit <visit id>"), "rent
  schedule" (rent), "monthly rate <rate>[ × <q>]" (MONTH),
  "<q 1 dp> <unit> × <rate 2 dp>" (else), "estimate" (no quantity / rate), + "; invoice rejected"
  for a rejected cell. Since fd2fa77 approved-with-difference items are already booked: they
  leave `lines` and go to `approved_with_difference` (each + `amount_to_book` 0.0), never in the
  totals. Totals per (currency, direction) = Σ estimate, never summed across directions, sorted by
  currency then To pay before To receive. Response `{month, close_date, lines, totals: [{currency,
  direction, label "To pay" | "To receive", estimate}], approved_with_difference,
  difference_totals: [{currency, direction, label, difference (Σ)}]}` (before fd2fa77 `totals:
  [{currency, estimate}]` and approved-with-difference rows inside `lines`).
- **Export**: columns Lease, Asset, Serial, Category ("Rent" / "Maintenance reserves" /
  "Maintenance claims"), Direction ("To pay" / "To receive"; since fd2fa77), Line, Quantity, Unit,
  Rate, Estimate, Currency, Status ("Not received" / "To review" / "Approved with difference"),
  Invoiced, Difference, Basis. CSV = the lines to book, then the approved-with-difference lines
  (Status tells them apart); xlsx sheets "Estimates for close" (the lines), "Approved with
  difference" (since fd2fa77) and "Summary" (Month, Close date, then "<To pay | To receive>
  <currency>" rows with the estimate in the Close date column and "Difference <to pay | to
  receive> <currency>" rows; before fd2fa77 "Total <currency>"). File name
  `estimates_for_close_<YYYY-MM>.csv / .xlsx`.
- Tests (`test_estimates_for_close`, I1 with lines 1 and 5 approved): Oct 2026, close 2026-11-06;
  lines Rent, LLP · LH 900111, PRSV · RH 900222, APU · APU 7001 (6Y approved, left out); PRSV · LH
  900111 in `approved_with_difference` 31,200.00 / 30,000.00 / −1,200.00, amount_to_book 0.0;
  difference_totals [{USD, to_pay, "To pay", −1,200.00}]; totals [{USD, to_pay, "To pay", Σ lines}];
  PRSV · RH
  900222 to_review, 290.0 FH × 104.0, serial 900222, note "290.0 FH × 104.00"; Rent note "rent
  schedule", difference 2,000.00. Nov 2026: six lines, all not_received; 6Y 12,480.00 note
  "monthly rate 12,480.00"; total USD 392,880.00 (rent 300,000 + 6Y 12,480 + LLP 150 FC × 60 +
  PRSV 2 × 300 FH × 104 + APU 300 h × 30, the aircraft's hours) as {USD, to_pay, "To pay"}. The
  CSV header is exactly
  "Lease,Asset,Serial,Category,Direction,Line,Quantity,Unit,Rate,Estimate,Currency,Status,Invoiced,Difference,Basis";
  the xlsx has the sheets "Estimates for close", "Approved with difference", "Summary" with "To
  pay USD". Claims (`test_estimates_for_close_include_claims`, Aug 2026): one claims line PRSV · LH
  900111, estimate = |the visit's claim|, not_received, direction to_receive, note "PRSV visit
  900111, 10 Jun – 9 Aug 2026"; totals directions [to_pay, to_receive]. L-QIC
  (`test_close_estimates_split_to_pay_and_to_receive`, May 2026): To receive USD 1,036,256.00,
  claim note "PRSV visit QE202, 10 Mar – 9 May 2026", Summary has "To pay USD" and "To receive
  USD"; (`test_approved_with_difference_is_out_of_the_close_total`, Oct 2026, INV-QIC-2610 line 1
  33,550.00 approved against 34,556.50) → PRSV · LH QE201 out of `lines`, in
  approved_with_difference (34,556.50 / 33,550.00 / −1,006.50 / 0.0), difference_totals [{USD,
  to_pay, "To pay", −1,006.50}].
- **Screen:** Lease Manager → Invoice Controlling → "Estimates for close" (frontend 30c95bc,
  §B7.8).

### B5.18 Rate labels (`financial/labels.py`, backend e87ecfa, alignment items 6 and 12)
One label rule for every rate on Rates, Reserves, Cash Flows and Invoice Controlling: event +
position + serial. Pure functions over plain rows; never raise. Separator `SEP` = " · ".
- `positions(fleet_rows, component_rows)` → serial → position: Fleet LHENG_ESN → LH, RHENG_ESN →
  RH, APU_SN → APU; then Components (Component_ID, else Unit_ID) with Position LHENG / LH → LH,
  RHENG / RH → RH, APU → APU (first found wins).
- `unit_part(uid)` = "<position> <uid>" (just the uid without a position).
- `rate_label(event_id, unit_id=None, positions, covered=None, others=False)`: no event → "Rent";
  with `covered` (units an all-units row covers): none → the event; else "<event> · <unit_part
  joined ", ">" + " (other units)" when `others`; no unit → the event; else "<event> ·
  <unit_part>".
- `units_on(asset, fleet, components)` → [(serial, ENGINE | APU)] on the aircraft now: the Fleet
  row's LHENG_ESN, RHENG_ESN, APU_SN, then Components with `Installed_On_Tail` = the asset and
  Unit_Kind ENGINE / APU.
- `event_kind(event_id, events)`: the one Unit_Kind of the Events rows of that Event_ID; else
  `LLP` / `LLP_*` → ENGINE, `APU*` → APU; else ENGINE when listed, else "".
- `covered_now(lease, event_id, lease_event_rows, …)` → (units, others): `own` = Unit_IDs of the
  lease's rows of that event; an ENGINE / APU lease → [its Asset_ID] unless own; an aircraft lease
  → `units_on` of the event's kind minus `own` (an AIRFRAME / unknown kind → []); `others` =
  any own row.
- `label_for_row(row, lease, …)`: a row with Unit_ID → `rate_label(event, unit)`; no lease → the
  event; a combined rate (Params `covers`) → the event; else `rate_label(event, covered=…,
  others=…)`.
- `legacy_key(label)` → (event, serial) for the earlier wording (" ESN " / " S/N ") or the new one
  (text after " · " without "(other units)" / "(each unit)", the last word of the first
  comma part); else None.
- Test `test_label_rule_all_units_row_lists_the_units_it_covers_now` (SX-ABC: LH V1003, RH V1005,
  APU P77; rows LLP blank + LLP V1003, PRSV blank, APU_SV blank, C4 blank): "LLP · RH V1005 (other
  units)", "LLP · LH V1003", "PRSV · LH V1003, RH V1005", "APU_SV · APU P77", "C4"; `legacy_key`
  "PRSV ESN 900111" / "PRSV · ESN 900111" → (PRSV, 900111), "LLP · RH V1005 (other units)" →
  (LLP, V1005). Cash Flows of an all-units LLP row plus an E-901 row: {"LLP · LH E-901", "LLP ·
  RH E-902 (other units)"}.

### B5.19 Engine / APU replacement, Record_From, MR ↔ EOL by date (plan step 1, backend 379c565)

Code: `financial/replacement.py` (new; pure functions over plain table rows, `ValueError` text =
the 400 message), `financial/engine.py`, `financial/loader.py` (`_rate_window`),
`financial/rates_view.py` (`rate_window_fields`), `financial/invoice_control.py`,
`financial/accounting_close.py`, `api/db_routes.py`, `store/base.py` (`apply_rows`). Spec
`docs/finance/unit_replacement_and_payment_type.md`. Tests `tests/finance/test_plan_20261218.py`,
`tests/store/test_plan_20261218_routes.py` (all data fictional). Plan
`docs/finance/PLAN_20261218_FULL.md` §1–§3.

**Storage** (no migration: rows are JSON in `data jsonb`, §B3.1):

| What | Where |
|---|---|
| Rate charged from a date (installed unit) | `Lease_Events.Charge_From_Date` (escalation still from `Rate_Start_Date`) |
| Rate ends (removed unit) | `Lease_Events.Rate_End_Date` |
| Unit back on the lease (gap not charged) | `Params.paused = [{from, to}]` |
| Payment type changes from a date | `Params.type_change_date`, `Params.type_change_to` (MR / EOL) |
| "EOL paid becomes MR reserve" | `Params.eol_to_reserve = true` |
| EOL amount actually paid | `Params.eol_paid_amount`, `Params.eol_paid_date` |
| Nothing recorded before | `Leases.Record_From` |
| Carry a balance | two `MR_Opening_Balances` rows on the date (old unit 0, new unit its balance + amount) |
| Close a balance | `MR_Ledger` Claim, Reference `CLOSE-<unit>-<date>` (the one cash line) + `MR_Opening_Balances` 0 |

**When a rate is charged and how it is paid** (`engine.py`):
- Loader (`_rate_window`) adds to each Lease_Events row: `charge_from`, `rate_end`, `paused`
  (sorted (from, to) pairs), `type_change` `{date, to}` or None, `eol_to_reserve` (bool),
  `eol_paid` `{amount, date}` or None (§B3.7 for the warnings).
- `mr_window(lev)` = (first day, last day) the rate is paid as MR, open ends None:
  - lo = charge_from, hi = rate_end;
  - an MR row changing to EOL on D: hi = min(hi, D − 1 day);
  - an EOL row: None unless it changes to MR on D, then lo = max(lo, D);
  - hi < lo → None. `is_mr_rate(lev)` = `mr_window(lev) is not None`.
- `eol_settlement(lev, lease)`: EOL row changing to MR → ("change", D); plain EOL row →
  ("redelivery", Redelivery_Date); MR row changing to EOL → ("after_change", Redelivery_Date);
  plain MR → None.
- `rate_in_force(lev, a, b)`: at least one day of [a, b] ∩ [charge_from, rate_end] outside
  `paused`. `_days_charged(a, b, paused)` = days of [a, b] (inclusive) minus the paused days in it.
- First day charged (`_charge_from`): Charge_From_Date, else Rate_Start_Date, else the first
  Rate_History Effective_From of the reserve, else delivery. With an MR window start it is
  max(that, window start).
- **Day share in a slice:** a slice of month m starting on day `d` with fraction `frac` covers
  `round(frac × days_in_month)` days from d. When the window has an end or pauses, only
  `n = _days_charged(d, min(slice end, hi), paused)` days count: `frac = n / days_in_month`; a
  slice with n = 0 is skipped. Slices now start on their own first day (`d` = the later of the
  month start, the period start (Period 1: delivery), delivery and Record_From; before 379c565 the
  start date was not applied to `d`).
- **Entered balance inside a month** (`accrue`, §B5.4): the share of the slice's own days on or
  before the balance date D is `max(0, min(D, slice end) − d + 1) / n` (before: the share of the
  whole month).
- **Flying of a unit in a month** (`_Ctx.tail_at(unit, m)`): the Unit_Movements installation
  (Unit_ID, Tail, Installed_Date, Removed_Date; blank removal = open) covering the most days of the
  month (the first such row on a tie), else the current aircraft (Fleet / Components). Used for
  the inherited FH / FC and APU hours (`util`, APU hours), so a removed engine's months before the
  removal still fly with its old aircraft (test r5: E1, no longer on any aircraft, Jan 2026 = 310
  FH × 100.00 = 31,000.00).
- `_rate_lines(levs, lease, unit, …)` replaces the old MR / EOL split per unit: the EOL line (if
  `eol_settlement` gives one; the row of the period at the payment date, carrying the type change)
  is a one-off cash line, or with `eol_to_reserve` a **deposit** into the reserve; then
  `_mr_lines` runs when any row is an MR rate or there is a deposit. A deposit is the EOL_COMP
  line itself, placed in its payment month with `balance_after` = the reserve after it (`move`
  on its date) and note "…; added to the MR reserve (claimable)". A plain EOL_COMP line has no
  `balance_after`.
- **Installed unit's reserve:** when every row of the reserve has a Charge_From_Date, visits that
  started before the earliest one are not claimed from it.
- **Reminders:** no rate escalation reminder after a row's Rate_End_Date (the window ends at
  min(period end, Rate_End_Date); a window ending before the start is skipped).

**EOL compensation by mode** (`_eol_lines(lev, lease, unit, ctx, issues, mode, at)`; the plain
rule is §B5.7):
- Payment date P = the change date for "change", else Redelivery_Date. Each line carries `_date` = P.
- `eol_paid` set → one EOL_COMP line of that amount in the paid month, tag `actual`, cf_source
  `invoiced`, source HISTORICAL when the month ≤ the As_Of month else PROJECTED, note "EOL paid
  (entered)" + the mode text; nothing is computed.
- "change": a change date before the data date → no line, INFO "Lease <id> EOL <eid> <uid>:
  changed to MR on <date> (before the data date) — enter the EOL amount paid to show it.". The
  condition is measured at the end of the month of P − 1 day; the rate period runs from the last
  shop visit of the event inside [delivery, P] (else delivery) and only months before P's month
  count; derate / escalation / Rate_History at P. Beyond the projection → WARNING "…: the change to
  MR (<date>) beyond the projection horizon — EOL not computed.". Source HISTORICAL when P's month ≤
  As_Of month, else PROJECTED. Note "<direction>: used <x> <unit> at the change − delivery condition
  <dc>; EOL up to the change to MR on <date>".
- "after_change" (MR → EOL on D): measured at redelivery. When no shop visit of the unit for this
  event starts in [D, redelivery], `flown` = Σ units of the rate's months from D and
  `delta = used_at_return − max(Delivery_Condition, used_at_return − flown)`; note adds "; used
  since the change <flown> <unit>" and "EOL since the change from MR on <D>". With such a visit the
  normal rule applies (the whole condition).
- `comp = delta × rate`; ONE_WAY floors at 0.

**Record_From** (`lease["record_start"]` = Record_From when after delivery, else delivery):
- Rent: each period starts at max(period start, record_start); the escalation still counts from
  the period's own start (§B5.8). Rent reductions of provisions before the record month are
  dropped.
- MR: slices start at record_start; an MR_Opening_Balances row dated before delivery **or on /
  before Record_From** is the opening balance (balance line note "opening balance <x> entered on
  <date> (record start)", or "(before delivery)"; the INFO "dated before delivery" only for the
  latter); MR_Ledger rows before record_start are dropped with an INFO (§B3.4); projected claims
  with a claim date before record_start are dropped.
- Invoice Controlling: `Control.months()` starts at the record_start month; the grid's
  `control_from` = max(control_from, record_start month) when Record_From is set;
  `close_estimates` includes a lease when record_start ≤ the month end.
- Invoice Controlling rates follow the payment type: `_lev` and `global_candidates` take a row
  when `is_mr_rate` (not only Payment_Type MR); with a month, `global_candidates` lists a rate only
  when its MR window and `rate_in_force` cover a day of that month.

**Balances belong to a rate** (`rate_keys`, `check_rate_key`; plan §1):
- The (event, unit) pairs a balance / claim of a lease may use: each Lease_Events row with a
  Unit_ID (label `rate_label(e, u)`); each all-units row (label `label_for_row`) and, unless it is
  a combined rate (`covers`), the units it covers now (`covered_now`, without units with their own
  row) and, for an ENGINE / APU event, every unit ever installed on the asset at a matching
  position (Unit_Movements Tail = Asset_ID; LH / RH for ENGINE, APU for APU), each labelled with
  `covered=[unit]`.
- `check_rate_key(lease, event, unit, t, what)` → None, or: blank event "Pick the rate (event) of
  the <what>."; lease without rates "Lease <id> has no rate yet — add the rate first, then its
  <what>."; else "<event>[ <unit>] is not a rate of lease <id>. Pick one of its rates: <labels,
  unique, joined ", ">.". `what` = "balance", "claim" (MR_Ledger Type Claim) or "ledger entry".
- Applied by `POST` / `PUT /db/table/{MR_Opening_Balances|MR_Ledger}/row` (sheet name any case)
  when the row has `Event_ID` and a `Lease_ID` of a lease in the database (400 with the text).
  Rows written straight to the store or uploaded are not checked (they can still become orphans,
  §B6.3 `GET /db/reserves`).

**Replacement** (`plan_replacement(lease_id, body, t, today)`; route §B6.3):
- Checks, in order (400 unless noted): lease not found → 404 "Lease <id> not found."; Asset_Kind
  not AIRCRAFT (blank = AIRCRAFT) → "Replace engine / APU works on an aircraft lease."; position
  (`norm_position`) not LH / RH / APU → "position must be LH, RH or APU."; no date → "date must be
  the installation date (YYYY-MM-DD)."; removal date (default the day before) ≥ date → "The removal
  date must be before the installation date."; date outside the lease → "<D Mon YYYY> is outside
  lease <id> (<delivery> to <redelivery>)."; nothing fitted → "No unit fitted at <pos> on <tail>.
  Add the installation in Engines & APU first."; `old_unit` given and not the fitted one → "<x> is
  not fitted at <pos> on <tail> (<fitted> is)."; no new serial → "Pick or type the new serial.";
  same serial (any case) → "<old> is already fitted there."; date ≤ the open row's Installed_Date →
  "Date must be after <old> was installed (<D Mon YYYY>)."; the new serial has a Unit_Movements
  row with blank Removed_Date or Removed_Date ≥ date → "<new> is on <tail or 'another aircraft'>
  (<pos>) on that date."; rate_mode not same / new → 'rate_mode must be "same" or "new".'; new
  without a rate → "New rate: fill in the rate form (rate or table, start date, escalation).".
- The fitted unit (`current_unit`): the latest open Unit_Movements row (Tail = Asset_ID, position,
  blank Removed_Date), else the Fleet column (LHENG_ESN / RHENG_ESN / APU_SN) with no row to close.
- Installations: the open row gets Removed_Date = removal date, Removed_TSN / Removed_CSN; a new
  row Unit_ID = new, Tail, Position (the old row's, else LH / RH / APU), Installed_Date = date,
  Installed_TSN / CSN, Notes. Fleet `<column> = new` only when date ≤ today (`fleet_updated`).
- Rates of the old unit (`unit_rates`): its own rows per event, else the all-units rows (blank
  Unit_ID, not combined) of events of its kind (ENGINE for LH / RH, APU).
  - Own rows: Rate_End_Date = min(existing end, removal date).
  - All-units rows: split — each row is deleted and written again for the old unit with
    Rate_End_Date = removal date and unchanged for each other unit it covers now; its blank-unit
    Rate_History rows are copied per unit (old + others); when it covered only the old unit, the
    blank-unit MR_Opening_Balances / MR_Ledger rows of the event move to the old unit (`split`).
  - "same": a copy of each old row for the new unit with Charge_From_Date = date, Rate_End_Date
    blank, Params without `paused` / `eol_paid_amount` / `eol_paid_date` (Rate_Start_Date kept, so
    the escalation continues); the old unit's Rate_History rows are copied too.
  - "new": `new_rate` = the Rates form body `{event_id?, tables, links}` (or a list, or
    `{event: body}`; also `new_rates`). Each Lease_Events link row is written with Lease_ID,
    Event_ID, Unit_ID = new, Charge_From_Date = date, Rate_End_Date blank, Rate_Start_Date blank →
    date, Payment_Type blank → MR; Rate_History links are written for the new unit; each table
    replaces the Rate_Tables rows of its table_id ("New rate <e>: rate table <id> has no rows."
    when empty). Event unknown → "New rate: say which event it is for (event_id)."; no
    Lease_Events link → "New rate <e>: the rate row (Lease_Events) is missing.".
  - **Unit back:** when the new unit already has rows for the event on this lease, they reopen
    (Rate_End_Date blank) and the gap (old end + 1 day … date − 1 day) is appended to `paused`;
    mode "back". A new rate for it → "<new> already has a <e> rate on this lease — it continues
    from <D Mon YYYY>. Change it in Rates.".
- Balances (default: the old unit's balance stays with it, claimable; the new unit starts at 0):
  - `opening_balance {amount, date? (default removal date), event_id?}` (or a list) → an
    MR_Opening_Balances row for the new unit; event required when the new unit has several rates
    ("Opening balance: say which rate (event_id) — <events>."); amount not a number → "Opening
    balance: amount must be a number.".
  - `carry_balance` true (every old event the new unit also has; none → "Carry: <new> has none of
    <old>'s rates.") or a list of events; an event the new unit lacks → "Carry: <new> has no <e>
    rate to take the balance."; with an opening balance on the same event → "Either carry <old>'s
    <e> balance or enter an opening balance, not both.". The amount = `carry_amounts[e]` when sent,
    else the old unit's end-of-month balance of the removal month from a forecast run on the
    planned rows (`balance_month_end`); unknown → "The <e> balance of <old> on <D Mon YYYY> is not
    known — open the database (or type the amount).". Rows: MR_Opening_Balances on the removal
    date, old 0 and new = amount.
  - `close_balance {amount, date? (default removal date), event_id?}` → MR_Ledger Claim
    `CLOSE-<old>-<date>` + MR_Opening_Balances 0 on the date; with a carry of the same event →
    "Carry <old>'s <e> balance or close it, not both."; negative → "Close balance: the amount paid
    out cannot be negative.".
- Summary `{lease_id, tail, position, old_unit, new_unit, removal_date, date, removed_tsn,
  removed_csn, installed_tsn, installed_csn, rate_mode, rates [{event_id, old_label, new_label,
  old_end, new_from, mode same|new|back, old_rate, new_rate, split?}], opening_balance, carry_balance,
  carry [{event_id, amount, from_unit, to_unit, date, text}], close_balance, balances_stay
  [{event_id, label, unit_id, amount}], fleet_updated, components {added, updated}, texts}`.
  Rate texts (`_rate_text`): "<rate 2 dp> per <basis>" or "<method> <table> per <basis>".
- `texts` (shown before Save), in order: "<old> off <tail> <pos> on <removal>; <new> on from
  <date>."; per rate "<old label>: rate ends <D Mon YYYY>."; "The all-units <e> rate is now one
  rate per unit (<units>)." (when split into more than one); "<new label>: its own rate and balance
  continue from <date>." / "<new label>: new rate <rate> from <date>." / "<new label>: same rate as
  <old> from <date>."; "Balance carried: <amount> from <old> → <new> on <date>."; "<old> <e>
  balance closed: <amount> paid on <date>; 0 after."; "<label>: <amount> stays with <old>
  (claimable)." (or "<label>: the balance stays with <old> (claimable)." when unknown); "<new> <e>
  starts at <amount> on <date>."; "<new> starts at 0." (no opening, no carry); "Fleet shows the new
  unit from <date>." (date after today). Money "1,234.56", days "15 Mar 2026".

**Carry later** (`POST /db/reserves/{lease}/carry`): `balance_at(lines, lease, event, unit, date)`
= the month's MR_BALANCE when the date is the month end; else the previous month's MR_BALANCE (0
if none) + (Σ the month's MR_ACCRUAL and GAP lines) × day / days in the month; None when the
forecast has no line of that reserve. `carry_rows`: from-unit 0 and to-unit (its own balance at
the date + amount), both As_Of_Date = the date.

**Worked examples** (spec and tests):
- *Replacement* (route tests, lease L-RPL on SX-RPL, 1 Jan 2025 – 31 Dec 2027; PRSV FLAT 100.00 /
  FH, 3 % on 1 Jan 2026; 310 FH a month; E1 (LH) removed 14 Mar 2026, E2 installed 15 Mar 2026;
  `tests/finance` uses the same numbers one year later on TS-RPL): E1 March 14/31 × 310 = 140 FH ×
  103.00 = 14,420.00; E2 March 170 FH × 103.00 = 17,510.00; April E2 31,930.00. E1 balance on 14 Mar
  2026 = 12 × 31,000.00 + 2 × 31,930.00 + 14,420.00 = **450,280.00**. Default: stays with E1, E2
  starts at 0 (summary "PRSV · LH E1: 450,280.00 stays with E1 (claimable)." and "E2 starts at
  0."). Carry: E2 = 450,280.00 + 17,510.00 = 467,790.00 (March), 499,720.00 (April); rows (E1,
  2026-03-14) 0 and (E2, 2026-03-14) 450,280.00. Close: one MR_CLAIM −450,280.00 in March 2026 and
  E1's balance 0 (note "computed 0.00; difference 0.00"). E1 back on 1 May 2026: paused 15 Mar –
  30 Apr, May balance 450,280.00 + 31,930.00 = 482,210.00. New rate 120.00 on an all-units row
  with an opening balance 1,000.00 and a close: "The all-units PRSV rate is now one rate per unit
  (E1, E9).", E2 March 120.00 × 170 = 20,400.00, balance 21,400.00; E9 31,930.00 unchanged. Later
  carry from Reserves on 30 Apr 2026: (E1) 0, (E2) 499,720.00; on 31 May 2026 after it → "Nothing
  to carry: the PRSV balance of E1 on 31 May 2026 is 0.00.". The whole replacement is ONE audit
  entry; the dry run writes nothing.
- *Record_From* (spec §2; test L-REC-01, 1 Oct 2024 – 31 Oct 2030, rent 270,000.00, 2.5 % on 1 Oct
  2025, Record_From 15 Mar 2026, 6Y MONTH 2,000.00, balance 50,000.00 on 15 Mar 2026, a January
  2026 ledger row): first line month Mar 2026; rent March 276,750.00 × 17/31 = 151,766.13, April
  276,750.00; MR March 2,000.00 × 17/31 = 1,096.77, balance 51,096.77 (note "(record start)"),
  April 53,096.77; the January ledger row is not recorded (INFO); invoice checks start Mar 2026.
  Route test: L-RPL rent 250,000.00 from 15 Mar 2026 → March 250,000.00 × 17/31 = 137,096.77.
- *EOL ↔ MR* (spec §3; test L-EOL-01, 1 Jan 2025 – 31 Dec 2029, E7 PRSV FLAT 50.00 / FH, delivery
  condition 2,000 FH, ONE_WAY, condition 9,500 FH at 31 Dec 2026, +310 FH a month): EOL → MR from 1
  Jan 2027: (9,500 − 2,000) × 50.00 = 375,000.00 settled on 1 Jan 2027, then MR 15,500.00 a month
  (none in Dec 2026). Switch on: balance 390,500.00 (Jan), 406,000.00 (Feb). Switch off: a one-off
  cash item and the reserve starts at 15,500.00. EOL paid entered 375,000.00 on 15 Jan 2027 with the
  switch on: tag `actual`, balances 390,500.00 / 406,000.00 / 421,500.00 (Jan–Mar). MR → EOL from 1
  Jan 2027: MR stops after Dec 2026 (balance 46,500.00 after Oct–Dec); at redelivery (Dec 2029)
  20,660 FH used; 36 × 310 = 11,160 FH flown since the change → 558,000.00 (the whole 18,660 FH
  would be 933,000.00). Invoice candidates: an EOL rate changing to MR on 1 Jan 2027 is not listed
  for Dec 2026 and is listed for Feb 2027; `mr_window` = (2027-01-01, None), `eol_settlement` =
  ("change", 2027-01-01).

## B6. API

All routes need `Authorization: Bearer <Supabase access token>`, except `/` and `/health`. Each user
has an in-memory session bucket.

### B6.1 Session model
- **Two sources** per session: `database` (the saved database) and `excel` (an uploaded workbook,
  memory only).
  - `POST /data/source` switches between them; every page follows.
  - `PUT /data/sheets` refuses with 409 while the database is shown.
- **Opening and sign-out.** On open and on sign-out the app calls `POST /data/clear`; on open it
  then calls `/db/load` when a database exists.
- **After a backend restart** the saved database reopens automatically. Parallel requests wait for
  that one reopen.

### B6.2 `api/main.py`

| Method | Path | Purpose |
|---|---|---|
| GET | / , /health | Liveness; `ai_configured` |
| GET | /snapshot | Loaded state, as-of, counts |
| GET | /fleet/summary, /fleet/aircraft?as_of, /fleet/aircraft/{tail}, /fleet/status, /fleet/rent | Fleet views (active fleet as of a date) |
| GET | /fleet/utilisation, /fleet/utilisation/units, /utilisation/historic | Utilisation (forward, per unit, actual history by kind) |
| GET | /forecast/events, /llps, /powerplant/units | Projection outputs. Each `/forecast/events` row has id, tail (a spare shows its own serial), unit, kind, family, event, category, dueDate, reason, reasonText, cost, costCurrency, position (LH / RH / APU / AIRFRAME / LG / SPARE), and `tatDays` (integer, 0 = none) / `returnDate` (Return_Date, else dueDate) (§B4.9) |
| GET | /forecast/missing-status | Backend e87ecfa: `Projection.missing_status` of the session's projection — `[{unit_id, tail, kind, unit_type, event_id, event_name, text}]` for the unit × events with no status, not projected anywhere (§B4.3); `[]` without a dataset. Test: empty session → []; the TS-NOS upload → 24MT, 36MT, 48MT and `/forecast/events` [] |
| GET | /llp-rate?units&stub&year | Catalogue LLP rate preview (parts, weights, missing) |
| GET | /data/sheets, /data/sheets/names, /data/sheets/{name} | Session sheets. Contract sheets and Event_Costs keep blanks blank and numbers at full precision (whole numbers as integers, dates YYYY-MM-DD); other sheets' blank numbers stay blank |
| POST | /data/upload | Load an Excel workbook into the session (source = excel) |
| PUT | /data/sheets | Edit the session Excel (409 if the database is shown) |
| POST | /data/clear | Empty the session |
| POST | /ai/ask {question, page, history} | Claude with tools over the fleet and lease finance |
| POST | /report | Management briefing |
| GET/POST | /market/upload, status, report, operators, operator, lessor, types, type, settings, export; POST /market/insights | Market Intelligence |
| GET | /finance/methods (since 8480c71 `financial/__init__.py` runs the method discovery at package import, so `fin.methods()` stays the function: before, the first finance run bound the sub-package `methods` over it and this route raised — an order-dependent failure of `test_api`), /finance/status, /finance/cashflows (lease_id/lease, asset_id/asset, from, to), /finance/consistency, /finance/notifications, /finance/reconciliation, /finance/reminders, /finance/leases | Finance |
| GET | /finance/cashflows/assets | Asset picker of the cash flow by asset: `[{kind AIRCRAFT\|ENGINE\|APU, id, label, lease_ids, first_month, last_month, has_status}]`; `[]` with no dataset or no Leases / Event_Costs (§B5.15, backend e82fdb1) |
| GET | /finance/cashflows/asset?asset&kind&mode&from&to&rates | Cash flow of one aircraft (its own rates + the engines / APU installed on it) or one engine / APU. `asset` required; `kind` AIRCRAFT / ENGINE / APU (any case, blank = guessed; else 400 "kind must be AIRCRAFT, ENGINE or APU"); `mode` performed / projection / combined (default combined; else 400 "mode must be performed, projection or combined"); `from` / `to` YYYY-MM or YYYY-MM-DD (else 400 "from must be YYYY-MM or YYYY-MM-DD" / "to …"); `rates` = comma-separated rate labels to show (blank = all). → `{asset, kind, mode, status_month, last_utilisation_month, lease_ids, rates, hidden_rates, lines, visits, totals, utilisation, end_of_lease, missing_status, skipped, issues}` (§B5.15; `hidden_rates`, `utilisation`, `end_of_lease` since backend 8480c71; month totals cover every rate, also hidden ones). Reads the session dataset, so database mode works the same; the three mode runs are cached on the finance result |
| GET | /finance/cashflows/asset/export?…&format=xlsx\|csv | The same cash flow as a file (default xlsx; else 400 "format must be xlsx or csv"): xlsx sheets "Cash flow", "Visits", "End of lease", "Lines" in screen words (since 8480c71; before "Cash flow" + "Lines"), csv = the lines; attachment `cashflow_<asset>_<mode>.xlsx/.csv` (§B5.15) |
| PUT/DELETE | /finance/leases/{id} | Edit / delete a lease |
| GET | /export/{name} | Excel exports and the guide files (sample, template, presentation) |

### B6.3 `api/db_routes.py`

| Method | Path | Purpose |
|---|---|---|
| GET | /db/status, /db/sheets, /db/export, /db/audit | Database state, sheets, "Download everything (Excel)", audit |
| POST | /db/open, /db/start, /db/load | Open / start (empty or from the session) / load into the session |
| POST | /db/preview, /db/preview-excel {sheets} | Preview a save (all sheets, or chosen sheets of the session Excel) |
| POST | /db/save {resolutions, name, load, keep_view} | Save the previewed changes |
| POST | /db/erase {password} | Erase everything; 403 on a wrong login password. [code ≠ doc: Part A §2 and §8 say typed "ERASE" / `{confirm:"ERASE"}`; since abe594c the route requires the login password, checked with Supabase Auth. The store method still checks the word internally.] |
| POST | /data/source | Switch database ↔ excel |
| GET | /db/table/{sheet} | Rows of one sheet: `{sheet, key, keys, columns, enums, total, rows: [{_key, …columns}]}` plus `numeric` (sorted column names) for sheets in `NUMERIC_COLUMNS` (Event_Costs). `enums` = static lists + the tenant's `_Lists` + the method registry; for Event_Costs also `Event_ID` = the tenant's Events `Event_ID` values (unique, sheet order; only when Events has any). A later table whose migration has not run reads as empty |
| POST/PUT/DELETE | /db/table/{sheet}/row | Add / edit (a key change renames) / delete one row. Text typed in a numeric column is stored as a number (§B3.1). Saving to a later table whose migration has not run → error "<Sheet> needs a one-time database update: run supabase/migrations/<file> in the Supabase SQL editor." Since backend 16f440f a POST / PUT on Fleet, Unit_Movements, Components or Thrust_Map (sheet name in any case) then runs `sync_components` (§B3.2 Components) and adds `components: {added: [ids], updated: [ids]}` to the answer; a sync failure leaves the row saved and adds `components_error` (the delete does not sync). Tests `tests/store/test_components_sync.py`: a Fleet row ZZ-FAK (ZZ320, LH QX1001, RH QX1002, APU QA9001; Thrust_Map ZZ320 → V2527-A5) adds the three (ENGINE LH / RH, APU APU, Installed_On_Tail ZZ-FAK); a Unit_Movements row QX7777 ZZ-FAK RHENG from 2020-01-01 adds QX7777 ENGINE RH on ZZ-FAK; a typed Unit_Type "TYPED-X" stays. Since backend 379c565 the rows sync_components writes are worked out by `components_changes(rows, today)` (plain rows, also used on the rows a replacement is about to save). Since 379c565 a POST / PUT on MR_Opening_Balances or MR_Ledger whose row has `Event_ID` and the `Lease_ID` of a lease in the database must name a rate of that lease (`_check_balance_row`, §B5.19): else 400 "<event>[ <unit>] is not a rate of lease <id>. Pick one of its rates: <labels>." (test: "PRSV E77 is not a rate of lease L-RPL. Pick one of its rates: PRSV · LH E1, RH E9, PRSV · LH E1, PRSV · RH E9."; an all-units rate's covered unit E9 is accepted). Both routes take `?reload=false` (frontend `dbAddRow` / `dbUpdateRow` send it for all but the last of several writes) |
| POST | /db/components/sync | Backend 16f440f: runs `sync_components` now → `{ok: true, added: [Component_ID], updated: [Component_ID]}` (one upsert, reason "components follow fleet / installations", only when something changed). Called by the Lease Manager once when a database is open (frontend b9afc5f, §B7.5) |
| DELETE | /db/table/{sheet}/rows | Erase this tab (every row of one sheet) |
| GET | /db/rates/{lease} | Rate cards per event and unit (matrix by year, `rate_from` per year, applied, revisions, covers, LLP fields, running and history from the forecast; §B5.13). Since backend e87ecfa it also reads Fleet, Components and Events; each card has `label`, `adjustment.mode`, `rate_charged_now`, `charged_by_year`, `charged_source` and, from the forecast (`charged_from_lines`; the all-units card without the units that have their own card), `running`, `history`, `charged_by_unit_year`. Since backend 379c565 each card also has `rate_window_fields`: `charge_from`, `rate_end` (YYYY-MM-DD or null), `paused` [{from, to}], `type_change` {date, to} or null, `type_change_text` ("Changes from 1 Jul 2026 to EOL") or null, `eol_to_reserve` (bool), `eol_paid` {amount, date} or null |
| POST | /db/rates/{lease}/event | Edit a rate in place: editable columns (Payment_Type, Method, Basis, Rate, Rate_Start_Date, Escalation_Pct, Escalation_Date, Escalation_Frequency, Reimbursable, Reimbursement_Cap, Delivery_Condition, EOL_Direction, Adjustment_Method, Adjustment_Date; since backend 379c565 also Charge_From_Date, Rate_End_Date) + Params keys reimbursement, event_cost, event_cost_escalation_pct, event_cost_date, lessor_contribution, lessor_contribution_escalated, ratio_lookup, initial_ratio, running_rate, running_rate_date, llp_source, llp_reserve, stub_pct, llp_escalation (since 379c565 also type_change_date, type_change_to, eol_to_reserve, eol_paid_amount, eol_paid_date) |
| POST | /db/rates/{lease}/payment-type?reload=true {event_id, unit_id?, change_date: "YYYY-MM-DD" \| null, to: "MR" \| "EOL", eol_to_reserve?: bool, eol_paid_amount?: number \| null, eol_paid_date?: date \| null} | Backend 379c565 (§B5.19): writes the Params of every Lease_Events row of the rate (all periods; rate found by `_same_rate`, 404 "No such rate.") in one change (`put_rate_table` with links only). Only the keys sent change: `change_date` a date → `type_change_date` / `type_change_to`, null → both removed; `eol_to_reserve` true (also "true", "yes", "Yes", 1) → stored true, else removed; `eol_paid_amount` + `eol_paid_date` both → stored (amount commas removed), both blank → removed. 400: "change_date must be a date (YYYY-MM-DD)."; 'to must be "MR" or "EOL".'; "This rate is already <MR\|EOL>."; change date ≤ delivery or > redelivery → "The change date must be after delivery and by redelivery (<D Mon YYYY> to <D Mon YYYY>)."; to EOL with a row without Delivery_Condition → "Enter the delivery condition first (EOL needs it)."; one of amount / date only → "EOL paid: enter both the amount and the date (or neither)."; "EOL paid: the amount must be a number."; "EOL paid: the date must be a date (YYYY-MM-DD).". → the store answer + `type_change`, `type_change_text`, `eol_to_reserve`, `eol_paid`; then reload. Test: PRSV E1 to EOL from 2026-07-01 with eol_to_reserve → "Changes from 1 Jul 2026 to EOL", last MR_ACCRUAL month 2026-06; `{change_date: null, eol_to_reserve: false}` → `type_change` null, `eol_to_reserve` false |
| POST | /db/rates/{lease}/setting {mode monthly \| annual_reconciliation} | Rate adjustment (`annual_reconciliation` = ANNUAL_TRUE_UP, §B5.6). This route and `POST …/event` find the rate with ids compared trimmed (`_same_rate`, `_txt_id`: blank / "nan" / "none" = "") since e87ecfa; 404 "No such rate." |
| POST | /db/rates/{lease}/escalation {year, pct, onward} | One year's or "from year on" escalation; pct null removes it |
| DELETE | /db/rates/{lease}/event?event_id&unit_id&drop_tables&dry_run (also /db/rates/{lease}/setting, same parameters) | Backend e87ecfa (store `delete_rate`, alignment item 7): ONE write (one audit entry) removes the rate's Lease_Events rows (every period) and Rate_History rows, and with `drop_tables=true` the Rate_Tables rows of the tables (Rate_Table_ID of those rows) that no other Lease_Events / Rate_History row of any lease uses. Ids compared trimmed (a stored Unit_ID "nan" / "none" = blank = all units). → `{ok, removed: {lease_events: n, rate_history: n, rate_tables: [ids]}}`; `dry_run=true` → the same with `dry_run: true`, nothing written. 404 "No rate <event>[ <unit>] on lease <lease>.". Test `test_delete_rate_one_change_trimmed_ids_and_unused_tables`: PRSV "V81003 " (two periods, T-PRSV-A and T-SHARED; Rate_History T-PRSV-B and 251) → removed {2, 2, [T-PRSV-A, T-PRSV-B]} (T-SHARED stays, V81005 uses it); again → 404; `/setting` for V81005 without drop_tables → rate_tables []. Before e87ecfa: two writes, untrimmed ids, no `drop_tables` (the frontend of 1077b95 removed unused tables itself, §B7.5) |
| POST | /db/rate-table | Save a whole rate table + the Lease_Events / Rate_History row that uses it, in one change |
| POST | /db/leases/{lease}/rename {new_id} | Rename a Lease_ID everywhere (sheets, table IDs `<id>-…`, documents) |
| POST | /db/leases/{lease}/rent-steps?reload=true, body `{date, rent, currency?, esc_pct?, esc_date?, esc_freq?, reason = "Amendment", notes?}` | The rent changes from a date: split the Lease_Periods period containing it (first day = update that period), renumber, shift later Period_No of Lease_Events / Rate_History, copy the split period's Lease_Events rows to the new part; a lease with no rent writes the Fleet record's rent into Period 1 (§B5.8.1). 404 unknown lease; 400 bad date, negative rent, no delivery / redelivery dates, date outside the lease |
| DELETE | /db/leases/{lease}/rent-steps/{period_no}?reload=true | Remove a rent step: the period joins the one before it; its Lease_Events rows move to that period unless it has its own row for the event / unit, and its Rate_History rows move to that period; later Period_No move down by 1 (§B5.8.1). 400 for period 1 or a number beyond the last period. Since frontend 5c40a3b the screens use the period routes below instead (`api.rentStepDelete` is no longer called) |
| POST | /db/leases/{lease}/periods?reload=true {start, end, rent, currency?, esc_pct?, esc_date?, esc_freq?, reason?, notes?} | Backend 379c565 ("+ Add rent period", plan §2): body fields → Lease_Periods Period_Start, Period_End, Monthly_Rent, Currency, Rent_Escalation_Pct, Rent_Escalation_Date, Escalation_Frequency, Reason (default "Extension"), Notes ("" → null). Periods are renumbered 1…n by start date (`_write_periods`, later Period_No of Lease_Events / Rate_History shift up); → `period_no` of the new one. 400: "Enter the monthly rent of the period."; "<start\|end\|esc_date> must be a date (YYYY-MM-DD)."; "A rent period needs a start and an end date."; "The period must end on or after its start."; "The rent cannot be negative."; "The period must be inside the lease (<D Mon YYYY> to <D Mon YYYY>)."; overlap → "Overlaps Period <n> (<D Mon YYYY> – <D Mon YYYY>). Shorten Period <n> first, or use Rent changes from a date." |
| PUT | /db/leases/{lease}/periods/{period_no}?reload=true (same body) | Edit a period; only the fields sent change. 404 "Lease <id> has no Period <n>."; a start that changes the order → "Period <n> must stay after Period <n−1> and before Period <n+1>." (a middle period) or "Period <n> cannot move past another period."; then the checks above |
| DELETE | /db/leases/{lease}/periods/{period_no}?dry_run&reload=true | Delete a period: the Lease_Events and Rate_History rows with that Period_No go with it; later periods renumber. → `removed {period {period_no, start, end}, rates [{event_id, unit_id}], rate_history [{event_id, unit_id, effective_from}]}`; `dry_run=true` lists it, nothing written. 404 as above; 400 "A lease keeps at least one rent period.". Route test: Period 1 shortened to 31 Dec 2026, Period 2 2027 at 260,000.00 with 2 % on 1 Jul 2027 → RENT Dec 2026 250,000.00, Jan 2027 260,000.00, Aug 2027 265,200.00; deleting Period 2 removes its PRSV E1 rate |
| POST | /db/leases/{lease}/record-from?reload=true {date: "YYYY-MM-DD" \| null} | Backend 379c565: sets Leases.Record_From (§B3.4, §B5.19). 404 "Lease <id> not found."; 400 "date must be a date (YYYY-MM-DD)." / "Record from must be inside the lease (<D Mon YYYY> to <D Mon YYYY>).". → the store answer + `record_from`, `balances_before` [{event_id, unit_id, as_of, balance}] (the lease's MR_Opening_Balances dated before it) and `text` "Recorded from <D Mon YYYY>" or "Recorded from delivery" |
| POST | /db/leases/{lease}/replace-unit?reload=true {position LH\|RH\|APU, old_unit?, new_unit, date, removal_date?, removed_tsn?, removed_csn?, installed_tsn?, installed_csn?, notes?, rate_mode "same"\|"new", new_rate?, opening_balance?, carry_balance?, carry_amounts?, close_balance?, dry_run?} | Backend 379c565 (Overview → Replace engine / APU; rules, texts and errors §B5.19): reads Leases, Fleet, Unit_Movements, Lease_Events, Rate_History, Rate_Tables, Components, Events, MR_Opening_Balances, MR_Ledger, Thrust_Map; builds the rows (`plan_replacement`); runs the forecast on the session data with the planned sheets replaced (`_simulate`, only when the session shows the saved database) to read the old unit's balances at the removal month end; adds the carry rows (`add_carry`), the "stays" lines and the Components rows (`components_changes`); writes everything in ONE change with `apply_rows` (action "replace unit"). → `{ok, dry_run, summary {…, texts}, changes, report}`; not dry → then reload. 404 unknown lease; 400 with the text of the check; "carry_amounts: each amount must be a number." |
| GET | /db/reserves/{lease}?as_of&last_invoice | Reserve per event: entered balance, claims, balance at today / last invoice / a date, next projected claim. Items are keyed by (Event_ID, Unit_ID) from the lease's non-EOL Lease_Events rows (plus claims in MR_Ledger); `balance_now` / `projected_claims` hold one entry per forecast unit. The all-units item (blank Unit_ID) leaves out the units that have their own item for the same event (backend 5376249), so an own-rate engine shows only on its own line. Since backend e87ecfa: each item has `label` (§B5.18) and each `balance_now` entry its `label` (a unit of the all-units item: `rate_label(event, covered=[unit], others=…)`); an MR_Opening_Balances row or MR_Ledger claim goes to its own item, else to the all-units item when that item covers the unit now (`covered_now`; the entry then carries `unit_id`), else to **`orphans`** `[{event_id, unit_id, label, opening, claims}]` (no matching rate; listed apart, never in `items`). Ids compared trimmed. Test `test_reserves_labels_orphans_and_move`: LLP all-units "LLP · RH V81005 (other units)" holds the V81005 balance 538,439.00; PRSV blank 2,220,131.82 and PRSV V81090 2,180,057.35 are orphans (since 379c565 the test writes the orphan rows straight to the store, because the row route now refuses them with "… is not a rate of lease L-T"). Since backend 379c565: items come from every rate with a reserve — an MR row, or an EOL row that changes to MR or has `eol_to_reserve`; each item adds `payment_type`, `charge_from`, `rate_end`, `type_change`, `type_change_text`, `eol_to_reserve`; the answer adds `record_from` (YYYY-MM-DD or null). Route test after a carried replacement: E1 `rate_end` 2026-03-14 with `balance_now` 0.00, E2 `charge_from` 2026-03-15 with 499,720.00 |
| POST | /db/reserves/{lease}/carry?reload=true {event_id, from_unit, to_unit, date, amount?, dry_run?} | Backend 379c565, "Carry balance to…" (§B5.19): the from-unit's balance at the close of the date (`balance_at` on the session's forecast lines, or `amount` when sent) moves to the to-unit: two MR_Opening_Balances rows in one change (`apply_rows`, action "carry balance"), currency = the rate's, else the lease's. 400: "date must be a date (YYYY-MM-DD)."; "event_id, from_unit and to_unit are required."; same unit → "Pick another unit to carry the balance to."; either unit not a rate of the lease → the `check_rate_key` text ("balance"); "amount must be a number."; unknown balance → "The <e> balance of <from> on <D Mon YYYY> is not known — open the database (or type the amount)."; zero → "Nothing to carry: the <e> balance of <from> on <D Mon YYYY> is 0.00."; 404 "Lease <id> not found.". → `{ok, dry_run, summary {event_id, from_unit, to_unit, date, amount, to_balance_before, to_balance_after, text "<amount> from <from> → <to> on <D Mon YYYY>"}, changes, report}` |
| POST | /db/reserves/{lease}/orphans/move {event_id, unit_id, as_of, to_event_id, to_unit_id, dry_run?} | Backend e87ecfa (store `move_opening_balance`): re-keys one MR_Opening_Balances row (same lease, event, unit, As_Of day) to a rate of the lease in one change; Notes get "moved from <event>[ <unit>]". 400 "as_of is required (the balance date).", "to_event_id is required.", "The balance is already on that rate."; 404 "No rate … on lease …" / "No balance <event>[ <unit>] on <date> for lease <lease>."; 409 "The rate … already has a balance on <date> — remove one first.". → `{ok, moved: {from, to}}`. Remove = the usual row delete |
| GET | /db/claims/check?lease_id&event_id&date&amount&unit_id&currency&invoice&contribution&reference&old_reference | Claim check before saving (reads only, §B5.12); 404 "Lease <id> not found." See below |
| GET | /db/provisions/{lease} | Provisions, reductions to date, replaced engines, installations |
| POST | /db/movements/read, /db/movements/save | Installations file for provisions. Since e87ecfa the reader also returns Installed_TSN / Installed_CSN / Removed_TSN / Removed_CSN (§B8); since 16f440f `/save` also runs `sync_components` (`components` in the answer) |
| GET | /db/movements/template | Backend e87ecfa: `installations_sample.xlsx`, sheet Unit_Movements, every Unit_Movements column, two fictional rows (V10001 TS-ABC LH from 2024-03-15, Part_No V2527-A5, Installed_TSN "35120:00", Installed_CSN 16020, Notes "Example — replace"; V10002 TS-ABC RH 2021-06-02 → 2024-03-14, "28010:30" / 13100 → "33250:15" / 15400) |
| POST | /contracts/read (file, amendment, lease_id), /contracts/apply | Claude reads a contract → proposal → apply; the file is kept. Since backend 86031b5 (`store/contract_extract.py`) the structured-output schema sent to the API is `API_SCHEMA = _api_schema(SCHEMA)`: the API allows at most 16 optional (union-typed) parameters per schema and SCHEMA has about 40, so every nullable field is sent as a plain string — a number as `{"type": "string", "description": "number, digits only (e.g. 251.5); empty string when not stated"}`, a boolean as the enum "yes" / "no" / "", an enum as its values without null plus "" — and the prompt says a value not stated is an empty string (before: null). The answer is turned back with `_decode(answer, SCHEMA)`: "" / spaces → None; numbers via `_num` (commas removed, then every character except digits, ".", "-" removed; "245,000.00" → 245000.0, "3.5%" → 3.5; unreadable → None); "yes" / "no" → true / false; other strings trimmed; objects and arrays recursively. Test `tests/store/test_extraction_schema_limits.py`: `API_SCHEMA` and every upper-case object schema of `store/extract.py` have ≤ 16 union types; the decode example `{"Monthly_Rent": "245,000.00", "MSN": "", "Rent_Escalation_Frequency": ""}` → 245000.0 / None / None, event Rate "251", Reimbursable "yes", Escalation_Pct "3.5%" → 251.0, true, 3.5, table row Ratio "1.5", Derate "" , Rate "189.21" → 1.5, None, 189.21 |
| POST/GET/DELETE | /documents, /documents/{id}/file, /documents/{id}, /documents/{id}/extract, /documents/{id}/lines, /approval-preview, /approve, /reject | Documents and invoice workflow (Part A §7.1). Since backend 8480c71 `POST /documents/{id}/lines` (`save_invoice_lines`) refuses with 409 "Lines of this invoice are already approved." once any line is approved |
| GET | /documents?kind&invoice_no&doc_type&category&from&to&status | Every document (database + this session). Filters (8480c71, plan §8, for the Documents Contracts / Invoices tabs): `kind` Contract / Invoice / Statement / Other (any case; else 400 "kind must be Contract, Invoice, Statement, Other."); `invoice_no` (contains); `doc_type` invoice / credit_note / debit_note (else 400 "doc_type must be invoice, credit_note or debit_note."); `category` rent / maintenance / claims; `from` / `to` YYYY-MM (the invoice's months overlap); `status` board or stored status (an invalid category / from / to / status → 400 "Invalid <key>: <value>."). Invoices carry `doc_type`, `doc_type_label`, `refers_to`, `categories`, `month_from`, `month_to`, `board_status`. No filter → the full list (invoices enriched). Test `test_documents_filters`: a contract, INV-0001 (maintenance, Oct), INV-0002 (rent, Nov, approved with difference), CN-0003 (credit note refers INV-0001) → kind=Contract → [contract]; kind=invoice → the three; invoice_no=CN → [CN-0003]; doc_type=credit_note → [CN-0003]; category=rent → [INV-0002]; from=2026-11&to=2026-12 → [INV-0002]; to=2026-10 → [INV-0001, CN-0003]; status=to_review → [INV-0001, CN-0003]; kind=Fax, doc_type=receipt, category=fuel, from=2026-13, status=lost → 400. Since backend fd2fa77 `status=awaiting_invoice` → 400 "status awaiting_invoice is a board cell status (a month with no invoice yet), not an invoice: open Invoice Controlling to see the awaiting months." |
| GET/POST | /notifications?today&days&include_dismissed, /notifications/{id}/read, /notifications/{id}/dismiss | Notifications: stored + computed (Track A) + since 8480c71 the Invoice Controlling reminders `invoice_not_received` / `month_close_due` (§B5.17), which keep the keys category, month, close_date, not_received, to_review and are de-duplicated by `id` (other kinds by kind + lease + asset + due date) |
| GET | /db/invoice-control/{lease_id}?category&from&to | Invoice Controlling grid of one lease (8480c71, §B5.16): `{lease_id, category, idle, asset_id, currency, status_month, control_from, threshold, columns, rows: [{month, cells: {rate_label: cell}, totals, before_control}], other_lines, documents, issues}` (`control_from` / `before_control` since fd2fa77). `category` rent / maintenance (default) / claims (else 400 "category must be rent, maintenance or claims."); `from` / `to` any month `parse_month` reads (since fd2fa77; else 400 "from: '<v>' is not a month — use YYYY-MM (e.g. 2026-10); also accepted: Oct 2026, October 2026, 10/2026, Oct-26."); unknown lease 404 "Lease <id> not found."; no finance sheets → `idle` true. Reads the database's Invoice_Lines, else the opened workbook's |
| POST | /db/invoice-control/upload (form: file, lease_id?, month?, category?) | Upload an invoice from anywhere: Claude reads it with the rate candidates of every lease (or of the given lease) and detects lessor, asset, month(s), category, document type; the lease is found from the asset + month (§B5.16); the lines are matched and saved pending. → `{doc_id, status, category, month, file_name, model, warnings, invoice_no, invoice_date, lessor, currency, total_amount, lease_id, asset_id, doc_type, refers_to, needs_lease, lease_candidates, lease_reason, detected {lessor, asset_ref, lease_id, category, doc_type, refers_to_invoice_no}, lines, cells}`; each line = the line view (`doc_id, invoice_no, line_no, status, amount, description, line_type, month, quantity, quantity_unit, rate, currency, rate_label, event_id, unit_id, assigned, confidence, match_note, notes`) + `doc_type, role, role_note, cell {category, month, rate_label} or null, matched`; `cells` = the grid cells the lines land in (with category, month, rate_label). Not sure of the lease → `needs_lease` true with `lease_candidates`. Errors: 400 empty file / bad month / category, 413 "File too large (max 25 MB).", 409 "no database: Invoice Controlling saves invoices in the database — save or open it first.", 415 "Only PDF (or PNG/JPEG) invoices can be read.", 503 without the AI key / 502 reading failed (the document is not kept). Since backend fd2fa77: the same bytes again → 409 `{message "Already uploaded on <D Mon YYYY> as <invoice no.>.", doc_id, invoice_no, uploaded_at, duplicate_file: true}` (not read again); a read failure's text ends " — or enter the lines by hand (POST /db/invoice-control/documents/manual)."; a note referring to a known invoice takes its lease (`lease_reason` "refers to invoice <no.>"); the line view adds `category, split_from, decision_note, checks, needs`; claims cells carry `claim_check` (§B5.16 "Review fixes") |
| POST | /db/invoice-control/{lease_id}/upload (form: file, category = maintenance, month?) | The same with the lease given (409 when the lease has no rates or rent) |
| POST | /db/invoice-control/documents/{doc_id}/lease {lease_id, month?, category?} | The user picks the lease of an uploaded invoice: its lines are matched to that lease's rates (no new AI call); 400 without lease_id; 409 when a line is already approved or the lease has no rates / rent. → as the upload, `lease_reason` "lease chosen" |
| GET | /db/invoice-control/documents/{doc_id} | Review of one invoice: `{document (+ board_status), file_url "/db/invoice-control/documents/<id>/file", lease_id, asset_id, category, needs_lease, lease_candidates, lines, cells}` (409 without a database) |
| GET | /db/invoice-control/documents/{doc_id}/file | The stored file, inline (`Content-Disposition: inline; filename="…"`); another user gets 404 |
| POST | /db/invoice-control/{lease_id}/assign {doc_id, line_no, rate_label?, month?, confirm?} | Assign one line to a rate or "Rent" and a month → `{doc_id, status, line, cells, checks, needs_confirmation, learned}` (`checks` / `needs_confirmation` since fd2fa77; `learned` = `{wording, event_id}` when the line's wording was taught as another name of the event, else null — backend 16f440f, §B5.16). Since fd2fa77 `rate_label` may be left out to change only the month (the line keeps its rate; a Rent line → "Rent"; none → 400 "rate_label is required: the line has no rate yet."); an other charge → 422 "Line <n> is an other charge ('<description>'): interest, fees and taxes never count as rent or maintenance reserves — leave it as other or reject it."; `confirm: true` confirms the confirm-type checks at once. 400 when doc_id / line_no is missing ("doc_id and line_no are required."), the lease has no such rate ("Lease <id> has no rate '<label>'.") or no month is known ("month is required (YYYY-MM): the line has none."); 404 line / invoice not on the lease; 409 approved line |
| POST | /db/invoice-control/{lease_id}/decide?reload=true {doc_id, line_nos: [..] \| "all", decision: approve \| approve_over_limit \| approve_additional \| reject \| reject_duplicate \| reopen, reason?, confirm?} | Decide lines (§B5.16) → `{doc_id, decision, status, skipped, line_nos, lines, replaced: [{doc_id, line_no}], ledger, balances, cells}`; approved MR lines posted to MR_Ledger; then the session reloads (`_after_edit`). Since fd2fa77: lines with open checks are held (named line → 409 `{message, line_no, checks}`; "all" → listed in `skipped`, 409 when nothing else is left); approve_over_limit needs a reason (400 "A reason is required to approve over the limit."); reopen needs a reason and takes the postings back; `balances[]` carry `before`, `after`, `change`, `source` ("cash flow" / "ledger") |
| POST | /db/invoice-control/{lease_id}/split {doc_id, line_no, parts: [{rate_label, amount, quantity?, month?}]} | Since fd2fa77: split one pending line across rates (§B5.16) → `{doc_id, status, split_from, lines, cells}`. 400 "doc_id, line_no and at least two parts are required." / "each part must be {rate_label, amount, quantity?}." / "Part <i>: lease <id> has no rate '<label>'." / "Part <i>: amount must be a number." / "Part <i>: quantity must be a number." / "Part <i>: month is required (the line has none)." / "Line <n> has no amount to split." / "The parts add up to <sum>; the line is <amount>."; 404 "Line <n> not found on this invoice."; 409 no rates / rent, or the line is approved |
| POST | /db/invoice-control/documents/manual {header, lines} | Since fd2fa77: enter an invoice by hand (§B5.16) → the upload answer + `entered_by_hand: true`. 400 on a missing invoice_no, empty lines, bad doc_type, line_type, amount or month; 409 when the given lease has no rates or rent |
| GET | /db/invoice-control/inbox | Since fd2fa77: invoices waiting for a lease → `{invoices: [invoice row + lease_candidates, lease_reason, review_url], total}`; without a database `{invoices: [], total: 0}`. Pick the lease with `POST …/documents/{doc_id}/lease` |
| GET | /db/invoice-control/invoices?category&lease_id&asset&lessor&from&to&status&min_amount&max_amount&invoice_no&text&doc_type | Find invoices across leases, newest first → `{invoices, total, filters}` (row keys §B5.16); an invalid value → 400 "invalid filter value: <keys>."; since fd2fa77 `status=awaiting_invoice` → 400 (the text of `GET /documents`) |
| POST | /db/invoice-control/search/parse {text} | A description → `{filters, model}` (the keys of the route above, validated; never a query); 400 "text is required."; 503 without the AI key |
| GET | /db/invoice-control/close-estimates?month&format&today | "Estimates for close" across leases → `{month, close_date, lines, totals, approved_with_difference, difference_totals}` (§B5.17; the last two and `direction` since fd2fa77); `month` default = the month closing next from `today` (default the server date; bad → 400 "today must be YYYY-MM-DD."); `format` xlsx / csv → attachment `estimates_for_close_<YYYY-MM>`; else 400 "format must be xlsx or csv." |
| POST | /claims/read | Claude reads a claim invoice |
| GET/POST | /db/utilisation/template, /read (file, sheet), /save {rows, update_status} | Utilisation upload |
| GET/POST | /db/derate/template, /read, /save | Derate upload |
| GET/POST | /db/engines/template, /read, /save; GET /db/engines/locations | Engines log |
| GET/POST | /db/llp-catalog/template, /read (engine_type), /save | LLP catalogue (merges price years into Price_History) |
| GET/POST | /db/thrust-map/template, /read, /save | Thrust map |
| GET/POST | /db/llp-registry/template, /read (unit_id), /save {rows, replace = true} → {saved, removed} | LLP registry. Since e87ecfa the template has every LLP_Registry column (§B8) and `/read` takes Unit_Kind (blank = ENGINE) and Counter (blank = FC) |

**`GET /db/claims/check`** (backend a45e236) gathers the inputs of `check_claim` (§B5.12):
- **Rate:** the Lease_Events rows of the lease and event whose `Unit_ID` is `unit_id` or blank;
  the exact unit row wins, else the first.
- **Other claims:** MR_Ledger rows of the same lease / event / unit (or blank unit) with
  `Type` = Claim, except the row whose `Reference` = `old_reference` (the claim being edited).
- **Balance at the claim date** (from the session's finance result; unknown if there is none):
  the last `MR_BALANCE` line before the claim month (0 if none) + the claim month's
  `MR_ACCRUAL` × day of the claim date / days in the month − Σ |`Amount`| of the other claims
  (above) dated in the same month and before the claim date (`Date < date[:10]`), each with a
  readable number (claims are stored as positive amounts, so they lower the balance before;
  backend bd38a52 — before it they were added as stored, and any unreadable amount dropped the
  whole term).
- **Visits:** projected events from the projection (`Event_ID` = event, or every `LLP_*` when the
  event is `LLP`; `Unit_ID` = unit_id, else `Tail` = the lease's `Asset_ID`; start = `Date`,
  back = `Return_Date`), plus Event_History rows with the same Event_ID and `Unit_ID` = unit_id
  (else the tail); back = `Return_Date`, else `Date`.
- Errors in reading the finance result or the projection are ignored (balance / projected
  visits stay unknown).

## B7. Screens (`fleet-forecast-ui`)

### B7.1 Shell
- **Navigation groups:**
  - Monitor: Overview, Current Fleet Status, Fleet, Utilisation, Notifications.
  - Planning: SV Dashboard, Event Log.
  - Assets: Aircraft Detail, Powerplant (Engines & APUs, LLP Status), Lease Manager, Cash Flows.
  - Analyst: Ask Claude, Market Intelligence.
  - Data: Excel Database, My Database, Export, Guide & Templates.
  - `/contracts`, `/leases` and `/documents` redirect to Lease Manager (`/data-editor`).
- **Sidebar badge:** "Opening my database…" / "Showing Excel · <name>" / "My database · <updated
  date>" / "Session only — nothing saved".
- **Source switch** (Overview only): "Showing my database" / "Showing the Excel file".
- **Assistant:** a discreet header button (⌘J) opens the side panel. It knows the page and the
  lease, and offers suggestions.
- **Header, right side** (`AppShell.tsx`, frontend 30c95bc), in this order: **"Upload invoice"**
  (`GlobalUploadInvoice`, not in mock mode), the assistant button, the notification bell (not in
  mock mode). "Upload invoice" is an outline button (file-up icon; the word shows from the md
  width up; hover title = `IC_HINTS.upload`), shown only when `GET /db/status` says
  `has_database`; flow in §B7.8.
- **Database settings:**
  - Shows the updated date, the as-of date and the row counts.
  - "Download everything (Excel)".
  - "Erase everything" opens a password dialog: "Your login password", with the text "All rows and
    files in your database. Cannot be undone. Download everything (Excel) first if you may need
    it."

### B7.2 Monitor / Planning / Assets
- **Overview:** "Live total fleet", "Aircraft in service", aircraft by family, spare engines,
  "Spare APUs".
- **Current Fleet Status, Fleet, Utilisation:** TSN/CSN monitor, active fleet as of a date,
  forward and actual utilisation.
- **SV Dashboard, Event Log:** projected visits with trigger and reason text, position and family
  filters.
  - Shared table `EventTable` columns: Due date, Back in service, Tail, Position, Unit, (Kind),
    Family, Category, Event, Reason.
  - **Back in service** (TAT): `returnDate` followed by "· n d" (TAT days) when the event has a
    turnaround time, else "—". Header hover (title): "Due date + the event's turnaround time (TAT,
    days) from My Database → Events".
  - Event Log export (CSV / Excel) columns: Due, Back in service (blank when no TAT), TAT days (0 =
    none), Tail, Position, Unit, Kind, Type, Family, Category, Event, Reason.
- **Aircraft Detail, Powerplant:** per-unit next event.
- **LLP Status:** "Life-limited parts with consumed versus remaining cycles per part". Columns
  include Engine, Part, Limit, "Life (consumed ▸ remaining)" and "Projected date". It shows the
  prorated life used when proration is on. Empty state: "No parts match these filters."
- **Cash Flows:** rebuilt per asset (frontend 964445f) — full specification in §B7.7. It calls
  `GET /finance/cashflows/assets`, `/finance/cashflows/asset` and `/asset/export` (§B5.15); the
  old lease / asset / Tag page on `GET /finance/cashflows` is gone (the route itself stays, used
  by other screens).
- **Notifications:** bell and page. The bell (`NotificationBell`) is a link to `/notifications`
  with the unread count ("99+" above 99; aria-label "Notifications · <n> unread"); the list, texts
  and "Open" links are on the page. Since backend 8480c71 the list also holds the Invoice
  Controlling reminders `invoice_not_received` and `month_close_due`, severity warning (backend
  titles and messages §B5.17). Since frontend 30c95bc (`src/lib/db.ts`):
  - Kind words (`NOTIFICATION_KINDS`): … `invoice_pending_approval` "Invoice to approve",
    `invoice_not_received` "Invoice not received", `month_close_due` "Month close" (the others
    unchanged: off_lease_gap "Off-lease gap", escalation_due "Escalation due", adjustment_due
    "Adjustment due", redelivery_due "Redelivery due", period_ending "Period ending",
    invoice_difference "Invoice difference", consistency_error "Consistency error",
    rent_reduction "Rent reduction").
  - Text column (and the export's Title column) = `notificationText(n)`: for
    `invoice_not_received` "Invoice not received: <lease_id or —> <Rent | Maintenance reserves |
    Maintenance claims> <Mon YYYY of month, else due_date>"; for `month_close_due` "Month close
    <Mon YYYY> on <DD Mon YYYY of close_date, else due_date>: <not_received or 0> not received,
    <to_review or 0> to review"; every other kind its `title`. The backend `message` stays as
    the grey second line. Tests: "Invoice not received: L-T1 Maintenance reserves Oct 2026",
    "Invoice not received: L-T1 Rent Oct 2026", "Month close Nov 2026 on 7 Dec 2026: 4 not
    received, 2 to review" (since frontend 1077b95 the day has no leading zero; before it "07 Dec
    2026"). Since frontend 44d3b98 the backend `title` comes first: when it is not blank and not
    just the kind with "_" → " ", the Text column shows it as it is (tests: "Invoice not received:
    Maintenance reserves Oct 2026 · L-T1", "Claim not sent: Maintenance claims Oct 2026 · L-T1",
    "Invoices waiting for a lease (2)"); the texts above are the fallback for an item without a
    title.
  - Kind column (and the export's Kind) = `notificationKind(n)` since 44d3b98: reason
    `claim_not_sent` → "Claim not sent"; id `invoice_waiting_for_lease` or reason
    `waiting_for_lease` → "Waiting for a lease"; else the kind word above.
  - "Open" (`notificationTarget`): `invoice_pending_approval` with a doc_id →
    `/data-editor?tab=invoices&review=<doc_id>[&asset=<asset_id>][&lease=<lease_id>]` (the review
    drawer of §B7.8), without one → `/documents`; `invoice_not_received` →
    `/data-editor?tab=invoices&view=board[&asset][&lease][&cat=<category>][&from=<YYYY-MM>&to=<YYYY-MM>]`
    (that month only); `month_close_due` → `/data-editor?tab=invoices&view=close[&month=<YYYY-MM>]`;
    since 44d3b98 the inbox item (id `invoice_waiting_for_lease` or reason `waiting_for_lease`)
    → `/data-editor?tab=invoices&view=find` (Find invoices with its "Waiting for a lease" box,
    §B7.8), checked before the kind. Other kinds unchanged.
  - `AppNotification` gains the optional keys category, month, close_date, not_received,
    to_review; since 44d3b98 also `reason` (claim_not_sent | invoice_not_received |
    waiting_for_lease) and `count`.
- **Every table** has ExportMenu (CSV / Excel / PNG).

### B7.3 Data pages
- **Excel Database** ("Edit the Excel file uploaded in this session — assumptions, utilisation,
  any sheet — then re-run. Your saved database is not touched."):
  - Add row / Delete row / "Apply changes" ("Changes applied — forecast recalculated").
  - "Add to database" lets the user pick one or several tabs → preview → save, keeping the Excel
    shown.
  - When the database is shown: "Your saved database is shown right now." with a switch hint.
- **Guide & Templates:** downloads "Blank template", "Test database" and "Overview presentation"
  (PowerPoint), plus "Fill the tabs in this order" and "Two ways to work" (Session only / My
  database).

### B7.4 My Database (`/database`)
- **Subtitle:** "What applies to the whole fleet, the checks, and the database itself. Asset by
  asset: Lease Manager."
- **Panels:** "My database" (settings), "Fleet-wide tables", "Consistency · n".
- **Tabs, in order:** Fleet, Events, Unit Types, Event Links, LLP registry, LLP catalogue, Thrust
  map, Config, Settings, Lists, Utilisation, Derate, Engines location.
  - How the chips are built (`database.tsx`, frontend 0faff31): `[FLEET_TAB, ...fleetWideChips(all),
    UTIL_TAB, DERATE_TAB, ENGINES_TAB]`, where `all` = the sheet names from `GET /db/sheets` (else
    `KNOWN_SHEETS`) after `groupSheets`, and `fleetWideChips(all)` = the `FLEET_WIDE` names present
    in `all`, minus `DB_SUB_SHEETS`.
  - `FLEET_WIDE` (`src/lib/db.ts`) = Events, Event_Costs, Unit_Types, Event_Links, LLP_Registry,
    LLP_Catalog, Thrust_Map, Config, Accounting_Calendar (since frontend 30c95bc), Settings,
    _Lists. These sheets are never shown per asset in Lease Manager (`SHARED`).
  - `DB_SUB_SHEETS` = { Event_Costs, Accounting_Calendar (30c95bc) }: shown inside another tab,
    never as its own chip.
  - `EDITOR_GROUP_DEFS` "Assets" group: Fleet, Components, LLP_Registry, LLP_Catalog,
    Thrust_Map, Unit_Types, Events, Event_Costs, Event_Links; "Status" group: Unit_Status,
    Utilization, Config, Accounting_Calendar (30c95bc), Settings, _Lists.
- Column headers of the SheetEditor tables carry an ⓘ InfoTip when `COLUMN_HINTS` has a text for
  that sheet and column (list in §B7.6).
- Each upload tab (Utilisation, Derate, Engines location, LLP registry, LLP catalogue, Thrust map)
  has an ⓘ beside its upload / sample buttons (texts in §B7.6, "Upload tabs").
- **Sub-tabs (`SheetParts`, `src/components/db/SheetParts.tsx`, frontend 0faff31).** A row of
  small buttons (`role="tablist"`, each `role="tab"` with `aria-selected`; classes `rounded-md
  border px-3 py-1 text-xs font-medium`, selected `border-primary/60 bg-primary/10
  text-foreground`, others `border-border text-muted-foreground hover:text-foreground`). It opens
  on the first part. Under the buttons, when `PART_NOTE[sheet]` exists, one line
  (`text-xs text-muted-foreground`), then `<SheetEditor key={part} sheet={part} hasDb />`.
  - **Fleet:** parts `FLEET_PARTS` = [["Fleet", "Aircraft"], ["Components", "Engines & APUs"]]
    (the Fleet / Components sheets as the app reads them). Same look as before; the old
    `FleetOverview` component is replaced by SheetParts.
  - **Events:** parts `EVENT_PARTS` = [["Events", "Events"], ["Event_Costs", "Event costs"]].
    - "Events": the Events SheetEditor (as before).
    - "Event costs": the note "Cost of one shop visit. Used in Cash Flows at each projected
      visit, escalated to the visit year." and the Event_Costs SheetEditor (column hovers
      §B7.6; Event_ID pick-list from Events; Cost, Cost_Year, Escalation_Pct, Active_From_Year
      right-aligned number fields from `SHEET_SPEC.Event_Costs.numeric`). [Since backend e82fdb1
      the cost gives EVENT_COST lines in `GET /finance/cashflows/asset` (§B5.15) and drives MR
      claims (§B5.4); since frontend 964445f the Cash Flows page shows it ("Event costs out",
      Shop visits, §B7.7).]
    - Before the migration has run (live database) the table reads as empty ("No rows.") and
      saving shows the backend message naming `20261217000100_event_costs.sql`; a load error
      shows the backend's message in an alert.
  - `SHEET_SPEC.Event_Costs` (`src/lib/db.ts`): key Unit_Kind, Unit_Type, Event_ID,
    Active_From_Year; numeric Cost, Cost_Year, Escalation_Pct, Active_From_Year; columns
    Unit_Kind, Unit_Type, Event_ID, Cost, Currency, Cost_Year, Escalation_Pct, Active_From_Year,
    Notes.
  - **Config** (frontend 30c95bc): parts `CONFIG_PARTS` = [["Config", "Settings"],
    ["Accounting_Calendar", "Accounting calendar"]] (`SheetParts.tsx`; `database.tsx` renders
    `<SheetParts key="Config" parts={CONFIG_PARTS} />` for the Config chip).
    - "Settings": the Config SheetEditor. A row whose `Setting` is `Close_Working_Day` or
      `Close_Reminder_Working_Days` shows an ⓘ after the setting name in the table cell
      (`settingHint(sheet, setting)` → `SETTING_HINTS`, §B7.6; only on sheet Config).
    - "Accounting calendar": the note "Close date for a given month. Wins over Close_Working_Day
      for that month." (`PART_NOTE.Accounting_Calendar`) and the Accounting_Calendar SheetEditor
      (column hovers §B7.6). `SHEET_SPEC.Accounting_Calendar`: key Month; columns Month,
      Close_Date, Notes (no numeric column). Until migration 20261217000200 has run (live
      database) the table reads as empty.
- **Events / Unit Types / Event Links / Settings / Lists:** SheetEditor.
  - Driver and LLP Driver are pick-lists.
  - The LLP link event is chosen from that unit type's events.
- **Utilisation and Derate:**
  - "Download sample" → "Upload file" (choose the tab) → review: tab selector, "n rows", "Update TSN
    / CSN" (utilisation only), "Save into database".
  - Toast: "Saved into database · n rows · TSN/CSN updated on n status rows".
- **Engines location:**
  - Buttons: "Upload installations / removals", "Sample file".
  - Table:
    - Search "ESN or aircraft…".
    - Filters: engine ("All engines"), status ("On wing and removed").
    - Sorts: date / engine / aircraft / status.
    - Columns: ESN, Status (On wing / Removed), Aircraft ("from X" if removed), Position, Since,
      TSN, CSN.
  - Clicking an ESN shows its history: Aircraft, Position, Installed, Removed, TSN at removal, CSN
    at removal.
  - Empty state: "No installations or removals saved yet."
  - The Unit_Movements SheetEditor sits below.
- **LLP registry:**
  - Input "Engine / APU serial (if not in the file)", "Upload LLP status", "Sample file".
  - Checkbox, on by default: "This file is the full LLP list of X — remove their LLPs that are not
    in it (parts taken off since)".
  - Warnings: missing serial; "Not in your fleet:".
  - Toast: "Saved into database · n LLPs · n no longer installed removed".
- **LLP catalogue:**
  - Switch "Prorate LLP life by thrust" (Config LLP_Prorate_By_Aircraft), with an ⓘ after the label.
    Hint when on: "life used
    = cycles at each thrust ÷ that limit". Hint when off: "the limit for the thrust the engine runs
    at now applies".
  - Engine type input (offered from Unit Types; typing is still allowed), "Upload LLP list",
    "Sample file".
  - Columns: Engine type, P/N, Description, Thrust, Life limit (cycles), Catalogue price, Ccy,
    Year, Prices by year.
- **Thrust map:**
  - Add form:
    - Aircraft type (from the Fleet families).
    - Engine type (optional, "Any engine").
    - Thrust (suggestions 22K, 24K, 24.5K, 27K, 30K, 33K, 35K).
    - "Add".
  - Buttons: "Upload thrust map", "Sample file".
- **SheetEditor (shared):**
  - Search and "n of m".
  - "Erase this tab", with the confirm "Erase all n rows of X?".
  - Export.
  - "Add item": "Add one row"; rate sheets also offer "Paste rate table".
  - Per row: Edit / Delete.
  - Empty state: "No rows."
  - Linked fields (Lease_ID, Unit_ID, Event_ID…) are dropdowns from the user's own sheets plus
    "type another".
  - Amounts are formatted $/€ with separators.

### B7.5 Lease Manager (`/data-editor`)
- **Server not reachable:** when the database status request fails with a network error (not an
  API error), the page shows only the title "Lease Manager" and the message "Cannot reach the
  server — check your connection and reload. Your database is not affected." (8ed2787).
- **No database yet:** the start screen offers "Save to my database" / "Start my database".
- **Components follow Fleet** (frontend b9afc5f): when a database is open (`hasDb`), the page calls
  `api.componentsSync()` (`POST /db/components/sync`, §B6.3) once per visit; when it added or
  updated rows every query is refreshed; errors are ignored silently. [code note: the comment says
  "only fills blanks, never overwrites a typed value"; the backend also moves Installed_On_Tail /
  Position to the installation open today, §B3.2.]
- **Root:** `<div className="lm space-y-6">` (the `lm` class scopes the Lease Manager CSS, see
  "Visual polish" at the end of this section), then `PageHeader` "Lease Manager".
- **Filter bar** (`<div className="lm-bar flex flex-wrap items-end gap-3 rounded-xl border
  border-border bg-card px-4 py-3">`):
  - "Aircraft / engine / APU" select, grouped Aircraft / Spare engines / APUs / Leases without a
    fleet item.
  - A Lease select, when there is more than one lease.
  - "Add an asset" (since frontend 5c40a3b the guided form `AddAssetGuided.tsx`; before it
    `AddAssetDialog` in `SheetEditor.tsx`: Aircraft / Spare engine / APU first, then the Fleet
    fields, Date of manufacture after MSN, Aircraft_Family a dropdown with "+ New family"). Dialog
    "Add an asset":
    - Kind pills (radio group, aria-label "Asset kind"): "Aircraft" (default) / "Spare engine" /
      "Spare APU"; switching clears the form.
    - Aircraft: "Tail *" (upper-cased), "MSN", "Aircraft type" (placeholder "e.g. A320-214"),
      "Aircraft family" (placeholder "e.g. A320ceo"), "Delivery *" (date); then a table Position |
      Serial | Type (ⓘ "Blank: taken from the Thrust map.", placeholder "Thrust map") | TSN at
      installation | CSN at installation | Installed (date, shows the delivery date until typed),
      rows "LH engine", "RH engine", "APU" (aria-labels "<LH|RH|APU> serial / type / TSN / CSN /
      installed").
    - Spare engine / APU: "<Engine|APU> serial *", "<Engine|APU> type", "Delivery *", and the line
      "Spare <engine|APU>: no aircraft."
    - Problems (`assetProblem`, first wins, shown as "Needed: <problem>" in amber,
      `data-testid="asset-problem"`, once a tail / serial or delivery is typed; Save disabled):
      "Tail" / "Serial"; "<id> is already in the fleet" (any case); "Delivery date"; per filled
      unit: "<serial> is entered twice", "<LH engine|RH engine|APU>: installation date", "<…>: TSN /
      CSN must be numbers", "<serial> is on <tail or "another aircraft"> on that date" (`clashOf`).
    - Save (`assetWrites`, one request per row, `reload=false` on all but the last): aircraft →
      Fleet `{Tail, MSN (a number when only digits), Aircraft_Type, Aircraft_Family, Delivery_Date,
      Asset_Kind "Aircraft", LHENG_ESN / RHENG_ESN / APU_SN}` (Aircraft_Type is not a Fleet column of
      §B3.2; it is kept as an extra column), then Components `{Component_ID, Unit_Kind ENGINE|APU,
      Unit_Type}` for each unit with a type typed (update, else add), then one Unit_Movements row
      per unit `{Unit_ID, Tail, Position LH|RH|APU, Installed_Date (typed, else delivery),
      Removed_Date null, Installed_TSN, Installed_CSN}`. Spare → Fleet `{Tail = serial, Asset_Kind,
      Status "SPARE", Aircraft_Family = type (else "APU" for an APU), Delivery_Date}` and Components
      `{Component_ID, Unit_Kind, Unit_Type}`. [code ≠ plan: plan §1 says one write and an
      installation date of delivery or Record from; the screen sends several row writes and uses
      the delivery date.] Errors in red through `plainText`; success toast "<id> added".
    - After saving: "<id> added" (check icon) with "Still needed" links: "Lease and rates" (Lease
      Manager, that asset, Rates tab), "Current status (TSN / CSN / last shop visit)" (Engines & APU
      tab; the unit serials in grey), "Utilisation" (My Database page); footer "Open <id>".
  - "Upload a contract" / "Upload a contract or amendment": "Read a contract with Claude" →
    amendment checkbox → review the proposal → apply. The document is kept as kind Contract.
- **Empty text:** "Choose an aircraft, spare engine or APU above…".
- **Tabs** (`ASSET_TABS` in `data-editor.tsx`, id = URL `?tab=` → label; frontend 06a770d, the
  Invoice Controlling tab added in 30c95bc): `overview` Overview, `rates` Rates, `engines`
  Engines & APU, `claims` Reserves & claims, `invoices` Invoice Controlling (§B7.8), `provisions`
  Terms (renamed from "Special provisions"; the id stays `provisions`), `documents` Documents
  (Contracts | Invoices, below). Any other or missing `?tab=` opens Overview; changing tab clears
  `?sheet=`. Rates, Engines & APU, Reserves & claims and Terms show, when the asset has no lease,
  "No lease on <asset> yet. Upload its contract or add one in Tables → Leases." ("Upload its
  contract" is a link button opening the contract upload); Invoice Controlling shows the same
  text unless `?view=find` or `?view=close`.
- **URL search params** (`validateSearch`, frontend 30c95bc): asset, lease, tab, sheet, q, doc,
  and for Invoice Controlling view (`board` | `find` | `close`), cat (`rent` | `maintenance` |
  `claims`), from, to (YYYY-MM, board range), month (YYYY-MM, Estimates for close), review
  (doc ids joined by ","). Only non-empty strings are kept. The tab's state lives in these params
  (`AssetView` props `ic` / `onIc`; without them it keeps its own state).
- **No asset chosen:** with `?tab=invoices` or `?review=` the page shows Invoice Controlling
  without an asset (opens on Find invoices, §B7.8); else with `?doc=` the panel "Document"
  (`DocumentFiles` focused on that document); else the empty text below.
- **Footer:** a link to My Database.

**Overview** (panel "Lease overview"; order: Edit details form when open, header, Engines & APU
table, Rent schedule, Maintenance compensation).
- **"Edit" button** (panel action, outline, pencil icon; shown when the form is closed and the
  asset has a Leases or Fleet row) opens **Edit details** (`EditDetails`, frontend cb0d8f9) at the
  top of the panel:
  - Title "Edit details", the line "The rent is changed in Rent schedule below, so the older rent
    is kept.", and a close ✕ (aria-label "Close").
  - Section "Lease" (when there is a lease): one field per Leases column (as the SheetEditor
    reads them) except `Lease_ID`, `Monthly_Rent`, `Currency` and columns starting "_". Section
    "Asset" (when there is a Fleet row): one field per Fleet column except `Tail` and "_"
    columns. Grid of 4 columns on wide screens.
  - Field label = the column name with "_" → space, "Pct" → "%", "ESN" / "SN" → "serial" (e.g.
    "Rent Escalation %", "LHENG serial", "APU serial"). Columns ending in "Date" are date inputs
    (value = first 10 characters), the rest text; "NaN" shows blank.
  - "Save changes" (spinner while saving) / "Cancel". Only changed fields are sent: blank → null;
    columns matching `/(_Pct|_Rent|Monthly_Rent_(USD|EUR)|_Cap|^MSN)$/` (ending `_Pct`, `_Rent`,
    `_Cap`, the Fleet `Monthly_Rent_USD` / `Monthly_Rent_EUR` (frontend 58952e1), and `MSN`)
    become numbers when they parse (spaces
    removed, "," before 3 digits dropped, a remaining "," = decimal point); other values are
    trimmed text. Leases → `dbUpdateRow({sheet: "Leases", key: {Lease_ID}, row: {Lease_ID,
    …changed}})` (only with a Lease_ID); Fleet → `dbUpdateRow({sheet: "Fleet", key: {Tail:
    asset}, row: {Tail, …changed}})`. The store merges into the existing row.
  - Toast "<n> field saved" / "<n> fields saved", or "Nothing changed"; the form closes.
- Header fields:
  - Tail.
  - Lease ID, editable with the pencil. It suggests the tail code and renames the lease
    everywhere.
  - MSN / ESN / APU serial.
  - Manufactured (editable date) and Age (years).
  - Asset kind, Category.
  - **Monthly rent** = the rent in force today: the rent-schedule period with Period_Start ≤
    today ≤ Period_End (`rentOn` over `useRentPeriods(lease, fleetRow)`, so with no Lease_Periods
    rows the implicit period's rent is the Leases Monthly_Rent, else the Fleet record's, frontend
    58952e1), in that period's currency; when no period is in force or its rent is blank: the
    Leases Monthly_Rent (currency = the lease's Currency, else EUR when the Fleet row has only
    Monthly_Rent_EUR, else USD); else Fleet Monthly_Rent_USD; else Monthly_Rent_EUR; else "—".
    Format `en-US` currency, no decimals. A blank rent is never shown as $0.
  - **Status** (frontend dd62b7c; shown when the asset has a Leases or Fleet row; placed after
    Monthly rent), worked out from today (`new Date().toISOString().slice(0, 10)`, ISO strings
    compared):
    - delivery `dlv` = Leases Delivery_Date, else (when the lease value is null / missing) Fleet
      Delivery_Date, first 10 characters;
    - redelivery `rdl` = the latest of Leases Redelivery_Date (else Fleet Redelivery_Date) and
      every rent-schedule period's end (blanks dropped, sorted, last);
    - **Active** when `dlv` is set and `dlv ≤ today` and (`rdl` blank or `today ≤ rdl`); else
      **Inactive**.
    - Active: label "Active" (text-lg, semibold) after a pulsing green dot: `<span
      className="relative flex size-2.5" aria-hidden><span className="absolute inline-flex
      size-full animate-ping rounded-full bg-emerald-400 opacity-75" /><span className="relative
      inline-flex size-2.5 rounded-full bg-emerald-500" /></span>` (Tailwind `animate-ping`).
      Inactive: label "Inactive" in `text-muted-foreground`, no dot.
    - Hover (`title` on the whole Status block): "No delivery date" (no `dlv`); "Not delivered yet
      (delivery <dlv>)" (today before delivery); "Redelivered on <rdl>" (today after redelivery);
      else "Between delivery <dlv> and redelivery <rdl, or —>". Dates ISO `YYYY-MM-DD`.
    - A stored `Status` column (on the Leases row or the Fleet row) is no longer shown.
- **Other details** (a `dl` grid, 2 columns from `sm`, 4 from `lg`, between the header and the
  Engines & APU table; shown when not empty): every column of the Leases row, then of the Fleet
  row, except columns starting "_", blank values (null, "", "NaN") and those in the header or the
  components table: `Status`, `Lease_ID`, `Tail`, `Asset_ID`, `MSN`, `Manufacture_Date`,
  `Asset_Kind`, `Leased_Owned`, `Monthly_Rent`, `Monthly_Rent_USD`, `Monthly_Rent_EUR`,
  `Currency`, `LHENG_ESN`, `RHENG_ESN`, `APU_SN`.
  - Labels: `Aircraft_Family` / `Asset_Type` → "Aircraft family" (aircraft) or "Type" (engine /
    APU); `Rent_Escalation_Pct` → "Rent escalation %"; `Owner` → "Owner"; `Lease_Category` →
    "Lease category"; others = the column name with "_" → space and "Pct" → "%".
  - Values: columns ending "Date" → first 10 characters; ending "Pct" → "<v>%"; numbers `en-US`;
    else the text.
  - The same label with the same value from both rows is shown once; the same label with a
    different Fleet value is added as "<label> (fleet)".
- "Engines & APU on this asset": a heading row (micro label) and the table: Position, Kind,
  Serial, Type, TSN, CSN, and the as-of date.
- **"Replace engine / APU"** (frontend 06a770d; rebuilt on the backend route in frontend 5c40a3b;
  `ReplaceUnit.tsx`). On the heading row, right aligned, when the asset kind is Aircraft or unknown
  and the form is closed: an outline button (lucide `Repeat` icon) "Replace engine / APU" followed
  by an ⓘ with `REPLACE_UNIT_HINT` (since 5c40a3b): "Pick the position, the new serial and the
  dates. Check shows what changes (rates, balances) before Save." The button opens the form
  between the heading and the table; Cancel / a successful save closes it. Props `leaseId` (the
  lease of the asset; also passed from the Engines & APU on-wing cards), `tail`, `fleetRow`,
  `initialPos`. The form box has aria-label "Replace engine / APU".
  - **Data read:** the Unit_Movements, Components, Lease_Events and Events tables
    (`useEditorTable`), and the asset's Fleet row.
  - **No lease** (blank `leaseId`): "No lease on <tail> yet." with a ghost "Close" button.
  - **Positions on wing** (the "Position" select, aria-label "Replace position", options
    "<position> · <serial>" in the order LHENG, RHENG, APU; default the first): for each open
    Unit_Movements row of this tail (Unit_ID filled, Removed_Date blank), sorted by Installed_Date,
    the latest one per position. Position mapping (`posLabel`, upper-cased): starts "LH" → LHENG,
    starts "RH" → RHENG, contains "APU" → APU, else the value itself; `posCode` gives the route's
    LH / RH / APU. **Fleet-serial fallback:** a position with no open row but a serial in its Fleet
    column (LHENG_ESN / RHENG_ESN / APU_SN) counts as on wing with that serial (no Installed_Date).
  - **No positions at all:** "No installations on <tail> yet. Add them in Engines & APU." with a
    ghost "Close" button.
  - **Row 1:** "Position" (select; changing it clears the serial); "Removed" (the fitted serial,
    read-only, `data-testid="old-unit"`); "New serial" (text input, aria-label "New unit",
    placeholder "Search or type", datalist suggestions); "Removal date" (date, aria-label "Removal
    date"; shows the day before the installation date until typed); "Installation date" (date,
    aria-label "Installation date").
  - **Row 2:** "TSN at removal", "CSN at removal", "TSN at install", "CSN at install" (text inputs,
    `inputMode="decimal"`, right-aligned, aria-labels the same, blank allowed, read by `parseLife`)
    and "Notes" (aria-label "Replacement notes").
  - **TSN / CSN typed** (`parseLife`): spaces removed; "," before exactly three digits is a
    thousands separator, another "," is the decimal point ("45,210.5" and "45 210,5" → 45210.5,
    "1,5" → 1.5); blank → null; not a number → NaN.
  - **Opened for a position** (1077b95, prop `initialPos`): the on-wing card's "Replace" opens the
    form on that position (LHENG / RHENG / APU); when the asset has no such position, the first
    one. The installation row's Position (old row's, else LH / RH / APU) and the Fleet column are
    now set by the backend (§B5.19).
  - **"What does the new <engine|APU> get charged?"** (micro label): a two-button radio group
    (aria-label "New rate or same rate") "Same rate" (default) | "New rate".
    - Same rate: the line "Same rate as <old serial>[ from <D Mon YYYY>]".
    - New rate: each rate built shows as "<event> · <rate 2 dp, or "table", or "—"> per <basis,
      default FH>[ · from <D Mon YYYY>]" with an × (aria-label "Remove new rate"); an outline
      button "Fill in the new rate" (pencil; "Another event" with a plus once one is there) opens
      the Rates wizard (`RateTableWizard` with `hasDb`, `initialLeaseId` = the lease, `buildFor` =
      the new serial, `onBuild`): the wizard does not save; its button reads "Use this rate" and
      hands the Rates body `{event_id, tables, links}` back (one per event; a second one for the
      same event replaces the first). In that mode the wizard hides the New rate / Rates change
      mode pills, the "Applies to" pills (shows "For <serial>" instead; the row's Unit_ID = the new
      serial) and the "Current reserve balance (optional)" field.
  - **"Balances"** (micro label):
    - "Old <engine|APU>'s balance stays with <old serial>" (`data-testid="balance-stays"`) while
      neither carry nor close is ticked.
    - Checkbox "Carry the old <word>'s balance to the new <word>" (unticked by default). When
      ticked and checked, one line per carried event "<event>: <amount> from <old> → <new> on <D
      Mon YYYY>" (`data-testid="carry-amount"`, from the dry-run summary). Ticking carry hides the
      two options below.
    - Checkbox "Close the old <word>'s balance" with ⓘ "Paid out on the date: one cash line, then
      0." → "Rate" select (only when the old unit has more than one rate; "Choose…"; aria-label
      "Close rate"), "Amount" (aria-label "Close amount"), "Date" (aria-label "Close date"; shows
      the removal date until typed).
    - Checkbox "Opening balance for the new <word>" + grey "(else 0)" → "Rate" select (aria-label
      "Opening balance rate", when the new unit has more than one rate), "Amount" (aria-label
      "Opening amount"), "Date" (aria-label "Opening date"; default the removal date).
    - The rates of a unit (`unitEvents`): the lease's Lease_Events rows with that Unit_ID, plus the
      all-units rows (blank Unit_ID, no "covers" in Params) whose event is of the position's kind
      (Events.Unit_Kind containing APU / ENG; without an Events row: APU when the Event_ID contains
      "APU", ENGINE when it starts with PRSV, LLP, EPR, ENG, EGT, FAN, CORE, HPT or LPT). The new
      unit's rates = the old unit's + the events of the new rates built.
  - **Validation** (`replaceProblem`, then the form; first problem wins; messages verbatim):
    1. no position → "Pick a position"
    2. blank serial → "Pick or type the new serial"
    3. installation date not `YYYY-MM-DD` → "Pick the installation date" (before 5c40a3b "Pick the
       date")
    4. same serial as now (case-insensitive) → "<serial> is already fitted there"
    5. a typed removal date not `YYYY-MM-DD` → "Pick the removal date"; on / after the installation
       date → "Removal must be before installation"
    6. installation date on or before the current row's Installed_Date (when it has one) → "Date
       must be after <serial> was installed (<D Mon YYYY>)"
    7. clash (`clashOf`: a Unit_Movements row of the same Unit_ID, any case, whose Removed_Date is
       blank or on / after the date) → "<serial> is on <tail, or "another aircraft"> (<LHENG|RHENG|APU>)
       on that date" (bracket left out without a Position)
    8. a TSN / CSN typed that is not a number ≥ 0 → "TSN / CSN must be numbers"
    9. New rate without a rate built → "Fill in the new rate"
    10. close ticked with an amount that is not a number ≥ 0 → "Close: enter the amount"
    11. opening ticked with an amount that is not a number → "Opening balance: enter the amount"
    The message shows in amber (`role="alert"`) once a serial or a date is typed; a backend error
    shows there instead (through `plainText`, §B9).
  - **Suggestions** (datalist): Components rows whose `Unit_Kind` contains "APU" for the APU
    position, else "ENG"; their Component_ID, without the fitted unit and, once the date is a full
    day, without any unit fitted elsewhere on that date.
  - **Body** (`ReplaceUnitBody`): `{position, old_unit, new_unit (trimmed), date, removal_date (the
    typed one, else the day before), removed_tsn, removed_csn, installed_tsn, installed_csn (null
    when blank), notes (trimmed or null), rate_mode, new_rate (list, only for "new"), carry_balance,
    opening_balance {amount, date?, event_id?} and close_balance {…} (only when ticked and carry is
    off), dry_run}`.
  - **Buttons:** outline "Check" (spinner; disabled while there is a problem) → `api.replaceUnit`
    with `dry_run: true`; the summary list (aria-label "Summary", bullet list of `summary.texts`
    through `plainText`) shows under the form. "Save" (spinner) is enabled only when the shown
    summary belongs to the current form (any change asks for Check again) → the same body with
    `dry_run: false`. Ghost "Cancel". A result with `ok: false` shows its report messages joined
    " · " (else "Not saved"); on success every query is refreshed, toast "<serial> installed on
    <tail>", the form closes. Before 5c40a3b the form wrote the rows itself (close the old
    Unit_Movements row, add the new one, Fleet when the date ≤ today) and had no rates or balances.
- **Rent schedule** (`RentSchedule`, frontend cb0d8f9; hidden when the asset has no lease):
  - Heading "Rent schedule" with ⓘ: "Each line is the rent from one date to another. A change
    from a date (amendment, step-up, reduced rent until a date) adds a line and keeps the older
    rent for history and past invoices. Example: 200,000 until 28 Feb 2027, then 180,000."
    On the heading row, right: ghost buttons "+ Rent changes from a date" and (frontend 5c40a3b)
    "+ Add rent period"; opening one closes the other's form.
  - **"Record from"** (frontend 5c40a3b, `RecordFrom` in `LeaseDetails.tsx`; first line under the
    heading): "Record from" with ⓘ "Rent, MR, balances and invoice checks start on this date.
    Opening balances are dated on it.", then the saved date in bold (`data-testid="record-from"`,
    "D Mon YYYY") or "Delivery" when blank, and a pencil (aria-label "Edit record from"). Editing:
    date input (aria-label "Record from"), "Save" (spinner; disabled when the value is neither
    blank nor a full day), ghost "From delivery" (only when a date is saved; saves null), ghost
    "Cancel". Save → `api.recordFrom(leaseId, date | null)` (`POST /db/leases/{id}/record-from`);
    every query refreshed, toast = the answer's `text` ("Recorded from 15 Mar 2026" / "Recorded
    from delivery"); errors in red (`role="alert"`, through `plainText`). When the answer lists
    balances dated before the date: an amber box (`data-testid="balances-before"`) "Balances dated
    before <D Mon YYYY>: <event>[ · <unit>] <D Mon YYYY>[ (<balance 2 dp>)] · …". Record_From is
    not shown in the Overview details grid nor in Edit details (both skip the column).
  - **"Rent charged from"** (frontend 1077b95; alignment round item 4): a line above the table
    "Rent charged from <D Mon YYYY>" (bold, `data-testid="rent-charged-from"`) with a pencil
    button (aria-label "Edit rent charged from"). The date = the first rent row's start (Period
    1's Period_Start; with no Lease_Periods rows the lease's Delivery_Date). Editing shows a date
    input (aria-label "Rent charged from"), "Save" (spinner; disabled while there is a problem or
    a save runs) and ghost "Cancel"; problems (`chargedFromProblem`, amber, `role="alert"`): not
    `YYYY-MM-DD` → "Pick a date"; after the first period's end → "Must be on or before <D Mon
    YYYY> (end of the first rent period)". Save: when the lease has Lease_Periods rows,
    `dbUpdateRow({sheet: "Lease_Periods", key: {Lease_ID, Period_No: the lowest}, row: {Lease_ID,
    Period_No, Period_Start: date}})`; else `dbAddRow` of Period 1 from the lease header
    (`firstPeriodRow`: Period_No 1, Period_Start date, Period_End = Redelivery_Date (else the
    row's end, else null), Monthly_Rent = the shown rent (Fleet fallback included), Currency,
    Rent_Escalation_Pct, Rent_Escalation_Date, Escalation_Frequency of the lease, Reason
    "Original"). Then every query is refreshed, toast "Rent start saved"; errors show the report
    messages joined " · " (else "Not saved"). Below it the plain line "Nothing is charged before
    this date. Later changes: 'Rent changes from a date'." The forecast's RENT lines start at
    Period 1's Period_Start (§B3.4); the rule "nothing before each rate's Rate_Start_Date" of the
    same alignment item is backend work in progress (§B12).
  - Rows (`useRentPeriods(lease, fleetRow)`): the lease's Lease_Periods sorted by Period_No; with
    none, one row from the Leases header (Delivery_Date → Redelivery_Date, Monthly_Rent, Currency,
    Reason "Lease").
  - **Rent when the lease has none** (frontend 58952e1): in that single header row, a blank or
    non-numeric Leases Monthly_Rent is replaced by the Fleet row's `Monthly_Rent_USD`, else
    `Monthly_Rent_EUR`; the currency is the lease's Currency, else "EUR" when only
    Monthly_Rent_EUR gave the rent, else "USD"; the Reason is "Fleet record" (when the Fleet rent
    is used) instead of "Lease". The same rule writes Period 1 when the first step is saved
    (§B5.8.1).
  - A blank or non-numeric rent (header or Lease_Periods row) is null and shows "—", never $0
    (`amt`).
  - Columns (since frontend 5c40a3b the first column is "Period" = Period_No): From, Until (`dayOrDash` since frontend 1077b95, "1 Mar 2027"; before it `en-GB` "01
    Mar 2027"; "—" when blank), Monthly rent (right-aligned,
    `en-US` currency, no decimals; currency = the row's, else the lease's, else USD), Escalation
    ("<pct>% <frequency in lower case>", frequency blank = annual; "None" when the % is 0 / blank),
    Reason ("—" when blank), Notes (truncated, full text on hover; "—" when blank).
  - The row in force today is highlighted and its Reason cell gets a small "now" badge; rows that
    ended before today are greyed.
  - **Row actions** (frontend 5c40a3b; before it only a bin on every row except the first with
    "Remove this step?" → `api.rentStepDelete`, toast "Rent step removed"): a pencil (aria-label
    "Edit period <n>") opens the period form for that row; a bin (aria-label "Delete period <n>",
    only when there is more than one period) first asks the backend what goes
    (`api.periodDelete(leaseId, n, true)`), then shows a red box (`role="alertdialog"`, aria-label
    "Delete rent period"): "Delete Period <n> (<D Mon YYYY> – <D Mon YYYY>)?", a list
    (`data-testid="period-goes"`) "Rate <event>[ · <unit>]" and "Rate change <event>[ · <unit>][
    from <D Mon YYYY>]", or "No rates set for this period only."; "Delete" (red, spinner) →
    `api.periodDelete(leaseId, n)`, toast "Rent period deleted"; "Cancel".
  - **Period form** ("+ Add rent period", or a row's pencil; box aria-label "New rent period" /
    "Period <n>", title the same): "Start *" (date, aria "Period start"), "End *" (aria "Period
    end"), "Monthly rent *" (aria "Period rent"), "Escalation %" (aria "Period escalation %",
    placeholder "none"), "Frequency" (Annual / Semi-annual / Quarterly / Monthly; default Annual;
    aria "Period escalation frequency"), "First escalation" (date, aria "Period first escalation"),
    "Reason" (Extension / Amendment / Original; new period default Extension, an edited row keeps
    its Reason when it is one of these, else Original; aria "Period reason"), "Notes" (aria "Period
    notes"); "Save period" (spinner) and ghost "Cancel". An edited row starts with its own values
    (Rent_Escalation_Pct, Escalation_Frequency, Rent_Escalation_Date; the header row's for a lease
    without periods). Problems (`periodProblem`, amber, shown once a start, end or rent is typed;
    Save disabled): "Start and end dates", "End must be on or after start", "Monthly rent", "The
    rent cannot be negative", "Escalation %" (typed and not a number). Amounts read by
    `parseAmount` (§B9). Save → `api.periodAdd(leaseId, body)` or `api.periodEdit(leaseId, n,
    body)` with `{start, end, rent, esc_pct (null when blank), esc_date (null when blank), esc_freq,
    reason, notes (null when blank)}`; toast "Rent period added" / "Period <n> saved". Overlaps and
    the lease dates are the backend's check (§B6.3); its message shows in red under the table.
  - Button "+ Rent changes from a date" opens a form: "From *" (date, aria "Rent from"), "New
    monthly rent *" (aria "New monthly rent"), "Escalation %" (placeholder "none"), "Frequency"
    (Annual / Semi-annual / Quarterly / Monthly; default Annual), "First escalation" (date),
    "Reason" (Amendment / Extension / Original; default Amendment), "Notes" (placeholder "e.g.
    Amendment 2, reduced rent"), "Save" (disabled until From and a valid rent are given) /
    "Cancel". Save → `api.rentStep(leaseId, {date, rent, esc_pct (null when blank), esc_date
    (null when blank), esc_freq, reason, notes (null when blank)})` (no currency: it inherits);
    toast "Rent change saved — the forecast uses it from that date"; errors show the API message
    (§B5.8.1).
- **"Maintenance compensation" chips** (`<span className="lm-chip px-3 py-1 text-xs">`, rounded
  pill from the scoped CSS below; frontend 524012e, before it `rounded-md border border-border
  px-2.5 py-1`), one per Event_ID among the lease's Lease_Events:
  "**<Event_ID>** · <Payment_Type(s), blank = MR, joined "/"> per <Basis of the first row, else
  "?"> · <units>". Units (frontend cb0d8f9; before it a blank Unit_ID showed "all"):
  - the kind = Events.`Unit_Kind` of the first Events row with that Event_ID (case-insensitive),
    else ENGINE when one of the rate's own units is an engine;
  - the list = the rate rows' own Unit_IDs plus, when a row has a blank Unit_ID ("all"), every
    unit of that kind in the Engines & APU table (ENGINE → kind Engine, APU → kind APU) that has
    no own rate; de-duplicated and ordered as in that table;
  - no units (e.g. an airframe event) → the " · <units>" part is left out.

**Rates** (panel "Rates by asset").
- **Buttons:** "Rates applied per year" / "Back to rates"; "Add an event rate" / "Add a rate".
- **Columns:**
  - Event, with edit / amend / copy / delete icons beside it. Titles: "Edit this rate" (pencil);
    "Amend: new rates from a date (the older rate is kept for history)" (lucide `CalendarClock`,
    aria-label "Amend", frontend cb0d8f9); "Copy this rate to another engine or event". Each
    opens the card and toggles its wizard panel (Edit / Amend / Copy) inside it.
    **Window notes** (frontend 5c40a3b, `windowNotes(card)`): under the event a small grey line
    (`data-testid="rate-window"`) joining with " · ": "Charged from <D Mon YYYY>", "Ends <D Mon
    YYYY>", "Paused <D Mon YYYY> – <D Mon YYYY>" (each), the card's `type_change_text` ("Changes
    from 1 Jan 2027 to MR"), and "EOL paid <amount in the card currency> on <D Mon YYYY>[ →
    reserve]" or, without a paid amount, "EOL paid → reserve" when the switch is on. No line when
    none applies.
  - Type, Paid per.
  - Source: "FH/FC matrix [× derate]", "LLP catalogue · stub x%" or "Single rate".
  - Escalation.
  - Rate set: Monthly | Annually toggle for matrices, else Fixed.
  - Reimbursement, Lessor contribution, Running now.
- **Applies-to text:** "each engine: LH … · RH …", or "not used — every engine has a separate X
  rate". A combined rate shows "covers …".
- **Delete** (since frontend 1077b95; alignment round item 7): the bin button (title and
  aria-label "Delete this rate") opens a confirm row under the card (`DeleteRateConfirm`,
  `role="alertdialog"`, aria-label "Delete this rate", light red background):
  - "Delete <Event_ID>[ · <Unit_ID>]? Removed:" then a list: "Rate[ (<n> lease periods)]" (n =
    the Lease_Events rows when more than one); "Rate history (<n>): <rate as money, else the
    Rate_Table_ID, else "table"> from <D Mon YYYY>" joined " · " (when there is history); one
    "Rate table <id> (<rows> rows)" per rate table only this rate uses; "Kept (used by another
    rate): <ids>" (grey) for tables another rate uses. Buttons "Delete" (red, spinner) and ghost
    "Cancel".
  - Plan (`rateDeletePlan`): rows of Lease_Events and Rate_History with the same Lease_ID,
    Event_ID and Unit_ID (compared trimmed); their Rate_Table_IDs; a table is removed only when no
    other Lease_Events / Rate_History row uses it and it has rows.
  - Delete (`deleteRate`): `DELETE /db/rates/{lease}/event?event_id&unit_id&drop_tables=true`; when
    that answers 404 (stored ids differ from the trimmed ones shown) the history and the rate rows
    are removed one by one by their stored keys (`_key`, else Lease_Events (Lease_ID, Event_ID,
    Unit_ID, Period_No) / Rate_History (Lease_ID, Event_ID, Unit_ID, Effective_From)); then each
    planned rate table row not reported as removed (`DELETE /db/table/Rate_Tables/row`, key
    Rate_Table_ID, Ratio, Derate; a 404 there is ignored). Every row delete but the last sends
    `?reload=false` (one forecast reload at the end). A result with `ok: false` throws its
    messages (else "Not deleted"), shown as an error. Since backend e87ecfa the route itself
    compares ids trimmed, honours `drop_tables` and answers `removed` (§B6.3), so the 404
    fallback and the extra table deletes only run against an older backend.
  - Card keys are unique (`cardKey`: "<event>|<unit>", repeats "#1", "#2" …), because a rate can
    have one card per lease period and a repeated key left a deleted row on screen.
  - Before 1077b95: inline confirm "Delete this rate?" deleting every period of the rate and its
    applied rates (no rate tables).
- **Expanded row:**
  - "Edit rate".
  - For a matrix, tabs "Rates applied by year" / "Matrix" ("Edit matrix"). Escalation cells are
    editable per year ("Y only" / "from Y on").
  - A single rate shows Current rate and Next year, and "Show all years (a–b)". The years run from
    the start to max(today + 1, lease end).
  - **Current year** (frontend cb0d8f9) = the last year of the card whose `rate_from` (§B5.13;
    missing = 1 January) is ≤ today, else this calendar year. It drives "Current rate", the
    highlighted row with "Current", "Next year (<current + 1>)", the two-year default view and
    the "Current" mark in "Rates applied by year". Example: a rate escalating each 1 July shows
    the previous year as Current until 30 June.
  - In the single-rate year table a year whose `rate_from` is not 1 January shows "from <d Mon>"
    beside it (`en-GB`, e.g. "2027 from 1 Jul").
  - Range note: "A range is the lowest – highest monthly rate…".
  - Applied rates: "Rate charged now", "New rate charged".

**Add a rate** (dialog title "Add a rate" / "Edit rate · X" / "Copy rate · X" / "Amend rate · X —
new rates from a date (the older rate is kept)"). Field labels with a `RATE_HINTS` entry carry an
ⓘ InfoTip (§B7.6).
- **Mode pills** (only without a rate being edited): "New rate" / "Rates change from a date (keeps
  history)". A change writes a Rate_History row (Lease_ID, Event_ID, Unit_ID, Effective_From = the
  "New rates apply from *" date, Rate or a new Rate_Table_ID `<lease>-<event>[-<unit>]-<YYYY-MM>`
  with its table, Reason Amendment, Source Letter) through `POST /db/rate-table`, plus the
  Lease_Events Method / Params when Params are set. It needs an existing rate for the event
  ("Needed: an existing rate for this event (use New rate first)").
- **Amend** (`RateTableWizard` with `edit` = the card and `amend = true`, frontend cb0d8f9): mode
  starts as "change" (no pills shown), the card's values are filled in except the start date,
  which is cleared so the user enters "New rates apply from *" ("Needed: change date" until
  then). Saving takes the change path above; toast "Amendment saved — older rate kept in
  history". The Rate_History row has blank Period_No and Escalation_Frequency, so the amended rate
  escalates with the Lease_Events row (§B5.3 worked example: amended 6,500 from 1 Mar 2027 →
  6,727.50 from the next anniversary, 1 Jul 2027).
- **Asset.** Lease ID = the existing lease, or a new one (tail code for aircraft, else the serial).
- **Event**, grouped by unit kind. Extra choices:
  - "+ Combined rate (name it, choose its events)…": a name (for example LANDING GEAR) and
    "Covers — one reserve; a shop visit of any of these is claimed from it", with at least 2
    events.
  - "+ Other … event…".
  - For engines and APUs: "LLP reserve (life-limited parts)".
  - **Hint under Event** (first match wins; `contract` = the first Lease_Events row of the lease
    with this Event_ID and Unit_ID, any period):
    1. change mode (Rates change from a date / Amend), asset and event chosen, no `contract` →
       "No rate for this event yet — use New rate first."
    2. a `contract` (any mode) → "Current rate: <rate>, escalation <pct>% <frequency> (kept)"
       (frontend cb3861d), where `<rate>` = "table <Rate_Table_ID>" when the row has a table,
       else its Rate formatted `toLocaleString("en-US")` (e.g. "6,500"), else "—"; `<pct>` =
       Escalation_Pct (blank → 0); `<frequency>` = Escalation_Frequency in lower case (blank →
       "annual"). Example: "Current rate: 6,000, escalation 3.5% annual (kept)". "(kept)" says the
       change keeps this escalation (§B5.3: a dated rate escalates with the Lease_Events row's %,
       frequency and anniversary dates). The values are the Lease_Events row's, not a later
       Rate_History amendment.
    3. an asset chosen → "Grouped by unit — the aircraft's family, engines and APU."
- **Applies to** (unit pills):
  - Unticking gives one engine its own rate. `Unit_ID` is set only when exactly 1 of more than 1
    unit is chosen.
  - For LLP rates every engine is listed, greyed "· no LLPs registered" when it has none.
- **Rate:**
  - Table (FH/FC, derate) / Single rate.
  - For LLP: "From LLP catalogue prices" / "Direct rate".
- **Currency:** pills USD / EUR. Default = the contract currency, else the lease currency, else
  USD. All the rate's amounts are in it.
- **LLP options:**
  - Stub life %.
  - Reserve use: Per LLP / Pooled.
  - Escalation: Catalogue prices, year on year / Escalation %.
  - Parts table: Part, P/N, S/N, Catalogue price, Price year, Limit, Life used, Rate/cycle, Share,
    Total.
- **Table options:**
  - Derate yes / no; ratio points / bands; derate points / bands.
  - A paste area with preview. Later pasted years that are pure escalation collapse into one matrix
    + escalation.
- **Fields:**
  - "Rates apply from *".
  - Escalation % and First escalation (default: start + one frequency step).
  - Escalation frequency: Annual / Semi-annual / Quarterly / Monthly / None.
  - Rate adjustment: "Monthly — interpolated" / "Annually — applied rate, reconciled each year".
    For annual reconciliation: Reconciliation date, first-year FH/FC, and the applied rate per
    year.
  - Paid per, Payment type. For EOL: Delivery condition and Direction.
  - Reimbursable: fully / lesser of cost / No. Then Estimated event cost and Reimbursement cap.
  - Current reserve balance + Balance as of (saved to MR_Opening_Balances, Notes "Entered with the
    rate").
  - Lessor contribution + escalated?.
  - "Different escalation in some years" ("Add a year").
  - Rate running now / Took effect on / As of.
- **Payment type change** (frontend 5c40a3b, `PaymentTypeChange`; only when editing a rate — not
  Copy, Amend or the Replace engine / APU "New rate"): a bordered box (aria-label "Payment type
  change") with "Changes from · to <MR|EOL>" (date, aria-label "Changes to <MR|EOL> from"; the
  other type than the rate's Payment_Type), then, when a date is set, "Changes from <D Mon YYYY>
  to <type>" and a ghost "No change" (clears the date). For a change to MR (or when the switch is
  on or an amount is typed): a switch "EOL paid becomes MR reserve" (aria-label the same) with ⓘ
  "On: the EOL amount paid is added to this rate's reserve on the payment date (claimable). Off: a
  one-off cash item.", "EOL paid" (amount, aria-label "EOL paid amount") and "Paid on" (date,
  aria-label "EOL paid date"). Opens with the card's `type_change`, `eol_to_reserve`, `eol_paid`.
  Missing-field words added to "Needed: …": "the change date" (typed, not a full day), "EOL paid:
  amount and date" (one without the other), "EOL paid: a number". After the rate is saved and
  only when one of these changed: `api.ratesPaymentType(lease, {event_id, unit_id, change_date
  (null = no change), to, eol_to_reserve, eol_paid_amount (null when blank), eol_paid_date (null
  when blank)})` (`POST /db/rates/{lease}/payment-type`); its error shows in red under the box.
- **Params kept on Edit** (frontend 5c40a3b, `keptParams`): an edited rate's own Params are kept
  except the keys the wizard sets itself (`WIZARD_PARAMS`: ratio_lookup, covers, llp_source,
  llp_reserve, stub_pct, llp_escalation, escalation_schedule, initial_ratio, running_rate,
  running_rate_date, reimbursement, event_cost, lessor_contribution, lessor_contribution_escalated),
  so `paused`, the type change and EOL paid keys survive an Edit; Copy and the replacement "New
  rate" start without them.
- **Footer:** "Needed: …" lists the missing fields. The save button reads "Use this rate" inside
  Replace engine / APU (`onBuild`), else "Save" / "Save rate table" / "Save rate".
- **Method mapping:** single → FLAT; table without derate → RATIO_CURVE; derate bands →
  RATIO_DERATE_BANDS; else RATIO_DERATE_POINTS.
- **Copy** is refused for the same event and unit.

**Reserves & claims.**
- "Balance as of" selector (Today / Last invoice entered / A date…) has an ⓘ (`PROVISION_HINTS`).
- **Columns:** Event, Balance entered, Claims entered, Balance (today / at the last invoice / at a
  chosen date), Next projected claim.
- **Event cell subtitle** (small grey line under the Event_ID, frontend 4f80973): a row with a
  Unit_ID → "Unit <Unit_ID>"; the all-units row → its serials, i.e. the distinct `unit_id`s of
  its `balance_now` entries, leaving out blanks and the lease's Asset_ID: one → "Unit V13100",
  more → "Units <a>, <b>"; "each unit" only when there are none.
- **Rows** come from `GET /db/reserves` (since backend 379c565 also an EOL rate that changes to
  MR or whose EOL payment goes to the reserve; a removed unit's rate stays as its own row with its
  balance, an installed unit's rate has its own row).
- **"Carry balance to…"** (frontend 5c40a3b; ghost button per row, shown when a unit of the row
  has another unit with a rate of the same event to carry to): opens the panel "Carry balance ·
  <rate name>" (aria-label "Carry balance", close ✕) — `CarryForm`. Units of a row (`unitsOf`):
  its Unit_ID, else the units in its `balance_now` (not blank, not the asset). Fields: "From"
  (select of the row's units that have a target; aria "Carry from"), "To" (select "Choose…" + the
  other units of rows with the same event, sorted; preselected when only one; aria "Carry to"),
  "On" (date, aria "Carry date"), "Amount" with ⓘ "Blank: the balance on that date."
  (placeholder "balance", aria "Carry amount"). "Preview" (outline, spinner) → `api.reservesCarry`
  with `dry_run: true` → line (`data-testid="carry-preview"`) "<summary text> · <to>: <before 2
  dp> → <after 2 dp> on <D Mon YYYY>"; "Confirm" is enabled only for the previewed values → the
  same with `dry_run: false`, toast "Carried: <summary text>", panel closes, all queries refresh.
  Errors in red (through `plainText`). A rate name (`rateName`) = the backend `label`, else
  "<event>[ · <unit>]".
- **"Enter balance" / "Update balance"** (button per row; "Update balance" when the row has an
  entered balance). Opens the panel **"Reserve balance · <Event_ID>[ · <Unit_ID>]"** (since
  frontend 5c40a3b the title is "Reserve balance" and a "Rate" select, aria-label "Balance rate",
  lists every row of the lease by `rateName`; picking another row loads its latest entry; save
  errors show in red under the form through `plainText` instead of a toast) with a close
  ✕ (aria-label "Close") — `BalanceForm` in `src/components/db/ReservesClaims.tsx` (frontend
  e906052).
  - Text: "The balance the reserve held on a date (e.g. from the lessor's statement). The reserve
    builds up from the latest one; claims and MR up to that date are already in it." ("accruals"
    → "MR" since frontend 5c40a3b; the "Balance today" cell title likewise reads "From the
    forecast on the saved database: entered balance + MR − claims.")
    [code ≠ doc since backend e82fdb1: the engine now resets the reserve at **every** entered
    balance from its own date (§B5.4 Entered balances), so older entries still count for their
    dates; the panel's text and the "used" / "history" labels still describe the old
    latest-only rule (frontend 0faff31).]
  - **Entries list** (only when the item has entered balances, `item.opening`, sorted by date by
    the backend): a small table, newest first, one row per MR_Opening_Balances entry — date
    (`nice`), balance (`money`, right-aligned), then "used" for the newest (medium weight) and
    "history" for older ones (grey), and a remove button (trash icon, title "Remove this entry",
    aria-label "Remove balance of <YYYY-MM-DD>"). Remove calls `api.dbDeleteRow({sheet:
    "MR_Opening_Balances", key: {Lease_ID, Event_ID, Unit_ID (blank → ""), As_Of_Date}})`
    (`DELETE /db/table/MR_Opening_Balances/row`), refreshes all queries and toasts "Balance entry
    removed — reserve recalculated"; errors toast the message. Removing the "used" entry makes the
    next older one used.
  - **Fields:** "Balance as of" (date input, aria-label "Balance date") and "Balance" (text,
    decimal, right-aligned, aria-label "Balance"). Both open **filled with the latest entered
    entry** (its As_Of_Date and Balance); empty when there is none.
  - **Buttons** (disabled without a date, without a valid number, or while saving):
    - **"Save"** (labelled **"Save balance"** when no balance is entered yet). Writes the row
      `{Lease_ID, Event_ID, Unit_ID, As_Of_Date, Balance (parsed, commas allowed), Notes "Entered
      in Lease Manager"}`:
      - date equal to an existing entry's date → `dbUpdateRow` on that key (amount changed);
      - otherwise, when an entry exists → `dbDeleteRow` of the latest entry, then `dbAddRow` of
        the new row, so the shown entry really moves to the new date (no old entry left behind);
      - no entry yet → `dbAddRow`.
    - **"Add as a newer statement"** (outline; shown only when an entry exists and the date
      differs from the latest entry's date) → `dbAddRow` only; the old entry stays as "history".
      (When the date equals an older history entry's date, that entry is updated instead.)
  - On success: the panel closes, all queries refresh, toast "Balance saved — reserve
    recalculated"; errors toast the message.
  - The engine uses the entry with the latest As_Of_Date (§B5.4).
- **"Add a claim":** upload a claim invoice that Claude reads (`/claims/read`), or type it.
  - Fields: Event (`<event> · <unit>`; since frontend 5c40a3b the rate name `rateName`, i.e. the
    backend label), Claim date, Amount, **Currency** (3 letters, shown upper
    case, placeholder "lease", aria-label "Claim currency", frontend 1051b48), "Invoice total" (ⓘ,
    placeholder "optional", frontend 2d76e4d), Reference, Notes, button "Save claim".
  - Reading an invoice fills Claim date, Amount, Reference, Currency (when the read gives one)
    and the Event (matched case-insensitively, with the unit when given), then shows "Claude read
    the invoice[ (n lines)]. Check the date, amount and event, then save."
  - **Claim check box** (`aria-label` "Claim check"): runs `api.claimCheck` live once an event
    is chosen and the date is a full `YYYY-MM-DD`; it re-runs on any change of event, unit,
    date, amount, invoice total, reference or currency (sends `currency` when filled, and
    `old_reference` when editing). It shows
    "Balance before <n>", "Claim <n>", "Balance after <n>" (red when below 0) and
    "Max claimable" (ⓘ) "<n> · <binding limit> <CCY>"; numbers `en-US`, up to 2 decimals, "—"
    when unknown.
  - **"Use max"** (shown when Max claimable is known and differs from the amount) puts Max
    claimable into Amount.
  - **Warnings** list below, each "⚠ <text>"; C7 in red, the others amber.
  - **"Save claim"** is disabled while the check says blocking (C7), as well as without an
    event, date or valid amount.
  - A Currency different from the lease currency gives C7 and blocks "Save claim".
  - The form sends no `contribution`, so the invoice limit uses the rate's
    `Params.lessor_contribution`.
  - Saving writes the MR_Ledger row `{Lease_ID, Event_ID, Unit_ID, Date, Type "Claim", Reference
    (typed, else "CLAIM-<date>"), Amount, Currency (upper-cased, blank = null), Notes (blank =
    null)}`; editing a claim deletes the old row first.
  - The claims table shows Date, Event, Amount, Reference, Notes.
  - Toast: "Claim saved — reserve balance recalculated". Since frontend 5c40a3b a refused save
    (e.g. a claim on an event / unit that is not a rate of the lease, §B5.19) shows the backend
    text in red under the form.
- **Empty state:** "No maintenance-reserve rates on this asset yet. Add a rate first (Rates tab)."

**Engines & APU** (`?tab=engines`, `EnginesApu` in `SpecialProvisions.tsx`, frontend 06a770d).
Reads `GET /db/provisions/{lease}` (query key `["db", "provisions", leaseId]`); "Loading…" with a
spinner, an error in red, then the panel "Engine & APU installations · <tail>" (moved here from
the Terms tab):
- **Panel actions:** `ExportMenu` (compact; file `installations_<tail>`, columns Unit, Position,
  Installed, Status, TSN at install, CSN at install (since frontend 1077b95; before it Unit,
  Position, Installed, Removed); values: Installed as YYYY-MM-DD, Status as on screen, TSN / CSN
  as numbers or empty), "Upload file" (`.xlsx,.xls,.csv`, aria-label "Installations file",
  `POST /db/movements/read` → preview "<n> installation(s) read" with Unit / Aircraft / Position /
  Installed / Status / TSN at install / CSN at install (first 50 rows, up to 5 issues in amber
  "(+n)"; the reader returns no TSN / CSN, so those show "—"), "Save all" / "Cancel" →
  `POST /db/movements/save`, toast "Installations saved"), "Add installation".
- **On-wing cards** (frontend 1077b95, `OnWingCards`; alignment round item 3): three cards in a row
  above the table — "LH engine", "RH engine", "APU" (`data-testid` on-wing-LHENG / -RHENG /
  -APU). Each card (`onWing(movements, fleetRow, Components, Unit_Status, today)`): the unit = the
  movement row at that position (`posLabel`) installed on or before today and not removed before
  today (the latest Installed_Date), else the Fleet row's LHENG_ESN / RHENG_ESN / APU_SN; type =
  its Components `Unit_Type` (small, grey); "On wing since <D Mon YYYY>" (the open row's
  Installed_Date), else "Installation date not recorded"; "TSN / CSN at install" "<TSN> / <CSN>"
  (`lifeTxt`: en-US up to 2 decimals, "—" when blank); "TSN / CSN now" "<TSN> / <CSN>" only when
  known — the largest Unit_Status TSN / CSN of the unit, else the Components row's TSN / CSN
  (Components has no such columns in the sheet spec, §B3.2); a ghost "Replace" button (aria-label
  "Replace <title>") opens "Replace engine / APU" on that position (`initialPos`) inside this
  tab; no unit → "None recorded".
- **Form** (Add / Edit): "Unit (ESN / APU S/N) *" (suggestions = the lease's spares), "Position"
  (LH engine / RH engine / APU; default LH), "Installed *", "Removed", since 1077b95 "TSN at
  install" and "CSN at install" (decimal inputs, aria-labels the same, read with `parseLife`),
  Save / Cancel. Save needs a unit, a full Installed date, Removed blank or ≥ Installed and (since
  1077b95) TSN / CSN blank or a number ≥ 0; it sends Installed_TSN / Installed_CSN with the row;
  an edit that changes the unit or installed date deletes the old row first; toast "Installation
  saved".
- **Table** (newest Installed first; heads since 1077b95 "Unit, Position, Installed, Status, TSN
  at install, CSN at install, <blank>"): Unit (with a "spare" tag for the lease's spares), Position
  ("—" when blank), Installed (`dayOrDash`), Status ("Removed <D Mon YYYY>", or a green pill "On
  wing" when Removed_Date is blank; before 1077b95 the column was "Removed"), TSN at install, CSN
  at install (right-aligned, `lifeTxt`, "—" when blank), Edit and a trash button (title "Remove",
  toast "Installation removed").
- **Empty state:** "No installations recorded on <tail> yet."

**Terms** (`?tab=provisions`; component `SpecialProvisions`; data still the Lease_Provisions
sheet, unchanged; renamed from "Special provisions" in frontend 06a770d — panel title "Terms",
the installations panel moved to Engines & APU).
- **"Add a provision"**, with the types "Rent reduction (spare engine / APU installed)" and Other.
- **Fields:**
  - Applies from, until.
  - Positions.
  - "Spares that count" (All spares).
  - Reduction basis: Amount per month, per spare / Percent.
  - Reduction starts: On the installation date / A number of days after installation (field
    label "Starts", with ⓘ).
  - Settled: Monthly, on the rent invoice / At the end of the lease (field label "Settled", with ⓘ).
  - "Replacement engine by lessor" (with ⓘ): "No shop visit in the projection · MR keeps accruing".
  - "Add a period (amendment)".
  - Contract excerpt (paste a screenshot or upload an image / PDF; it is kept in Documents).
  - Notes.
- **Panels:** Terms (the provisions list); Rent reductions ("Saved to date"); Replaced engines.
  The "Engine & APU installations · <tail>" panel is no longer here (Engines & APU tab).
- **Empty state:** "No terms on this lease yet."

**Documents** (`?tab=documents`; since frontend 30c95bc two inner tabs, tab list aria-label
"Document kind": **Contracts** (default) | **Invoices**; the choice is local state, not in the
URL).
- **Contracts:** panel "Files" = `DocumentFiles` with `fixedLease`, `fixedAsset`, `focusDoc` and
  `notKind="Invoice"`: the list leaves out documents of kind Invoice, and the upload's "Kind"
  select offers Contract / Statement / Other (default Contract). Without `notKind` (elsewhere)
  the select keeps all four kinds (Contract, Invoice, Statement, Other) with default Invoice.
- **Invoices:** panel "Invoices" = `InvoiceDocuments` (§B7.8), then, when the asset has a lease,
  panel "Invoice reconciliation" (`Reconciliation`, the approval workflow of Part A §7.1; moved
  here from the single Documents page).

**Visual polish** (frontend 524012e; same layout, quieter and more even colours). The page root
has class `lm`, the filter bar `lm-bar`, the maintenance chips `lm-chip`. Panels are the shared
`Panel` (`<section className="min-w-0 rounded-xl border border-border bg-card p-4 shadow-soft
sm:p-5">`, `src/components/ff/ui.tsx`). The CSS appended at the end of `src/styles.css`, scoped to
`.lm` so other pages are unchanged:

```css
/* Lease Manager polish — same layout, quieter and more even colours (scoped to .lm) */
.lm section.rounded-xl,
.lm .lm-bar {
  background: linear-gradient(180deg, color-mix(in oklch, var(--card) 96%, white 4%) 0%, var(--card) 140px);
  border-color: color-mix(in oklch, var(--border) 70%, transparent);
  box-shadow: 0 1px 0 0 oklch(1 0 0 / 0.04) inset, 0 12px 32px -18px oklch(0 0 0 / 0.6);
}
.lm .border-border,
.lm .border-border\/60 { border-color: color-mix(in oklch, var(--border) 60%, transparent); }
.lm table tbody tr { transition: background-color 150ms ease; }
.lm table tbody tr:hover { background-color: color-mix(in oklch, var(--accent) 40%, transparent); }
.lm [role="tablist"] {
  background: color-mix(in oklch, var(--card) 85%, transparent);
  border: 1px solid color-mix(in oklch, var(--border) 60%, transparent);
}
.lm [role="tab"] { transition: color 150ms ease, background-color 150ms ease; }
.lm [role="tab"][data-state="active"] { box-shadow: 0 1px 2px oklch(0 0 0 / 0.35); }
.lm button, .lm a { transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease, opacity 150ms ease; }
.lm input, .lm select { transition: border-color 150ms ease, box-shadow 150ms ease; }
.lm input:focus-visible, .lm select:focus-visible {
  outline: none; border-color: color-mix(in oklch, var(--primary) 60%, transparent);
  box-shadow: 0 0 0 3px color-mix(in oklch, var(--primary) 18%, transparent);
}
.lm .num, .lm .text-lg { font-variant-numeric: tabular-nums; }
.lm .lm-chip {
  border-radius: 9999px; border: 1px solid color-mix(in oklch, var(--primary) 28%, var(--border));
  background: color-mix(in oklch, var(--primary) 8%, transparent);
}
```

What it does: panels and the filter bar get a soft top-to-bottom gradient (card colour lightened
4% at the top, plain card from 140px), lighter borders (70% of the border colour) and a deep soft
shadow; all `border-border` lines are 60% strength; table rows highlight on hover (accent 40%,
150 ms); the tab list sits on a light card background with a thin border and the active tab has a
small shadow; buttons, links, inputs and selects fade their colours over 150 ms; inputs and
selects show a primary-coloured focus ring (3px, 18%); numbers (`.num`, `.text-lg`) use tabular
figures; chips are pills with a primary-tinted border (28%) and background (8%).

### B7.6 Hover help (ⓘ InfoTip)
- **Component** `src/components/ff/InfoTip.tsx`: a small ⓘ (lucide `Info`) after a label, as a
  focusable `span` (`role="img"`, `tabIndex 0`, aria-label "Help: <text>"); a click does nothing
  (prevented, not propagated, so it never sorts or submits). Hover or focus shows the text in a
  tooltip (delay 100 ms, max width xs, small text).
- **Texts** live in `src/lib/hints.ts`, each "what it is, how to fill it, one example".

**`COLUMN_HINTS`** (My Database SheetEditor column headers; `columnHint(sheet, column)`):

| Sheet | Column | Hover text |
|---|---|---|
| Events | Event_ID | Short code of the maintenance event, used everywhere else. Example: PRSV, 6Y, NOSE_LG. |
| Events | Driver | What uses up the event's life: FH, FC, CALENDAR (months) or APUH. Example: an engine performance restoration runs on FH. |
| Events | Hard_Limit | Life between two shop visits, in the driver's unit. Example: 20000 (FH) or 72 (months). |
| Events | Soft_Threshold_Years | Bundle this event into a linked shop visit when less than this many years of life remain. Example: 1 = do it if under a year is left. |
| Events | TAT_Days | Turnaround time: days from the start of the shop visit until the unit is back in service. Blank = no turnaround time. Example: 60. |
| Event_Costs | Unit_Kind | Kind of unit, as in Events. Example: ENGINE, APU, AIRFRAME. |
| Event_Costs | Unit_Type | Unit type the cost is for, as in Unit Types. Example: V2500. |
| Event_Costs | Event_ID | Event this cost is for, as in Events. Example: PRSV. |
| Event_Costs | Cost | Cost of one shop visit in the cost year. Example: 4500000. |
| Event_Costs | Currency | Money of the cost. Example: USD. |
| Event_Costs | Cost_Year | Year the cost is stated in. Later years add the escalation. Example: 2025. |
| Event_Costs | Escalation_Pct | Yearly increase after the cost year, in %. Example: 3 → 2027 cost = 2025 cost × 1.03². |
| Event_Costs | Active_From_Year | First year this cost applies. Add a new row with a later year when the price changes; older rows stay as history. Example: 2027. |
| Event_Costs | Notes | Free text, e.g. the quote it comes from. Example: Shop quote Q3 2025. |
| Accounting_Calendar | Month | Month you close, as YYYY-MM. Example: 2026-12. |
| Accounting_Calendar | Close_Date | Day that month closes. Wins over Close_Working_Day. Example: 2027-01-08. |
| Accounting_Calendar | Notes | Free text. Example: Moved for the holidays. |
| LLP_Registry | SLSV | Cycles the part has used (CSN). Example: 14200. |
| LLP_Registry | Limit_Cycles | Life limit of this part in cycles. Leave blank to use the LLP catalogue limit. |
| LLP_Registry | ToGo | Cycles left = limit − cycles used. |
| LLP_Catalog | Thrust | Thrust rating the limit applies to (e.g. 27K, 33K). Blank = one limit for every thrust. |
| LLP_Catalog | Price_Year | Year of the catalogue price. Upload one row per year to keep a price history. |
| LLP_Catalog | Price_History | All catalogue prices kept for this part, by year. Filled by the upload. |

The Driver hover names the stored value `CALENDAR_MONTHS` (frontend 7c31951).

**`RATE_HINTS`** (Add a rate dialog; `rateHint(label)` drops a trailing " *" and trims, then takes
the entry whose key equals the label exactly; if none, the first entry (in this order) whose key
the label starts with, skipping the key "Rate" (so "Rates apply from" and "Rate adjustment" never
fall back to the "Rate" text). Frontend 7c31951; test in `src/components/db/LlpRegistry.test.ts`:
"Rate *" → "One number…", "Rates apply from *" → "First day…", "Reimbursement cap (optional) ·
USD" → "Maximum…", "Nothing" → none):

| Label starts with | Hover text |
|---|---|
| Aircraft / engine / APU | Pick the aircraft, engine or APU this rate belongs to. An aircraft shows its airframe, gear, both engines and the APU. |
| Event | The maintenance event the reserve pays for. Combined = one rate and one reserve shared by several events; any of them can claim from it (e.g. LANDING GEAR = nose + main gear). |
| Applies to | Choose the engines this rate applies to; each keeps its own reserve. Untick one to give the other its own rate. |
| Rate (exact match only) | One number per unit of the basis, in the money of the start date. Example: 95.50 USD per FH. |
| Stub life | Part of each LLP's life expected to be lost at removal; it raises the rate. Example: 10% → 279 ÷ 0.9 = 310 per cycle. |
| Reserve use | Per LLP = each part can only use its own share; Pooled = any LLP can use the whole LLP reserve. |
| Escalation % | % added at each escalation date when no year-specific % is set. Example: 3% Annual: 100 → 103 → 106.09. |
| Escalation frequency | How often the % is applied. Example: Semi-annual at 1.5% ≈ 3.02% a year. |
| Escalation | Catalogue = each year's rate follows that year's price list, stepping on 1 January; % = the start rate grows by your %. |
| First escalation | Date of the first increase; later ones follow the frequency. Example: the lease anniversary. |
| Rates apply from | First day this rate is charged; for LLP rates it also picks the catalogue price year. |
| New rates apply from | Date the new rate replaces the old one; the old one stays in the history. |
| Rate adjustment | Monthly = each month uses the rate of its actual FH/FC; Annually = a fixed applied rate, trued up once a year. |
| Paid per | What the rate is multiplied by: FC for LLPs, FH for engine performance, Month for airframe checks. |
| Payment type | MR = paid monthly into a reserve; EOL = settled once at redelivery from the condition. |
| Delivery condition | Life used at delivery, in the rate's unit; EOL pays for the change from it. Example: 4,000 FH since last shop visit. |
| Direction | One way = only the lessee pays if returned worse; Mirror = the lessor also pays if returned better. |
| Reimbursable | How much comes back at the shop visit. Example: lesser of 4.2M cost and 3.8M reserve = 3.8M. |
| Estimated event cost | Expected shop visit cost, used for 'lesser of cost'. Example: 5,500,000. |
| Reimbursement cap | Maximum paid out per event, whatever the balance. Blank = no cap. |
| Current reserve balance | Balance the lessor confirms on a date; the forecast starts from it. |
| Balance as of | Date of that confirmed balance. |
| Lessor contribution | Lessor's share of the first shop visit for life used before delivery. Example: 600,000. |
| Contribution escalated | Yes = the contribution grows like the rate; No = fixed amount. |

- "Applies to" (the unit pills heading) shows its hint directly.
- Labels with no hover: "Paste the table from Excel *", "Reconciliation date", "First-year FH/FC
  (optional)", "Rate running now · <ccy>", "Took effect on *" / "As of".

**`PROVISION_HINTS`** (`src/lib/hints.ts`; Terms tab (was "Special provisions", frontend 06a770d) `Field` labels look up the label text
exactly; Reserves & claims "Balance as of", "Invoice total", "Max claimable"):

| Label | Where | Hover text |
|---|---|---|
| Provision | Terms, provision type field (key fixed from "Type", frontend e43ae4c) | Rent reduction = lower rent while your own spare engine or APU is fitted to the leased aircraft. |
| Starts | Terms, rent reduction | From the installation date, or a set number of days after it. Example: 30 days after installation. |
| Settled | Terms, rent reduction | Monthly = deducted on each rent invoice; End of lease = built up and paid at redelivery. |
| Replacement engine by lessor | Terms | The lessor provides an engine instead of a shop visit; no claim is made in that window. |
| Max claimable | Reserves & claims, Add a claim check box | The most you can claim now: the smallest of the reserve on the claim date, the cap left and the invoice less the lessor contribution. The limit that binds is named. |
| Invoice total | Reserves & claims, Add a claim | Optional. The shop-visit invoice; the claim cannot be more than this less any lessor contribution. Example: 2,900,000 − 600,000 = 2,300,000. |
| Balance as of | Reserves & claims | Show balances today, at the last invoice entered, or on any date you choose. |

**Upload tabs** (My Database; ⓘ beside the upload / sample buttons, frontend 9df1371):

| Tab | Hover text |
|---|---|
| Utilisation | FH and FC flown per aircraft, engine or APU, per period. Past months are history; the forecast projects from them. Example: SX-ABC, Oct 2026, 310.5 FH, 142 FC. |
| Derate | Average take-off derate % per engine and period; rate tables with derate read it. Example: V10001, Oct 2026, 12.5%. |
| Engines location | Upload the engine installation and removal log; it tells which aircraft each engine flies on and for how long. Example: Removal V10001 from SX-ABC on 14 Mar 2025. |
| LLP registry | Upload an engine's LLP status sheet (P/N, S/N, cycles used, limit). The engine serial can be a column or typed above. Example: one file with 15 LLPs per engine. |
| LLP catalogue | OEM life limits and catalogue prices per engine type; one row per year keeps a price history. Example: Fan disk 2026 = 520,000 USD, 2027 = 548,600 USD. |
| LLP catalogue, switch "Prorate LLP life by thrust" | Counts each cycle against the limit of the thrust the engine flew at (from Engines location and the Thrust map). Example: cycles flown on an A321neo use the 33K limit. |
| Thrust map | Which thrust an engine type runs at on each aircraft type; it picks the LLP limit. Example: PW1100G-JM on A321neo = 33K. |

**`CASHFLOW_HINTS`** (`src/lib/hints.ts`, Cash Flows page, §B7.7; frontend 964445f). Since
frontend 30c95bc the page takes its hover texts from `CF_TIPS` (below); of `CASHFLOW_HINTS` only
`source` and `gap` are still shown, the other four keys are defined but unused:

| Key | Where (since 30c95bc) | Hover text |
|---|---|---|
| mode | unused (was the Mode ⓘ) | Actual: past only — reported utilisation × rates. Projected: future only — starts from your current status. Actual & projected: past, then future; balances carry over. |
| rates | unused (was the Rates ⓘ) | Show or hide a reserve. Totals never change. |
| ownShare | unused (was on Own share) | What the shop visit costs you: cost minus the claim back. |
| source | ⓘ after the marker legend under the Monthly table | Green check = Approved: invoice checked and approved in Invoice Controlling. Dotted = Estimate · not checked yet: utilisation × rate. Blue ring = Projected. Underlined amount: hover to see our estimate. |
| inShop | unused (was on "Shaded = in shop") | Shaded months: unit in the shop. No flying, no MR for those days; rent continues. |
| gap | the start of the Gap chip hover in the Monthly table (30c95bc) | Flying since the last report, found by the status TSN/CSN. Billed once, in the status month. |

**`CF_TIPS`** (`src/lib/cashflow-asset.ts`, frontend 30c95bc; "One move, one example"):

| Key | Where | Hover text |
|---|---|---|
| kind | ⓘ after the Asset kind switch | Pick Aircraft, Engine or APU. An aircraft also shows its installed engines and APU. |
| asset | ⓘ after the asset picker | The asset to show. Type to search, e.g. “TS-QAX” or “ESN QE101”. |
| mode | ⓘ after the Mode switch | Actual = past months from reported flying. Projected = future from your current status. Actual & projected joins both and carries the balances. |
| window | ⓘ after the From → To inputs | Limits the months shown; balances never change. Quick picks count from the status month. |
| rates | ⓘ after the "Rates" label | Click a reserve to hide it from charts and table. Totals stay for the whole asset. |
| filter | ⓘ after the Event / Asset / serial multi-selects (when one shows) | Keeps only the reserves of these events or units. Example: PRSV on QE101 only. |
| export | hover title of the Export button | Excel = this screen plus every line; CSV = every line. Uses the same filters. |
| rentMr | KPI "Rent + MR paid" | Rent and maintenance reserves billed in the window. Approved invoice amounts win over estimates. |
| claims | KPI "Claims back" | Money the lessor pays back for shop visits in the window. Negative = money back, as in the table. |
| costs | KPI "Event costs" | Shop visit costs starting in the window, priced in the visit year. Example: 5.0 M × 1.04² = 5.41 M in 2027. |
| own | KPI "Own share", Shop visits header "Own share" | Cost minus claim, per visit starting in the window. What the shop visit really costs you. |
| balance | KPI "Reserve balance[ at <Mon YYYY>]" | Sum of reserve balances at the last month shown. At redelivery it is what the lessor keeps. |
| retained | KPI "Retained by lessor at redelivery" | Reserve balances left with the lessor at redelivery, whole lease. |
| eol | KPI "End of lease" | End-of-lease compensation in the window. |
| checked | KPI "Checked" | Past months where every rent and MR figure comes from an approved invoice. |
| cash | ⓘ in the "Cash per month" panel header | Bars = cash per month: up is paid out, down is received. Hatched = projected; click a bar to open the month. |
| balances | ⓘ in the "Reserve balances" panel header | One line per reserve. Drops to zero at a claim, then builds again; an entered balance resets it from its date. |
| util | ⓘ after "Shaded = in shop" (Utilisation chart) | Aircraft flying per month. Shaded months = a unit in the shop. |
| entered | defined, not used on screen (same text as the `balance_entered` flag) | Balance reset to the figure you entered. Example: 1,200,000 on 30 Jun 2026. |
| diff | defined, not used on screen (same text as the `invoice_difference` flag) | Approved invoice differs from our estimate. Hover the amount to see our figure. |
| tat | Shop visits header "TAT days" | Days in the shop. No flying and no hourly MR for those days; rent continues. |
| claim | Shop visits header "Claim date" | Claim is paid the month the unit comes back. Back after redelivery = claimed at redelivery. |
| source | Lines table header "Source" | Approved = invoice approved; Estimate = utilisation × rate; Projected = future; Recorded visit = from Event History. |
| missing | ⓘ after the "Missing status" heading | A reserve without current TSN/CSN gets no projected shop visit. Add Unit_Status to fix. |
| endOfLease | ⓘ in the "End of lease" panel header | Per reserve at redelivery: MR paid, claims back, balance and what the lessor keeps. |

The flag badges of the Monthly table, Shop visits and Lines table have their own hover texts
(`FLAG_TEXT`, §B7.7).

**`IC_HINTS`** (`src/lib/hints.ts`, Lease Manager → Invoice Controlling, §B7.8; frontend
30c95bc; "One move, one example". Test: every text contains "Example", is under 170 characters
and contains none of accrual / computed / performed / correction):

| Key | Where | Hover text |
|---|---|---|
| board | ⓘ of the view button "Monthly board" | Month by month: our estimate, what the lessor invoiced, the difference. Click a cell to review it. Example: Nov 2026 PRSV. |
| find | ⓘ of the view button "Find invoices" | Every invoice, all leases. Filter, or describe what you need. Example: PRSV claims for SX-DVS in H1 2026. |
| close | ⓘ of the view button "Estimates for close" | Lines without an approved invoice for the month you close. Example: Nov 2026 → book these estimates. |
| category | "Category" (board switch, Find, upload dialog, Documents → Invoices) | Rent, Maintenance reserves (monthly MR) or Maintenance claims (money back after a shop visit). Example: PRSV claim → Maintenance claims. |
| from | "From" (board, Find, Documents → Invoices) | First month shown. Example: 2026-01. |
| to | "To" (board, Find, Documents → Invoices) | Last month shown. Example: 2026-12. |
| upload | ⓘ after the board's "Upload invoice", title of the header button, upload dialog title and "File (PDF)" | Drop the lessor's PDF. Claude reads it, finds the lease and fills Invoiced. Example: INV-2611.pdf. |
| uploadMonth | upload dialog "Month" | Month the invoice covers. Example: 2026-11. |
| cell | board header "Month" | Top: estimate. Middle: invoiced. Bottom: difference. Red = over the limit, amber = approved anyway. Example: 1,000.00 / 1,200.00 / +200.00. |
| rate | review table header "Rate" | Which rate this line pays. Change it if Claude picked wrong. Example: “Eng #2 Perf. Restoration” → PRSV ESN 123. |
| approve | hover title of a line's "Approve" | Accept this line. MR lines go to the reserve ledger; utilisation never changes. Example: PRSV Nov 2026 → reserve +31,000.00. |
| reject | hover title of a line's "Reject" | Refuse this line. Give a short reason. Example: Wrong FH. |
| approveAll | ⓘ after "Approve all" | Approve every open line that has a rate. Example: 4 lines matched → 4 approved. |
| rejectAll | ⓘ after "Reject all" | Reject every open line. Give one reason. Example: Sent twice. |
| duplicate | ⓘ after "Approve as additional" / "Reject as duplicate" | Same item and month as an earlier invoice. Additional = count both; Duplicate = drop this one. Example: INV-2611 sent twice. |
| pickLease | "Lease" of the lease picker | Claude was not sure. Pick the lease this invoice belongs to. Example: DVS · SX-DVS. |
| allAssets | ⓘ after the "All assets" switch | Off = only this asset. On = every asset. Example: on → all lessors' invoices. |
| describe | "Describe what you need" | Type what you want in plain words; Claude turns it into filters you can remove. Example: rejected rent invoices 2026. |
| lessor | Find "Lessor" | Part of the lessor name. Example: Aercap. |
| status | "Status" (Find, Documents → Invoices) | Where the invoice stands. Example: To review. |
| type | "Type" (Find, Documents → Invoices) | Invoice, credit note (money back) or debit note (extra charge). Example: CN-12 → Credit note. |
| amount | Find "Min amount" / "Max amount" | Total of the invoice, sign ignored. Example: min 10000. |
| invoiceNo | "Invoice no." (Find, Documents → Invoices) | Any part of the number. Example: 2611. |
| text | Find "Text" | Words found in the invoice or its lines. Example: APU. |
| closeMonth | Estimates for close "Month" | Month you are closing. Blank = the next one to close. Example: 2026-11. |
| export | ⓘ after the Estimates for close "Export Excel" / "CSV" buttons | Download the list for your books. Example: Excel for the month-end file. |

**`SETTING_HINTS`** (`src/lib/hints.ts`, frontend 30c95bc; ⓘ in the Setting cell of My Database
→ Config → Settings, `settingHint(sheet, setting)` only for sheet "Config"):

| Setting | Hover text |
|---|---|
| Close_Working_Day | Month M closes on this working day of month M+1 (Sat/Sun skipped). Example: 5 → Nov 2026 closes on 7 Dec 2026. |
| Close_Reminder_Working_Days | The bell starts warning this many working days before the close. Example: 3 → from 2 Dec 2026. |

(Texts since frontend 1077b95; before it "07 Dec 2026" / "02 Dec 2026". The backend Config keys
`Rent_Grace_Days`, `Reserve_Due_Working_Day`, `Claim_Reminder_Days` and `Control_From` of backend
fd2fa77 have no hover text yet.)

- **Sub-tab notes** (`PART_NOTE`, `SheetParts.tsx`; a plain line, not a hover): Event_Costs →
  "Cost of one shop visit. Used in Cash Flows at each projected visit, escalated to the visit
  year."; Accounting_Calendar (30c95bc) → "Close date for a given month. Wins over
  Close_Working_Day for that month."
- **`REPLACE_UNIT_HINT`** (frontend 06a770d; text since 5c40a3b): ⓘ after the "Replace engine /
  APU" button on the Lease overview (§B7.5): "Pick the position, the new serial and the dates.
  Check shows what changes (rates, balances) before Save." (Before 5c40a3b: "A replacement
  arrived? Pick the position, the new serial and the date. The old unit is removed the day before,
  the new one installed on that date. Forecasts and cash flows follow at once.")
- **Step 1 hover texts** (frontend 5c40a3b, inline in the components, §B7.5): Replace engine /
  APU "Close the old <word>'s balance" → "Paid out on the date: one cash line, then 0."; Rent
  schedule "Record from" → "Rent, MR, balances and invoice checks start on this date. Opening
  balances are dated on it."; rate wizard "EOL paid becomes MR reserve" → "On: the EOL amount paid
  is added to this rate's reserve on the payment date (claimable). Off: a one-off cash item.";
  Reserves "Carry balance" Amount → "Blank: the balance on that date."; Add an asset Type column →
  "Blank: taken from the Thrust map."
- **Other hover texts:** event tables "Back in service" header (§B7.2); Lease overview "Rent
  schedule" ⓘ (text inline in `LeaseDetails.tsx`, §B7.5); button titles on the rate cards
  ("Edit this rate", "Amend: new rates from a date (the older rate is kept for history)", "Copy
  this rate to another engine or event") and on rent steps ("Remove this step (the rent before it
  carries on)").

### B7.7 Cash Flows (`/cashflows`, frontend 964445f)
One aircraft, engine or APU at a time, on the backend cash flow by asset (§B5.15). The page never
recalculates money: every amount, balance and total comes from the API; the page only groups,
hides and formats.

**Files.**
- `src/routes/_authenticated/cashflows.tsx`: route `/_authenticated/cashflows`, `seo("Cash
  Flows", "Cash flow by aircraft, engine or APU: rent, MR paid, shop visit costs, claims back and
  reserve balances.")`, component `AssetCashFlow`.
- `src/components/cashflow/AssetCashFlow.tsx` (page, filter bar, KPI strip, missing status,
  Notes), `CashFlowCharts.tsx` (charts), `CashFlowTable.tsx` (Monthly table, Shop visits, source
  markers), `CashFlowLines.tsx` (Lines table).
- `src/lib/cashflow-asset.ts`: pure helpers (`cfQuery`, `cfPath`, `cfExportPath`,
  `fullCashFlow`, `ym`, `monthLabel`, `thisMonth`, `QUICK_PICKS`, `quickRange`, `STATUS_LABEL`,
  `monthRows`, `checkedMonths`, `chartMonths`, `kpis`, `rateLabels`, `visitSort`, `FLAG_TEXT`,
  `BADGE_FLAGS`, `TYPE_LABEL`, `typeLabel`, `sourceLabel`, `serialOf`, `eventOf`, `LINE_COLS`,
  `lineValue`, `lineOptions`, `filterSortLines`, `NO_LINE_FILTER`, `KIND_LABEL`, `MODES`; since
  frontend 30c95bc also `dayLabel` (no time zone shift; since frontend 1077b95 it calls
  `format.dayLabel`: "2026-12-07" → "7 Dec 2026", no leading zero; before it "07 Dec 2026"), `anchorMonth`, `unitSerials`, `eolRows`, `visitSourceLabel`, `missingDetailText`,
  `MISSING_REASON`, `flagWords`, `CF_TIPS`).
- `src/lib/hints.ts` `CASHFLOW_HINTS` and, since 30c95bc, `CF_TIPS` in `cashflow-asset.ts`
  (§B7.6).
- `src/types.ts`: `CfAssetKind` = AIRCRAFT | ENGINE | APU; `CfMode` = performed | projection |
  combined; `CfAsset {kind, id, label, lease_ids, first_month, last_month, has_status}`; `CfRate
  {rate_label, unit_id, serial, event_id, currency}`; `CfSource` = invoiced | estimate | projected
  | actual_visit; `CfLine` (the API `lines[]` keys of §B5.15 + optional `period_no`); `CfVisit`;
  `CfTotal {month, currency, rent, mr, eol, event_costs, claims, own_share, total}`;
  `CfMissingStatus {unit_id, serial, unit_kind, event_ids, text}`; `AssetCashFlow` (the response
  keys of §B5.15); `CfParams {kind, asset, mode, from, to}` (from / to = YYYY-MM, blank = all).
  Since 30c95bc (merged interface declarations): `AssetCashFlow` + `hidden_rates: string[]`,
  `utilisation: CfUtilMonth[]`, `end_of_lease: CfEndOfLease[]`; `CfUtilMonth {month, fh, fc,
  apu_hours, in_shop_days_by_unit}`; `CfEndOfLease {lease_id, rate_label, unit_id, serial,
  event_id, currency, redelivery, mr_paid, claims_paid, balance_at_redelivery,
  retained_by_lessor, eol}`; `CfMissingStatus` + `details?: {event_ids, reason, text}[]`;
  `CfVisit` + `claim_date?`.
- The old page (filters Lease / Asset / From / To / Tag on `GET /finance/cashflows`, tags actual /
  computed / projected) is removed. Its helpers in `src/lib/db.ts` (`filterLines`,
  `monthlyTagged`, `tagOf`, `assetOptions`, `EMPTY_CF_FILTER`) remain, used only by
  `src/test/db.test.ts` (still there at 30c95bc).

**Data calls** (`src/lib/api.ts`, `src/lib/queries.ts`):
- `api.cashflowAssets()` → `GET /finance/cashflows/assets` (null → `[]`; mock mode `[]`). Query
  `q.cashflowAssets(enabled)`: key `["finance", "cashflows", "assets"]`, no retry.
- `api.cashflowAsset(p)` → `GET /finance/cashflows/asset?<cfQuery(p)>`, the answer passed through
  `fullCashFlow(r, p)`: asset / kind / mode default to the params, `status_month` and
  `last_utilisation_month` to null, every list to `[]`, each line's `flags` to `[]` and `note` to
  "", each visit's `flags` and `event_ids` to `[]`; since 30c95bc also each missing-status
  entry's `event_ids` and `details` to `[]`, `hidden_rates` and `end_of_lease` to `[]`,
  `utilisation` to `[]` with each month's `in_shop_days_by_unit` to `{}` (test: "fills the new API
  keys when an older backend leaves them out"). Query `q.cashflowAsset(p, enabled)`: key
  `["finance", "cashflows", "asset", kind, asset, mode, from, to]`, enabled only with an asset, no
  retry, `placeholderData` = the previous answer (the page uses an answer only when its `asset`
  equals the chosen asset).
- `api.cashflowAssetExport(p, format, rates?)` → `GET /finance/cashflows/asset/export?<cfQuery(p,
  rates, format)>` with the user's token; the file is downloaded under the name in the
  Content-Disposition header, else `cashflow_<asset>_<mode>.<xlsx|csv>`.
- `cfQuery(p, rates?, format?)`: `asset`, `kind`, `mode` always; `from` and `to` only when not
  blank; `rates` (labels joined by ",") only when a non-empty list is given; `format` last.
  Examples (tests): `{AIRCRAFT, TS-EXA, projection, from 2026-01, to ""}` →
  `/finance/cashflows/asset?asset=TS-EXA&kind=AIRCRAFT&mode=projection&from=2026-01`;
  `cfExportPath({ENGINE, 900111, combined, 2026-01, 2026-12}, "xlsx", ["Rent", "PRSV ESN
  900111"])` →
  `/finance/cashflows/asset/export?asset=900111&kind=ENGINE&mode=combined&from=2026-01&to=2026-12&rates=Rent%2CPRSV+ESN+900111&format=xlsx`.
- The page never sends `rates` to `GET /finance/cashflows/asset` (test: no call has a `rates`
  key). Hiding a rate is done on screen only, so KPIs and month totals always cover every rate.
  `rates=` is sent only on export (below). Every change of kind, asset, mode, From or To refetches.

**Page states** (title "Cash Flows" in every state):
1. Snapshot or database status loading → table skeleton (5 rows).
2. Nothing loaded (no Excel snapshot, no saved database, no session) → `EmptyState` with its
   default text "Upload your database to begin — nothing is pre-loaded." (while the database is
   opening: "Opening your database…").
3. Asset list loading → skeleton (5 rows); asset list error → the message in red (`role="alert"`).
4. No assets → EmptyState "No leases or event costs yet. Add a lease in Lease Manager."
5. Asset chosen, cash flow not there yet → six KPI skeletons + table skeleton (6 rows); cash flow
   error → the message in red (`role="alert"`).
6. Cash flow with no month in the window → KPI strip, missing status, then a panel "No cash flow
   in this window." (Shop visits, Notes and Lines still follow when present).
- Header subtitle (when a cash flow is shown): "Lease <lease_ids joined ", ">" and "Status <Mon
  YYYY>" (the status month), joined by " · ", each part only when present.
- The page uses the Lease Manager look (`.lm` wrapper, filter bar `.lm-bar`, §B7.5).
- Months are written "Mon YYYY" (`monthLabel`, e.g. "Sep 2026") everywhere on screen; amounts
  with 2 decimals, quantities with 1.

**Filter bar** (sticky under the top bar, `data-testid="cf-filters"`; since frontend cd88304
`lm-bar sticky top-16 z-40 … rounded-xl border border-border bg-card px-4 py-3 shadow-md` — solid
card background and z-index 40, before `z-20 … bg-card/95 … backdrop-blur`), top to bottom:
- Row 1:
  - **Asset kind** switch (segmented, group "Asset kind"): Aircraft | Engine | APU. A kind with no
    asset is disabled. On first load the page opens on Aircraft; when no aircraft exists it moves
    to the first kind (order Aircraft, Engine, APU) that has assets, then to that kind's first
    asset (API order: AIRCRAFT, ENGINE, APU, then id). Changing the kind picks the kind's first
    asset and resets the rate filters (hidden chips, Event, Asset / serial, selected month); From,
    To and mode are kept. Followed by an ⓘ (`CF_TIPS.kind`, 30c95bc).
  - **Asset picker** (aria-label "Asset"; options = the `label` of each asset of the kind, e.g.
    "TS-EXA (A320)", "ESN 900111 (CFM56-5B4)"): fewer than 15 assets → a plain drop-down; 15 or
    more → a searchable list (button showing the label or "Choose…", search box "Search…",
    empty result "Nothing found.", matching on "<label> <id>", a check mark on the current
    asset). Changing the asset resets the rate filters as above. Followed by an ⓘ
    (`CF_TIPS.asset`).
  - **Mode** switch (segmented, group "Mode") + ⓘ (`CF_TIPS.mode` since 30c95bc; before it
    `CASHFLOW_HINTS.mode`), exactly three buttons in this order:

    | Label | API `mode` |
    |---|---|
    | Actual | performed |
    | Actual & projected (default, pressed at start) | combined |
    | Projected | projection |

  - Right side: a spinner (aria-label "Updating") while the cash flow refetches, and **Export**
    (outline button with a download icon, aria-label "Export cash flow", hover title
    `CF_TIPS.export`, disabled without an asset) → menu "Excel (.xlsx)" / "CSV".
- Row 2:
  - **From** → **To**: two month inputs (aria-labels "From" / "To"), blank at start (= the whole
    result), separated by "→", then an ⓘ (`CF_TIPS.window`).
  - **Quick picks** (pill buttons; a pick shows pressed when From and To equal its range; since
    30c95bc each pill's hover title is "<Mon YYYY> – <Mon YYYY>" of its range),
    `quickRange(pick, asset, anchor)` with M = the anchor month: since frontend 30c95bc
    `anchorMonth(status_month)` = the result's status month (YYYY-MM), else the browser's current
    month (before 30c95bc always the browser month). "This year" = the anchor's year:

    | Label | From | To |
    |---|---|---|
    | Last 12 months | M − 11 months | M |
    | This year | January of the current year | December of the current year |
    | Next 5 years | M | M + 59 months |
    | Full lease | the asset's `first_month` (YYYY-MM) | the asset's `last_month` (blank when null) |

    Test (now = 17 Dec 2026): Last 12 months 2026-01 → 2026-12; This year 2026-01 → 2026-12; Next 5
    years 2026-12 → 2031-11; Full lease of TS-EXA (first 2026-01-01, last 2029-12-01) 2026-01 →
    2029-12. Anchor tests (30c95bc): anchor "2025-11-01" → Last 12 months 2024-12 → 2025-11;
    "2025-11" → This year 2025-01 → 2025-12, Next 5 years 2025-11 → 2030-10; `anchorMonth("2025-11-01")`
    = "2025-11", `anchorMonth(null)` = the current month; on the page (status month Nov 2026)
    "Last 12 months" sends from 2025-12, to 2026-11.
  - **Chart currency** switch (segmented, group "Chart currency", right aligned), only when the
    month totals hold more than one currency; default = the currency of the first RENT line, else
    the first currency in alphabetical order.
- Row 3 (only when the result has at least one reserve rate):
  - **Event** multi-select (only when the rates have more than one event) and **Asset / serial**
    multi-select (only when they have more than one serial), followed by an ⓘ (`CF_TIPS.filter`)
    when either shows. Options come from `rates` without
    Rent: event = `event_id`, else "—"; serial = `serial`, else `unit_id`; sorted. Multi-select
    button text: "All" / the one value / "<n> selected"; its list starts with "Clear selection"
    when something is ticked. They narrow which rate chips are offered.
  - **Rates** label + ⓘ (`CF_TIPS.rates` since 30c95bc), then one chip per reserve rate label (`rateLabels` =
    `rates[].rate_label` without "Rent", in API order, e.g. "PRSV ESN 900111", "LLP ESN 900111",
    "6Y") that passes Event and Asset / serial. A chip on: solid border, filled dot in the rate's
    colour; off (clicked): dashed border, label struck through, hollow dot. "Show all" (link)
    appears when fewer than all labels are shown; it resets hidden chips, Event, Asset / serial and
    the selected month.
  - Rate colour = `PALETTE[index of the label among all labels % 12]`, PALETTE = #8b7cf6, #17b3a3,
    #e0a458, #3987e5, #d55181, #199e70, #c98500, #6aa5ff, #b07cd8, #5fc4b8, #e07a5f, #9bc53d.
  - What the rate filters change: the MR / end-of-lease / event-cost / claim series of the cash
    chart, the lines of the reserve-balance chart and the rate column groups of the Monthly table.
    They never change the KPIs, the Month total columns or the Lines table (tests: hiding "LLP ESN
    900111" or picking Event "LLP" removes / keeps the column groups while the KPI tiles and the
    footer Total stay the same).

**Export (bar).** Same params as the screen (kind, asset, mode, from, to). `rates` = ["Rent", …the
shown labels] only when fewer than all labels are shown (hidden chips or Event / Asset / serial
filter), else not sent (= all). On failure a toast shows the error message, else "Export failed".
File layout §B5.15. Tests: all shown, Excel → `(params, "xlsx", undefined)`; "LLP ESN 900111"
hidden, CSV → `["Rent", "PRSV ESN 900111"]`; Event "LLP" → `["Rent", "LLP ESN 900111"]`.
Since backend 8480c71 the file's "Month total" columns are the response `totals`, computed before
the `rates` filter, so they equal the screen's (D1 of "Cash flow" names the hidden rates and says
"Month totals still include every rate."); the earlier note that an export with hidden rates had
smaller month totals no longer applies. The backend also returns `period_no` on every line now
(the Lines table's Period column had shown "—"), `hidden_rates`, `utilisation`, `end_of_lease`,
`visits[].claim_date` and `missing_status[].details`. Since frontend 30c95bc the page uses
`utilisation` (Utilisation chart, shop days), `end_of_lease` (End of lease panel and KPI tiles),
`claim_date` (Shop visits), `details` (Missing status) and shows `period_no` in the Lines table;
`hidden_rates` is read into the response but not shown.

**No-status note** (mode is not Actual and the chosen asset has `has_status` false; amber,
`role="note"`): "No current status for <asset label>. Upload Unit_Status (TSN, CSN, as-of date) to
project. “Actual” works without it." Switching to Actual hides it (test).

**KPI strip** (since frontend 30c95bc six to eight tiles; grid 2 per row, 4 from md, from xl
`repeat(auto-fit, minmax(150px, 1fr))`; before it six tiles 2 / 3 / 6 per row).
`kpis(cf, {from, to})` works per currency; each tile shows one line per currency in compact form
"USD 1.5M" (up to 2 decimals), hover = the exact figure "1,500,000.00 USD"; "—" when empty. Sign
rule as in the table (30c95bc): money out positive, money back (claims) negative. Every tile has
an ⓘ (`CF_TIPS`, §B7.6). Tiles in order:

| Tile (accent) | Value per currency | Shown |
|---|---|---|
| Rent + MR paid (blue) | Σ (rent + mr) of the API `totals` (before 30c95bc Σ (rent + mr + eol)) | always |
| End of lease (amber) | Σ eol of the `totals`; a currency with \|Σ\| < 0.005 shows no line | only when some currency has \|eol\| ≥ 0.005 |
| Claims back (green) | Σ claims of the `totals`, negative (before 30c95bc Σ \|claims\|) | always |
| Event costs (pink) | Σ event_costs of the `totals` | always |
| Own share (amber) | Σ `own_share` of the **visits** whose month (`visit_month`, else `start`) is inside From / To (blank = open); null (—) when none; never split per month (before 30c95bc Σ own_share of the month totals) | always |
| Reserve balance[ at <Mon YYYY>] (teal) | for each reserve rate label, the `balance_after` of its last non-rent line in the window that has one; summed per currency; the label adds " at <Mon YYYY>" = the latest of those lines' months | always |
| Retained by lessor at redelivery (red) | Σ `end_of_lease[].retained_by_lessor` (whole lease, not the window) | only when some entry has a value |
| Checked (green) | "X of Y months", hover "Months whose figures are all approved"; "—" when Y = 0 | always |

Checked rule (`checkedMonths`): Y = month rows of the window that are not projected (month ≤ the
status month); X = those whose status is "approved" (below). Test fixture (fictional TS-EXA, ESN
900111, status month Nov 2026; lines Sep 2026 – Feb 2027): Rent + MR paid = 1,500,000 + 37,800 +
13,252.50 + 74,400 + 16,800 + 6,000 + 21,600 + 15,390; Claims back −950,600 (tile "-950.6K");
Event costs 5,408,000; Own share 4,457,400 (5,408,000 − 950,600; the visit starts 15 Dec 2026:
window from 2027-01 → null, window 2026-12 → 4,457,400); Reserve balance 434,642.50 (PRSV 0 + LLP
434,642.50), label "Reserve balance at Feb 2027"; Retained by lessor 1,452,000 (812,000 + 640,000,
tile "1.45M"); no End of lease tile; Checked "1 of 3 months" (Sep approved; Oct, Nov estimate).
Without `end_of_lease` in the response, retained is null and the tile is hidden.

**Month rows** (`monthRows(cf)`; one row per month with a line or a total, ascending):
- Rent = Σ RENT + RENT_REDUCTION amounts; "rent approved" when any of them has source invoiced;
  rent estimate = Σ their `estimate_amount`.
- Per rate label (non-rent lines) one cell: Qty = Σ MR_ACCRUAL `quantity`; unit = its
  `quantity_unit`; Rate = the MR_ACCRUAL `rate`; approved / projected = an MR_ACCRUAL with source
  invoiced / projected; estimate = Σ MR_ACCRUAL `estimate_amount`; in-shop days = the largest
  MR_ACCRUAL `in_shop_days`; Gap = the GAP line; Amount = Σ MR_ACCRUAL + GAP + ADJ_DEBIT +
  ADJ_CREDIT + EOL_COMP (no such line → no amount); Balance = the last `balance_after` of the
  label in the month; flags = the union of its lines' flags.
- Since frontend 30c95bc a per-month rate (MR_ACCRUAL with `quantity_unit` MONTH) runs on in the
  shop: its in-shop days are not counted and its `in_shop` flag is dropped (no "·<n>d", no Shop
  mark on that rate). Month in-shop days = the largest MR_ACCRUAL `in_shop_days` of the non-MONTH
  rates, raised to the largest day count of any unit in the API `utilisation[].in_shop_days_by_unit`
  of that month (every unit, airframe checks too). Test: a "6Y TS-EXA" MONTH line with 17 shop
  days and flag in_shop in Dec 2026 → that cell 0 days, no in_shop flag; PRSV cell 17; month 17.
- Before 30c95bc the rows also held FH / FC / APU h = the largest MR_ACCRUAL quantity of each unit
  (MONTH ignored); since 30c95bc the flying comes from the API `utilisation` (charts, below).
- Month status: month after the status month → **projected**; else, over the month's RENT,
  RENT_REDUCTION and MR_ACCRUAL lines: all with source invoiced → **approved**, some → **part
  approved**, none → **estimate**. Words (`STATUS_LABEL`): approved "Approved", part approved
  "Partly approved", estimate "Estimate · not checked yet", projected "Projected".

**Missing status** (`missing_status` non-empty; amber, `role="note"`, aria-label "Missing
status"): heading "Missing status" + ⓘ (`CF_TIPS.missing`). Since frontend 30c95bc: one entry per
unit with its serial (else unit_id) printed once, then one sub-line per `details[]` item (when the
API sends none: one sub-line from `event_ids` / `text`): a small amber reason tag (`MISSING_REASON`:
no_status "No status", no_llp_list "No LLP list", not_in_events "Not in Events"; no tag for
another reason) and the detail text without its leading "<…serial…>: " (`missingDetailText`:
when the part before the first ": " contains the serial, it is cut and the first letter is
capitalised; else the text as given). Test: unit 900222 named once, two details; no_status reads
"No status" + "No current status for PRSV — shop visits not projected."; "ESN 900222: no LLP list
— LLP replacements not projected." → "No LLP list — LLP replacements not projected.". (Before
30c95bc one line per unit "<serial> · <event_ids> — <API text>".) When `skipped` is non-empty a small grey "<n> skipped" sits beside it, its
hover listing "<unit_id>[ <event_id>]: <reason>" one per line.

**Charts.** All three: x-axis months "Mon YYYY", y-axis compact numbers, no animation. A click on
any month (bar, line or empty space) selects that month in the Monthly table and scrolls the row
to the centre (smooth). Reference lines: "Status" (amber, dashed, label top-left) at the status
month and "Today" (grey, dotted, label top-right) at the browser's current month, each only when
that month is on the chart; "Today" is left out when it equals the status month. Tooltip box:
header "<Mon YYYY> · <status word>" (`STATUS_LABEL` of the month); then only items that are not
zero; "Nothing this month" when none.
1. **"Cash per month"** (+ " · <ccy>" when there is a chart currency), full width,
   `data-testid="cash-chart"`, stacked bars around zero (`chartMonths`: with more than one
   currency only the lines of the chart currency; with one, all lines):

   | Series | Colour | Lines summed |
   |---|---|---|
   | Rent paid | #3987e5 | RENT + RENT_REDUCTION (never filtered by the rate chips) |
   | MR paid | #8b7cf6 | MR_ACCRUAL + GAP + ADJ_DEBIT + ADJ_CREDIT of the shown rates |
   | End of lease | #c98500 | EOL_COMP of the shown rates |
   | Event costs out | #d55181 | EVENT_COST of the shown rates |
   | Claims back | #199e70 | MR_CLAIM + LESSOR_CONTRIBUTION of the shown rates (negative, below zero) |

   A series that is zero in every month is left out (legend included). Bar look per month:
   Approved = solid colour; Estimate · not checked yet and Partly approved = the same colour
   lighter (opacity 0.62); Projected = hatched (45° stripes of the colour over a 28 % tint). Legend
   line under the chart: "Approved" (solid swatch), "Estimate · not checked yet" (lighter swatch),
   "Projected" (hatched swatch), "Click a month to open it in the table". Tooltip
   (`cashTipItems(d, ccy)`): each non-zero series "<amount 2 dp> <ccy>" with its colour; "MR
   paid" is followed by one indented line per rate label with a non-zero amount (no currency).
   Export (icon menu) `cashflow_monthly`: Month, Status, Rent paid, MR paid, End of lease, Event
   costs out, Claims back (+ PNG of the chart). Since 30c95bc an ⓘ (`CF_TIPS.cash`) sits before
   the export menu. Tests: Oct 2026 → items ["Rent paid"] and header
   word "Estimate · not checked yet"; Feb 2027 → status projected, items ["Rent paid", "MR paid",
   "PRSV ESN 900111", "LLP ESN 900111", "Claims back"]; Sep 2026 → approved.
2. **"Reserve balances"** (+ " · <ccy>"), left half: one line per shown rate label that has a
   balance (with a chart currency, only rates in that currency), in the rate colour; a month without a balance keeps the previous one (carried forward;
   blank before the first). Tooltip: each label's balance (2 dp). Empty: "No reserve balance."
   Export `cashflow_balances`: Month + one column per label. Header: ⓘ (`CF_TIPS.balances`, 30c95bc)
   always, then the export menu when a line is shown.
3. **"Utilisation"**, right half: lines FH #3987e5, FC #17b3a3, APU h #e0a458 (only those that
   have values); in-shop months shaded amber (12 %) as runs of consecutive months. Since frontend
   30c95bc the values are the API `utilisation[]` of the month (`fh`, `fc`, `apu_hours`: the
   aircraft's or unit's flying; before it the largest MR quantity per unit), and the shop days come
   from `in_shop_days_by_unit` (units with > 0 days, keyed by serial via `unitSerials` — the first
   serial seen for the unit_id in rates, visits, lines; else the id); month in-shop days = the
   most of them. Header text "Shaded = in shop" + ⓘ (`CF_TIPS.util`; before 30c95bc `inShop`).
   Tooltip (`utilTipItems`): FH / FC / APU h (1 dp), then, when any unit is in the shop, "In shop
   <n> d" and one indented line per serial "<serial> <n> d". Empty: "No utilisation." Export
   `cashflow_utilisation`: Month, the shown of FH / FC / APU h, "In shop days", "In shop" (e.g.
   "900111 17 d, APU-7 13 d"). Test: Dec 2026 FH 300, FC 150, APU h 190, shop {900111: 17}; Feb
   2027 in shop 13 d, tooltip items FH, FC, APU h, In shop, 900111, APU-7; Sep 2026 0.

**Monthly table** (panel "Monthly", max height 68 % of the window, sticky header, first column and
footer; since frontend cd88304 its scroll box has `className="isolate"` — its own stacking context,
so the sticky header and month column scroll under the filter bar; every `TableWrap` of
`components/ff/ui.tsx` is `isolate` too):
- Header row 1: "Month" (over both header rows), one group per shown rate label (four columns,
  label as the API gives it), "Month total". Header row 2: per rate the unit ("FH", "FC", "APU h",
  "Month"; "Qty" when unknown), "Rate", "Amount", "Balance"; then the Month total columns
  (`TOT_KEYS`, since frontend 30c95bc): "Rent", "MR paid", "End of lease" (only when some month
  total has |eol| ≥ 0.005), "Event costs", "Claims", "Total" — Rent + MR paid (+ End of lease) +
  Event costs + Claims = Total; no "Own share" column any more (own share is per visit: KPI and
  Shop visits). Before 30c95bc: "Rent", "Event costs", "Claims", "Own share" (+ ⓘ), "Total". Test:
  the last five headers are Rent, MR paid, Event costs, Claims, Total; Feb 2027 MR paid = 21,600 +
  15,390, Claims −950,600, 300,000 + MR paid + Event costs + Claims = Total.
- Month cell: status marker (Approved = green check; Partly approved = faded green check;
  Estimate · not checked yet = small dotted grey circle; Projected = small blue ring; hover = the
  word), the month, and an amber "Shop" tag (hover "In shop <n> days") when in shop.
- Rate cells: Qty (1 dp, else "—") followed by an amber "·<n>d" (hover "In shop <n> days") when
  the unit was in the shop; Rate (2 dp, grey; blank when none); Amount: source marker (green
  check when approved, blue ring when projected, else dotted) + amount (2 dp; negative green;
  "—" when the rate had no amount that month). When an approved amount differs from our estimate
  by 0.01 or more the amount is dotted-underlined with hover "Estimate <estimate 2 dp>". A Gap
  adds an amber "Gap" chip (hover since 30c95bc "<`CASHFLOW_HINTS.gap`> [<gap note> · ]<qty 1
  dp> × <rate 2 dp> = <amount 2 dp>"; before it "<gap note> · <qty> × <rate> = <amount>"; e.g.
  note "status TSN 45,670.0 − expected 45,050.0") and tints the amount cell amber; then the flag
  badges (below); Balance (2 dp, else "—").
- Month total: Rent = the month's rent with its marker (approved when any rent line is approved;
  hover estimate when different), "—" when zero and not approved; MR paid, (End of lease), Event
  costs, Claims, Total = the API totals of the month (cells carry `data-tot="<key>"`) (one figure per currency, each followed by its small
  currency code when there is more than one currency; "—" when zero; negatives green; Total
  medium weight).
- Rows: click = select (highlighted with an outline; no scroll); projected rows slightly dimmer;
  a month with a Gap has the whole row tinted amber.
- Footer "Total": per rate Σ Qty (1 dp, "—" when 0), blank, Σ Amount, closing balance (last
  balance in the window); Month total columns = Σ of the API totals of all rows, per currency.
- Under the table, the marker legend (`data-testid="source-legend"`) + ⓘ (`CASHFLOW_HINTS.source`),
  each item = marker icon + word + text: [green check] "Approved" " — invoice approved in Invoice
  Controlling" (30c95bc; before it "— invoice checked in Invoice Controlling"); [dotted circle]
  "Estimate · not checked yet" " — utilisation × rate"; [blue ring] "Projected".
- Export (icon menu) `cashflow_table`: "Month", "Status" (the word), per shown rate "<label>
  <unit|Qty>", "<label> Rate", "<label> Amount", "<label> Balance", then the Month total columns
  as shown ("Rent", "MR paid", ["End of lease",] "Event costs", "Claims", "Total") from the API
  totals (with more than one currency: each per currency, "<name> <ccy>"); PNG of the table.
- **Flag badges** (`FLAG_TEXT` [short, hover]; only the flags in `BADGE_FLAGS` show as badges in
  the Amount cell; the others have texts but no badge):

  | Flag | Badge | Hover | Badge shown |
  |---|---|---|---|
  | no_utilisation | No util. | No utilisation reported for this month: no MR. | yes |
  | gap_negative | Gap − | Status is below the reported utilisation: flagged, not credited. | yes |
  | gap_unknown | Gap ? | No TSN/CSN reading: gap unknown. (before 30c95bc "No TSN/CSN reading to compute the gap.") | yes |
  | balance_entered | Entered | Balance reset to the figure you entered. Example: 1,200,000 on 30 Jun 2026. (example added in 30c95bc) | yes |
  | invoice_difference | Diff | Approved invoice differs from our estimate. Hover the amount to see our figure. (before 30c95bc "Invoice differs from our estimate.") | yes |
  | cap_binding | Cap | Claim limited by the cap. | yes |
  | above_cap_forfeited | Forfeit | Balance above the cap forfeited. | yes |
  | claimed_at_redelivery | Redel. | Back after redelivery: claimed at redelivery. | yes |
  | no_opening_balance | No open. | No opening balance: starts at 0. | yes |
  | opening_from_history | Hist. | Opening balance taken from the actual history. | yes |
  | cost_currency_differs | Ccy | Event cost in another currency than the reserve. | yes |
  | own_share_negative | Claim > cost | Claim back above the cost. (30c95bc) | yes |
  | in_shop | Shop | Unit in the shop part of the month: less flying, less MR. | no (shown as "·<n>d") |
  | part_month | Part | Delivery or redelivery inside the month: prorated. | no |
  | ratio_undefined | Ratio | No cycles this month: previous FH/FC ratio used. | no |
  | no_event_cost | No cost | No event cost found: own share unknown. | no |
  | status_date_differs | As-of | Status as-of date is not in the status month. | no |

  An unknown flag would show its name with "_" as spaces.

**Shop visits** (panel "Shop visits · <n>", only when the result has visits; sorted by `start`).
Since frontend 30c95bc (exact dates, `dayLabel` "D Mon YYYY" since 1077b95; claims negative):
- Columns: **Start** (a link showing the visit's `start` date, else its month "Mon YYYY";
  aria-label = the visit month "Mon YYYY"; click selects and scrolls to that month in the Monthly
  table), **Unit** (serial, else unit_id), **Events** (joined ", "), **TAT days** + ⓘ
  (`CF_TIPS.tat`; "—" when none), **Return** (`return` date, else the return month, else "—"),
  **Claim date** + ⓘ (`CF_TIPS.claim`; `claim_date`, else the claim month, else "—"), **Cost**,
  **Claim**, **Lessor contr.** (only when some visit has |lessor_contribution| ≥ 0.005), **Own
  share** + ⓘ (`CF_TIPS.own`; medium weight, followed by the small currency code), **Flags** (the
  `FLAG_TEXT` badges of the visit's flags), **Source** (marker + word, `visitSourceLabel`:
  projected "Projected" (blue ring), actual_visit "Recorded visit", invoiced "Approved" (green
  check), else "Estimate"; dotted marker for the last two).
- Amounts (Cost, Claim, Lessor contr., Own share) with 2 dp, "—" when null; negative amounts green
  (a claim back is negative). Rows carry `data-visit=<visit_id>`; projected visits slightly
  dimmer.
- Export `cashflow_visits`: Start, Unit, Events, TAT days, Return, Claim date (`claim_date`, else
  `claim_month`), Cost, Claim, Lessor contribution, Own share, Currency, Flags (short flag words
  joined ", "), Source (the words above).
- Test: the one projected visit shows "15 Dec 2026", "13 Feb 2027", a `cap_binding` badge,
  "Projected", "-950,600.00" and "4,457,400.00".
- Before 30c95bc: Visit month (link "Mon YYYY", blue ring when projected), Unit, Events, TAT days,
  Return (month), Cost, Claim (green), Own share (+ ⓘ `ownShare`); export Visit month … Source
  (API value).

**End of lease** (since frontend 30c95bc; `EndOfLeaseTable`, panel "End of lease" with an ⓘ
(`CF_TIPS.endOfLease`) and export, `data-testid="end-of-lease"`; only when `end_of_lease` is not
empty; placed after Shop visits): one row per reserve (`eolRows`: sorted by redelivery, then
lease, then reserve). Columns: Lease (only when more than one lease), Reserve (`rate_label`),
Redelivery (`dayLabel`, "—"), MR paid, Claims (= −`claims_paid`, money back negative), Balance at
redelivery, Retained by lessor (medium weight + small currency code), End of lease (`eol`; only
when some row has |eol| ≥ 0.005). Amounts 2 dp, negatives green, "—" when null. Footer per
currency "Total[ <ccy>]": Σ MR paid, −Σ claims_paid, Σ balance at redelivery, Σ retained
(`data-eol-total=<ccy>`), Σ eol. Export `cashflow_end_of_lease`: Lease, Reserve, Redelivery, MR
paid, Claims (negative), Balance at redelivery, Retained by lessor, [End of lease,] Currency. Test:
two rows, the first redelivery "31 Dec 2029", the second shows "-950,600.00", USD retained total
"1,452,000.00".

**Notes** (`issues` non-empty): a closed fold-out "Notes · <n>"; each line "<LEVEL> <message>",
ERROR red, WARNING amber, e.g. "WARNING TS-EXA: utilisation after the status month ignored."

**Lines table** (panel "Lines · <shown> of <all>", numbers with thousands separators; only when
the result has lines). It lists every line of the result in the window — all rates, whatever the
rate chips and the bar's Event / Asset filters — with its own filters:
- Filter row (`data-testid="lines-filters"`): multi-selects **Event** (event_id, else "—"),
  **Type** (type words, in order of first appearance), **Asset / serial** (serial, else unit_id),
  **Source** (in the order Approved, Estimate, Projected, Gap, Recorded visit; only those present),
  **Lease** (only when there is more than one lease); **Search** box (aria-label "Search lines"):
  case-insensitive text match on month, lease, asset, serial, unit, event, rate label, type word,
  source word, note and currency; **Clear** (shown when any filter or search is set) empties all.
- Columns (`LINE_COLS`), each header a sort button (first click ascending, second descending,
  third off; blanks last; equal values keep the API order): Month ("Mon YYYY"), Lease ("—"),
  Asset · serial ("<asset> · <serial>" when they differ, else the asset), Event ("—"), Period
  (`period_no`, "—"), Type, Qty ("<1 dp> <FH | FC | APU h | MONTH>", "—"), Rate (2 dp, "—"),
  Amount (2 dp; negative green; MR balance lines grey), Ccy, Balance after (2 dp, "—"), Source
  (+ ⓘ `CF_TIPS.source`, 30c95bc), and since 30c95bc **Flags** (the line's `FLAG_TEXT` badges;
  sorted by the short words joined ", ", `flagWords`) and **Note** (the line's note, grey, cut to
  one line with the full note as hover; sorted by text).
- Type words (`TYPE_LABEL`): RENT and RENT_REDUCTION "Rent", MR_ACCRUAL "MR paid", GAP "Gap",
  MR_BALANCE "MR balance", MR_CLAIM "Claim", LESSOR_CONTRIBUTION "Lessor contribution",
  EVENT_COST "Event cost", ADJ_DEBIT and ADJ_CREDIT "Adjustment", EOL_COMP "End of lease",
  MR_PAYMENT "MR payment", MR_REIMBURSEMENT "Reimbursement"; any other type: "_" → space, lower
  case, first letter capital.
- Source words (`sourceLabel`): a GAP line → "Gap" (amber chip); source invoiced → "Approved"
  (green check); projected → "Projected" (blue ring); actual_visit → "Recorded visit" (dotted
  marker); estimate → "Estimate" (dotted marker).
- GAP rows tinted amber; projected rows slightly dimmer. (Before 30c95bc the row hover was the
  note; now the note has its own column.)
- At most 1,000 rows drawn; then "First 1,000 shown · export for all."; no match → "No lines
  match."
- Export (icon menu, disabled when no line matches) `cashflow_lines` = exactly the filtered and
  sorted lines, columns Month (YYYY-MM), Lease, Asset · serial ("<asset> · <serial>"), Event,
  Period, Type, Qty, Rate, Amount, Ccy, Balance after, Source and, since 30c95bc, Flags (short
  words) and Note.
- Test (18 fixture lines): "Lines · 18 of 18"; Type "MR paid" → 10 of 18; + Source "Approved" →
  2; Clear, Source "Gap" → 1; Clear, search "45,670" → 1; Event "PRSV" → 8; Amount sorted
  ascending → first −950,600.00, descending → first 5,408,000.00; "MR paid", "Event cost" and
  "Claim" appear; CSV export has those 14 columns (12 before 30c95bc), 8 rows, first Amount
  5408000, every Event PRSV; the headers "Flags" and "Note" are sort buttons.

**Words on this page** (§B9): never "computed", "performed", "accrual" or "correction" on screen;
the test asserts the page text contains none of "performed", "computed", "accrual" and no "Tag".

**Tests** (`src/components/cashflow/AssetCashFlow.test.tsx`, 13; 23 since 30c95bc, all pass; fictional fleet
TS-EXA / ESN 900111 / 900222; the API and the file export are mocked; charts get a fixed size):
- Page: "sends every filter to the API and refetches on change" (first call `{kind AIRCRAFT,
  asset TS-EXA, mode combined, from "", to ""}`; From 2026-10, To 2027-03; "Full lease" → 2026-01
  … 2029-12; "Engine" → `{kind ENGINE, asset 900111}`; `cfPath` example); "has exactly three modes
  with user words and maps them to the API mode"; "hiding a rate hides its columns but never
  changes totals"; "clicking a month in the chart or the visits list scrolls the table there and
  highlights it" (first bar → Sep 2026 selected and scrolled; visit link "Dec 2026" → Dec
  selected, Sep not); "names missing status once per unit, each detail with its reason, and keeps
  issues under Notes" (30c95bc; "Notes · 1" closed); "exports with the same params (shown rates only when some are hidden)"; "highlights the
  gap line amber with its note, and shows flags and sources" (Nov 2026 row `data-gap`, Gap chip
  label contains "status TSN 45,670.0", Oct has a `no_utilisation` badge, Sep has "Approved"
  markers and the hover "Estimate 37,200.00", legend contains "Estimate · not checked yet",
  Checked "1 of 3 months"); "Event filter in the bar picks the monthly rates; totals stay";
  "Lines table: filters, search, sort, count and export of exactly the filtered lines"; "shows
  short empty states: no assets, projection without status".
- Helpers: "tooltip lists only non-zero series, status once in the header word"; "KPIs come from
  every rate, signs as in the table; own share per visit; balance with its month"; "quick picks
  count from the status month, else today".
- Added in 30c95bc ("Cash Flows page — review follow-up" and helpers): "month totals: Rent + MR
  paid + Event costs + Claims = Total, no mixed own share column"; "KPI tiles: claims negative
  (money back), balance with its month, retained by lessor"; "visits table: exact dates, claim
  date, flags, source"; "end-of-lease panel: per reserve balance, claims back, retained by
  lessor"; "quick picks count from the status month"; "legend says Approved = invoice approved";
  "utilisation chart uses the asset's flying from the API, shop days per serial"; "no shop mark on
  a per-month rate; the asset row still shows the shop days"; "fills the new API keys when an
  older backend leaves them out"; "missing-status detail drops the repeated serial; flag words
  avoid engine words" (the `gap_unknown` text has no "comput…"). Figures are in the sections
  above.

### B7.8 Invoice Controlling (Lease Manager `?tab=invoices`, frontend 30c95bc; review fixes frontend 44d3b98)
The screens of the backend of §B5.16 / §B5.17 (routes §B6.3). The page never recalculates money:
estimates, invoiced amounts, differences, flags, statuses and explanations come from the API.
Words on screen: Estimate, Invoiced, Difference, Why, To review, Not received, Approved,
Approved with difference, Rejected, Awaiting invoice (never "accrual", "computed", "performed",
"correction"; §B9). Months "Mon YYYY" and days "D Mon YYYY" (no leading zero since frontend
1077b95, `format.dayLabel`; "—" when blank) with fixed English month names
(`monLabel` / `dayLabel` in `src/lib/invoice-control.ts`: Jan … Dec, the same as the backend,
whatever the browser locale); money 2 dp with separators (`money2`, "—" when null); signed
differences "+200.00" / "−1,200.00" (`signedMoney`, real minus sign; 0 has no sign).

**Data calls** (`src/lib/api.ts`; queries in `src/lib/queries.ts`, all `retry: false`; every
query key starts with "invoice-control" except the Documents list):
- `icGrid(leaseId, category, from?, to?)` → `GET /db/invoice-control/{lease}?category=<c>[&from][&to]`
  (empty values dropped; tests: `L%20T1?category=claims&from=2026-01&to=2026-06`,
  `L-T1?category=rent`). Query `q.icGrid` key ["invoice-control", "grid", lease, category, from,
  to], enabled only with a lease, previous answer kept while refetching.
- `icUpload(file, hints?)` → `POST /db/invoice-control/upload` (form: file, then lease_id, month,
  category only when given). `icUploadLease(lease, file, {category, month?})` → `POST
  /db/invoice-control/{lease}/upload` (form: file, category, month when given).
- `icSetLease(doc, {lease_id, month?, category?})` → `POST /db/invoice-control/documents/{doc}/lease`
  (test body `{lease_id: "L-T2"}`).
- `icDocument(doc)` → `GET /db/invoice-control/documents/{doc}`; `icDocumentFile(file_url)` = the
  file fetched with the user's token as a Blob (an iframe cannot carry the bearer token), shown
  through `URL.createObjectURL` (revoked on change / unmount).
- `icAssign(lease, {doc_id, line_no, rate_label?, month?, confirm?})` → `POST
  /db/invoice-control/{lease}/assign` (since 44d3b98: rate left out = a month-only change;
  `confirm: true` confirms the line's checks; answer `{doc_id, status, line, checks,
  needs_confirmation, cells}`).
- `icDecide(lease, {doc_id, line_nos: string[] | "all", decision, reason?, confirm?})` → `POST
  /db/invoice-control/{lease}/decide`; decision approve | reject | approve_additional |
  reject_duplicate, since 44d3b98 also approve_over_limit | reopen; answer `{doc_id, decision,
  status, line_nos, lines?, skipped?: [{line_no, message, checks, needs}], balances?}`.
- Since 44d3b98: `icSplit(lease, {doc_id, line_no, parts: [{rate_label, amount, quantity?,
  month?}]})` → `POST /db/invoice-control/{lease}/split`; `icManual(header, lines)` → `POST
  /db/invoice-control/documents/manual {header, lines}` (header keys invoice_no, invoice_date,
  lessor, currency, lease_id, month, category, doc_type, refers_to, asset_ref, total_amount; line
  keys description, amount, line_type, rate_label, month, quantity, quantity_unit, rate,
  currency); `icInbox()` → `GET /db/invoice-control/inbox` (query `q.icInbox`, key
  ["invoice-control", "inbox"]). Tests: split body `{doc_id: "d2", line_no: "4", parts:
  [{rate_label: "LLP ESN 900111", amount: 600, month: "2026-09"}, {rate_label: "PRSV ESN 900111",
  amount: 400}]}`; manual body `{header: {invoice_no: "INV-M1", month: "2026-10"}, lines:
  [{description: "Rent Oct", amount: 500, rate_label: "Rent", month: "2026-10"}]}`.
- **Months to the API** (since 44d3b98, `toYm`): "2026-10-01" → "2026-10", "2026-10" stays;
  anything else is sent as typed (e.g. "26-10", "Oct-26") so the backend answers 400 with its
  message ("from: '26-10' is not a month — use YYYY-MM.", shown as the board's red alert). Applied
  to the grid's from / to, the upload `month` hints, set-lease, assign, split parts, manual header
  and lines, the Find filters from / to, and the close-estimates month and export path (tests:
  `?category=maintenance&from=2026-03&to=2026-05`, `close-estimates?month=2026-11`,
  `invoices?from=2026-01`).
- **`ApiError.body`** (since 44d3b98, `src/lib/api.ts`): when the API answers a `detail` object
  with a string `message`, the error keeps the whole object in `body` (null otherwise). Read by
  `decideConflict` (409 of decide: `{message, line_no, checks}` for one line or `{message,
  skipped}` for "all"; null unless 409 with checks or skipped; `needs` worked out by `needsOf`)
  and `duplicateFile` (409 of an upload with `duplicate_file` and `doc_id` → `{doc_id,
  invoice_no, uploaded_at, message}`); `readingUnavailable` = status 503.
- `needsOf(checks)` (same rule as the backend): unconfirmed checks only; any blocking →
  "blocked"; any with needs approve_over_limit → "approve_over_limit"; any other → "confirm";
  none → null.
- `icInvoices(filters)` → `GET /db/invoice-control/invoices?<filterQuery>`: keys in the order
  category, lease_id, asset, lessor, from, to, status, doc_type, min_amount, max_amount,
  invoice_no, text; null / "" left out (test: `?category=claims&asset=SX-T1&from=2026-01&to=2026-06&doc_type=credit_note&min_amount=100`).
- `icParse(text)` → `POST /db/invoice-control/search/parse {text}` → `{filters, model}`.
- `icCloseEstimates(month?)` → `GET /db/invoice-control/close-estimates[?month=YYYY-MM]`;
  `icCloseExport(month, "xlsx" | "csv")` downloads `…/close-estimates?month=<m>&format=<f>` as
  `estimates_for_close_<m>.<f>`.
- `documentsFiltered(f)` → `GET /documents?kind&invoice_no&doc_type&category&from&to&status`
  (empty left out; test `?kind=Invoice&invoice_no=0826&status=approved`); query `q.invoiceDocs`.
- After an upload, set lease, assign or decision the queries "invoice-control", "documents",
  "finance", "notifications" and "db" are refreshed (upload: "invoice-control" and "documents";
  since 44d3b98 also after a split (all five), a manual entry ("invoice-control", "documents") and
  an inbox "Use" ("invoice-control", "notifications")).

**Tab layout** (`InvoiceControl`, props asset, leaseId, state = the URL params of §B7.5, onState
= merge into the URL):
- Top row: a segmented switch (aria-label "Invoice Controlling view", `IC_VIEWS`) **Monthly
  board** | **Find invoices** | **Estimates for close**, each button followed by its ⓘ
  (`IC_HINTS.board` / `find` / `close`, §B7.6); then, with an asset and a lease, the grey text
  "Lease <lease> · <asset>". `?view=` = board | find | close; any other value → board when there
  is a lease, else find.
- One panel with the chosen view. Monthly board without a lease: "Choose an asset with a lease to
  see its board.". Find invoices is re-mounted when the asset changes.
- The review drawer opens for the doc ids in `?review=` (comma-separated); closing it clears
  `review`.

**Monthly board** (`MonthlyBoard`):
- Controls: "Category" + ⓘ (`category`) — a small segmented switch **Rent** | **Maintenance
  reserves** | **Maintenance claims** (`cat` = rent | maintenance | claims; default maintenance);
  "From" / "To" month inputs (ⓘ `from` / `to`; aria-labels "Board from" / "Board to"; blank = the
  API's full range); "All months" (ghost button, only when From or To is set) clears both. Right
  side: since 44d3b98 "Controlled from <Mon YYYY>" (grey, `data-testid="control-from"`; only
  when the grid is not idle and has `control_from`; test "Controlled from Mar 2026"), then
  "Flag over <threshold>" (the grid's `threshold` text; only when the grid is not idle), the
  export menu (file `invoice_board_<lease>_<category>`, PNG of the table; disabled without rows),
  "Upload invoice" (file-up icon) + ⓘ (`upload`) → the upload dialog with the category, no month.
- States: loading → table skeleton (6 rows); error → the message in red (`role="alert"`); no grid,
  idle grid or no columns → EmptyState "No <rent | maintenance reserves | maintenance claims> on
  lease <lease> to check."; no rows → "No months in this range.".
- Table (max height 65 % of the window): header "Month" + ⓘ (`cell`), one column per grid
  column (label, plus the serial in grey when it differs from the unit id; header hover title =
  event name · serial · position · "per <basis>" · currency, the present ones), and "Total" for
  Maintenance reserves / claims when there is more than one column. Rows newest month first.
- Month cell: a button "Mon YYYY" (aria-label "Open <Mon YYYY>"): opens the review of every
  document of that month's cells; none → the upload dialog with that month and category.
- Rows before the control start (since 44d3b98, the grid row's `before_control` true): the row
  is greyed (50 % opacity) with the hover title "Before control start", and an
  "awaiting_invoice" cell there shows no status chip (blank status in the export); other
  statuses show as usual.
- Board cell (`BoardCell`, a button, aria-label "<Mon YYYY> <column label>"; "—" when the month
  has no cell): line 1 Estimate (title "Estimate"; "—"), line 2 Invoiced (title "Invoiced"; "·"
  when none; since 44d3b98 blank when only amounts in another currency exist), then one amber
  line "<amount> <currency>" per `invoiced_other_currency` entry and, when the cell has
  `currency_differs`, the amber text of `currencyDiffText` (below), line 3 Difference (title
  "Difference"; signed, + " (+x.x%)" when |difference| ≥ 0.005 and a % exists; not shown when the
  currency differs), line 4 only when credit or debit notes exist: "Inv <invoices>[ · CN
  <signed>][ · DN <signed>]", then the status chip and "Possible duplicate" when flagged. Colour
  (`diffTone`): flagged and not approved_with_difference → red text and red-tinted cell; flagged
  and approved_with_difference → amber; else grey. Hover title "Why: <why>" (also read by screen
  readers); since 44d3b98 why = the currency text, else the cell's `claim_check.why`, else the
  explanation text. Click: the cell's documents → review; none → upload dialog with the
  month and category.
- **`currencyDiffText(cell, leaseCcy)`** (44d3b98): null unless `currency_differs`; reads
  "invoice in <A[, B]>, lease in <XXX>" from the explanation text, else the currencies of
  `invoiced_other_currency` and the grid's / lease currency → "Currency differs (<invoice
  currencies> vs <lease currency>)", or just "Currency differs" when either is unknown (tests:
  "Currency differs (EUR vs USD)" from the explanation "Currency differs: invoice in EUR, lease in
  USD"; "Currency differs (GBP vs USD)" from `invoiced_other_currency` GBP and lease USD; board
  cell "Mar 2026 LLP · ESN 900111" shows "210.00 EUR" and no difference).
- Total cell: per currency the estimate + currency, the invoiced (when not null) and the
  difference (when |difference| ≥ 0.005).
- Export columns: Month, then per column "<label> estimate", "<label> invoiced", "<label>
  difference", "<label> status" (status word without ✓ / ⚠; blank for none; since 44d3b98 the
  difference column holds the currency text when the currency differs, and the status is blank
  for "Awaiting invoice" before the control start).
- Under the table (when present): "Lines without a rate" — one link per `other_lines` row
  "<invoice no or —> · line <n> · <description or line type> · <amount>" (opens its review) — and
  "Invoices on this lease" — one chip per document (invoice no, else file name, else id, + status
  chip) opening its review.

**Status chips** (`StatusChip`; `STATUS_LABEL`): awaiting_invoice "Awaiting invoice" (grey),
to_review "To review" (blue), approved "✓ Approved" (green), approved_with_difference "⚠ Approved
with difference" (amber), rejected "Rejected" (red); stored document statuses pending_approval /
read / uploaded read "To review" (blue); not_received (Estimates for close) grey; none → no chip;
any other status: "_" → " ". Document type chip (`DocTypeChip`): "Invoice" (grey), "Credit note"
(green), "Debit note" (amber), + " · refers to <no.>" when known. "Possible duplicate": red chip.

**Review drawer** (`ReviewDrawer`; a right-side sheet, title "Invoice review", width up to
min(1500px, 96vw)). With several documents, tabs "Document 1", "Document 2", … (aria-label
"Invoices"); the first is open. Per document (`ReviewPanel`):
- Left (from the lg width): the file in an iframe (title "Invoice <no. or file name>"), a spinner
  while loading, "File not available." on error.
- Header facts: Invoice (no., else file name), Lessor, Date (`dayLabel`), Total ("<amount>
  <currency>"), Lease ("<lease> · <asset>", "—"), Category (word, "—"); the type chip (from the
  document Notes "credit_note | debit_note | invoice" and "refers to <no.>", else the lines'
  doc_type, else invoice) and the status chip (board status, else stored status).
- No lease known (`needs_lease`): an amber box with the lease picker (`LeasePicker`: "Lease" + ⓘ
  `pickLease`, aria-label "Pick lease", first option "Choose…" or "No lease found" when there is
  no candidate, options = the candidate label, else "<lease> · <asset>", the reason below in
  grey) and "Use this lease" → set lease, toast "Lease set".
- Bar: "<n> lines · <m> to review"; since 44d3b98 a checkbox **Confirm checks on assign**
  (aria-label the same; off by default; when on, every assign from this panel sends `confirm:
  true`); export menu (file `invoice_<no. or doc id>`, columns Line, Description, Month, Amount,
  Rate, Estimate, Invoiced, Difference, Why, Status; since 44d3b98 Line, Description, Category,
  Month, Amount, Rate, Estimate, Invoiced, Difference, Why, Checks, Status, Note — Difference
  blank when the currency differs, Why = the currency text, else the claim-check why, else the
  explanation / role note / match note, Checks = the check texts joined " · " with "Confirmed: "
  before a confirmed one, Note = the line's `decision_note`); **Approve all**
  + ⓘ (`approveAll`; enabled with a lease when some open line is assigned) → decide all /
  approve; **Reject all** + ⓘ (`rejectAll`; enabled with a lease and an open line) → the reject
  box.
- Reject box (red): "Reject all open lines" or "Reject line <n>", a "Reason" input (required),
  "Confirm reject" → decide reject with the trimmed reason, "Cancel". Since 44d3b98 the same box
  (`ActionPanel`, amber) serves **Reopen**: "Reopen line <n>", input "Reason" (aria-label "Reopen
  reason", required), button "Reopen" → decide `reopen` with the trimmed reason, "Cancel"; the
  reject input's aria-label is "Reject reason". Several lines read "line 1, 2".
- **Errors** (44d3b98): a decide error that is not a 409 with checks / skipped shows as a red box
  above the lines (`role="alert"`, no toast); an assign error shows in red under that line's Why
  (`role="alert"`, e.g. the backend 422 "Line 3 is an other charge ('Late payment interest'):
  interest, fees and taxes never count as rent or maintenance reserves — leave it as other or
  reject it."); set-lease errors stay toasts.
- **Checks panel** (44d3b98, `ActionPanel`, `role="dialog"`, aria-label "Checks of line <n>"):
  opened by Approve / Approve as additional on a line whose `needs` (else `needsOf(checks)`) is
  set, by a 409 of decide naming a line (`decideConflict`; the decision approve_additional is
  kept when it was the one sent), or by "Decide" in the skipped list. Title "Line <n> can't be
  approved" (blocked, red box), "Line <n> needs a reason" (approve_over_limit, amber) or "Line
  <n> needs a confirmation" (confirm, amber); then the message in grey (only when no check has
  the same text) and the check chips. Controls: approve_over_limit → input "Reason" (aria-label
  "Over limit reason") and **Approve over limit** (disabled until a reason is typed) → decide
  `approve_over_limit` with the trimmed reason; confirm → checkbox **I checked this** and
  **Confirm & approve** (disabled until ticked) → decide approve (or approve_additional) with
  `confirm: true`; every kind → **Reject** (switches to the reject box for those lines) and
  **Cancel**. Blocked offers only Reject / Cancel. Tests: "Approve line 2" → panel "Checks of line
  2", "Confirm & approve" disabled, after "I checked this" → `{doc_id: "d2", line_nos: ["2"],
  decision: "approve", confirm: true}`; a 409 `{message, line_no: "1", checks}` → "Approve over
  limit" with "Lessor agreed in writing" → `{…, decision: "approve_over_limit", reason: "Lessor
  agreed in writing"}`.
- **Skipped lines** (44d3b98; amber box, `data-testid="skipped"`): after Approve all, the
  answer's `skipped` (or a 409 with `skipped` only, when nothing was approved) lists "Skipped
  (<n>)" with **Close**, and per line "Line <n>", its message in grey and **Decide** (opens the
  checks panel of that line; approve_additional for a possible duplicate). Test: "Skipped (1)",
  "Currency differs: invoice in EUR".
- Lines table: **Line as written** (description, else line type; under it "#<n> · <Mon YYYY>[ ·
  <quantity> <unit>][ × <rate>] · <amount>"; since 44d3b98 a grey line "<category word>" ("Other
  charge" for category other) and / or "Part of line <split_from>" joined " · "; the type chip
  for a credit / debit note line; since 44d3b98 the `decision_note` in grey italics, e.g.
  "Confirmed: Quantity unit FC does not fit"),
  **Rate** + ⓘ (`rate`) — a select (aria-label "Rate for line <n>") with "Assign…" and the rate
  labels (the grid columns of the document's first month, "Rent" for a maintenance / claims
  document, and the lines' own labels); choosing one posts assign with the line's month (since
  frontend cd88304, when the answer has `learned`, a success toast 'Learned: "<wording>" =
  <event_id>' with the description "Next invoices with this wording are matched automatically.";
  type `IcLearned {wording, event_id}`, `IcAssignResult.learned?`); disabled
  for an approved line; since 44d3b98 under it a month input (aria-label "Month for line <n>",
  the line's month, disabled for an approved line) — a new month posts assign with the month
  only, no rate (test `{doc_id: "d2", line_no: "1", month: "2026-10"}`); without a lease the
  cell reads "Pick the lease" —, **Estimate** (since frontend cd88304 with, when the cell has a
  rate, a second line "rate in force <rate 2 dp>" in 11 px grey, `data-testid="rate-now-<n>"`),
  **Invoiced** (since 44d3b98 blank when only other-currency amounts exist, each "<amount>
  <currency>" in amber below; "—" when none), **Difference** (red / amber as on the board; "—"
  when the currency differs) of the line's grid cell, **Why** (the cell's explanation, else the
  line's role note, else the match note when not assigned; since 44d3b98: the currency text in
  amber when the currency differs; nothing when the cell has a claim-check why, as the box shows
  it; then, on a Maintenance claims document, the **claim-check box**; then, for a pending line,
  the **check chips**; then the line's assign error), **Status**
  (pending → "To review", approved, rejected; + "Possible duplicate" when the line's role is
  possible_duplicate), and the actions for a pending line with a lease: a possible duplicate gets
  "Approve as additional" / "Reject as duplicate" (reason "duplicate") + ⓘ (`duplicate`); any
  other line "Approve" (title `approve`, "Blocked" when blocked; needs an assigned line; since
  44d3b98 disabled when needs = blocked, and opening the checks panel when the line needs a
  confirmation or a reason) / "Reject" (title `reject`; opens the reject box) / since 44d3b98
  **Split** (scissors icon, aria-label "Split line <n>", disabled when the line has no amount).
  "Approve as additional" follows the same needs rule. Since 44d3b98 an approved line (with a
  lease) gets **Reopen** (aria-label "Reopen line <n>") → the reopen box.
- **Check chips** (`CheckChips`, 44d3b98, `data-testid="checks"`): first the needs chip
  (`NEEDS_LABEL`: blocked "Blocked" red, approve_over_limit "Needs a reason" amber, confirm
  "Needs confirmation" amber; from the line's `needs`), then one row per check: a small tag "✓
  Confirmed" (green; text grey) for a confirmed check, "Blocking" (red) for severity blocking,
  else "Check" (amber), then the check text.
- **Claim-check box** (`ClaimCheckBox`, 44d3b98, `data-testid="claim-check"`; from the cell's
  `claim_check`): "Max claimable" <money2>, "Limit" <`limitLabel(binding)`: "reserve balance" →
  "Reserve balance", "cap left for this shop visit" → "Cap left", "invoice less lessor
  contribution" → "Cost less lessor share", "invoice" → "Shop cost", another name as it is, none
  "—">, "Balance" "<before> → <after>", and "Why" <why> in red when present. Test: "1,036,256.00",
  "Reserve balance", "1,036,256.00 → -4,163,744.00", "Over balance (+4,163,744.00)" and the chip
  "Needs a reason".
- **Split dialog** (`SplitDialog`, 44d3b98): title "Split line <n> · <amount>"; starts with two
  parts — part 1 the line's rate, each part half the absolute amount (2 dp); per part a rate
  select (aria-label "Part <i> rate", first option "Rate…", options = the panel's rate list), an
  amount (aria-label "Part <i> amount", step 0.01), a month (aria-label "Part <i> month", blank =
  left out) and × (aria-label "Remove part <i>", disabled at two parts); **Add part**; the problem
  in amber (`splitProblem`, `data-testid="split-problem"`): "At least two parts." / "Each part
  needs a rate and an amount." / "Parts add up to <sum>; the line is <line>." (sum of absolute
  part amounts vs the absolute line amount, equal to the cent); API error in red; **Cancel** /
  **Split** (disabled while a problem shows) → `icSplit`, toast "Split", refresh. Test: parts 700
  "PRSV ESN 900111" + 300 "LLP ESN 900111" on a 1,000.00 line (1,200.00 shows "Parts add up to
  1,200.00; the line is 1,000.00.").
- After a decision a toast "Approved" / "Rejected" / "Saved" (by the returned status; since
  44d3b98 "Reopened" for a reopen); the skipped list is replaced by the answer's `skipped`.
  Footer line: "Approving never changes utilisation."

**Upload** (two ways; accepted files: PDF, PNG, JPEG):
- **Header "Upload invoice"** (`GlobalUploadInvoice`, §B7.1): picks a file → `icUpload` (button
  reads "Reading…" with a spinner). Lease found → toast "Read <invoice no. or file name or
  'invoice'>" and navigation to `/data-editor?tab=invoices&review=<doc>[&asset=<asset>][&lease=<lease>]`
  (`reviewSearch`; the review inside the detected asset's Invoice Controlling). Lease not sure
  (`needs_lease`) → dialog "Which lease?" with "<invoice no. or file name>[ · <lessor>]", the lease
  picker (first candidate preselected, the reason below), **Later** (closes and opens the review
  without a lease) and **Open review** (set lease, then navigate). Closing the dialog = Later.
  Since 44d3b98: the same file again (409 `duplicate_file`) → dialog **Already uploaded** with
  the notice; reading unavailable (503) → the "Enter invoice by hand" form with the backend
  message as its amber reason line, and its result goes the same way as a read upload (lease
  dialog when `needs_lease`, else toast "Read <invoice no.>" and the review); other errors →
  toast.
- **Board upload** (`UploadInvoiceDialog`, title "Upload invoice · <lease>" + ⓘ `upload`):
  "Category" (select, prefilled), "Month" (month input, prefilled from the clicked month, ⓘ
  `uploadMonth`), "File (PDF)" (ⓘ `upload`); "Cancel" / "Upload & read" ("Reading…" while
  busy; disabled without a file) → `icUploadLease`; on success the review of the new document
  opens. Since 44d3b98: a third footer button **Enter by hand** (between Cancel and Upload &
  read) replaces the dialog with the manual form, prefilled with the lease, the category and the
  month (no reason line); a 409 `duplicate_file` shows the notice inside the dialog (its Open
  opens that document's review); a 503 opens the manual form with the backend message as reason;
  other errors show in red in the dialog (`role="alert"`, no toast).
- **Already-uploaded notice** (`DuplicateFileNotice`, 44d3b98; amber, `role="alert"`): "This file
  was already uploaded on <D Mon YYYY of uploaded_at, else "an earlier date">[ (invoice <no.>)]"
  and **Open** (header: navigation to `/data-editor?tab=invoices&review=<doc>`). Test: "This file
  was already uploaded on 18 Dec 2026 (invoice INV-T-1)".
- **Enter invoice by hand** (`ManualEntryDialog`, 44d3b98; title "Enter invoice by hand"; the
  reason line in amber when given). Header fields (aria-label "Manual <label in lower case>"):
  "Invoice no.", "Date" (date), "Lessor", "Currency", "Lease", "Asset", "Month" (month),
  "Category" (select: "Detect" = blank, Rent, Maintenance reserves, Maintenance claims), "Type"
  (select Invoice / Credit note / Debit note, default Invoice), "Refers to" (only when the type is
  not Invoice). "Lines": per row Description (placeholder "Description"), Amount ("Amount", step
  0.01), Rate ("Rate", typed label), a month, Qty ("Qty"), Unit ("Unit") and × (aria-label
  "Remove line <i>", disabled with one row; field aria-labels "Line <i> description" … "Line <i>
  unit"); **Add line**. **Save** is enabled when the invoice no. is not blank and at least one row
  has a description or amount and every such row has a description and a number amount;
  **Cancel**. `manualBody` sends only filled fields (invoice no. trimmed; rows with neither
  description nor amount dropped; quantity as a number). Errors in red (e.g. "line 1 month:
  '26-10' is not a month — use YYYY-MM."). On success the queries "invoice-control" and
  "documents" refresh and the review opens. Tests: header `{invoice_no: "INV-M1", lease_id: "L-T1",
  month: "2026-10", category: "rent", doc_type: "invoice"}`, line `{description: "Rent Oct 2026",
  amount: 500, rate_label: "Rent"}` → review `review=d10, asset TEST-01, lease L-T1`; `manualBody`
  of a credit note → `{invoice_no: "INV-1", lessor: "Fake Lessor", doc_type: "credit_note",
  refers_to: "INV-0"}` and `[{description: "A", amount: -50, quantity: 10, quantity_unit: "FH"}]`.

**Find invoices** (`FindInvoices`):
- Since 44d3b98, first: **Waiting for a lease** (`Inbox`; amber box, aria-label "Waiting for a
  lease"; hidden when `GET /db/invoice-control/inbox` returns none): heading "Waiting for a lease
  (<total>)", export menu (file `invoices_waiting_for_lease`; columns Invoice, Date, Lessor,
  Total, Currency, Lease found (the `lease_reason`), Candidates (lease ids joined ", ")); table
  Invoice (no., else file name, else id), Date, Lessor ("—"), Total (+ currency), Lease (select,
  aria-label "Lease for <invoice>", first option "Choose…" or "No lease found" without
  candidates, options = candidate label, else "<lease> · <asset>", first candidate preselected;
  error in red below) and the actions **Use** (disabled without a lease; set lease → toast "Filed
  to <lease>", refreshes "invoice-control" and "notifications") and **Open** (the review). Test:
  "Waiting for a lease (1)", options "Choose…", "L-T1 · TEST-01", "L-T2 · TEST-02"; Use →
  `icSetLease("d9", {lease_id: "L-T2"})`.
- "Describe what you need" + ⓘ (`describe`; placeholder "PRSV claims for SX-DVS in the first half
  of 2026") and **Find** (sparkle icon; Enter submits) → `icParse`; the parsed filters (null = not
  set) are merged into the current ones; when they name an asset, "All assets" is switched on.
  Error → toast.
- "All assets" switch + ⓘ (`allAssets`), only when the tab has an asset; off by default (on
  without an asset). Off → the asset is sent as `asset` and a fixed chip "Asset <asset>" shows.
- Filters (ⓘ each): Category (All / Rent / Maintenance reserves / Maintenance claims), Lessor,
  From, To (month), Status (All / To review / Approved / Approved with difference / Rejected —
  `awaiting_invoice` is not offered), Type (All / Invoice / Credit note / Debit note), Min amount,
  Max amount, Invoice no., Text.
- Chips (`filterChips`), each with an × (aria-label "Remove <label>"): category word, "Asset
  <a>", "Lease <l>", "Lessor <x>", "From <Mon YYYY>", "To <Mon YYYY>", status word (without ✓ /
  ⚠), type word, "≥ <min>", "≤ <max>", "No. <no.>", "“<text>”"; "Clear" removes all.
- "<n> invoices", since 44d3b98 **Enter by hand** (opens the manual form empty; on save the
  review of the new document opens), and the export menu (file `invoices`; columns Invoice, Date,
  Type, Lessor, Assets, Leases, Category, Months, Total, Currency, Status).
- Table: Invoice (no., else file name), Date, Type (chip + refers to), Lessor, Asset, Lease,
  Category (words joined ", "), Months ("Mon YYYY" or "Mon YYYY – Mon YYYY"), Total (+ currency),
  Status (board status, else stored). Row click → review. Empty: "No invoices match.".

**Estimates for close** (`CloseEstimates`):
- "Month" + ⓘ (`closeMonth`; aria-label "Close month"; blank = the month closing next, the
  input then shows the API's month), "Closes on <D Mon YYYY>" (`data-testid="close-date"`, e.g.
  "7 Dec 2026").
- Right: the screen export menu (file `estimates_for_close_<m>`, PNG; columns Lease, Asset,
  Serial, Category, Line, Quantity, Unit, Rate, Estimate, Currency, Status, Difference, Basis;
  since 44d3b98 the rows of every section, the approved-with-difference rows last),
  **Export Excel** and **CSV** (the backend files, §B5.17; spinner while busy; error toast) + ⓘ
  (`export`).
- Sections (`CloseSection`, since 44d3b98; each only when it has rows): **To pay (<n>)**
  (`data-testid="close-to_pay"`), **To receive (<n>)** (`close-to_receive`) and **Approved with
  difference (<n>)** (`close-difference`, the API's `approved_with_difference`). A line's
  direction is the API's `direction`, else claims → to_receive and every other category →
  to_pay (`directionOf`; `DIRECTION_LABEL` to_pay "To pay", to_receive "To receive"). Each
  section has its own export menu (file `estimates_for_close_<m>_to_pay` / `_to_receive` /
  `_difference`, the same columns) and its table (max height 50 % of the window): Lease, Asset,
  Serial, Category, Line (rate label), Quantity ("<q> <unit>"), Rate, Estimate (+ currency), in
  the difference section a **Difference** column (signed, amber), Status (chip "Not received" /
  "To review" / "Approved with difference"; outside the difference section + the signed
  difference in amber when present), Basis (the note). A row with documents opens their review.
  Totals under each table: To pay / To receive "<To pay | To receive> <currency> <estimate>" (the
  API `totals` entries of that direction, an entry without direction counting as to_pay);
  Approved with difference "Difference <label in lower case, else the direction word> <currency>
  <signed difference>" per `difference_totals` entry. Empty (no lines and no
  approved-with-difference rows): "Nothing to estimate for <Mon YYYY>.". Test: "To pay (1)" with
  "To pay USD" 1,100.00; "To receive USD" 250,000.00 with the basis "PRSV visit QE202, 10 Mar – 9
  May 2026"; "Approved with difference (1)" with "Difference to pay USD" and "+20.00" twice (row
  and total); clicking "Monthly rent" opens ["d8"]; "Export Excel" → `icCloseExport("2026-11",
  "xlsx")`; none of the banned words of §B9 on the page.

**Documents → Invoices** (`InvoiceDocuments`, §B7.5): filters (ⓘ each) Invoice no. (placeholder
"Search…"), Type, Category, From, To, Status (as in Find) → `GET /documents?kind=Invoice&…`; the
rows are then kept to this lease or asset (all rows when neither is set). "<n> invoices" + export
(file `invoices`; columns Invoice, Date, Type, Refers to, Category, Months, Total, Currency,
Status, File). Table: Invoice, Date, Type, Category, Months, Total, Status, File (link: the file
via `GET /documents/{id}/file` shown below in a 600 px iframe with its name and "Close"), and
"Review" (opens the review drawer). Empty: "No invoices.".

**Tests** (frontend 30c95bc; fictional data, API mocked): `InvoiceControl.test.tsx` 20,
`invoice-control-api.test.ts` 6, `invoice-reminders-config.test.tsx` 5,
`lease-manager-tabs.test.tsx` (2 new), `db.test.ts` (target of `invoice_pending_approval`) —
listed in §B2. Since frontend 44d3b98: `InvoiceReviewFixes.test.tsx` (new, 21: helpers; checks,
needs, category, split_from, decision note; currency differs; confirm; 409 → approve over limit;
skipped after Approve all (also a 409 with skipped only); reopen; claim-check box; month-only
assign, confirm on assign, 422 on the line; split; duplicate file in both uploads; 503 → manual
entry → review; Enter by hand from the board; `manualBody`; inbox shown / hidden; control start
and currency differs on the board; a 400 month message; To pay / To receive / Approved with
difference), `invoice-control-api.test.ts` 9, `invoice-reminders-config.test.tsx` 6,
`InvoiceControl.test.tsx` 20 (fixtures with `direction` and the inbox mock). The four suites run
56 tests, all pass (run 18 Dec 2026).

## B8. Upload formats

Since backend e87ecfa every sample with a table behind it carries every column of that table (test
`test_every_sample_has_every_column_of_its_table`: LLP registry, LLP catalogue — except
Price_History, kept by the app —, thrust map, installations). The full sample / template workbooks
under `assets/` (built by `scripts/`) are not rebuilt.

Every upload tab reads any sheet layout. The header row can sit under a title block: the reader
tries skipping 0–5 rows (0–7 for the LLP registry). Column names match case-insensitively through
aliases. Each tab offers a sample file with 2–3 example rows.

| Upload | Columns (aliases) | Rules | Sample |
|---|---|---|---|
| Utilisation | Tail / Serial (tail, serial, esn, s/n, registration, msn), From (start), To (end, until), FH (hours), FC (cycles, landings), TSN, CSN | A period is split into calendar months by days. TSN/CSN go on the last month only. The kind comes from the database (no Kind column). Saves to Historic_Utilization. Optional "Update TSN / CSN" on Unit_Status. | `utilisation_sample.xlsx`, sheet Utilisation, columns Tail / Serial, From, To, FH, FC, TSN, CSN: the first 3 units of the database (else SX-ABC, V10001, P-1001), period 2026-10-01 → 2026-10-31, figures 310.5 / 142 / 41,250.5 / 19,820; 305.0 / 140 / 38,110.0 / 17,405; 295.0 / 160 / 21,030.0 / 30,210 (FH / FC / TSN / CSN). |
| Derate | Tail / Serial, From, To, Average derate % | A tail expands to its engines. A value between 0 and 1 is × 100. Per month into Derate. | `derate_sample.xlsx`, sheet Derate, columns Tail / Serial, From, To, Average derate %: the first 2 engines of the database (else V10001, V10002), 2026-10-01 → 2026-10-31, 12.5 and 10.0. |
| Engines log | Date, Booking (INST… / ON / FIT = install; REM… / OFF = removal), SN / BN, A/C, Position, TSN (h:mm or duration), CSN, PartNo | Sorted per unit and date (removal before install on the same day). An install while a period is open closes the old one that day, with an issue. A removal with no open install → Notes "Installed before dd/mm/yyyy (first record of the file)". On save, such a removal closes the matching open period already in the database. Locations = the latest period per engine. | 3 rows: V10001 removal, V10003 install, V10001 install on SX-ABD |
| LLP catalogue | Engine type, P/N, Thrust, Description, Life limit, Price, Currency, Price year, year columns ("2025", "Price 2026") | One row per engine type + P/N + thrust. Year columns become Price_History. Save merges years with the saved ones; Price_Year / Catalog_Price = the latest year. Engine type can be given on screen. | V2500-A5 PN-0001: 2026 520,000, 2027 548,600; PW1100G-JM PN-0101 33K 690,000 |
| LLP registry | Unit_ID (unit_id, esn, engine serial, engine s/n, engine sn, engine, apu serial, apu s/n, unit), LLP_PN, LLP_SN, Description (description, part name, name, nomenclature), CSN (csn, cycles since new, cycles used, slsv, cycles), Limit_Cycles (limit_cycles, life limit, limit, cycle limit, certified life), ToGo (togo, to go, cycles remaining, remaining, cycles to go), Unit_Kind (unit_kind, unit kind, kind), Counter (counter) | CSN = limit − to-go, or to-go = limit − CSN. Unit_Kind from the file (upper case; blank = ENGINE) and Counter from the file (upper case; blank = FC) since backend e87ecfa (before: always ENGINE / FC); SLSV = CSN (or 0). Replace (default on) removes that unit's parts not in the file → `removed`. | `LLP_registry_sample.xlsx`, sheet LLP_Registry, every LLP_Registry column in table order (Unit_ID, Unit_Kind, LLP_PN, LLP_SN, Description, Counter, Limit_Cycles, ToGo, SLSV, Expected_Date; since e87ecfa — before: Engine_SN, LLP_PN, LLP_SN, Description, CSN, Life_Limit, Cycles_Remaining): V10001 ENGINE PN-0001 / SN-0001 Fan disk FC 20,000 / 5,800 / 14,200; V10001 ENGINE PN-0002 / SN-0002 HPT stage 1 disk FC 20,000 / 650 / 19,350; A20001 APU PN-0501 / SN-0501 Turbine wheel FC, no limit, SLSV 8,100. It reads back as written (last row A20001, APU, FC). |
| Thrust map | Aircraft_Type, Engine_Type, Thrust, Notes | Thrust normalised (27,000 → 27K) | A320neo PW1100G-JM 27K; A321neo 33K; A320ceo V2500-A5 27K |
| Installations (Lease Manager → Engines & APU, "Upload file") | Unit_ID, Tail, Position, Installed_Date, Removed_Date, Notes (aliases); since backend e87ecfa the counter columns (`_move_col`): a header containing the word / prefix / suffix "tsn" or "csn" (also "_tsn", " csn") → Installed_TSN / Installed_CSN, or Removed_TSN / Removed_CSN when the header contains "remov" or the word "off" | Positions normalised to LH / RH / APU. TSN as hours: "h:mm" text or a number (`_hours`; "41250:30" → 41250.5); CSN a number (`_num_or_none`); blank → null. Saving (`POST /db/movements/save`) aligns Components (16f440f). Tests `test_installations_upload_reads_tsn_and_csn_at_installation`: the sample reads Installed_TSN 35,120.0 / CSN 16,020 and Removed_TSN 33,250.25 / CSN 15,400; CSV "ESN;Aircraft;Position;Installation date;Removal date;TSN at installation;CSN at installation" row "V99001;SX-DVS;LH;16/03/2026;;41250:30;20110" → 2026-03-16, 41,250.5, 20,110, saved as such | `installations_sample.xlsx` (`GET /db/movements/template`, backend e87ecfa): sheet Unit_Movements, every Unit_Movements column (Unit_ID, Tail, Position, Installed_Date, Removed_Date, Notes, Part_No, Installed_TSN, Installed_CSN, Removed_TSN, Removed_CSN); rows V10001 TS-ABC LH from 2024-03-15 (V2527-A5, "35120:00", 16020, Notes "Example — replace") and V10002 TS-ABC RH 2021-06-02 → 2024-03-14 ("28010:30", 13100 → "33250:15", 15400) |
| Full workbook | All sheets of §B3 | Excel upload (session) → optional save to the database with preview and conflict resolutions | Guide & Templates: template and test database |
| Invoice (Invoice Controlling; routes `POST /db/invoice-control/upload` and `/{lease_id}/upload`, backend 8480c71; screens since frontend 30c95bc: header "Upload invoice" and the board's "Upload invoice" dialog, §B7.8) | A PDF (or PNG / JPEG) lessor invoice, credit note or debit note, max 25 MB; read by Claude (no column names) | Database mode only. Lines saved to Invoice_Lines as pending; nothing reaches the calculations before a decision (§B5.16). Since backend fd2fa77 / frontend 44d3b98: the same file again → the notice "This file was already uploaded on <D Mon YYYY> (invoice <no.>)" with Open; reading unavailable → the "Enter invoice by hand" form (also offered by choice: board dialog and Find invoices "Enter by hand"; `POST /db/invoice-control/documents/manual`) | — (tests use fictional, stubbed readings) |
| Accounting_Calendar (sheet of the full workbook; backend 8480c71; no upload tab; typed in My Database → Config → Accounting calendar since frontend 30c95bc) | Month (YYYY-MM), Close_Date, Notes | Merged by Month; saving needs migration 20261217000200 on Supabase | — |
| Event_Costs (sheet of the full workbook; no own upload tab) | Unit_Kind, Unit_Type, Event_ID, Cost, Currency, Cost_Year, Escalation_Pct, Active_From_Year, Notes (exact names; the lookup trims column names) | Merged by key (Unit_Kind, Unit_Type, Event_ID, Active_From_Year); a new price = a new row with a later Active_From_Year. Also typed row by row in My Database → Events → Event costs. Saving needs migration 20261217000100 on Supabase | Test database rows and template tab: §B5.14 (in the scripts; the committed `.xlsx` files are not rebuilt yet) |

## B9. Conventions and user preferences
- **Words.** Never the word "correction"; say edit / update / change. Use plain wording such as
  Edit and Save. On screen also never "computed", "performed" or "accrual" (user rule, recorded
  with the Cash Flows rebuild, frontend 964445f): say Actual / Actual & projected / Projected for
  the modes, "MR paid" for a monthly reserve payment, "Estimate · not checked yet" for a figure
  of ours not yet matched to an approved invoice, "Approved" for an approved invoice figure,
  "Recorded visit" for a shop visit from Event_History. API values (`performed`, `MR_ACCRUAL`,
  `estimate`) stay as they are in data and files. Since backend 8480c71 the per-asset cash flow's
  notes, issue messages and xlsx export use the same screen words (`_words`, §B5.15; e.g. "our
  figure", "Approved invoice INV-0007 line 2", "Flat rate per FH"); the CSV keeps the codes.
  Invoice Controlling uses "Estimate", "Not received", "To review", "Approved with difference"
  (§B5.17). Since backend 7f1f4e0 the "Estimates for close" Basis of a claim reads "claim worked
  out for the shop visit <id>" (before it "computed claim of the shop visit <id>"). The Invoice
  Controlling hover texts are tested to contain none of accrual / computed / performed /
  correction (§B7.6). Money back (claims) is shown negative everywhere on the Cash Flows page
  (KPI, Monthly table, Shop visits, End of lease; frontend 30c95bc).
  **Word filter** (frontend 5c40a3b, `plainText` in `src/lib/step1.ts`): backend texts shown by the
  step 1 screens (Replace engine / APU summary and errors, Carry, Record from, rent periods, rate
  payment type, balance / claim errors, Add an asset) pass through it, in this order: "computed
  0.00" → "Balance 0.00; difference 0.00"; "correction(s)" → "change"; "computed" → "worked out";
  "performed" → "done"; "accrual(s)" → "MR" (whole words, any case). The mock reason texts of
  `src/lib/mock.ts` read "Done earlier with PRSV — hard link" / "Done earlier with FIV — soft link
  (within 12 months of its limit)" (before "Performed earlier …"; the backend reason text of §B4.3
  is unchanged). **Amounts typed** (`parseAmount`, same file): spaces, "$" and "€" removed; blank →
  null; "12,345.6" (commas as thousands groups) → 12345.6, otherwise the first "," is the decimal
  point ("12 345,6" → 12345.6); not a number → NaN.
- **Dates on screen.** Months "Mon YYYY"; days "D Mon YYYY" without a leading zero everywhere:
  the backend texts since 7f1f4e0 ("7 Dec 2026", month-close title; the cash-flow notes "30 Jun
  2026") and the frontend since 1077b95 (`dayLabel` / `dayOrDash` in `src/lib/format.ts`, used by
  Notifications, `SETTING_HINTS`, Cash Flows visit dates, Invoice Controlling, Rent schedule,
  Rates, Engines & APU, Replace engine / APU, the Overview; `fmtDate` default and the calendar /
  SV dashboard dates use `day: "numeric"`; Reserves & claims `nice` too). Before 1077b95 the
  frontend wrote "07 Dec 2026".
- **Text.** Minimal on-screen explanation. No small explanation lines under fields, and hover help
  (ⓘ InfoTip, §B7.6) instead of paragraphs. A hover text says what the item is, how to fill it
  and gives one example.
- **Tables.** Simple tables, not cards or tiles. One rates table per asset.
- **Data.**
  - No hard-coded or prefilled data. Built-in lists are fallbacks only, and the user can always
    type another value.
  - Samples are clearly labelled sample files with example rows.
  - The test database uses fake data only.
- **Empty start.** The app starts empty unless the user has a saved database. Session-only remains
  a clear choice.
- **Assets.** Lease = asset. An aircraft lease uses the tail code, and an engine / APU lease uses
  its serial. Installed engines / APUs are units of the aircraft, never separate assets.
- **Lease_Category.** OA is an entity, never a lease category.
- **Dates and positions.** Dates are shown dd/mm/yyyy in notes and as ISO in data. Positions are
  LH / RH / APU.
- **Releases.** The user decides pushes and live migrations (Part A header).
- **Documentation.** Every change is recorded in this document (change log below).
- **Recorder after every change** (user rule, 2026-12-17). The recorder runs after every change
  to either repository: it reads the new commits, updates every affected section of this
  document (not only the change log), bumps the version and copies it to the Desktop as
  `FLEET_FORECAST_MASTER_SCHEMA.md`. The document must stay rebuild-grade: a coding agent given
  it should recreate the app exactly (exact labels, fields, formulas, routes, edge cases, tests).
- **Rent and rate history** (app rule, backend 6358bfd / frontend cb0d8f9). A rent change is
  entered as a change from a date (Rent schedule), so the older rent is kept; Edit details does
  not offer the rent. Rate amendments likewise keep the older rate (Amend). A blank rent is "no
  rent entered" (null, shown "—"), never 0; when the lease has no rent the Fleet record's rent
  is used — in the screens labelled "Fleet record" (frontend v1.5) and in the forecast with an
  INFO issue (backend 0136536, v1.6). Rates and rate changes set for one period follow the rent
  steps (§B5.8.1). An amended rate keeps the contract's escalation (Amend hint "(kept)", §B5.3).
  Event costs follow the same rule: a new price is a new Event_Costs row with a later
  Active_From_Year, and older rows stay as history (§B5.14).
- **One rate, one label** (alignment round, backend e87ecfa). Every screen names a rate "<event> ·
  <position> <serial>" (an all-units row: the units it covers now, "(other units)" when others have
  their own row; airframe / combined rate: the event) and shows the same rate charged, from one
  backend source (§B5.13, §B5.18). The adjustment words on screen are "Monthly" / "Annually" and
  the yearly line is "Annual adjustment". Nothing is charged before its start date (rent: "Rent
  charged from"; MR: the rate's start); nothing is projected without a status.

## B10. Change log (newest first)

### 2026-12-18 — v1.18 (plan step 1: backend 379c565, frontend 5c40a3b; contract reading 86031b5)
- **Backend 379c565** — engine / APU replacement, carry, balances tied to rates, Record_From, rent
  periods, MR ↔ EOL by date (plan `PLAN_20261218_FULL.md` §1–§3; spec
  `docs/finance/unit_replacement_and_payment_type.md`). Why: a replaced engine must keep its own
  balance unless the user moves it, the new one must be charged from its installation (same or new
  rate), leases taken over mid-way need a record start, and rates can switch between EOL and MR.
  - New columns (no migration): `Leases.Record_From`, `Lease_Events.Charge_From_Date`,
    `Lease_Events.Rate_End_Date`; Params keys `paused`, `type_change_date` / `type_change_to`,
    `eol_to_reserve`, `eol_paid_amount` / `eol_paid_date` (§B3.4, §B3.7).
  - Engine: `mr_window`, `is_mr_rate`, `eol_settlement`, `rate_in_force`, day share inside slices,
    `tail_at` (flying from Unit_Movements), `_rate_lines` (EOL as cash or as a reserve deposit),
    EOL modes change / after_change / paid, Record_From in rent, MR, ledger, claims, provisions,
    reminders after Rate_End_Date; Invoice Controlling and accounting close follow Record_From and
    the payment type (§B5.4, §B5.7, §B5.8, §B5.19).
  - New `financial/replacement.py`; routes `POST /db/leases/{id}/replace-unit`, `POST
    /db/reserves/{id}/carry`, `POST/PUT/DELETE /db/leases/{id}/periods`, `POST
    /db/leases/{id}/record-from`, `POST /db/rates/{id}/payment-type`; balance-row validation on the
    MR_Opening_Balances / MR_Ledger row routes; `GET /db/reserves` and `GET /db/rates` new keys;
    `POST /db/rates/{id}/event` new editable columns and Params; `components_changes`;
    `Store.apply_rows` (§B3.1, §B6.3).
  - Files: `api/db_routes.py`, `src/fleet_erp/financial/{replacement (new), engine, loader,
    rates_view, invoice_control, accounting_close}.py`, `src/fleet_erp/store/base.py`,
    `docs/finance/unit_replacement_and_payment_type.md` (new); tests
    `tests/finance/test_plan_20261218.py` (new: r1–r5, rf1–rf3, e1–e5),
    `tests/store/test_plan_20261218_routes.py` (new), `tests/store/test_alignment_routes.py`
    (orphan rows written straight to the store).
- **Backend 86031b5** — contract reading sends optional fields as strings. Why: the API allows at
  most 16 optional parameters per structured-output schema (the contract schema has about 40).
  `API_SCHEMA` / `_decode` in `src/fleet_erp/store/contract_extract.py`; test
  `tests/store/test_extraction_schema_limits.py` (both the contract and the invoice schemas ≤ 16)
  (§B6.3 `/contracts/read`).
- **Frontend 5c40a3b** — step 1 screens (§B7.5, §B7.6, §B9):
  - `ReplaceUnit.tsx` rebuilt on `POST …/replace-unit`: removal and installation dates, TSN / CSN
    at removal and install, Same rate | New rate (the Rates wizard in `onBuild` mode), Balances
    (stays / carry / close / opening), Check (dry run, summary) then Save; `REPLACE_UNIT_HINT` new
    text; `leaseId` passed from the Overview and the Engines & APU cards.
  - `ReservesClaims.tsx`: "Carry balance to…" (Preview / Confirm), rate select in the balance
    form, rate names from the backend label in balance and claim forms, errors in the form; panel
    text and cell title say "MR" instead of "accruals".
  - `LeaseDetails.tsx`: "Record from" (`RecordFrom`), Period column, edit / delete per period with
    the list of what goes, "+ Add rent period" form; Record_From left out of Edit details and the
    Overview details grid (`data-editor.tsx`).
  - `RateTableWizard.tsx`: `PaymentTypeChange` (Changes from · to MR / EOL, "EOL paid becomes MR
    reserve", EOL paid / Paid on), `keptParams` / `WIZARD_PARAMS`, `onBuild` / `buildFor`;
    `RatesByAsset.tsx`: `windowNotes` under the event, card type keys.
  - `AddAssetGuided.tsx` (new) replaces `AddAssetDialog` in Lease Manager: aircraft basics +
    engines / APU table, then "Still needed" links.
  - `src/lib/step1.ts` (new: route types, `parseAmount`, `isDay`, `plainText` word filter);
    `src/lib/api.ts` (`replaceUnit`, `reservesCarry`, `recordFrom`, `periodAdd`, `periodEdit`,
    `periodDelete`, `ratesPaymentType`; `dbAddRow` / `dbUpdateRow` take `reload`); `src/lib/mock.ts`
    "Done earlier with …".
  - Tests: `AddAssetGuided.test.tsx`, `RateWizardStep1.test.tsx`, `RentPeriods.test.tsx`,
    `ReservesCarry.test.tsx`, `step1.test.ts` (new); `ReplaceUnit.test.tsx`,
    `RatesByAsset.test.tsx`, `src/test/lease-manager-tabs.test.tsx` updated.
- **Docs only after 86031b5** (backend 54bed04, 8875af2, abc6ccd): plan §14 working with incomplete
  data, §15 new contract → whole lease filled by Claude, "Save updates fleet, components,
  movements, status"; `docs/commercial/COMMERCIAL_SCHEMA.md` v0.2 (data levels and onboarding) and
  v0.3 (differentiators) — a separate business document, reference only (header, §B12).
- This document: header v1.18; §B3.1, §B3.4, §B3.7, §B5.4, §B5.7, §B5.8, new §B5.19, §B6.3, §B7.5,
  §B7.6, §B9, §B12 updated.

### 2026-12-18 — v1.17 (alignment backend e87ecfa; other invoice names and Components sync 16f440f; frontend cd88304, b9afc5f; live migrations)
- **Backend e87ecfa** (alignment round items 2, 4, 5, 6, 7, 8, 10, 12; spec
  `docs/finance/specs/cashflow_by_asset_IMPLEMENTED.md` "Alignment round 2026-12-18"):
  - #8 annual adjustment: rate charged from Rate_History held flat to the next adjustment date,
    adjustment dates (blank = each year end, posted in January), year ratio Σ FH ÷ Σ FC → matrix
    escalated → adjusted rate, one line type `ANNUAL_ADJUSTMENT` (Line_Type Adjustment, "Annual
    adjustment") moving the reserve, next rate charged = adjusted × escalation, projected years
    alike; worked example 251.00 → 269.10 → 50,680.00 debit Jan 2027, 2027 rate 278.5185, 2027
    −64,273.50 credit Jan 2028; monthly mode unchanged (§B5.6, §B5.1, §B5.3, §B5.11, §B5.15).
  - #12 / #6 one rate and label: `financial/labels.py` (§B5.18); `rates_view` keys `label`,
    `rate_charged_now`, `charged_by_year`, `charged_source`, `adjustment.mode`; `charged_from_lines`
    with `charged_by_unit_year` (§B5.13); Cash Flows and Invoice Controlling labels "PRSV · LH
    900111" (was "PRSV ESN 900111"), earlier stored labels still resolve (`legacy_key`; §B5.15,
    §B5.16); Reserves `label`, `orphans`, `POST /db/reserves/{lease}/orphans/move` (§B6.3).
  - #7 rate delete in one write with trimmed ids, `drop_tables`, `dry_run`, `removed`; also
    `DELETE …/setting`; POST `/event` and `/setting` compare ids trimmed (§B6.3, §B7.5).
  - #4 start dates: MR from Rate_Start_Date, else the first Rate_History Effective_From, with the
    day share of its month; rent from Period 1's Period_Start; months before it belong to Period 1
    for the rates (§B5.4, §B5.8).
  - #2 no status, no projection: `has_status`, `Projection.missing_status`, `GET
    /forecast/missing-status`, Config `Project_Without_Status`, EOL not computed for such events,
    finance `has_status` counts Last_SV_Date (§B4.3, §B4.4, §B5.7, §B5.15, §B3.2 Config, §B6.2).
  - #10 `infer_unit_types` (Thrust_Map, then aircraft family) used by the projection and finance;
    missing-status reason `no_unit_type` and the inferred-type words in `not_in_events` (§B4.10,
    §B5.15).
  - #5 LLP registry sample with every column and reader taking Unit_Kind / Counter; `GET
    /db/movements/template`; installations reader with Installed / Removed TSN and CSN (§B8,
    §B3.2 Unit_Movements, §B6.3).
  - Files: `api/db_routes.py`, `api/main.py`, `financial/{cashflow_asset, engine, invoice_control,
    labels (new), loader, methods/annual_true_up, rates_view, reconcile}.py`, `store/base.py`,
    `store/extract.py`, `technical/engine.py`, FIX_QUEUE (+1 frontend item), tests
    `tests/finance/test_alignment_20261218.py`, `tests/store/test_alignment_routes.py` and label
    / line-type updates in eight other test files.
- **Backend 16f440f**: `sync_components` + `POST /db/components/sync`, run after Fleet /
  Unit_Movements / Components / Thrust_Map row edits and the installations save (§B3.2, §B6.3);
  invoice wording: `alias_key`, `learned_aliases` from Config "Invoice_Alias: <wording>" =
  Event_ID, industry wording rules, `_by_order` LH-then-RH split at confidence 0.6 "by line order
  (…) — check", assign teaches the wording and returns `learned`; `explain` adds `rate_invoiced` /
  `rate_in_force` and " · invoiced X, rate in force Y" (§B5.16, §B3.2 Config). Tests
  `tests/finance/test_invoice_aliases.py`, `tests/store/test_components_sync.py`.
- **Frontend cd88304**: `TableWrap` and the Cash Flows monthly table `isolate`; Cash Flows filter
  bar `z-40`, solid `bg-card`, `shadow-md` (§B7.7); review drawer "rate in force …" under each
  estimate and the toast 'Learned: "<wording>" = <event>' with its description (§B7.8).
- **Frontend b9afc5f**: `api.componentsSync()`; the Lease Manager calls it once when a database is
  open (§B7.5).
- **Live database**: migrations `20261217000100_event_costs.sql` and
  `20261217000200_accounting_calendar.sql` run on 2026-12-18 and verified (both tables, 8 policies,
  notification kinds incl. `invoice_not_received` / `month_close_due`, `erase_tenant()` covering
  both) (§B3.6, §B12).
- **Roadmap**: the approved plan `docs/finance/PLAN_20261218_FULL.md` (§B12 item 10, not built).
- Inconsistencies noted: the ANNUAL_TRUE_UP registry still declares `adjustment_date` required
  though a blank date now means "each year end"; the b9afc5f comment says Components sync "never
  overwrites a typed value" while it moves Installed_On_Tail / Position to the open installation;
  the committed frontend tests still mock the earlier label wording ("PRSV ESN 900111").

### 2026-12-18 — v1.16 (Invoice Controlling screens of the review fixes)
Frontend 44d3b98 (13:30). Backend unchanged since fd2fa77 (its uncommitted working-tree edits are
not described).
- **Frontend 44d3b98 — Invoice Controlling: checks and over-limit approval, confirm, reopen, split,
  manual entry, duplicate file notice, lease inbox, control start, To pay / To receive, currency
  differs, notification titles** (§B2, §B5.16, §B7.2, §B7.8, §B8, §B12). Why: the screens of the
  backend review fixes fd2fa77 (product review of 18 Dec 2026, P1 / P2 items) and the
  differences 3 and 4 of v1.15. What:
  - Review drawer: check chips ("✓ Confirmed" / "Blocking" / "Check") and needs chips ("Blocked",
    "Needs a reason", "Needs confirmation"); the claim-check box (Max claimable, Limit, Balance
    "before → after", Why); "Currency differs (EUR vs USD)" with the other-currency amount and no
    difference; the checks panel ("Line <n> can't be approved" / "needs a reason" / "needs a
    confirmation"; "Approve over limit" with a reason; "I checked this" + "Confirm & approve";
    Reject; Cancel); "Skipped (<n>)" after Approve all with "Decide"; "Reopen" with a reason;
    "Split" dialog; per-line month input (month-only assign); "Confirm checks on assign"; line
    category / "Other charge" / "Part of line <n>" / decision note; errors in place (red box,
    under the line) instead of toasts; export columns + Category, Checks, Note.
  - Uploads: "Already uploaded" notice "This file was already uploaded on <D Mon YYYY> (invoice
    <no.>)" with Open (header and board); 503 → "Enter invoice by hand"; board dialog "Enter by
    hand"; new `ManualEntry.tsx`.
  - Find invoices: "Waiting for a lease (<n>)" inbox with lease picker, Use ("Filed to <lease>") /
    Open; "Enter by hand".
  - Monthly board: "Controlled from <Mon YYYY>", rows before it greyed ("Before control start")
    without "Awaiting invoice"; currency-differs cells.
  - Estimates for close: sections "To pay (<n>)", "To receive (<n>)", "Approved with difference
    (<n>)" with their own exports and totals ("To pay USD", "To receive USD", "Difference to pay
    USD").
  - Notifications: backend titles shown; kind "Claim not sent" / "Waiting for a lease"
    (`notificationKind`); the inbox item opens Find invoices; `AppNotification.reason` / `count`.
  - API layer: `ApiError.body` (the 409 detail object), `toYm` months, `icSplit`, `icManual`,
    `icInbox`, assign `confirm` / month only, decide `confirm` / approve_over_limit / reopen.
  - Files: `src/components/invoices/{CloseEstimates,FindInvoices,InvoiceControl,ManualEntry (new),MonthlyBoard,ReviewDrawer,UploadInvoice,parts}.tsx`,
    `src/lib/{api,db,invoice-control,queries}.ts`, `src/routes/_authenticated/notifications.tsx`,
    `src/types.ts`; tests `src/components/invoices/InvoiceReviewFixes.test.tsx` (new, 21),
    `InvoiceControl.test.tsx` (fixtures), `src/test/invoice-control-api.test.ts` (+3),
    `src/test/invoice-reminders-config.test.tsx` (+1). The four suites: 56 tests, all pass.
- **This document:** version v1.16; header; §B2 files and tests; §B5.16 pointer to the screens;
  §B7.2 Notifications; §B7.8 (data calls, months, `ApiError.body`, board, review drawer, uploads,
  manual entry, Find invoices inbox, Estimates for close, tests); §B8 Invoice row; §B12 (built,
  fix queue); v1.15 differences 3 and 4 marked resolved.
- **Differences noted (code ≠ code / doc):**
  - v1.15 difference 5 stays: the committed `FIX_QUEUE.md` still lists the `awaiting_invoice`
    filter item (done in fd2fa77), the dayLabel item (done in 1077b95) and now also the
    Notifications backend-title item (done in 44d3b98).
  - The manual form has no fields for the header `total_amount` or the line `line_type`, `rate`
    and `currency` that `POST …/documents/manual` accepts.
  - The inbox table does not show `lease_reason` on screen (only in its export, "Lease found").
  - The v1.15 items still open: Unit_Movements TSN / CSN columns, rate-delete `drop_tables`, the
    stored hash length, and no `SETTING_HINTS` for the four Config keys of fd2fa77.

### 2026-12-18 — v1.15 (invoice reading schema; Invoice Controlling review fixes; Engines & APU cards, Rent charged from, rate delete, day format)
Backend 092c3ba (13:04), frontend 1077b95 (13:16), backend fd2fa77 (13:19).
- **Backend 092c3ba — invoice reading** (§B2, §B5.16). Why: uploads failed with API 400 "too
  many union-type parameters" (alignment round item 1). Text fields of the structured-output
  schema are plain strings ("" = not stated) so only the number fields stay nullable (the API
  allows 16 nullable parameters); `_blank_to_none` turns "" back into None; the prompt says "an
  empty string when a text is not printed". File: `src/fleet_erp/store/extract.py`.
- **Backend fd2fa77 — Invoice Controlling review fixes** (§B3.2, §B3.4, §B3.5, §B3.7, §B5.4,
  §B5.16 "Review fixes", §B5.17, §B6.3). Why: the product review of 18 Dec 2026 08:34
  (`docs/qa/PRODUCT_REVIEW_INVOICES_20261218_0834.md`, P1-1 … P1-10, P2-1 … P2-13) and the
  FIX_QUEUE item. What: claim guard (`claim_check` on claims cells, `approve_over_limit` with a
  reason); line checks (currency differs, implausible amount, unit mismatch, claim over limit /
  not reimbursable, visit outside the lease) with `needs` / `confirm` / `skipped`; another
  currency never summed; Estimates for close split into To pay / To receive with
  approved-with-difference apart (`direction`, `approved_with_difference`, `difference_totals`,
  CSV Direction column, xlsx sheet "Approved with difference", Summary "To pay USD"); claim basis
  "PRSV visit QE202, 10 Mar – 9 May 2026"; lease found from "MSN / ESN / S/N / Tail / Reg."
  references and from the invoice a note refers to; typed months (`parse_month`, 400 text with
  `MONTH_HELP`); reserve balances before / after from the cash flow, signed; `claim_balance_at`
  return / induction in the engine and the estimate (detail column `claim_basis`); one notice per
  invoice and titles without ids; other charges never rent or reserves (422); reopen with ledger
  take-back ("<ref> reopened", "<ref> (2)"); split; position words in the fallback match; due-date
  rules (`Rent_Grace_Days`, `Reserve_Due_Working_Day`, `Claim_Reminder_Days`, lease Params) and
  "Claim not sent"; `Control_From` and the grid's `control_from` / `before_control`; same-file
  refusal by SHA-256; manual entry; inbox and "Invoices waiting for a lease (n)";
  `status=awaiting_invoice` refused as a filter. Files: `api/db_routes.py`,
  `src/fleet_erp/financial/{invoice_control,accounting_close,engine,loader,cashflow_asset}.py`,
  `src/fleet_erp/store/{base,invoices,extract,schema}.py`, tests
  `tests/store/test_invoice_review_fixes.py` (new, 32 cases), `tests/finance/test_accounting_close.py`,
  `tests/finance/test_invoice_control.py`, `tests/store/test_invoice_control_api.py`; docs
  `docs/finance/specs/cashflow_by_asset_IMPLEMENTED.md` (new section), `docs/finance/specs/FIX_QUEUE.md`
  (eight items), `docs/finance/ALIGNMENT_ROUND_20261218.md` (new), the review file. No migration.
- **Frontend 1077b95** (§B2, §B3.3, §B3.4, §B6.3, §B7.2, §B7.5, §B7.6, §B7.7, §B7.8, §B8, §B9). Why:
  alignment round items 3, 4 and 7 and the FIX_QUEUE day-format item. What: Engines & APU on-wing
  cards (LH engine, RH engine, APU; "On wing since …", TSN / CSN at install and now, Replace),
  table column "Status" ("Removed <date>" / "On wing") and the columns / fields "TSN at install",
  "CSN at install" (Unit_Movements `Installed_TSN` / `Installed_CSN`), also in "Replace engine /
  APU" (opened on a position, `initialPos`); Rent schedule "Rent charged from" (Period 1's
  Period_Start); rate delete with a confirm list, rate tables only that rate uses removed, 404
  fallback by stored keys, unique card keys, errors shown; `dayLabel` "7 Dec 2026" everywhere.
  Files: `src/components/db/{OnWingCards (new),SpecialProvisions,ReplaceUnit,LeaseDetails,RatesByAsset,ReservesClaims}.tsx`,
  `src/lib/{rateDelete (new),format,api,hints,cashflow-asset,invoice-control}.ts`,
  `src/routes/_authenticated/{calendar,data-editor,sv-dashboard}.tsx`; tests `LeaseDetails.test.tsx`,
  `RatesByAsset.test.tsx`, `ReplaceUnit.test.tsx`, `SpecialProvisions.test.tsx`,
  `src/lib/rateDelete.test.ts` (new), `InvoiceControl.test.tsx`,
  `src/test/invoice-reminders-config.test.tsx`.
- **This document:** version v1.15; header; §B2 files and tests; §B3.2 Config keys; §B3.3
  Unit_Movements TSN / CSN; §B3.4 Leases Params, Lease_Periods rent start, MR_Ledger references;
  §B3.5 Invoice_Lines fields, document Notes, notices; §B3.7 `claim_balance_at`; §B5.4 claim
  balance and reopened rows; §B5.16 extraction and "Review fixes"; §B5.17 due dates, notices, To pay
  / To receive; §B6.3 routes; §B7.2, §B7.5, §B7.6, §B7.7, §B7.8; §B8; §B9 dates; §B12.
- **Differences noted (code ≠ code / doc):**
  - Alignment item 3 asks for new Unit_Movements columns `TSN_At_Install` / `CSN_At_Install`; the
    frontend writes the existing columns `Installed_TSN` / `Installed_CSN` instead (open item:
    they are now written by the UI; the installations upload and its sample do not read them yet).
  - The frontend's rate delete sends `drop_tables=true` and reads `removed.rate_tables`; the
    backend route has neither, so the frontend deletes the unused rate tables row by row.
  - The committed Estimates for close screen still shows "Total <currency>" per totals entry and
    ignores `direction` / `approved_with_difference`; the committed review drawer does not offer
    approve_over_limit / confirm / reopen / split / manual entry / inbox (frontend working tree has
    uncommitted Invoice Controlling edits). [Resolved in v1.16 by frontend 44d3b98.]
  - Notifications show their own "Invoice not received: …" text also for a backend "Claim not sent"
    item; the inbox item has no doc_id and opens `/documents`. [Resolved in v1.16 by frontend
    44d3b98.]
  - `FIX_QUEUE.md` still lists the `awaiting_invoice` filter item, done in fd2fa77, and the
    dayLabel item, done in 1077b95.
  - The spec text says "sha256 of the upload"; the code stores the first 32 hex characters.
  - The four new Config keys have no frontend hover texts (`SETTING_HINTS`).

### 2026-12-18 — v1.14 (Invoice Controlling frontend; Cash Flows review follow-up; close wording)
Frontend 30c95bc (2026-12-18 08:26) and backend 7f1f4e0 (2026-12-18 08:27).
- **Invoice Controlling frontend** (§B7.8). Why: plan §5–§8 (user, 2026-12-17) on the backend of
  8480c71 — invoices uploaded from anywhere, reviewed line by line beside the PDF, a monthly board
  per lease, search across all invoices, estimates for the month close.
  - New `src/components/invoices/`: `InvoiceControl.tsx`, `MonthlyBoard.tsx`, `ReviewDrawer.tsx`
    (PDF as a blob URL), `FindInvoices.tsx` (All assets switch, "Describe what you need" → parsed
    filters as removable chips), `CloseEstimates.tsx` (Export Excel / CSV), `UploadInvoice.tsx`
    (header button and board dialog, lease picker, navigation to the review),
    `InvoiceDocuments.tsx`, `parts.tsx`; new `src/lib/invoice-control.ts` (types, labels, fixed
    month names, `filterQuery`, `filterChips`, `mergeFilters`, `cellOfLine`, `diffTone`).
  - `src/lib/api.ts`: `documentsFiltered`, `icGrid`, `icUpload`, `icUploadLease`, `icSetLease`,
    `icDocument`, `icDocumentFile`, `icAssign`, `icDecide`, `icInvoices`, `icParse`,
    `icCloseEstimates`, `icClosePath`, `icCloseExport`; `src/lib/queries.ts`: `icGrid`,
    `icDocument`, `icInvoices`, `icClose`, `invoiceDocs`.
  - `src/routes/_authenticated/data-editor.tsx`: tab `invoices` "Invoice Controlling" after
    "Reserves & claims"; URL params view, cat, from, to, month, review; Invoice Controlling
    without an asset; Documents → Contracts | Invoices (Invoice reconciliation moved under
    Invoices) (§B7.5).
  - `src/components/db/DocumentsView.tsx`: `DocumentFiles` prop `notKind` (Contracts leaves
    invoices out).
  - `src/components/ff/AppShell.tsx`: "Upload invoice" in the header (§B7.1).
  - `src/lib/db.ts`: kind words "Invoice not received" / "Month close", `notificationText`,
    `notificationTarget` links into Invoice Controlling (incl. `invoice_pending_approval` → its
    review); Accounting_Calendar in `SHEET_SPEC`, `FLEET_WIDE`, `DB_SUB_SHEETS` and the Status
    group; `src/routes/_authenticated/notifications.tsx` shows `notificationText` (§B7.2);
    `src/types.ts` `AppNotification` reminder keys.
  - My Database → Config sub-tabs "Settings" | "Accounting calendar" (`CONFIG_PARTS`, `PART_NOTE`,
    setting-row ⓘ via `settingHint`; `SheetParts.tsx`, `SheetEditor.tsx`, `database.tsx`, §B7.4).
  - `src/lib/hints.ts`: `IC_HINTS`, `SETTING_HINTS`, `settingHint`, `COLUMN_HINTS.Accounting_Calendar`
    (§B7.6).
- **Cash Flows review follow-up** (§B7.6, §B7.7). Why: use the new backend keys of 8480c71 and the
  product review (own share per visit, not per month; claims as money back; real flying).
  - Utilisation chart from the API `utilisation` with shop days per serial; no shop mark on a
    per-month rate; own share per visit in the window (KPI) and in Shop visits; month total columns
    Rent / MR paid / [End of lease] / Event costs / Claims / Total (no Own share column); KPI tiles
    End of lease, "Reserve balance at <Mon YYYY>", "Retained by lessor at redelivery"; claims
    negative in KPI, visits and end of lease; End of lease panel; Shop visits with exact Start /
    Return / Claim date, Lessor contr., Flags and Source words; missing-status details with reason
    tags; Lines table Flags and Note columns; quick picks from the status month; legend "invoice
    approved"; Gap chip hover starts with `CASHFLOW_HINTS.gap`; flag texts (gap_unknown without
    "compute", balance_entered / invoice_difference wording, new own_share_negative "Claim >
    cost"); `CF_TIPS` on every control.
  - Files: `AssetCashFlow.tsx`, `CashFlowCharts.tsx`, `CashFlowLines.tsx`, `CashFlowTable.tsx`,
    `src/lib/cashflow-asset.ts`, `src/types.ts`.
- **Backend 7f1f4e0** (§B3.6, §B5.17, §B9). Why: the differences noted in v1.13.
  - `financial/accounting_close.py`: month-close title "Month close <Mon YYYY> on <D Mon YYYY>: <n>
    invoice[s] not received" and message with "invoice" for 1, "invoices" otherwise (was
    "invoice(s)" and "07 Dec 2026"); claim basis "claim worked out for the shop visit <id>" (was
    "computed claim of …").
  - `supabase/migrations/README.md`: rows for `20261215000100_llp_catalog.sql` and
    `20261217000200_accounting_calendar.sql`.
  - `docs/finance/specs/FIX_QUEUE.md`: reduced to the one `awaiting_invoice` filter item.
  - The commit also holds this document's v1.13 text.
- **Tests:** frontend new `src/components/invoices/InvoiceControl.test.tsx` (20),
  `src/test/invoice-control-api.test.ts` (6), `src/test/invoice-reminders-config.test.tsx` (5);
  `AssetCashFlow.test.tsx` 13 → 23; `lease-manager-tabs.test.tsx` 4 → 6; `db.test.ts`
  (pending-approval target) — the six suites: 84 tests pass (run 2026-12-18). Backend
  `tests/finance/test_accounting_close.py` new wording; 4 tests pass.
- **This document:** version v1.14; header; §B2 files and tests; §B3.2 Accounting_Calendar;
  §B3.6 README; §B5.16; §B5.17 wording, tests and screen; §B7.1 header; §B7.2 notifications;
  §B7.4 Config sub-tabs; §B7.5 tabs, URL params, Documents; §B7.6 `CASHFLOW_HINTS` use, `CF_TIPS`,
  `IC_HINTS`, `SETTING_HINTS`, Accounting_Calendar column hints, `PART_NOTE`; §B7.7 (files, types,
  quick picks, KPI strip, month rows, charts, Monthly table, flags, Shop visits, End of lease,
  Missing status, Lines, tests); new §B7.8; §B8; §B9; §B12 (Invoice Controlling built, what
  remains, fix queue).
- **Differences noted** (code described):
  - Day format: the frontend writes "07 Dec 2026" (`dayLabel`, two-digit day; Notifications text
    "Month close Nov 2026 on 07 Dec 2026: …", `SETTING_HINTS` "07 Dec 2026" / "02 Dec 2026", visit
    dates "15 Dec 2026"), the backend since 7f1f4e0 "7 Dec 2026".
  - The Notifications page replaces the backend title of `month_close_due` / `invoice_not_received`
    with its own text ("…: 2 not received, 0 to review"; "Invoice not received: L-INV Rent Nov
    2026"), so the backend's new plural wording shows only in the grey message line and in the
    stored title. The bell icon itself shows only the count and links to the page.
  - The kind word of `invoice_pending_approval` stays "Invoice to approve"; plan §5 named the
    reminder "Invoice to review", and the board / chips say "To review".
  - FIX_QUEUE no longer lists the reserve-balance panel text (still "builds up from the latest
    one … accruals", `ReservesClaims.tsx`) nor the old `src/lib/db.ts` helpers (still present),
    though neither is done (§B12 item 7).
  - Hover texts and the Find placeholder use sample names: "SX-DVS", "DVS · SX-DVS", "TS-QAX",
    "ESN QE101", "INV-2611", and the lessor example "Aercap" (a real company name) in
    `IC_HINTS.lessor`.
  - `CASHFLOW_HINTS.mode`, `rates`, `ownShare`, `inShop` and `CF_TIPS.entered`, `CF_TIPS.diff`
    are defined but not shown.
  - The plan's sub-tabs Rent / Maintenance are a category switch inside "Monthly board" with a
    third value, Maintenance claims.

### 2026-12-18 — v1.13 (Invoice Controlling backend; cash-flow review fixes)
Backend 8480c71 (2026-12-18). Frontend unchanged (06a770d); its uncommitted Invoice Controlling
work is not described.
- **Invoice Controlling backend** (§B5.16, §B5.17, §B6.3). Why: plan §3, §5–§8 (user,
  2026-12-17) — invoices uploaded from anywhere, checked line by line against our estimate,
  several documents per item handled, month close supported.
  - New `src/fleet_erp/financial/invoice_control.py` (`Control`, `candidates`, `match_line(s)`,
    `text_positions` / `text_bases` / `text_serials`, `tag_lines`, `doc_notes` / `doc_meta`,
    `line_category`, `cell_key`, `roles`, `_cell`, `explain`, `grid`, `line_flags`, `line_roles`,
    `cells_for`, `global_candidates`, `lessor_match`, `resolve_lease`, `invoice_list`).
  - New `src/fleet_erp/financial/accounting_close.py` (`close_date`, `month_closing_next`,
    `minus_working_days`, `invoice_notifications`, `close_estimates`, `export_csv`, `export_xlsx`).
  - `api/db_routes.py`: routes `/db/invoice-control/upload`, `/{lease_id}/upload`,
    `/documents/{doc_id}/lease`, `/documents/{doc_id}`, `/documents/{doc_id}/file`,
    `/{lease_id}` (grid), `/{lease_id}/assign`, `/{lease_id}/decide`, `/invoices`, `/search/parse`,
    `/close-estimates` (json / csv / xlsx); `GET /documents` filters; `_process_invoice` takes the
    rate `candidates` and an `assign` step; `GET /notifications` adds the two reminders.
  - `src/fleet_erp/store/base.py`: `all_invoice_lines`, `update_invoice_lines`,
    `decide_invoice_lines` (approve / reject / approve_additional / reject_duplicate,
    replacements); `save_invoice_lines` refuses once a line is approved.
  - `src/fleet_erp/store/invoices.py`: `line_state`, `needs_decision`, `is_assigned`, `doc_status`,
    `reversal_rows`, credit-note postings in `approval_ledger_rows`.
  - `src/fleet_erp/store/extract.py`: Description / Rate_Label per line; asset_ref, lease_id,
    category, doc_type, refers_to_invoice_no per document; candidates in the prompt; `_ask`;
    `SEARCH_KEYS`, `validate_search`, `parse_invoice_search`.
  - `src/fleet_erp/store/schema.py`: sheet `Accounting_Calendar` (key Month; Month, Close_Date,
    Notes); Invoice_Lines columns Description, Rate_Label, Doc_Type, Refers_To, Category,
    Additional; notification kinds invoice_not_received, month_close_due; LATER_TABLES entry.
  - New migration `supabase/migrations/20261217000200_accounting_calendar.sql` — **not yet run on
    the live database** (§B3.6).
  - Config `Close_Working_Day` (default 5) and `Close_Reminder_Working_Days` (default 3) (§B3.2).
- **Cash-flow review fixes** (review `docs/qa/PRODUCT_REVIEW_CASHFLOWS_20261217_1657.md`,
  `FIX_QUEUE.md`). Why: the product review of the Cash Flows page found MR and shop visits on
  different flying, APU MR on FH, unnamed rates without a trigger, an export unlike the screen and
  totals that moved with hidden rates.
  - `technical/engine.py`: `unit_utilisation` — an installed engine / APU / propeller without its
    own Utilization row flies with its aircraft in the projection (P1-1, §B4.1).
  - `financial/engine.py`: `_Ctx.apu_hours` for APU_HR rates (P1-2, §B5.4); `_Ctx.hist_off_share`
    takes recorded shop days off inherited history (P1-3, §B5.1); no "ratio undefined" note on FLAT
    / APU_HR rates, one INFO issue for an APU_HR reserve (P2-11).
  - `financial/cashflow_asset.py`: every reserve checked for a trigger, `missing_status.details`
    with reasons no_status / no_llp_list / not_in_events (P1-4); totals and `lease_ids` before the
    rate filter, `hidden_rates` (P1-7); `utilisation` (P1-8); `end_of_lease` (P2-1); `period_no` on
    lines, `claim_date` on visits, no `in_shop` on MONTH-basis MR lines, notes / issues in screen
    words (P3); combined-rate EVENT_COST = the claim's cost once per claim, LLP part without a
    catalogue escalated like the claim (FIX_QUEUE); xlsx export with sheets Cash flow / Visits /
    End of lease / Lines in screen words (P1-6, P3-8) (§B5.15).
  - `financial/__init__.py`: method discovery at import, so `GET /finance/methods` never breaks
    after a finance run.
- **Tests:** new `tests/finance/test_invoice_control.py`, `tests/finance/test_accounting_close.py`,
  `tests/store/test_invoice_control_api.py`, `tests/technical/test_inherit_utilisation.py`;
  `tests/finance/test_cashflow_by_asset.py` 19 → 29 (changed: Performed recorded-visit claim
  −225,160.00, window / hidden-rate totals, missing_status shape, note words, claim_date, export
  sheets, API keys); `tests/store/test_db_routes.py` leaves the invoice reminders aside in the
  notification test; `tests/store/test_migrations.py` reads widened kind constraints. All 100 tests
  of the five changed / new finance, store and technical suites pass.
- **Docs in the commit:** `docs/finance/CASHFLOW_INVOICE_PLAN.md` §6–§8,
  `docs/finance/specs/cashflow_by_asset_IMPLEMENTED.md` (Invoice Controlling and product-review
  sections), `docs/finance/specs/FIX_QUEUE.md` (+3 items), the review file; this document's v1.12
  text was committed with it.
- **This document:** version v1.13; header; §B2 files and tests; §B3.2 Config keys and
  Accounting_Calendar; §B3.5 Invoice_Lines columns, line states and sign, document Notes, board
  status, notification kinds; §B3.6 migration; §B4.1; §B5.1; §B5.4 APU hours; §B5.9; §B5.10;
  §B5.15 (inclusion, event costs, words, response keys, utilisation, end of lease, export,
  worked examples); new §B5.16 and §B5.17; §B6.2; §B6.3 routes; §B7.2 bell; §B7.7 export note;
  §B8; §B9; §B12.
- **Differences noted** (code described):
  - The "Estimates for close" Basis of a claim is "computed claim of the shop visit <id>" — the
    word "computed" that the screen-word rule avoids (§B9).
  - The month-close title says "<n> invoice(s) not received" with the date "07 Dec 2026" (day with
    a leading zero); plan §6 wrote "X invoices not received"; the cash-flow notes write dates
    without the leading zero ("30 Jun 2026").
  - Plan §5.3 named two sub-tabs (Rent, Maintenance); the backend has a third category, claims.
  - The search / document `status` filter accepts `awaiting_invoice`, but a document's board
    status is never that value, so such a filter returns no invoice.
  - `supabase/migrations/README.md` does not list 20261217000200 (nor 20261215000100).
  - Accounting_Calendar has no upload tab, sample or screen, and `scripts/build_*` do not write it.
  - §B4.1 had already said installed units use the aircraft's utilisation; `run()` did so only
    from 8480c71.

### 2026-12-18 — v1.12 (Lease Manager: Engines & APU tab, Terms, Replace engine / APU)
- **Lease Manager tabs** (§B7.5). Why: installations get their own tab next to Rates, and
  "Special provisions" becomes the shorter "Terms". Frontend 06a770d:
  - `src/routes/_authenticated/data-editor.tsx`: new exported `ASSET_TABS` — Overview, Rates,
    Engines & APU (`?tab=engines`), Reserves & claims, Terms (`?tab=provisions`, id unchanged),
    Documents; the valid `?tab=` values come from it; `AssetView` exported; the Overview heading
    row "Engines & APU on this asset" gets the "Replace engine / APU" button with its ⓘ.
  - `src/components/db/SpecialProvisions.tsx`: panel title "Terms", empty text "No terms on this
    lease yet."; the installations panel removed from it; new `EnginesApu` (loads
    `GET /db/provisions/{lease}` and shows the `Installations` panel); `ExportMenu` added to the
    installations panel (`installations_<tail>`, Unit / Position / Installed / Removed). The
    Lease_Provisions sheet is unchanged.
- **Replace engine / APU** on the Overview (§B7.5). Why: a replacement unit is entered in one
  step — the old installation closes the day before, the new one starts on the date, and Fleet
  names the new serial once the date has come. New `src/components/db/ReplaceUnit.tsx`
  (`ReplaceUnit`, `dayBefore`, `posLabel`, `clashOf`, `replaceProblem`): position from the open
  Unit_Movements rows or the Fleet serial, suggestions from Components free on that date, six
  validation messages, writes Unit_Movements (update, then add) and Fleet (only when date ≤
  today), then invalidates every query.
- `src/lib/hints.ts`: `REPLACE_UNIT_HINT` (§B7.6); the `PROVISION_HINTS` comment now says Terms.
- Tests: `src/components/db/ReplaceUnit.test.tsx` (new, 9), `src/test/lease-manager-tabs.test.tsx`
  (new, 4), `src/components/db/SpecialProvisions.test.tsx` (Terms without installations;
  `EnginesApu`) (§B2).
- **Backend:** unchanged (e82fdb1). Uncommitted backend work is not described.
- **Plan additions** (backend `docs/finance/CASHFLOW_INVOICE_PLAN.md` §5–§8, user 2026-12-17;
  not built): Invoice Controlling decisions, accounting close, Find invoices placement, credit
  notes / duplicates and the Documents Contracts / Invoices tabs — recorded in §B12.
- **This document:** version v1.12; header; §B2 files and tests; §B3 Lease_Provisions and
  Unit_Movements notes; §B7.5 tabs, Overview "Replace engine / APU", new Engines & APU section,
  Terms section; §B7.6 `PROVISION_HINTS` places and `REPLACE_UNIT_HINT`; §B8 installations
  upload place; §B12 plan §5–§8.
- **Differences noted** (code described):
  - Replace engine / APU is offered on any asset whose kind is Aircraft or unknown; when it has
    no installation row and no Fleet serial it shows only "No installations on <tail> yet. Add
    them in Engines & APU."
  - The Fleet column is not updated later by itself: a future replacement leaves Fleet on the old
    serial until someone edits it (the note says "Fleet shows the new unit from <date>").
  - A Unit_Movements row whose Position is not LH / RH / APU-like appears under its own value and
    has no Fleet column, so Fleet is not updated for it.
  - The Terms tab keeps the URL id `provisions` and the component name `SpecialProvisions`.

### 2026-12-17 — v1.11 (Cash Flows page rebuilt: frontend)
- **Cash Flows page rebuilt per asset** (§B7.7). Why: the approved plan
  (`docs/finance/CASHFLOW_INVOICE_PLAN.md` §2, spec `cashflow_by_asset.md`) — the page now shows
  the backend cash flow by asset of v1.10 (§B5.15) instead of the classic lease lines. Frontend
  964445f:
  - `src/routes/_authenticated/cashflows.tsx`: the old page (Lease / Asset / From / To / Tag
    filters on `GET /finance/cashflows`, tags actual / computed / projected) replaced by
    `AssetCashFlow`; new page description.
  - `src/components/cashflow/AssetCashFlow.tsx` (new): filter bar — Asset kind (Aircraft /
    Engine / APU, empty kinds disabled), asset picker (drop-down, searchable from 15 assets),
    Mode Actual / Actual & projected (default) / Projected → performed / combined / projection,
    From → To with quick picks Last 12 months / This year / Next 5 years / Full lease, chart
    currency, Event and Asset / serial filters, rate chips with "Show all", Export (Excel / CSV;
    `rates=` only when some rates are hidden); no-status note; KPI strip (Rent + MR paid, Claims
    back, Event costs, Own share, Reserve balance, Checked "X of Y months"); Missing status and
    "<n> skipped"; Notes fold-out; empty states.
  - `src/components/cashflow/CashFlowCharts.tsx` (new): "Cash per month" stacked bars (Rent paid,
    MR paid, End of lease, Event costs out, Claims back; solid = Approved, lighter = Estimate · not
    checked yet, hatched = Projected), "Reserve balances" lines, "Utilisation" FH / FC / APU h with
    shaded shop months; Status / Today lines; tooltip "<month> · <status>" with non-zero items
    only; click a month → the table scrolls there.
  - `src/components/cashflow/CashFlowTable.tsx` (new): Monthly table (per rate Qty / Rate /
    Amount / Balance, Month total Rent / Event costs / Claims / Own share / Total; markers
    Approved / Partly approved / Estimate · not checked yet / Projected; Gap chip and amber row;
    flag badges; footer totals; marker legend); Shop visits table.
  - `src/components/cashflow/CashFlowLines.tsx` (new): Lines table with Event / Type / Asset /
    serial / Source / Lease filters, search, sortable columns, "Lines · X of Y", export of the
    filtered lines; type words ("MR paid", "Event cost", "Claim", …) and source words (Approved /
    Estimate / Projected / Gap / Recorded visit).
  - `src/lib/cashflow-asset.ts` (new): the pure helpers (query strings, month rows, month status,
    checked months, chart series, KPIs, quick picks, flag texts, type / source words, Lines filter
    and sort).
  - `src/lib/api.ts`: `cashflowAssets`, `cashflowAsset` (through `fullCashFlow`),
    `cashflowAssetExport`. `src/lib/queries.ts`: `q.cashflowAssets`, `q.cashflowAsset` (keeps
    the previous answer while loading). `src/lib/hints.ts`: `CASHFLOW_HINTS` (§B7.6).
    `src/types.ts`: `CfAssetKind`, `CfMode`, `CfAsset`, `CfRate`, `CfSource`, `CfLine`, `CfVisit`,
    `CfTotal`, `CfMissingStatus`, `AssetCashFlow`, `CfParams`.
  - Tests: `src/components/cashflow/AssetCashFlow.test.tsx` (new, 13 tests, pass).
- **Backend:** unchanged (e82fdb1). Uncommitted backend work (Invoice Controlling) is not
  described.
- **Still in progress** (§B12): Invoice Controlling.
- **This document:** version v1.11; header; §B2 frontend files and tests; §B5.15 page pointer;
  §B7.2 Cash Flows bullet; §B7.4 Event costs note; §B7.6 `CASHFLOW_HINTS`; new §B7.7; §B9 on-screen
  words; §B12 Cash Flows page moved to built.
- **Differences noted** (code described):
  - The exported file's "Month total" columns follow the `rates` filter (backend totals are of
    the returned lines, §B5.15), so with hidden rates they are smaller than the screen's totals,
    which always cover every rate.
  - The marker legend and the `source` hover say "invoice checked in Invoice Controlling", but
    Invoice Controlling is not built; today a figure is Approved when its Invoice_Lines row has
    Approved = yes (or it comes from MR_Ledger).
  - The Lines table has a "Period" column (`period_no`), but `GET /finance/cashflows/asset` lines
    carry no `period_no` (`LINE_KEYS`, §B5.15), so it always shows "—".
  - `CASHFLOW_HINTS.gap` is defined but not shown anywhere.
  - The `gap_unknown` badge hover says "No TSN/CSN reading to compute the gap." ("compute" is
    close to the banned on-screen word "computed", §B9).
  - Plan wording "Performed | Projection | Combined" and markers "Invoiced / Estimate" were built
    as Actual / Actual & projected / Projected and Approved / Estimate · not checked yet /
    Projected (§B12).

### 2026-12-17 — v1.10 (cash flow by asset: backend)
- **Cash flow by asset, backend** (§B5.15, §B6.2). Why: the user approved the Cash Flows rebuild
  per asset (plan `docs/finance/CASHFLOW_INVOICE_PLAN.md`, spec
  `docs/finance/specs/cashflow_by_asset.md` with the §13a decision); this commit builds its backend.
  Backend e82fdb1:
  - `src/fleet_erp/financial/cashflow_asset.py` (new): `cashflow_by_asset` (modes performed /
    projection / combined, EVENT_COST lines, visits with cost / claim / own share, totals per month
    and currency, missing_status / skipped, opening flags, approved rent invoices), `list_assets`,
    `export_xlsx` (sheets "Cash flow" and "Lines"), `export_csv`; `MODES`, `KINDS`, `LINE_KEYS`.
  - `api/main.py`: `GET /finance/cashflows/assets`, `GET /finance/cashflows/asset`,
    `GET /finance/cashflows/asset/export?format=xlsx|csv`; the three mode runs cached on the
    session's finance result. `/finance/cashflows` keeps its shape.
  - `src/fleet_erp/financial/engine.py` (every run, also the classic `/finance/cashflows`, §B5.1,
    §B5.4, §B5.5, §B5.14): one shop visit = the events of one unit with the same date
    (`_Ctx.visits()`, projection and Event_History); Event_History visits up to the end of the
    As_Of month and claimed in the month of Event_Date + the longest TAT (`event_tat`, LLP parts
    via `LLP_Link_To_Event`), back after redelivery → redelivery month (`_reserve_visits` replaces
    `_pool_visits`, `history_visits`, `history_cost`, `llp_replacements`); visit cost (Event_History
    → lease `event_cost` → Event_Costs) and LLP part prices taken at the visit start, not the claim
    month (`_ec_lookup`, `_lease_event_cost`); a claim is computed in its return month even
    without utilisation; every MR_Opening_Balances row resets the running balance at the close of
    its date, also after As_Of_Date (flag `balance_entered`, note "entered X on D; computed Y;
    difference Z"; mid-month: full accrual cash, only the share after the date builds the
    balance); MR_Ledger replaces only its own month and reserve, in any month (no "ledger gap"
    warning; ledger accruals keep our quantity / rate and `estimate_amount`); a ledger claim for a
    visit wins over the computed one; flags `claimed_at_redelivery`, `cap_binding`,
    `above_cap_forfeited`, `cost_currency_differs`; `flag_difference` (0.5 % / 1.00 threshold);
    `run_full(..., opts)` with `strict_history` (`no_utilisation`), `gap` (`_gap_info`, GAP line),
    `projected_visits`, `require_status`, `invoices` (`_approved_invoice_ledger`), `detail`
    (`DETAIL_COLUMNS`); Historic_Utilization TSN / CSN read for the Gap; new type order GAP 1.5,
    EVENT_COST 2.5; `LINE_TYPE` GAP → MR, EVENT_COST → "Event cost"; the result carries `.ctx`.
  - `src/fleet_erp/consistency.py`: `event_history()` rows carry `currency`.
  - `docs/finance/specs/cashflow_by_asset_IMPLEMENTED.md` (new): what was built, before / now table.
  - Tests: `tests/finance/test_cashflow_by_asset.py` (new, 19 tests), `tests/finance/test_event_costs.py`
    (E1, E2, claim priced in the visit year), `tests/finance/test_platform_engine.py` (opening
    balance examples 1 and 3 now assert the new entered-balance rules),
    `tests/store/test_db_routes.py::test_cashflow_by_asset_in_database_mode`. 56 tests of the three
    finance files pass.
- **Not built** (§B12, in progress): the frontend Cash Flows page rebuild and Invoice Controlling.
  The frontend is unchanged (0faff31).
- **This document:** version v1.10; §B2 tests; §B3.4 MR_Opening_Balances / MR_Ledger meaning;
  §B3.5 Invoice_Lines `Approved`; §B4.9 finance effects; §B5.1 line columns, order, `run_full`
  options; §B5.4 shop visits, claim timing, visit cost, ledger and entered balances rewritten
  (the old "only the latest balance ≤ As_Of", "after As_Of ignored", "ledger replaces history",
  "Event_History keeps its own date" rules removed); §B5.5 LLP replacement cost; §B5.10
  difference flag; §B5.14 cost year and spec differences; new §B5.15; §B6.2 routes; §B7.2, §B7.4,
  §B7.5 notes; §B12 now lists only the frontend rebuild and Invoice Controlling as in progress.
- **Differences noted** (code described): the Reserve balance panel (frontend) still says the
  reserve "builds up from the latest one" and labels older entries "history", while the engine
  now uses every entry from its date (§B7.5); the My Database note "Used in Cash Flows" is true for
  the backend route, not yet for the page (§B7.4); kept as the code had it against the spec:
  blank Event_Costs Currency / Active_From_Year and a cost in another currency still used for a
  lesser-of claim (§B5.14, §B12).

### 2026-12-17 — v1.9 (Event_Costs, Events sub-tabs, Cash Flows / Invoice Controlling plan)
- **New sheet Event_Costs** (§B3.2, §B5.14). Why: the user approved a price list of shop visits
  (plan §1) so that claims and, later, the Cash Flows page know what a visit costs when there is
  no actual cost and no lease cost. Backend d33fa97:
  - `src/fleet_erp/store/schema.py`: SheetSpec Event_Costs, key (Unit_Kind, Unit_Type, Event_ID,
    Active_From_Year), group status, table `wb_event_costs`; columns Unit_Kind, Unit_Type,
    Event_ID, Cost, Currency, Cost_Year, Escalation_Pct, Active_From_Year, Notes; new
    `NUMERIC_COLUMNS` / `numeric_columns()`; `enums(sheet, lists_frame, events_frame)` gives
    Event_Costs.Event_ID from the tenant's Events; `LATER_TABLES["Event_Costs"]`.
  - `src/fleet_erp/store/base.py`: `table_get` passes the Events rows for the pick-list and
    returns `numeric`; `_build_row` stores text typed in numeric columns as numbers.
  - `supabase/migrations/20261217000100_event_costs.sql` (+ README row): `wb_event_costs` with
    RLS and `erase_tenant()` covering it. **Not run on the live database yet — awaiting the
    user's approval.** Until then the table reads as empty and saving names the file.
  - `src/fleet_erp/financial/event_costs.py` (new): `rows`, `lookup`, `event_cost` — the row with
    the largest Active_From_Year ≤ the visit year; `Cost × (1 + Esc%/100)^(Y − Cost_Year)` exact
    (Decimal), half-up to the cent; blank Unit_Type = every type of that kind, exact type wins;
    AIRCRAFT read as AIRFRAME.
  - `src/fleet_erp/financial/engine.py`: `_unit_kinds_types` (Components → projection events →
    Fleet Aircraft_Family / lease Asset_Type, with the event's own kind and AIRFRAME) and
    `_table_cost`; in `_mr_lines` the claim cost order is now Event_History → lease Params
    `event_cost` → Event_Costs → none, with a WARNING when the Event_Costs currency differs from
    the lease's (no conversion). (§B5.4)
  - `api/main.py`: `/data/sheets` keeps Event_Costs blanks blank and numbers at full precision.
  - `scripts/build_test_database.py` (fictional rows, Instructions text) and
    `scripts/build_release_files.py` (template tab text); the committed `.xlsx` files were not
    rebuilt.
  - Tests: `tests/finance/test_event_costs.py`, `tests/store/test_event_costs_store.py`.
- **My Database: Events tab with sub-tabs "Events" / "Event costs"** (§B7.4, §B7.6). Frontend
  0faff31: new `src/components/db/SheetParts.tsx` (`SheetParts`, `PART_NOTE`), used by the Fleet
  tab (replacing `FleetOverview`) and the Events tab (`EVENT_PARTS`); `src/lib/db.ts`
  `DB_SUB_SHEETS`, `fleetWideChips`, Event_Costs added to `FLEET_WIDE`, the Assets group and
  `SHEET_SPEC`; `src/lib/hints.ts` `COLUMN_HINTS.Event_Costs` (nine hover texts);
  `src/routes/_authenticated/database.tsx`; test `src/components/db/SheetParts.test.tsx`.
- **Planned, not built** (§B12): `docs/finance/CASHFLOW_INVOICE_PLAN.md` and
  `docs/finance/specs/cashflow_by_asset.md` (with §13a decisions) — Cash Flows page rebuilt per
  asset with Performed / Projection / Combined, event costs, gap, invoiced months; Invoice
  Controlling tab in Lease Manager.
- **This document:** Postgres table names in §B3 now written as the code builds them
  (`wb_lease_events`, not `wb_leaseevents`; §B3.1); the migrations table lists the provisions
  migration's `erase_tenant()` too (§B3.6); version v1.9.
- **Differences noted** (code described): the Event costs note says "Used in Cash Flows" while
  the cost is only used in MR claims today (§B7.4); the spec's Event_Costs details differ from the
  code (table name, blank Currency / Active_From_Year, currency mismatch, notes, cost year;
  §B5.14); the spec's acceptance-test names for Event_Costs differ from the tests written.

### 2026-12-17 — v1.8 (reserve balance: edit the entry shown, newer statement, entries with remove)
- **Update balance edits the latest entered balance** (§B7.5, §B5.4). Why: the user changed the
  date of the 12Y reserve balance in "Update balance", but the form always opened empty and a new
  date was added as another row, so the old 31 Dec 2025 entry stayed shown (and the panel kept
  saying "Latest entered … as of 31 Dec 2025"). Frontend e906052
  (`src/components/db/ReservesClaims.tsx` `BalanceForm`, `ReservesClaims.test.tsx`):
  - the form opens filled with the latest entry's date and amount;
  - all entries listed newest first, "used" / "history", each with a remove button
    (`dbDeleteRow` on MR_Opening_Balances, key Lease_ID / Event_ID / Unit_ID / As_Of_Date; toast
    "Balance entry removed — reserve recalculated");
  - "Save" ("Save balance" when none exists): same date → update the row; other date → delete
    the latest row and add the new one, so the date really changes;
  - "Add as a newer statement" (only when the date differs from the latest) adds a row and keeps
    the old one as history;
  - the help text now says the reserve builds up from the latest balance (the "Latest entered: …
    — a later date replaces it from then on." sentence is gone).
  - No backend change: the engine already uses the latest As_Of_Date (§B5.4 now states it). The
    v1.7 schema itself was committed with backend c925f24.

### 2026-12-17 — v1.7 (all-units rate on the installed engines / APU, Reserves own-rate units, serials on the all-units row)
- **All-units rate of an event not projected on the aircraft** (§B5.4). Why: such a rate (e.g. a
  PRSV all-engines rate with no projected engine visit) was charged against the airframe. Backend
  5376249 (`src/fleet_erp/financial/engine.py`): new `_event_kind(ctx, eid)` (Events.Unit_Kind by
  Event_ID, cached on ctx); `_units_for(lev, lease, proj, issues, ctx)` — when no projected unit on
  the tail carries the event it uses the installed units of the event's kind (ENGINE →
  `ctx.engines_on[tail]` from Fleet LHENG_ESN / RHENG_ESN; APU → Fleet APU_SN) with INFO "Lease
  <id> event <eid>: not projected on <tail> — charged on the installed <kind> unit(s) <list>.";
  only if still none, the airframe as before. Own-rate engines are still removed afterwards
  (`run_full` passes ctx). Test
  `test_all_engines_rate_without_projection_uses_installed_engines_minus_own_rate`
  (`tests/finance/test_engine.py`).
- **Reserves: own-rate units only on their own line** (§B6.3). Backend 5376249 (`api/db_routes.py`,
  `db_reserves`): the all-units item (blank Unit_ID) leaves out the units that have their own
  item for the same event.
- **All-units row names its serials** (§B7.5). Frontend 4f80973
  (`src/components/db/ReservesClaims.tsx`): the Event subtitle of the all-units row lists the
  units of its balances, without the lease's asset ("Unit V13100" / "Units …"); "each unit" only
  when none.
- **Test of the amended-rate escalation** (§B5.3, §B2). Backend 98e7bf0:
  `test_amended_rate_escalates_with_the_contract_from_its_date` (6,000 Feb 2027, 6,500 Mar 2027,
  6,727.50 Jul 2027, 6,962.96 Jul 2028). The v1.6 code note (no test) in §B5.3 is removed. The
  v1.6 schema itself was committed with backend 98e7bf0.

### 2026-12-17 — v1.6 (forecast rent from the Fleet record, rate changes follow a removed step, amended-rate escalation)
- **Forecast uses the Fleet record's rent when the lease has none** (§B3.2, §B3.4, §B5.8, §B9).
  Why: the screens showed the Fleet rent while the forecast produced no RENT lines. Backend
  0136536 (`src/fleet_erp/financial/loader.py`): a Leases row with a blank / non-numeric
  Monthly_Rent takes the rent of the Fleet row with `Tail` = Asset_ID (Monthly_Rent_USD, else
  Monthly_Rent_EUR); currency = the lease's, else that column's; INFO issue "Lease <id>: no
  Monthly_Rent — the Fleet record's <rent> <ccy> is used." Test
  `test_blank_lease_rent_uses_the_fleet_record` (`tests/finance/test_engine.py`). The v1.5 code
  note in §B5.8 (forecast read only the lease's rent) is removed.
- **Rate changes of a removed rent step move to the period it joins** (§B3.4, §B5.8.1, §B6.3).
  Why: Rate_History rows numbered with the removed period were left carrying the number of the
  following period. Backend 0136536 (`api/db_routes.py`, `_period_rates(removed=p)`): the lease's
  Rate_History rows with Period_No = p become p − 1 before later numbers move down. On a split
  Rate_History rows are still only renumbered (not copied). No test covers the Rate_History move.
- **Amend rate hint** (§B7.5). Frontend cb3861d (`src/components/db/RateTableWizard.tsx`): the
  Event hint reads "Current rate: <table ID or the single rate>, escalation <pct>% <frequency
  lower case> (kept)" (was "Current rate: table <ID or —>, <pct>% <Frequency>").
- Document: §B5.3 now describes how a dated (amended) rate escalates (`_rh_at`, `_rh_rate`,
  `interp.escalate`: base = the Rate_History rate at Effective_From, the Lease_Events row's %,
  frequency and anniversary dates, only dates after Effective_From count) with a worked example
  (6,500 from 1 Mar 2027 → 6,727.50 from 1 Jul 2027), computed with the engine since no test
  covers it. §B2 test list updated. The v1.5 schema itself was committed with backend 0136536.

### 2026-12-17 — v1.5 (rent from the Fleet record, period rates follow rent steps, Status from today, Lease Manager polish)
- **Rent when the lease has none** (§B3.2, §B3.4, §B5.8, §B5.8.1, §B6.3, §B7.5, §B9). Why: a
  lease with a blank Monthly_Rent showed $0 although the aircraft's Fleet record has the rent.
  - Backend 259bb3e (`api/db_routes.py`, `_lease_periods`): when the first rent step writes the
    implicit period out, a blank / non-numeric Leases Monthly_Rent becomes the Fleet row's
    (`Tail` = Asset_ID) `Monthly_Rent_USD`, else `Monthly_Rent_EUR`; Currency = the lease's, else
    that column's. Test `test_rent_step_keeps_the_fleet_rent_when_the_lease_has_none`
    (`tests/store/test_db_routes.py`).
  - Frontend 58952e1 (`src/components/db/LeaseDetails.tsx`, `src/routes/_authenticated/data-editor.tsx`,
    `LeaseDetails.test.tsx`): `useRentPeriods(lease, fleetRow)` and `RentSchedule({lease,
    fleetRow})` use the Fleet rent in the single header row, Reason "Fleet record"; the Overview
    header Monthly rent follows; blank rents are null (`amt`), shown "—", never $0. Test "uses the
    fleet record's rent when the lease has none".
  - Document: new code note in §B5.8 — the forecast's implicit period still reads only the
    lease's rent (blank = 0, no RENT lines) until a step writes Period 1.
- **Period-specific rates follow rent steps** (§B3.4, §B5.8.1, §B6.3). Why: a rate set for one
  period was lost on the new part of a split period and was left on the wrong period when a step
  was removed. Backend 259bb3e (`api/db_routes.py`, new `_pno`, `_period_rates`): a split
  period's Lease_Events rows are copied to the new part; a removed period's rows move to the
  period it joins unless that period has its own row for the event / unit. Test
  `test_period_rates_follow_rent_steps` ([2, 3] after the split, [2] after the removal). The two
  v1.4 code notes on this (split and removal) are removed; Rate_History rows are still only
  shifted, now described in the main text.
- **Edit details saves the Fleet rent as a number** (§B7.5). Frontend 58952e1 (`LeaseDetails.tsx`):
  the number pattern is `/(_Pct|_Rent|Monthly_Rent_(USD|EUR)|_Cap|^MSN)$/`. The v1.4 code note
  (saved as text) is removed.
- **Overview Status from today** (§B7.5). Why: the stored status did not say whether the asset is
  on lease today. Frontend dd62b7c (`data-editor.tsx`): Active when Delivery_Date ≤ today ≤
  redelivery (the later of Redelivery_Date and the last rent period's end), with a pulsing
  emerald dot (`animate-ping`); else Inactive (muted); hover texts "No delivery date" / "Not
  delivered yet (delivery …)" / "Redelivered on …" / "Between delivery … and redelivery …". The
  stored `Status` column is no longer listed in the Overview details.
- **Lease Manager visual polish** (§B7.5). Frontend 524012e (`data-editor.tsx`, `src/styles.css`):
  root class `lm`, filter bar `lm-bar`, maintenance chips `lm-chip`; scoped CSS appended to
  `src/styles.css` (gradient panels, lighter borders, row hover, tab list, focus rings, tabular
  numbers, pill chips). Same layout.
- Document: §B7.5 now also describes the Overview "Other details" grid; §B2 test list updated
  (59 route tests). The v1.4 schema itself was committed with backend 259bb3e.

### 2026-12-17 — v1.4 (rent schedule, rate years from their escalation date, Amend, claim currency)
- **Claim check fixes** (§B3.4, §B5.12, §B6.3, §B7.5). Why: the in-month balance and the
  currency check did not work from the form.
  - Backend bd38a52 (`api/db_routes.py`, `db_claim_check`): claims entered earlier in the claim
    month now lower "balance before" (Σ |Amount|, stored positive; each unreadable amount is
    skipped instead of dropping the term).
  - Frontend 1051b48 (`src/components/db/ReservesClaims.tsx`, `src/lib/api.ts`): Add a claim has a
    Currency field (filled from the invoice read, or typed), sent to the check (`currency`, so C7
    can block) and saved as `MR_Ledger.Currency`.
  - The two v1.3 code notes (positive claims raising the balance; no currency sent) are removed.
- **Rent schedule** (§B3.4, §B5.8, §B5.8.1, §B5.11, §B6.3, §B7.5). Why: rent changes
  (amendments, step-ups, reduced rent until a date) must keep the older rent.
  - Backend 6358bfd (`api/db_routes.py`): `RentStep` body; `POST /db/leases/{id}/rent-steps`
    (write the implicit period out from the Leases header, split at the date, same-first-day
    update, renumber and shift Period_No of Lease_Events / Rate_History) and `DELETE
    /db/leases/{id}/rent-steps/{period_no}` (join with the previous period); 400 / 404 messages.
    Tests `test_rent_steps_from_lease_periods` (`tests/finance/test_engine.py`: Lease_Periods
    drive RENT, 200,000 → 180,000 from June) and `test_rent_steps_keep_history_and_shift_periods`
    (`tests/store/test_db_routes.py`).
  - Frontend cb0d8f9: new `src/components/db/LeaseDetails.tsx` (`EditDetails`, `RentSchedule`,
    `useRentPeriods`, `rentOn`) and `LeaseDetails.test.tsx`; `api.rentStep` / `api.rentStepDelete`
    in `src/lib/api.ts`; Lease overview "Edit" button, Rent schedule, header Monthly rent = rent in
    force today (`src/routes/_authenticated/data-editor.tsx`).
- **Maintenance compensation chips** (§B7.5). Frontend cb0d8f9: chips list engine / APU serials
  (own rates + for an "all" row the units of the event's Unit_Kind without their own rate)
  instead of "all".
- **Amend action on rates** (§B7.5, §B7.6). Frontend cb0d8f9 (`RatesByAsset.tsx`,
  `RateTableWizard.tsx`): CalendarClock button opens the wizard with `amend = true` (mode
  "Rates change from a date", start cleared, title "Amend rate · X — …", toast "Amendment saved —
  older rate kept in history").
- **Rate-card years from their escalation date** (§B5.13, §B7.5). Backend 6358bfd
  (`src/fleet_erp/financial/rates_view.py`): `at_of(y)` reads each year's rate at that year's
  escalation anniversary (1 January when the year has no step); new `rate_from` per year. Test
  `test_rate_card_year_shows_the_rate_from_its_escalation_date` (6,000 → 6,210 → 6,427.35).
  Frontend cb0d8f9: Current = the last year whose `rate_from` ≤ today; "from 1 Jul" beside the
  year.
- **Conventions** (§B9): the user rule that the recorder runs after every change.
- Document: new code notes on rate rows with an explicit Period_No when a period is split or a
  step removed (§B5.8.1), and on Fleet rent columns saved as text by Edit details (§B7.5).

### 2026-12-17 — v1.3 (claim checks F10, combined-rate visits at redelivery, Provision hover)
- **Claim checks (F10)** (§B2, §B5.11, §B5.12, §B6.3, §B7.5, §B7.6, §B11). Why: product review
  F10, the claims desk needs the most that can be claimed and warnings before saving.
  - Backend a45e236: new `src/fleet_erp/financial/claim_check.py` (`check_claim`: Max claimable =
    min of the reserve at the claim date, the cap left for claims within ±180 days, the invoice
    less lessor contribution; warnings C1–C8, C7 currency blocks); route `GET /db/claims/check`
    in `api/db_routes.py` (balance at the claim date from the finance lines, visits from the
    projection + Event_History). Tests `tests/finance/test_claim_check.py` (review example:
    claim 3,100,000 → Max claimable 2,300,000, balance after 550,000 at 2,300,000) and
    `test_claim_check_route` in `tests/store/test_db_routes.py`.
  - Frontend 2d76e4d: Add a claim gets "Invoice total", the check box (Balance before / Claim /
    Balance after / Max claimable with the binding limit), "Use max", warnings, and "Save claim"
    disabled when blocking; `api.claimCheck` and type `ClaimCheck` in `src/lib/api.ts`; hover
    texts "Max claimable" and "Invoice total" in `src/lib/hints.ts`; test in
    `src/components/db/ReservesClaims.test.tsx`.
  - Not built: claim Status column, C9 (per-LLP S/N).
- **Combined rates, visit back after redelivery** (§B5.4). Backend 019d941
  (`src/fleet_erp/financial/engine.py`, `_pool_visits`): a covered visit that starts in the lease
  and returns after redelivery is claimed in the redelivery month. The v1.2 code note is removed.
- **Provision hover** (§B7.6). Frontend e43ae4c: the `PROVISION_HINTS` key "Type" became
  "Provision", so the provision type field now shows its text. The v1.2 code note is removed.
- Document: new code notes on the claim check (positive stored claims in the in-month balance;
  the form sends no currency / contribution; differences from the review spec). v1.4 resolved
  the in-month balance and the currency; the form still sends no contribution.

### 2026-12-17 — v1.2 (TAT round 2, hover help on uploads and provisions, open findings)
- **TAT round 2** (backend 07e7b1a) (§B4.9, §B5.4, §B5.11). Why: product review round 2
  (`docs/qa/PRODUCT_REVIEW_20261217_0119.md`) findings T1, T2, T3, T4, T6.
  - T1: a projected visit that starts inside the lease and returns after redelivery is claimed in
    the redelivery month (single events in `_mr_lines`; LLP replacements via
    `llp_replacements(..., rd)`), instead of the whole reserve showing as retained by the lessor.
  - T2: one downtime per visit = the longest TAT_Days among all events done in it (trigger,
    linked, LLPs).
  - T3: LLP events take the TAT of the unit type's `LLP_Link_To_Event` engine visit.
  - T4: calendar checks count from release (`slsv` reduced by TAT in months after the reset).
  - T6: overlapping downtimes counted once: `off_union` / `downtime_union` in
    `technical/engine.py`; finance `_Ctx.off_share` uses `off_union`.
  - Files: `src/fleet_erp/financial/engine.py`, `src/fleet_erp/technical/engine.py`,
    `tests/finance/test_engine.py`, `tests/technical/test_apu_hours.py` (4 new tests).
- **Hover help** (§B7.4, §B7.5, §B7.6). Frontend 9df1371: ⓘ on the My Database upload tabs
  (Utilisation, Derate, Engines location, LLP registry, LLP catalogue and its prorate switch,
  Thrust map), on Special provisions ("Starts", "Settled", "Replacement engine by lessor") and on
  Reserves & claims ("Balance as of"); new `PROVISION_HINTS`. Files: `src/components/db/
  EnginesLocation.tsx`, `LlpCatalog.tsx`, `LlpRegistry.tsx`, `ReservesClaims.tsx`,
  `SpecialProvisions.tsx`, `ThrustMap.tsx`, `UtilisationUpload.tsx`, `src/lib/hints.ts`.
  Frontend 7c31951: `rateHint` matches the exact label first, so the "Rate *" text now shows
  (key "Rate *" → "Rate"); the Driver text says `CALENDAR_MONTHS`; test in
  `src/components/db/LlpRegistry.test.ts`.
- Document: §B11 Open findings added (the review's still-open items); the v1.1 code notes on the
  "Rate *" hover and the "CALENDAR (months)" wording are resolved and removed; new code notes on
  the unused "Type" provision hint, combined-rate visits after redelivery and the visit-month
  difference (T7).

### 2026-12-17 — v1.1 (turnaround time, downtime, hover help)
- **Turnaround time (TAT)** (§B3.2, §B4.4, §B4.9, §B5.4, §B6, §B7.2). Why: a shop visit takes the
  unit out of service, so claims and flying should follow the return date.
  - Backend ea73f74: `Events.TAT_Days` (blank = none) in `store/schema.py`; `_tat`; projected
    events carry TAT_Days and Return_Date; `/forecast/events` returns `tatDays` / `returnDate`;
    MR claims fall in the month the unit is back (`_done` in `financial/engine.py`). Files:
    `api/main.py`, `src/fleet_erp/financial/engine.py`, `src/fleet_erp/store/schema.py`,
    `src/fleet_erp/technical/engine.py`, `tests/finance/test_engine.py`.
  - Backend fc04fc8: downtime. `downtime_fraction`; the unit flies no FH / FC during its TAT, so its
    next visit moves later; an AIRFRAME event grounds the units on that tail; finance utilisation
    is reduced by the share of the month in the shop (`_Ctx.off_share`), so flight-based MR stops.
    Files: `financial/engine.py`, `technical/engine.py`, `tests/finance/test_engine.py`,
    `tests/technical/test_apu_hours.py`.
  - Frontend e7a4faf: "Back in service" column in `EventTable` (SV Dashboard, Event Log) and
    "Back in service" / "TAT days" in the Event Log export. Files:
    `src/components/ff/EventTable.tsx`, `src/routes/_authenticated/events.tsx`, `src/types.ts`.
- **LLP catalogue escalation once a year on 1 January** whatever the frequency (backend 032e516,
  `financial/engine.py`, test parametrised over 4 frequencies) (§B5.5). Why: catalogue prices are
  calendar-year lists.
- **CORS:** `http://127.0.0.1:8080` added to the default `ALLOWED_ORIGINS` (032e516,
  `api/main.py`) (§B1).
- **ⓘ hover help** (§B7.6, §B9). Frontend e7a4faf: `InfoTip.tsx`, `hints.ts` `COLUMN_HINTS`,
  SheetEditor headers. Frontend 8ed2787: `RATE_HINTS` on every Add a rate field
  (`RateTableWizard.tsx`); InfoTip became a focusable span that swallows clicks.
- **Lease Manager** shows "Cannot reach the server — check your connection and reload. Your
  database is not affected." when the server cannot be reached (8ed2787, `data-editor.tsx`)
  (§B7.5).
- Document: TAT placeholder replaced by the full rules; sample-file descriptions now describe the
  files the code writes (utilisation / derate); code notes added for the "Rate *" hover lookup,
  the "CALENDAR (months)" hover wording and the airframe grounding scope.

### 2026-12-17 — this document v1.0
- First full write of the master schema (Part B added; Part A kept verbatim).
- **Turnaround time (TAT), placeholder only (§B4.9)** — completed in v1.1 above.
  - Backend ea73f74: Events.TAT_Days, Return_Date, claims when the unit is back. At the time of
    writing, further TAT edits were uncommitted (since committed as 032e516 and fc04fc8).
  - Frontend e7a4faf: "Back in service" column; info icons with hover help on My Database columns.
- Sample files with 2–3 example rows for every upload tab (backend 4547f61; frontend ab5e906 adds
  the buttons on Engines location and Thrust map).
- LLP catalogue Price_History (price years per part). The LLP rate uses the start year's prices and
  escalates with the catalogue or by % (467d753 / 9af306a).
- LLP registry upload: any layout, preview, save. A new list removes parts no longer installed
  (1d8182d / 32240f1).
- LLP rate from the catalogue: stub life %, per-LLP or pooled reserve, preview endpoint
  `/llp-rate` (e8abd00 / a941766).
- Engines are always listed under Applies to, greyed when no LLPs are registered (4eea458).
- Edit / copy / delete icons beside the event (dc08de6).

### 2026-12-16
- Delete one rate, with all its periods and applied rates (6cdc820 / 765888c).
- A rate for one engine replaces the all-engines rate for that engine (91218fa); Copy a rate
  (664d3e4).
- A rate in its own currency, USD / EUR per rate (840ac58 / 76ae912). The first escalation follows
  the frequency.
- Combined rate with Params covers (e12428b / ed08dc5).
- Rates applied per year, and a range explained (352066e). Edit inside the expanded panel
  (aaf30d6). Engine(s) shown per rate (3ba8754). A single rate shows the current and next year
  (ff6866c).

### 2026-12-15
- LLP catalogue: a single limit (the lowest) when there is no thrust map (076a47d).
- Thrust map upload (d71c4ea / ca2386f). The catalogue is keyed by thrust, and Thrust_Map picks the
  limit (de0e89b / 021089b).
- Proration across aircraft types (03082ed / 14da1dd). Application in the key, Module removed
  (ce71829 / 5657458). LLP catalogue table (01c6c94 / b0d9f98).
- Engines location: log → on-wing periods. A rent reduction counts any known engine that is not the
  aircraft's own (28b1eca / 30fd184 / c7f1cd0). Erase this tab.
- Rent reduction periods (amendments) (59d8f61 / 7e3836a).
- My Database Fleet tab: Aircraft | Engines & APUs (09e5985 / a2c1454). Engine types offered from
  Unit Types (671efc9).

### 2026-12-13
- Derate and utilisation uploads into the database (f555a37, e8b45d2, f1ed951 / c233848, f55efbd,
  d6a2274).
- Manufacture_Date (0035278 / d67e89e, 3dee479).
- Driver / LLP Driver pick-lists (0d50be2 / 9dc6d16). APU hours driver (3b68c51).
- Assistant on every page with lease-finance tools (66c5661 / f83c171).
- Special provisions:
  - rent reduction, prorated, days-after option (f8cc1e6 / 4360fd1);
  - settled monthly or at end of lease (6316a19 / 52dff59);
  - replacement engine (e510e0c / 0b2ab5a);
  - excerpts and notes (6b68179).
- Lease ID = tail code, and rename everywhere (8c9e63b / 40b770c).
- Reserves & claims (de5c52e, a498728 / c235ffe, b2dd395). MR accrues only from the rate start and
  in months with utilisation (525a25d).
- Rates:
  - years to the lease end (6e97efa);
  - applied rate on the same date as a new matrix (5d8317d);
  - running rate (8cb921c / f4c8876);
  - simple table and Source column (268da1f, 6d5a0ac);
  - rates applied by year (664b101).
- Excel Database → save chosen sheets (e9bc638 / 980d78f).
- Lease Manager rebuilt per asset, with Overview, TSN/CSN as-of (a81afb6, fc27d7a, fb14d56).

### 2026-12-09
- Rates edited in place. Reimbursement basis full / lesser of cost; estimated event cost; lessor
  contribution (35d9064, a54c975).

### 2026-12-08
- Lease finance, the per-user database, and Guide & Templates downloads (79b77bb). Moved to the
  app's own Supabase project (4d34c45).
- Start my database (16cb4ab). Erase needs the login password (abe594c).
- Two data sources per session (d30bed9). Reopen after a restart (4c897c9, 13a2fe2).
- Contracts read by Claude (c56d8f2). The Excel Database edits only the session Excel (bbd7e72).
- Rate tables:
  - bands, per-year escalation schedule, `/db/rate-table` (690a9b9, 7b7cb6e);
  - rates by asset (40457af);
  - escalation per year or onward (b4c5d9f).
- Fleet:
  - rent types (d13db38);
  - Asset_Kind spellings and dropdowns (a65ba8a);
  - the TEST database cleaned (9974443);
  - As_Of_Date defaults to today (b38cc9a).

### November 2026
- **11-27, 11-26:** Market Intelligence (9aae170, debb142).
- **11-14:** generic historic utilisation by unit kind (8f907ec).
- **11-12, 11-11, safety:**
  - persistence removed, `/data/clear` (a07d88a);
  - the app starts empty (0e73ccd);
  - `/utilisation/historic` (4552365);
  - per-unit Driver authoritative, tolerant SLSV (28d08c9);
  - redelivery condition in the driver unit (b90e80e, bd9e92f).
- **11-05:** per-user isolation, token auth, CORS lock (b10123d); redelivery horizon and category
  (06abfed).
- **11-03:** deploy config (f5d4aad); rents and Leases (b8b5129, 258102b).
- **11-02:** LLP next shop visit from the soonest projected replacement (27d6e70, 20631a5);
  powerplant next event (b91f5a4).
- **11-01:** FastAPI backend wrapping the projection engine (0f92bf7). Claude analyst `/ai/ask`
  (3dea681, 630f1c2). As-of concepts (a0ba5c4). Landing gear unit kind (a778397).

### October 2026
- **10-20 → 10-29:** first version as a Streamlit app (c2bd54b … c6b42ea): SV Dashboard,
  utilisation and stats, login, Fleet Status TSN/CSN monitor, Guide & Templates.

### Earlier spec decisions
- See Part A §0, §0.1, §2.1, §7.1, §7.2 (2026-12-07).

## B11. Open findings (product review round 2, 2026-12-17 01:19)

Source: `docs/qa/PRODUCT_REVIEW_20261217_0119.md`. T1, T2, T3, T4 and T6 are done (07e7b1a,
§B4.9, §B5.4); F10 is done apart from the items listed below (a45e236, §B5.12). Still open, not
built:

| id | Open item |
|---|---|
| T5 | A visit is dated at month end and the in-month overflow is carried as flown after it; with TAT the downtime should start on the removal day inside the month and the post-visit SLSV should be 0. |
| T7 | The projection leaves the visit month at full flying, while finance takes the shop days of that month off, so dashboard FH and MR differ slightly. |
| T8 | The claim in the return month includes MR accrued after the return; proposed option "claim from balance at: removal / return". |
| T9 | The replacement-engine window (`is_replaced`) is tested on the claim (return) month, not the removal month. |
| F9 | Replacement engine by lessor: the physical swap (replacement ESN, its condition and MR, reserve at swap) is not modelled. |
| S1 | Spare engine cover is not modelled (spare assumed); proposed Config `Engine_Removal_Cover` with spare pool or aircraft grounded and AOG days. |
| F5 | Per-LLP sub-ledger (each part's own accrual at its own price, balance and claims) not built. |
| F7 | LLP reimbursement prorated by life used during the lease (`llp_reimb`, cycles at delivery) not built. |
| F10 | Done (a45e236 / 2d76e4d, §B5.12, §B7.5) except: the claim Status column (Draft / Submitted / Approved / Paid / Rejected, Not reimbursed = invoice − approved) and C9 (choose the LLP S/N for a per-LLP reserve). |

## B12. Planned / in progress

Approved plan `docs/finance/CASHFLOW_INVOICE_PLAN.md` (user, 2026-12-17) and implementation spec
`docs/finance/specs/cashflow_by_asset.md` (committed with backend d33fa97). **Built:** plan §1
Event_Costs (backend d33fa97, frontend 0faff31; §B5.14, §B7.4); the **backend** of the cash
flow by asset (backend e82fdb1): modes, visits, EVENT_COST / GAP lines, sources, flags, entered
balances from their date, ledger per month, claim timing with TAT for projected and recorded
visits, approved invoice amounts replacing the estimate, asset picker, xlsx / csv export and the
§10 consistency test — described in §B5.1, §B5.4, §B5.15 and §B6.2; the **frontend Cash
Flows page** (frontend 964445f, §B7.7); the cash-flow product-review fixes (backend 8480c71,
§B5.15); and the **backend of Invoice Controlling** (backend 8480c71: items 2–6 below — grid,
matching, upload anywhere, review, decisions, credit / debit notes, duplicates, replacements, Find
invoices + search parse, accounting close, reminders, Estimates for close, `/documents` filters;
§B5.16, §B5.17, §B6.3); and, since frontend 30c95bc (v1.14), the **frontend of Invoice
Controlling** — Lease Manager tab "Invoice Controlling" with Monthly board, review drawer with the
PDF, assign / decide, lease picker, Find invoices with "All assets" and describe-to-Claude chips,
Estimates for close with export, header "Upload invoice", Documents → Contracts | Invoices, the
notification texts and links, My Database → Config → Accounting calendar (§B7.2, §B7.4, §B7.5,
§B7.8). **Invoice Controlling is built.** Since backend fd2fa77 the review fixes are built in
the backend (§B5.16 "Review fixes"); their screens (checks, approve over limit, confirm, reopen,
split, manual entry, inbox, To pay / To receive) are built since frontend 44d3b98 (§B7.8). What
remains:
- the forwarding e-mail address that drops invoices into the review list (plan §5, "later");
- the FIX_QUEUE `status=awaiting_invoice` item is done in backend fd2fa77 (400 with a hint), though
  the file still lists it;
- ~~migrations `20261217000100_event_costs.sql` and `20261217000200_accounting_calendar.sql` not
  yet run on the live database~~ — both run on 2026-12-18 (§B3.6);
- the reserve-balance panel text and the old `src/lib/db.ts` helpers (item 7 below).

**1. Cash Flows page rebuilt in place** (`/cashflows`, not in Lease Manager) — **built** (frontend
964445f); the specification is §B7.7. Built as planned (asset kind → asset; From / To with the four
quick picks; three modes; show / hide each rate; three charts with hover and click-to-scroll;
monthly table per rate with source markers, rent, event costs, claims, own share and totals;
Excel / CSV export; missing-status and skipped units), with these differences from the plan text:
the mode words on screen are Actual / Actual & projected / Projected (API values performed /
combined / projection); the source markers are Approved / Estimate · not checked yet / Projected
(not "Invoiced / Estimate"); the page adds a KPI strip ("Checked: X of Y months"), Event and
Asset / serial filters for the rate chips, a Shop visits table, Notes and a filtered Lines table;
`rates` is sent only on export, never on the screen request (screen totals always cover every
rate).

**2. Invoice Controlling** (new Lease Manager tab after "Reserves & claims"; sub-tabs **Rent** and
**Maintenance**) — **built**: backend 8480c71 (§B5.16; it adds a third category **claims**),
frontend 30c95bc (§B7.8: the categories are a switch Rent | Maintenance reserves | Maintenance
claims inside the "Monthly board" view, not sub-tabs; one grid per category with a column per rate,
newest month first).
- Rent grid: one row per month — Estimate, Invoiced, Difference, Status. Maintenance grid: one
  row per month, one column group per component + rate (e.g. PRSV ESN 123, LLP ESN 123, 6Y, APU) —
  Estimate, Invoiced, Difference, Status; totals.
- Flow: upload the invoice in the sub-tab + month → Claude reads it (existing extraction) and
  fills Invoiced per recognised line, matching differing names to the lease's rates (e.g. "Eng #2
  Perf. Restoration" → PRSV of the RH engine's serial); unmatched lines left for the user →
  each difference flagged when `|Invoiced − Estimate| > max(0.5 % × |Estimate|, 1.00)` (the
  helper `engine.flag_difference` exists, §B5.10) with a short likely cause (Utilisation differs
  / Escalation not applied / Wrong rate / Unknown) → Approve or Reject per line or per invoice →
  approved amounts saved (Invoice_Lines Approved; MR posted to MR_Ledger as now) and used as Cash
  Flows history (the per-asset cash flow already reads approved Invoice_Lines, §B5.15); rejected
  / pending keep the estimate.
- Planned route `GET /invoice-control/{lease_id}?tab=rent|maintenance&from&to`; built as `GET
  /db/invoice-control/{lease_id}?category=rent|maintenance|claims&from&to` with tests
  `tests/finance/test_invoice_control.py` (I1) (§B6.3).

**3. Invoice Controlling — user decisions** (plan §5, 2026-12-17, approved "yes to all"; backend
built in 8480c71 — upload anywhere with lease detection and candidate list, review route with the
file, board statuses, the two reminders, invoice list and search parse; the "Invoice to review"
reminder is the existing `invoice_pending_approval` notice; screens built in frontend 30c95bc,
§B7.8 — the kind word stays "Invoice to approve" and its "Open" goes to the review):
- **Upload anywhere:** a global "Upload invoice" button in the app header and one in the Invoice
  Controlling tab. The user does not pick the aircraft: Claude reads the PDF and detects lessor,
  asset (tail / ESN / APU SN), lease, month(s) and category; if unsure, the user picks from a
  short candidate list.
- **Review screen** opens at once: PDF on the side; table: invoice line as written → matched
  rate, Estimate, Invoiced, Difference (flag), Why (explanation). Approve / Reject per line or
  whole invoice; unmatched lines assigned with one click.
- **Monthly board** (Lease Manager → Invoice Controlling): the estimate shows before any invoice
  arrives; status per month + line: Awaiting invoice / To review / Approved / Approved with
  difference / Rejected; click a month to open its review; upload there with lease + month
  prefilled.
- **Bell reminders:** "Invoice not received" (month closed, estimate exists, no invoice) and
  "Invoice to review" (pending decision).
- **Find invoices:** a searchable list of all invoices with filters (category, lease / asset,
  lessor, month range, status, amount, invoice no.) and the categories **Rent**, **Maintenance
  reserves**, **Maintenance claims** (claims = reimbursements requested from the lessor after a
  shop visit). A free-text box: the user describes what they want (e.g. "PRSV claims for <tail>
  in the first half of 2026") and Claude turns it into filters shown as editable chips — never a
  free-form database query.
- Later (not now): a forwarding e-mail address that drops invoices into the review list.

**4. Accounting close** (plan §6, user 2026-12-17; backend built in 8480c71, §B5.17 — Config
keys, Accounting_Calendar with migration 20261217000200 (run on the live database 2026-12-18),
reminders, Estimates for close + export; screens built in frontend 30c95bc: Config → Settings
tips and the Accounting calendar sub-tab, Estimates for close, the bell links, §B7.4, §B7.8):
- Settings (Config): `Close_Working_Day` (close of month M = working day N of month M+1, default
  5), `Close_Reminder_Working_Days` (default 3), weekends Saturday / Sunday; optional per-month
  override table `Accounting_Calendar` (Month `YYYY-MM`, Close_Date, Notes) — an override wins for
  that month. (Built in 8480c71: sheet and migration `20261217000200_accounting_calendar.sql`.)
- Bell: from N working days before the close date: "Month close <Mon YYYY> on <date>: X invoices
  not received" (and "Y invoices to review"), linking to Invoice Controlling filtered to that
  month.
- **"Estimates for close"** (Invoice Controlling; month picker, default the month closing next):
  every rent / maintenance reserve / claim line of that month without an approved invoice —
  lease, asset, serial, category, line (rate label), quantity + unit, rate, estimate amount,
  currency, status (Not received / To review / Approved with difference → difference), basis
  note. Export to Excel / CSV.
- On-screen words: "Estimate", "Not received", "To review" — never "accrual" (§B9).

**5. Placement** (plan §7, user 2026-12-17; built in frontend 30c95bc, §B7.8): "Find invoices" lives inside Lease
Manager → Invoice Controlling (a sub-view next to the monthly board and "Estimates for close"),
not on a separate page. It opens filtered to the asset chosen in Lease Manager, with a one-click
"All assets" switch. The global "Upload invoice" button stays in the header; after reading, it
opens the review inside Lease Manager → Invoice Controlling of the detected asset.

**6. Several invoices for the same item and period; Documents tabs** (plan §8, user 2026-12-17;
backend built in 8480c71 — document type and refers-to read, netting, possible duplicates with
approve as additional / reject as duplicate, replacements with ledger take-back, `GET /documents`
filters; the Documents tabs are built in frontend 30c95bc, §B7.5, §B7.8):
- Claude also reads the document type: invoice | credit_note | debit_note (and the invoice number
  it refers to, if printed). Credit notes carry negative amounts.
- Same lease + line (rate / rent / claim) + period covered by more than one document:
  - credit / debit note → nets against the original: Invoiced = invoice + notes; the cell shows
    the parts.
  - another invoice with the same sign → flagged "Possible duplicate" (same invoice number, or
    same amount, or same period and lessor); never added twice until the user decides ("Approve
    as additional" / "Reject as duplicate").
  - an invoice that replaces an earlier one (it says so, or the earlier one was rejected) → the
    later one counts.
- Approved invoices (and credit notes) are stored in Lease Manager → Documents, which gets two
  tabs: **Contracts** and **Invoices**. Invoices tab: search by invoice number, plus filters type
  (invoice / credit note / debit note), category, month range, status; open the PDF. (Built:
  Contracts = Files without invoices; Invoices = the filtered invoice list with "Review", then
  Invoice reconciliation, §B7.5.)
- Plan §6–§8 are committed with backend 8480c71.

**Decisions** (plan §4 and spec §13a, 2026-12-17): negative gap flagged only; positive gap one
line in the status month; claim in the return month; difference flag > max(0.5 %, 1 currency
unit); old Cash Flows page rebuilt in place; all spec §13 defaults accepted (visit year before
Cost_Year discounts; the lease `event_cost` also drives the EVENT_COST line; claim includes the
return month's accrual; status month from Config As_Of_Date; gaps under 1.0 ignored; Projection
without an entered balance starts from the Performed balance at end of S; mid-month entered
balance = full cash, partial balance; rent invoices compared net of rent reductions; event costs
on a leased asset only inside the lease; Gap included in the status-month estimate; cost in
another currency → full balance claimed, flag) **except #3**: an Event_History visit is claimed
in its return month (Event_Date + the visit's longest TAT), the same as a projected visit; claims
already in MR_Ledger for that visit win (no double claim). All of these are built in the backend
(e82fdb1) except one kept as the code had it: a cost in another currency is still used for the
lesser-of claim with a WARNING and flag `cost_currency_differs` (no full-balance switch; also
blank Event_Costs Currency = the reserve's, blank Active_From_Year = from the start) [code ≠ doc,
§B5.14].

**7. Fix queue** (`docs/finance/specs/FIX_QUEUE.md`). Since backend 7f1f4e0 the file holds one
item only: "[backend] invoice list / documents `status=awaiting_invoice` filter never matches
(board-only status) — drop it from the accepted values or map it." (open). The seven earlier items
were removed from the file in the same commit. Their state in the code at backend 7f1f4e0 /
frontend 30c95bc:
- done: the four backend items (combined-rate EVENT_COST = the claim's cost, LLP part escalated
  like the claim, totals before the rate filter, `period_no` on per-asset lines; backend 8480c71,
  §B5.15); `CASHFLOW_HINTS.gap` on the Gap chip and the `gap_unknown` hover without "compute"
  (frontend 30c95bc, §B7.7);
- **not done, though removed from the file:** the Reserves & claims reserve-balance panel text
  still reads "The balance the reserve held on a date (e.g. from the lessor's statement). The
  reserve builds up from the latest one; claims and accruals up to that date are already in it."
  (`ReservesClaims.tsx`; "builds up from the latest one" is no longer true and "accruals" breaks
  the word rule, §B9; since frontend 5c40a3b "accruals" reads "MR", "builds up from the latest
  one" remains); the old page helpers `filterLines`, `monthlyTagged`, `tagOf` … are still in
  `src/lib/db.ts` with their tests.

**8. Alignment round 18 Dec 2026 — backend built (e87ecfa, 16f440f); frontend partly** (`docs/finance/ALIGNMENT_ROUND_20261218.md`,
committed with backend fd2fa77; user requests structured by the main session). Live facts recorded
there (read-only, lease 3714 / SX-DVS): PRSV V13103 / V13105 RATIO_CURVE FH tables
3714-PRSV-V13103-2026 / -V13105-2026 (10 rows, 189.21–409.72), escalation 3.5 %, Rate_History "251
from 2026-01-01, Contract" for both, while the Rates tab shows "Rate charged now $251", the list
$246.44 and Cash Flows the monthly interpolated table rate (409.72, 245.77, 233.04 …); orphan
MR_Opening_Balances (PRSV unit blank 2,220,131.82; PRSV V13090 2,180,057.35) and unused tables
3714-PRSV-2025 / -2026 / -V13090-2025 / -2026; LLP all-units row labelled "LLP RH V13105" on Rates
and "LLP each unit — None (starts at 0) — $538,439" on Reserves; engines V13103 / V13105 without
Unit_Type (aircraft A320ceo → V2500). Requests and state:

| # | Area | Request (short) | Owner | State (backend 16f440f / frontend b9afc5f) |
|---|---|---|---|---|
| 1 | Invoices | Upload failed: API 400 "too many union-type parameters" | backend | done (092c3ba, §B5.16) |
| 2 | Event Log | An event with no status (no Unit_Status, Event_History or last-SV date) is never projected (Event Log, dashboard, cash flows); listed as missing status | backend | done (e87ecfa: §B4.3, `GET /forecast/missing-status`, Config Project_Without_Status) |
| 3 | Engines & APU | "Installed" = the date, "Removed" → "Status" ("Removed <date>" / "On wing"), TSN / CSN at installation (asked as new columns TSN_At_Install / CSN_At_Install, editable, in the upload + sample), three on-wing cards; fleet-wide upload stays | backend + frontend | frontend done in 1077b95 with the existing columns Installed_TSN / Installed_CSN (§B7.5); upload reads TSN / CSN and `GET /db/movements/template` done in backend e87ecfa (§B8); Components follow the installations since 16f440f |
| 4 | Rent | Rent from a "Rent charged from" date, nothing before it; same for each rate from its Rate_Start_Date | backend + frontend | frontend "Rent charged from" done in 1077b95 (writes Period 1 Period_Start); backend done in e87ecfa (MR from Rate_Start_Date / first Rate_History date with day share; rates not tied to the rent start; §B5.4, §B5.8) |
| 5 | LLP registry | Sample file gets Unit_Kind and every column the table shows; check all sample files against their tables | backend | done (e87ecfa, §B8; the `assets/` workbooks not rebuilt) |
| 6 | Reserves vs Rates | One label rule for every rate everywhere (event + position + serial; an all-units row names the units it covers now); orphan balances in a "Balances without a rate" block with Move to rate / Remove | backend + frontend | backend done (e87ecfa: `labels.py` §B5.18, Reserves `label` / `orphans`, `POST …/orphans/move`); frontend pending |
| 7 | Rates | Delete a rate works; it also removes its Rate_History and unused rate table, confirm lists what goes | backend + frontend | frontend done in 1077b95 (§B7.5); backend done in e87ecfa (one write, `drop_tables`, `dry_run`, `removed`; §B6.3) |
| 8 | Cash flows / PRSV | Annual adjustment: monthly the rate charged (Rate_History) × FH; at each adjustment date ratio = ΣFH ÷ ΣFC of the year → matrix (escalated) → adjusted rate; true-up line "Annual adjustment" = (adjusted − charged) × ΣFH; next year's charged = adjusted × contract %; monthly adjustment as today; Rates, list, Cash Flows, Reserves show the same rate charged | backend + frontend | backend done (e87ecfa: ANNUAL_ADJUSTMENT §B5.6, rates_view keys §B5.13); frontend pending |
| 9 | Cash flows | Classic lessor layout (per rate Qty / Rate charged / MR paid / Adjustment / Claim / Balance; months as columns or rows; adjustment rows highlighted; year subtotals; sections Rent · Reserves · Adjustments · Claims · Event costs · Net) | frontend | pending |
| 10 | Cash flows | Understandable missing-status texts; unit type inferred from Thrust_Map / aircraft family | backend + frontend | backend done (e87ecfa: `infer_unit_types` §B4.10, `no_unit_type` text §B5.15; Components filled by `sync_components` 16f440f) |
| 11 | Cash flows | Edit rate / Rate charged / Balance actions on each rate header (same dialogs as Lease Manager) | frontend | pending |
| — | Invoices | Lines worded differently ("Engine Refurbishment") matched to the lease's rates; names taught by assigning a line; two same-wording engine lines split by line order; rate in force shown next to a rate difference | backend + frontend | done (backend 16f440f, §B5.16; frontend cd88304: "rate in force" under the estimate, "Learned" toast, §B7.8) |
| — | Components | My Database → Components follows Fleet and the installations (engine / APU type from the thrust map) | backend + frontend | done (backend 16f440f `sync_components`, `POST /db/components/sync`; frontend b9afc5f, §B3.2, §B7.5) |
| 12 | Alignment | Every screen reads rate, label, balance and dates from one backend source; consistency test Rates "rate now" == Cash Flows rate charged == Reserves | backend | done (e87ecfa, test `test_consistency_rate_charged_and_label_everywhere`, §B5.13) |

**9. Fix queue after fd2fa77** (`docs/finance/specs/FIX_QUEUE.md`, eight items): "[backend] invoice
list / documents `status=awaiting_invoice` filter never matches — drop it or map it." (done in
fd2fa77, still listed); "[frontend] dayLabel "07 Dec 2026" → "7 Dec 2026" everywhere" (done in
1077b95, still listed); Notifications show the backend title for invoice_not_received /
month_close_due (done in frontend 44d3b98, still listed in the committed file) and label
invoice_pending_approval "Invoice to review" (open: the kind word is still "Invoice to approve");
open: the ReservesClaims balance panel text without "builds up from the latest
one" and "accruals" ("accruals" done in frontend 5c40a3b); remove the unused helpers in `src/lib/db.ts` (filterLines, monthlyTagged,
tagOf …) and their tests; `IC_HINTS.lessor` example with a fictional lessor name (it reads "Part of
the lessor name. Example: Aercap."); show or delete the unused hints (CASHFLOW_HINTS mode / rates /
ownShare / inShop; CF_TIPS entered / diff).

Since backend e87ecfa `FIX_QUEUE.md` also lists "[frontend] Manual entry: invoice total and per-line
type/rate/currency fields; inbox table: show lease reason on screen." (open).

**10. Full plan of 18 Dec 2026 — the roadmap** (`docs/finance/PLAN_20261218_FULL.md`,
approved by the user 2026-12-18 ("GO"); committed with backend 288a0fa and extended up to abc6ccd:
§4 annual adjustment (live, kept), §5 thrust tables, §6 Cash Flows rebuilt, §7 invoice memory, §8
asset recognised from the invoice, §9 Engines & APU tab, §10 notifications and e-mails, build
order, §11 AI usage counter, §12 customer's own AI, §13 Copilot / Claude connector, later, §14
working with incomplete data, §15 new contract → whole lease filled by Claude, Save updates fleet,
components, movements and status). **Step 1 (§1–§3) is built**: backend 379c565 and frontend
5c40a3b (§B5.19, §B6.3, §B7.5) — engine / APU replacement with same / new rate, balance stays /
carry / close / opening, summary before Save, "Carry balance to…", balance and claim entry only on
a rate of the lease, the guided "Add an asset", "Record from", "+ Add rent period", MR ↔ EOL from a
date and "EOL paid becomes MR reserve". Not built from §1: a rate moved to another unit taking its
balances and claims with it (preview), the "Balances without a rate" block with Move to rate on
screen (the backend `orphans` / `orphans/move` exist, §B6.3), and the add-asset single write.
Sections §4–§15 are not built unless described elsewhere in this document. Rules: no
hard-coded or prefilled data, minimal text, never the word "correction", on screen no "computed" /
"performed" / "accrual"; agents never touch deployed sites or the live database. Sections start
with: 1. balances and claims always tied to a rate, including engine / APU replacement (same or new
rate, the old balance stays with the old engine by default, optional carry / close); 2. Overview
"Record from" date and rent periods (+ Add rent period); further sections follow in the file.
Nothing of it is described as built in this document until committed.
