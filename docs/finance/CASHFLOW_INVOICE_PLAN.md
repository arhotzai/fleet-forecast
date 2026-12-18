# Cash Flows rebuild, Event Costs, Invoice Controlling — approved plan (user, 2026-12-17)

All agents: read this first. Fake data only. Never touch the deployed sites or the live
Supabase; never commit or push (the main session does). Never use the word "correction"
in UI text or docs. Keep UI text short; simple tables.

## 1. Event Costs (new sheet `Event_Costs`, new sub-tab under Events in My Database)
Columns: Unit_Kind, Unit_Type, Event_ID, Cost, Currency, Cost_Year, Escalation_Pct,
Active_From_Year, Notes. Key: (Unit_Kind, Unit_Type, Event_ID, Active_From_Year).
- Cost of a visit in year Y = Cost × (1 + Escalation_Pct/100)^(Y − Cost_Year), using the row
  with the largest Active_From_Year ≤ Y (older rows = history). No row active → no cost.
- A lease's own cost (Lease_Events Params `event_cost`) still wins for that lease's claim.
- New Postgres table `wb_event_costs` → a migration file in supabase/migrations + LATER_TABLES
  entry (reads as empty until the user runs it). Info tips on every column.

## 2. Cash Flows page (the EXISTING standalone page /cashflows — rebuilt; NOT in Lease Manager)
Layout top → bottom:
1. Filters: asset kind (Aircraft / Engine / APU) → asset (from the database); date From / To with
   quick picks (last 12 months, this year, next 5 years, full lease); mode switch
   Performed | Projection | Combined; show/hide each rate.
2. Charts: monthly stacked bars (rent, each reserve accrual, claims back, event cost out);
   reserve balance lines per rate; utilisation (FH, FC) per month with shop months shaded.
   Hover = month numbers; click a month = scroll the table to it.
3. Monthly table: per rate utilisation, rate in force, amount, balance, source marker
   (Invoiced / Estimate); rent, event costs, claims, own share (cost − claim), monthly total.
4. Export: Excel (as shown + one long sheet with every line) and CSV of what is filtered.
Everything recomputes with every filter.

An aircraft shows its own rates plus the engines / APU installed on it. An engine or APU shows its own.

