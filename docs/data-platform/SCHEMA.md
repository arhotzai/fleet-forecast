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