### Source of each month's figure
| Month | Rent | Each reserve |
|---|---|---|
| Past, approved invoice | invoiced amount | invoiced amount (posted to that reserve's balance) |
| Past, no approved invoice | estimate from rent schedule | estimate = utilisation × rate in force |
| Future | rent schedule | projection |
If an approved amount differs from the estimate, the estimate stays visible (hover / field).

### Modes
- Performed: needs only past utilisation (Historic_Utilization / Derate) and the rates. Each rate
  starts the month it took effect (Rate_Start_Date / Rate_History Effective_From); rent from the rent
  schedule. Past visits from Event_History use their recorded date and cost.
- Projection: starts from the uploaded current status (Unit_Status / Components TSN, CSN, SLSV, as-of).
- Combined: Performed up to the last utilisation month, then Projection; balances carry across.

### Inclusion
| Situation | Result |
|---|---|
| Component has no status and none of its events has a rate or an Event Cost | skipped quietly |
| Event has a rate or a cost, component has status | included: accrual, cost out, claim back |
| Event has a rate or a cost, component has no status | page names the missing status; other events still run |

### Projected shop visit, with TAT (must equal the Events / Dashboard projection)
| Item | Rule |
|---|---|
| Visit date | identical to the technical projection used by the Events/Dashboard screens (same engine, same uploaded status). A test fails if they differ. |
| Event cost out | in the visit month, Event Costs escalated to that year |
| In the shop | unit flies no hours for its TAT days → no accrual for them (part-month = flying share). Airframe event grounds the whole aircraft; rent continues. |
| Several events in one visit | one downtime, longest TAT; LLPs use their engine SV TAT; calendar checks restart from return |
| Claim back | in the month the unit returns (visit + TAT), under the lease rules already used by Reserves (balance, lesser of cost and balance, cap, reimbursable, lessor share, LLP rules). A visit back after redelivery is claimed at redelivery. |
| Balance | falls by the claim, builds again |
| Own share | cost − claim per visit |
(Existing engine already implements TAT/downtime/claims — reuse, do not duplicate.)

### Gap (Combined)
Gap = status TSN/CSN − (counters at the last utilisation month + utilisation since).
Positive → one highlighted "Gap" line in the status month (billed at the rate in force).
Negative → flagged only, no credit.

### Entered reserve balances
A balance entered in MR_Opening_Balances resets the running balance from its date — also when
dated after Config As_Of_Date (today ignored with a WARNING; change this).

## 3. Invoice Controlling (new tab in Lease Manager /data-editor, after "Reserves & claims")
Sub-tabs **Rent** and **Maintenance**.
- Rent grid: one row per month: Estimate, Invoiced, Difference, Status.
- Maintenance grid: one row per month, one column group per component + rate (e.g. PRSV ESN 123,
  LLP ESN 123, 6Y, APU): Estimate, Invoiced, Difference, Status.
Flow:
1. Upload the invoice in the sub-tab + month.
2. Claude reads it (existing extract.py pipeline) and fills Invoiced for each line it recognises,
   matching names that differ (e.g. "Eng #2 Perf. Restoration" → PRSV of that engine's serial) —
   give the model the lease's rate list (event, unit serial, rate, basis) as the candidates.
   Unmatched lines are left for the user to assign.
3. Each difference flagged (> max(0.5 %, 1 currency unit)), with a short explanation of the likely
   cause (different hours, escalation not applied, wrong rate…).
4. Approve or Reject per line or per invoice.
5. Approved amounts saved (Invoice_Lines Approved; MR posted to MR_Ledger as now); the Cash Flows
   history uses them. Rejected / pending → the estimate stays. Utilisation never changes.

## 4. Defaults (approved)
Negative gap flagged only · positive gap one line in the status month · claim in the return month ·
difference flag > max(0.5 %, 1 currency unit) · old Cash Flows page rebuilt in place.

## 5. Invoice Controlling — user decisions (2026-12-17, approved "yes to all")
1. **Upload anywhere**: a global "Upload invoice" button (app header) and one in the Invoice Controlling tab.
   The user does NOT pick the aircraft: Claude reads the PDF and detects lessor, asset (tail / ESN / APU SN),
   lease, month(s) and category; if unsure, the user picks from a short candidate list.
2. **Review screen** opens at once: PDF on the side; table: invoice line as written → matched rate,
   Estimate, Invoiced, Difference (flag), Why (explanation). Approve / Reject per line or whole invoice;
   unmatched lines assigned with one click.
3. **Monthly board** in Lease Manager → Invoice Controlling: estimate shown before any invoice arrives;
   status per month+line: Awaiting invoice / To review / Approved / Approved with difference / Rejected;
   click a month to open its review; upload there with lease+month prefilled.
4. **Bell reminders**: "Invoice not received" (month closed, estimate exists, no invoice) and
   "Invoice to review" (pending decision).
5. **Find invoices**: in Invoice Controlling, a searchable list of all invoices with filters
   (category, lease/asset, lessor, month range, status, amount, invoice no.) and categories
   **Rent**, **Maintenance reserves**, **Maintenance claims** (claims = reimbursements requested from the
   lessor after a shop visit). Plus a free-text box: the user describes what they want
   ("PRSV claims for SX-DVS in the first half of 2026") and Claude turns it into the filters (shown as chips
   the user can edit) — never a free-form database query.
6. Later (not now): forwarding email address that drops invoices into the review list.

## 6. Accounting close (user, 2026-12-17)
- Settings (Config): `Close_Working_Day` (close of month M = working day N of month M+1, default 5),
  `Close_Reminder_Working_Days` (default 3), weekends Sat/Sun; optional per-month override table
  `Accounting_Calendar` (Month YYYY-MM, Close_Date, Notes) — an override wins for that month.
- Bell: from N working days before the close date: "Month close <Mon YYYY> on <date>: X invoices not received"
  (and "Y invoices to review"), linking to Invoice Controlling filtered to that month.
- Month-end estimate list: Invoice Controlling → "Estimates for close" (month picker, default the month
  closing next) lists every rent / maintenance reserve / claim line of that month without an approved invoice:
  lease, asset, serial, category, line (rate label), quantity + unit, rate, estimate amount, currency,
  status (Not received / To review / Approved with difference → difference), basis note. Export to Excel/CSV.
- UI words: "Estimate", "Not received", "To review" — never "accrual".

## 7. Placement (user, 2026-12-17)
"Find invoices" lives inside Lease Manager → Invoice Controlling (a sub-view next to the monthly board and
"Estimates for close"), not on a separate page. It opens filtered to the asset chosen in Lease Manager, with a
one-click "All assets" switch. The global "Upload invoice" button stays in the header; after reading, it opens
the review inside Lease Manager → Invoice Controlling of the detected asset.

## 8. Several invoices for the same item and period; Documents tabs (user, 2026-12-17)
- Claude also reads the document type: invoice | credit_note | debit_note (and the invoice number it refers to,
  if printed). Credit notes carry negative amounts.
- Same lease + line (rate / rent / claim) + period covered by more than one document:
  - credit / debit note → nets against the original: Invoiced = invoice + notes; the cell shows the parts.
  - another invoice with the same sign → flagged "Possible duplicate" (same invoice number, or same amount,
    or same period and lessor); never added twice until the user decides (Approve as additional / Reject as duplicate).
  - an invoice that replaces an earlier one (states it, or earlier one rejected) → the later one counts.
- Approved invoices (and credit notes) are stored in Lease Manager → Documents, which gets two tabs:
  **Contracts** and **Invoices**. Invoices tab: filter by invoice number (search), plus type
  (invoice / credit note / debit note), category, month range, status; open the PDF.
