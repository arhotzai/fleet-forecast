# Cash flow by asset — what was implemented (2026-12-17)

Implements `cashflow_by_asset.md` §1–§8, §10, §11 and the §13a decision. Invoice Controlling (§9
routes, matching, approve / reject) is a later step; only "an approved invoice amount replaces
the estimate" (§8) is in. All test data is fictional.

## New
- `src/fleet_erp/financial/cashflow_asset.py` — per-asset cash flow (modes performed / projection /
  combined), EVENT_COST lines, visits with cost / claim / own share, totals per month and currency,
  missing_status / skipped, asset picker, Excel / CSV export.
- Routes: `GET /finance/cashflows/asset`, `GET /finance/cashflows/asset/export?format=xlsx|csv`,
  `GET /finance/cashflows/assets`. They read the session dataset like every finance route, so the
  opened database (database mode) works the same way. The old `GET /finance/cashflows` is unchanged
  in shape.
- `engine.run_full(ds, proj, use_ledger=True, opts=None)` — `opts` used only by the per-asset runs:
  `strict_history`, `gap`, `projected_visits`, `require_status`, `invoices`, `detail`.

## Engine behaviour changes (apply to every run, also the old /finance/cashflows)
| Before | Now |
|---|---|
| Only the latest MR_Opening_Balances row ≤ As_Of used; later rows ignored with a WARNING; months before it had no lines | Every row resets the running balance at the close of its date, also after As_Of. History is computed from the reserve start. The month of the date shows one MR_BALANCE (tag actual, flag `balance_entered`, note `entered X on D; computed Y; difference`). Date inside a month: full accrual cash, only the share after the date builds the balance (the old "accrual resumes after the date" proration is gone). Row before delivery: stands at delivery. |
| Any MR_Ledger Accrual made the ledger the whole history: computed history claims dropped, "ledger gap" WARNING | The ledger replaces only its own month and reserve; no "ledger gap" warning. Computed claims at recorded / projected visits stay unless a ledger claim exists for that visit (dated from the visit month up to the next visit, or in the claim month). |
| Ledger rows after the As_Of month ignored (except claims) | Ledger rows apply in any month. |
| A ledger Accrual line had no quantity / rate | It keeps our quantity and rate; `estimate_amount` (detailed runs) when different. |
| Each event claimed at its own Return_Date; Event_History visits claimed in their Event_Date month | One visit = the events of one unit with the same date; claim in the month of start + the visit's longest TAT (Event_History too, §13a — TAT from the Events sheet; LLP parts take their engine shop-visit TAT). Back after redelivery → the redelivery month. A visit starting outside the lease gives no claim. |
| Claims needed an accrual slice in the claim month | A claim is computed in its return month even when that month has no utilisation. |
| Lease `event_cost` escalated to the claim month; Event_Costs priced in the claim year | Both priced at the visit start (month for the lease cost, year for Event_Costs) — recorder point (a). |
| Event_History visits taken up to As_Of_Date | Up to the end of the As_Of month (spec §3). |

## Kept as the code had it (recorder points)
- (c) Event_Costs blank Currency = the reserve's currency (not USD); blank Active_From_Year = applies
  from the start.
- (d) Cost in another currency than the reserve: the unconverted cost is still used for a lesser-of
  claim, with the WARNING (`… in EUR, the reserve is in USD — no conversion made`); the per-asset
  lines also carry flag `cost_currency_differs`. No switch to the full-balance claim (§13 #12).

## Per-asset runs only (old route unchanged)
- Performed months without Historic_Utilization: MR_ACCRUAL 0.00 with flag `no_utilisation`
  (the classic run still falls back to projected utilisation with a WARNING).
- GAP line in the status month (Combined), flags `gap_negative` / `gap_unknown` /
  `status_date_differs`. The Gap uses the unit's TSN / CSN (Unit_Status of that event, else any row
  of the unit), so an LLP reserve gets one as in G1.
- Approved Invoice_Lines not yet in MR_Ledger (Reference `<Invoice_No>/<Line_No>`) are applied as
  ledger rows (MR ≥ 0 Accrual, < 0 Claim, Adjustment); approved Rent lines replace RENT +
  RENT_REDUCTION of their month (net). Rejected / pending → estimate.
- Projected visits of an event without current status are not claimed (named in `missing_status`).
- Projection-mode visits = every technical projection event (they are all dated ≥ the end of the
  status month; an event already due at the snapshot is dated at that month end and kept).
- In-shop days and the flying share after the status month come from the projection's visits only
  (as the technical engine); recorded visits give in-shop days up to the status month.

## Tests changed (old behaviour listed in §12)
- `tests/finance/test_platform_engine.py::test_ob_example1_opening_balance_and_ledger` — June now has
  the ledger accrual line inside the entered balance, history from delivery exists, and the
  "ledger gap" warning is gone (§7, §8). Balances Jul–Nov unchanged.
- `tests/finance/test_platform_engine.py::test_ob_example3_mid_month_opening_balance` — October
  accrual keeps its full cash (124 FH, 4,960.00); the balance is still 44,590.00 (§7), one
  MR_BALANCE line for the month.

## Tests added
`tests/finance/test_cashflow_by_asset.py` (T1, T1-b, T1-c, T1-d, G1, G2, B1, B1-mid, B2, §9.3
threshold helper, filters, engine selection / missing status, Performed with a recorded visit, idle,
owned asset, export, §10 on a built fixture and on the sample workbook, API routes);
`tests/finance/test_event_costs.py` (E1 a–e, E2, claim priced in the visit year);
`tests/store/test_db_routes.py::test_cashflow_by_asset_in_database_mode`.

## Invoice Controlling (Lease Manager tab, database mode) — plan §5, §6, §8

Code: `src/fleet_erp/financial/invoice_control.py` (grid, matching, roles of several documents, invoice
list, lease resolution), `src/fleet_erp/financial/accounting_close.py` (close date, reminders, estimates
for close + export), routes in `api/db_routes.py` (`/db/invoice-control/...`, filters on `GET /documents`),
store additions in `src/fleet_erp/store/base.py` (`decide_invoice_lines`, `update_invoice_lines`,
`all_invoice_lines`) and `src/fleet_erp/store/invoices.py`. The existing pipeline is reused (extract →
`_process_invoice` → Invoice_Lines → `approval_ledger_rows` → MR_Ledger); no second pipeline.

- Estimate = Combined / Performed per-asset cash flow on a copy of the workbook without Invoice_Lines and
  MR_Ledger: the invoiced value is never the estimate. Utilisation never changes on approval.
- Flag rule: `flag_difference` (|difference| > max(0.5 %, 1.00)).
- Matching post-check after the model: serial, then position (#1 / Eng 1 / LH / Left → LH; 2 → RH), then
  quantity unit (EFH/FH → FH; CYC/FC → FC; APU HRS → APUH; plain HRS accepted as FH or APUH — lenient on
  purpose). Ambiguous or failed check → the line stays unassigned for the user.
- Board statuses: awaiting_invoice | to_review | approved | approved_with_difference | rejected
  (document status from the line decisions: pending_approval while a line is pending; rejected when every
  decided line is rejected; approved_with_difference when an approved line's cell is flagged or a line is
  rejected; else approved).
- Claims sign convention: a claims invoice is money back to the lessee, so its MR lines are stored
  NEGATIVE (posted as MR_Ledger Claim). A claim line lands on the latest visit of that reserve started on
  or before the line month; its cell month is the visit's claim month; estimate = |computed MR_CLAIM|.
- Several documents for one item and period (§8): credit / debit notes net against the original
  (cell `parts`: invoices, debit_notes, credit_notes, not_counted). A later same-sign invoice is a
  possible_duplicate (same invoice number, same amount, or same period and lessor), not counted until
  decide `approve_additional` (Additional = TRUE, counted, posted) or `reject_duplicate`. An invoice that
  refers to an earlier one replaces it: approving it rejects the earlier line ("Rejected: replaced by …")
  and, if that line was approved, posts rows taking its MR_Ledger rows back (Accrual → negative Accrual;
  Claim → Adjustment; reference "<ref> replaced"). Arrival order = document upload time.
  Ledger postings: maintenance credit note → negative Accrual (the engine nets it in the month); a
  credit note against a claim → Adjustment (a Claim row always reduces the reserve).
- Document type / refers-to are stored in the document Notes ("Invoice Controlling (<category>) ·
  credit_note · refers to INV-…") and on each Invoice_Line (Doc_Type, Refers_To, Category, Additional —
  jsonb data, no migration).
- Accounting close: Config `Close_Working_Day` (default 5), `Close_Reminder_Working_Days` (default 3);
  optional sheet `Accounting_Calendar` (Month, Close_Date, Notes) overrides the close date. Weekends only
  are non-working days. Reminders: `invoice_not_received` (per lease + category + month, after the month
  ended) and `month_close_due` (from N working days before the close until the close date).
- MIGRATION TO RUN: `supabase/migrations/20261217000200_accounting_calendar.sql` (table
  `wb_accounting_calendar`, notification kinds invoice_not_received and month_close_due, erase_tenant).
- The export "Estimates for close" uses user-facing labels (Rent, Maintenance reserves, Maintenance
  claims; Not received, To review, Approved with difference).

Tests: `tests/finance/test_invoice_control.py`, `tests/finance/test_accounting_close.py`,
`tests/store/test_invoice_control_api.py` (sqlite + fake Supabase; extraction always stubbed).

## Product review 2026-12-17 follow-up (backend, 2026-12-18)
Source: `docs/qa/PRODUCT_REVIEW_CASHFLOWS_20261217_1657.md` and `FIX_QUEUE.md` (backend items).
All test data fictional.

### Engine behaviour (every run, also the old /finance/cashflows)
| # | Before | Now |
|---|---|---|
| P1-1 | Technical projection: an installed engine / APU / propeller without its own Utilization row had no flying (no shop visit projected) while finance billed MR on the tail's flying | `technical.engine.unit_utilisation`: its own row, else the host aircraft's — in the projection the same rule as `_Ctx.util`. Spares unchanged; a unit with no row anywhere still gets nothing in both |
| P1-2 | APU_HR months after the status month = the APU row's Annual_FH | `_Ctx.apu_hours`: the projection's APU hours (Annual_APU_Hours / APU_Hours_Per_FH; the tail's when inherited; inherited + Params `apu_hr_per_fh` → tail FH × it). Past months: own Historic_Utilization row as reported; inherited tail row → FH × `apu_hr_per_fh`, else the APU's (else the tail's) Utilization hours per FH, else × 1 |
| P1-3 | Months ≤ status month never reduced for shop time | An inherited (tail) row, or a projected fallback, in a month the unit was in the shop (recorded visit: Event_Date + TAT) is reduced by the off share (`_Ctx.hist_off_share`). A unit's own reported rows stay as reported |
| P2-11 | "ratio undefined (FC = 0)" note + flag on every FC = 0 month | Not on FLAT or APU_HR rates; an APU_HR reserve gets one INFO issue ("no cycles (FC = 0) in N month(s) …") |

### Per-asset cash flow (`financial/cashflow_asset.py`)
- **P1-4** every event with an MR reserve on the unit is checked (`_reserves`, combined rates left out). A
  `missing_status` entry is one per unit: `text` = the sentences joined, new key `details` =
  `[{event_ids, reason: no_status | no_llp_list | not_in_events, text}]`. Texts: "ESN u: no current
  status for E — shop visits not projected.", "ESN u: no LLP list — LLP replacements not projected.",
  "ESN u: E not in the Events sheet for <type> — shop visits not projected."
- **P1-7** `totals` are computed after the window, **before** the rates filter (hiding a rate never
  changes them); new key `hidden_rates` (labels hidden by `rates`). `lease_ids` also before the filter.
- **P1-8** new key `utilisation`: per month of the window (contiguous) `{month, fh, fc, apu_hours,
  in_shop_days_by_unit}`. Aircraft = the tail's FH / FC (reported ≤ S, projected after, reduced in
  airframe checks only) and its APU's hours; engine / APU = the unit's own flying (inherited, off in
  the shop). `in_shop_days_by_unit` lists units with > 0 days. Not affected by `rates`.
- **P2-1** new key `end_of_lease`: per reserve (and EOL) of a lease whose redelivery month lies in the
  mode: `{lease_id, rate_label, unit_id, serial, event_id, currency, redelivery, mr_paid, claims_paid
  (positive), balance_at_redelivery, retained_by_lessor (= max(balance, 0)), eol}`. Whole lease (the
  mode's months), not affected by window or rates.
- **P3** lines carry `period_no` (LINE_KEYS: after `lease_id`; EVENT_COST = the period of the visit
  start; approved rent = the replaced rent's). Visits carry `claim_date` (return date, or the
  redelivery date when claimed at redelivery). MONTH-basis MR lines no longer carry `in_shop` (the
  `in_shop_days` stay). Notes and issue messages in screen words (`_words`): "Approved invoice
  INV-QA-2610 line 2", "entered 1,200,000.00 on 30 Jun 2026; our figure 415,338.00; difference …",
  "Flat rate per FH", "MR ledger: MR paid", numbers with thousands separators, dates "30 Jun 2026";
  no engine-internal words (computed, performed, accrual). Month totals: total = rent + mr + eol +
  event_costs + claims (tested on every month).
- **FIX_QUEUE** EVENT_COST of an event covered by a combined rate uses that rate's `event_cost` (the
  claim's cost), once per (lease, combined rate, claim month); Event_Costs fallback looks up like the
  pooled claim. LLP part without a catalogue price list: projected EVENT_COST = part price × the LLP
  rate's escalation factor at the visit start month (as the claim).
- **P1-6 / P3-8 export** xlsx sheets "Cash flow", "Visits", "End of lease", "Lines". Cash flow: A1
  "<asset> — Actual | Projected | Actual & projected"; D1 "Hidden rates: … Month totals still include
  every rate." when filtered; Rent group = Rate, Rent, Source; reserve group = Quantity (FH|FC|APU
  h|months) (MR + Gap), Rate, MR paid (MR + Gap + adjustments only), [End of lease], Event cost, Claim,
  Balance, Source ("Approved", "Estimate · not checked yet", "Projected", "Recorded visit", "Gap");
  month totals per currency = Rent, MR paid, End of lease, Event costs, Claims, Shop net (cost −
  claims), Total. Months as dates "mmm yyyy", money `#,##0.00`. Lines sheet: user headers
  (`LINE_HEADERS`), type / source / flag words. CSV unchanged (LINE_KEYS, codes; notes in screen
  words).

### Also fixed
- `fleet_erp/financial/__init__.py`: method discovery runs at package import, so `fin.methods()` stays
  the function (before: after the first finance run the sub-package `methods` replaced it and
  `GET /finance/methods` raised — seen as an order-dependent failure of `test_api`).

### Tests
- Changed: `test_performed_mode_uses_recorded_visits_claimed_at_their_return` (claim −225,160.00:
  Jun 19/30 × 310 FH, Jul 0, Aug 13/31 × 310 FH), window / hidden-rates totals, missing_status shape,
  entered-balance and approved-invoice notes, T1 visit `claim_date`, export sheets / headers, API keys.
- Added (`tests/finance/test_cashflow_by_asset.py`): P1-1 §10 with units inheriting the aircraft's
  utilisation, P1-2, P1-3, P1-4, P1-6/P1-7 export, P1-8, P2 end of lease, P3 (period, claim date,
  words, totals, MONTH shop flag), FIX_QUEUE combined cost, FIX_QUEUE LLP escalation;
  `tests/technical/test_inherit_utilisation.py` (3).

## Invoice Controlling review fixes (product review 2026-12-18 08:34)

Regression tests: `tests/store/test_invoice_review_fixes.py` (the review's fake workbook L-QIC / TS-QIC). No DB
migration: new Invoice_Lines fields are JSON row data (`Confirmed`, `Decision_Note`, `Split_From`); the file
hash and "entered by hand" live in the document Notes; lease settings in an optional Leases `Params` JSON column
or the rate's Lease_Events `Params`; no new notification kind.

- **Claim guard (P1-1)** — every claims cell carries `claim_check` (financial/claim_check.py: max_claimable,
  binding, limits, balance_before/after, warnings, plus `over` [{limit, value, excess, category, text}],
  `over_limit`, `why`, `message`, `claim_balance_at`, `balance_return`, `balance_induction`, `cost`,
  `lessor_contribution`, `cap`). Limits: the reserve balance the claim draws on, cap left, shop cost less the
  lessor's share. A flagged claim's Why: "Over balance (+4,163,744.00); over cost (+400,000.00)"
  (categories over_balance / over_cost / over_cap / over_lessor_share), else "Balance date differs
  (−26,059.00)" when the other balance date explains it, else Unknown.
- **Line checks** — line views carry `checks` [{id, severity, needs, text, confirmed, why?}] and `needs`
  (blocked | approve_over_limit | confirm | null): `claim_over_limit`, `claim_not_reimbursable` (need
  decision `approve_over_limit` + reason), `currency_differs` (claims: blocking; others: confirm),
  `implausible_amount` (month total < 10 % or > 10× the estimate), `unit_mismatch`, `visit_outside_lease`
  (confirm = true). Plain approve of such a line → 409 {message, line_no, checks}; "all" leaves it pending and
  lists it in `skipped`. Stored on approval: `Confirmed` (check ids), `Decision_Note` ("Approved over limit:
  <reason>" / "Confirmed: …").
- **Currency (P1-2)** — a line in another currency is never summed into the cell: `invoiced` = lease-currency
  lines only (null if none), `difference` null, `flagged` true, `currency_differs` true,
  `invoiced_other_currency` [{currency, amount}], Why "Currency differs: invoice in EUR, lease in USD". An
  approved rent line in another currency (or category other) never becomes the cash-flow rent.
- **Estimates for close (P1-3, P1-4)** — lines carry `direction` to_pay (rent, reserves) | to_receive (claims);
  `totals` [{currency, direction, label "To pay"/"To receive", estimate}]; approved-with-difference items move to
  `approved_with_difference` (with `difference`, `amount_to_book` 0) and `difference_totals`; never in the totals.
  CSV gains a Direction column (approved-with-difference rows after the others); XLSX sheets Estimates for close,
  Approved with difference, Summary ("To pay USD", "To receive USD", "Difference to pay USD"). Claim basis text:
  "PRSV visit QE202, 10 Mar – 9 May 2026".
- **Lease detection (P1-5)** — `asset_ref_keys`: "MSN 9911", "ESN QE202", "S/N QA801", "APU S/N …", "Tail …",
  "Reg. …", "Serial No. …" resolve. A note / replacement whose `refers_to_invoice_no` is a known invoice takes its
  lease (reason "refers to invoice INV-…") and, when the lines have no month, its month.
- **Month input (P1-6)** — `ic.parse_month`: YYYY-MM, YYYY-MM-DD, YYYY/MM, MM/YYYY, "Oct 2026", "October
  2026", "Oct-26" (20yy). "26-10", "10/26", "Oct" … → 400 "'26-10' is not a month — use YYYY-MM …" (upload,
  grid from/to, close-estimates, assign, set-lease, manual entry).
- **Decide balances (P1-7)** — `balances[].before/after` from the finance run's reserve at the status month
  (before / after the reload), `source` "cash flow" (else "ledger"); `store.invoices.balances` keeps the sign
  of Accrual / Adjustment (a credit note lowers it).
- **claim_balance_at (P1-8)** — Params `claim_balance_at` = return (default, the engine as before) | induction
  (MR for utilisation after the induction month stays in the reserve; also "removal"). Rate Params first, then
  the lease's Params. Engine and Invoice Controlling estimate use the same value; engine detail column
  `claim_basis` on MR_CLAIM lines (balance_at, balance, balance_return, balance_induction, induction_date,
  claim_date, cost, cost_left, cap, lessor_contribution, reimbursable, lesser_of_cost). QA example: return
  1,036,256.00, induction 1,010,197.00 (May 26,059.00 stays in the reserve).
- **Notifications (P1-9)** — one notice per invoice: computed "waits for approval" items of documents the
  database already notifies are dropped (dedupe by doc_id), per-line "differs from calculation" items of
  months covered by Invoice Controlling documents are dropped; the rest titled without keys ("Invoice differs
  from calculation: L-1 PRSV QE201 Oct 2026"), UUID titles replaced. "Approved with N difference(s)" only once
  the invoice is decided (approved / approved_with_difference).
- **Assignment sanity (P1-10)** — Line_Type Other lines get Category "other"; interest / late fees / penalties
  / bank, admin, handling, legal charges / taxes are never assigned to rent or a reserve (422) and never post
  (approval_ledger_rows, cash-flow rent skip category other). Assign answers `checks`, `needs_confirmation`;
  `confirm: true` on assign confirms them.
- **Reopen (P2-1)** — decision `reopen` (reason required): approved lines back to pending, `Decision_Note`
  "Reopened: …", MR_Ledger reversal rows "<ref> reopened" (a Claim given back as Adjustment). The engine drops a
  "<ref> reopened" row together with the "<ref>" rows it takes back (the month shows its estimate again); a later
  approval posts "<ref> (2)". The pending notice comes back, the difference notice is dismissed.
- **Split (P2-2)** — `POST /db/invoice-control/{lease_id}/split` {doc_id, line_no, parts: [{rate_label, amount,
  quantity?, month?}]} (≥ 2 parts, amounts add up to the line's, sign of the line kept) → lines "<n>-1", "<n>-2"
  (`Split_From` n), each matched and decided alone. Answer {doc_id, status, split_from, lines, cells}.
- **Position words (P2-3)** — the Event_ID fallback narrows two or more rates by serial / position (Eng #1/#2,
  No.1/No.2, LH/RH) / basis: "LLP Reserve Eng #1" → LLP ESN QE201 (0.95, "position LH"); still several →
  "2 LLP rates fit (LH, RH) — pick one".
- **Due dates (P2-4)** — rent in advance: due the 1st, reminded after `Rent_Grace_Days` (Config, default 5);
  reserves in arrears: due working day `Reserve_Due_Working_Day` (default 10) of the next month; claims sent by
  the airline: "Claim not sent: …" (`reason` claim_not_sent) after `Claim_Reminder_Days` (default 0) past the
  claim month. Lease Params overrides rent_grace_days, reserve_due_working_day, claim_reminder_days.
  `due_date` = the due date.
- **Control start (P2-5)** — Config `Control_From` (YYYY-MM), else the first month an uploaded invoice covers,
  else the status month − 3. Grid: `control_from`, rows `before_control`; earlier cells never
  awaiting_invoice; no not-received reminders before it.
- **Same file (P2-8)** — sha256 of the upload (Notes "· sha256 …"; older uploads of the same size hashed from
  their file): identical bytes → 409 {message "Already uploaded on 18 Dec 2026 as INV-…", doc_id, invoice_no,
  uploaded_at, duplicate_file: true}; not read again.
- **Manual entry (P2-9)** — `POST /db/invoice-control/documents/manual` {header: {invoice_no, invoice_date?,
  lessor?, currency?, lease_id?, month?, category?, doc_type?, refers_to?, asset_ref?, total_amount?}, lines:
  [{description, amount, line_type?, rate_label?, month?, quantity?, quantity_unit?, rate?, currency?}]} → the
  same lease finding / matching / review answer as an upload, plus `entered_by_hand: true`. A failed read (503)
  points to it.
- **Month override (P2-10)** — assign accepts `month` alone (rate_label optional when the line has one).
- **Inbox (P2-13)** — `GET /db/invoice-control/inbox` → {invoices: [invoice row + lease_candidates,
  lease_reason, review_url], total}; bell item id `invoice_waiting_for_lease` (kind invoice_pending_approval,
  `reason` waiting_for_lease, `count`) "Invoices waiting for a lease (n)".
- **FIX_QUEUE** — `status=awaiting_invoice` is no longer an invoice filter: /db/invoice-control/invoices and
  /documents answer 400 "status awaiting_invoice is a board cell status …"; dropped from the search model's
  statuses.
- **Decide body** — decision approve | approve_over_limit | approve_additional | reject | reject_duplicate |
  reopen; `reason`; `confirm`. Answer adds `skipped`.

## Alignment round 2026-12-18 (backend: items 2, 4, 5, 6, 7, 8, 10, 12)

- **#8 Annual adjustment** — a matrix rate whose adjustment is "Annually" (Lease_Events
  `Adjustment_Method = ANNUAL_TRUE_UP`, written by `POST /db/rates/{lease}/setting` mode
  `annual_reconciliation`): each month MR = the RATE CHARGED × FH (or the basis). The rate charged is the latest
  Rate_History rate row (no table) effective ≤ the month, held flat until the next adjustment date; without one,
  the previous year's adjusted rate escalated (the year's escalation factor). At each adjustment date
  (`Adjustment_Date` + n years; blank = year end, posted in January for the year before) ratio = Σ FH ÷ Σ FC of
  the year → matrix escalated to that year → adjusted rate; one line **`ANNUAL_ADJUSTMENT`** (label "Annual
  adjustment", Line_Type Adjustment) = (adjusted − charged) × Σ FH of the year, > 0 debit to the lessee, < 0
  credit, in the adjustment month; it moves the reserve balance (`balance_after`). Line `rate` = adjusted −
  charged per unit; note "Annual adjustment YYYY-MM..YYYY-MM: FH/FC r → adjusted rate a vs rate charged c × q".
  Projected years: the same on projected utilisation. Monthly adjustment unchanged (interpolated each month).
  The computed adjustment replaces the former ADJ_DEBIT / ADJ_CREDIT of the annual method (MR_Ledger
  adjustments stay ADJ_DEBIT / ADJ_CREDIT). The analyst's true-up examples give the same amounts.
  Worked example (tests/finance/test_alignment_20261218.py): charged 251.00, 2026 = 2,800 FH / 1,400 FC →
  2.0 → 260.00 × 1.035 = 269.10 → 50,680.00 debit in Jan 2027; 2027 charged 278.5185.
- **#12 One rate** — `rates_view` cards: `label`, `rate_charged_now`, `charged_by_year` {year: rate},
  `charged_source` (applied | forecast), `adjustment.mode` (monthly | annual). `GET /db/rates/{lease}` overlays the
  forecast through `rates_view.charged_from_lines` (`running`, `history`, `rate_charged_now`, `charged_by_year`,
  `charged_by_unit_year`): current year = the rate charged now; later years = the projected rates charged.
  Consistency test: Rates "rate now" = Cash Flows MR_ACCRUAL rate of the status month = Invoice Controlling
  `rate_in_force`; labels equal on Rates, Reserves, Cash Flows, Invoice Controlling.
- **#6 Labels** — `financial/labels.py` (`rate_label`, `label_for_row`, `covered_now`, `positions`,
  `legacy_key`): "PRSV · LH V13103"; an all-units row lists the units it covers now ("LLP · RH V13105 (other
  units)" when other units have their own row, "PRSV · LH V1, RH V2" when none has); airframe / combined rate =
  the event. Cash Flows `rate_label` per reserve uses the same rule (replaces "PRSV ESN …" / "… S/N …"); Invoice
  Controlling columns and candidates follow it; stored Rate_Label values in the earlier wording still resolve
  (event + serial). `GET /db/reserves/{lease}`: items carry `label` (balance_now entries too); a balance / claim
  of a unit covered by the all-units row goes to that row (entry `unit_id`); **`orphans`** = balances / claims
  with no matching rate, listed apart. `POST /db/reserves/{lease}/orphans/move` {event_id, unit_id, as_of,
  to_event_id, to_unit_id, dry_run?} re-keys the MR_Opening_Balances row in one change (404 no balance / no such
  rate, 409 the target already has a balance that day); remove = the existing row delete.
- **#7 Delete a rate** — `DELETE /db/rates/{lease}/event` (and `/setting`) `?event_id&unit_id&drop_tables&dry_run`:
  ids compared trimmed (blank / "nan" unit = all units); Lease_Events (every period) + Rate_History (+ with
  drop_tables the Rate_Tables no other Lease_Events / Rate_History row of any lease uses) removed in ONE write
  (store `delete_rate`) → {ok, removed: {lease_events, rate_history, rate_tables: [ids]}}; dry_run writes
  nothing. `/event` and `/setting` POST routes also compare ids trimmed.
- **#4 Start dates** — no MR before the rate's Rate_Start_Date, else the first Rate_History Effective_From of the
  reserve; a start inside a month charges the days from it. Rent: nothing before Period 1's Period_Start ("Rent
  charged from"); lease months before it still belong to Period 1 for the rates (MR is not tied to the rent start).
- **#2 No status, no projection** — technical engine: an event with no status (no Unit_Status counter / TSN / CSN /
  Last_SV_Date, no Event_History) is not projected (no shop visit, no reset, no redelivery check; airframe
  24MT / 36MT / 48MT included) and is listed in `Projection.missing_status` [{unit_id, tail, kind, unit_type,
  event_id, event_name, text}] → `GET /forecast/missing-status`. Status rows show `Status: missing`, series
  `no_status`; EOL on such an event is not computed (warning). Config `Project_Without_Status = Yes` keeps the
  earlier rule. The §10 visits = projection test still holds.
- **#10 Unit type** — `technical.engine.infer_unit_types(ds)`: an installed engine / APU without a Components
  Unit_Type takes it from Thrust_Map (aircraft type → Engine_Type matched to the Events type: same text, prefix,
  or the one type sharing the longest leading text, e.g. V2527-A5 → V2500), else from the units of that kind on
  aircraft of the same family. Used by the projection and the finance unit info. Missing text without a type:
  "Engine V13103 has no engine type — set Unit_Type in My Database → Fleet → Engines & APUs (V2500 expected for
  A320ceo); shop visits not projected." (reason `no_unit_type`); an inferred type is named in the not-in-Events text.
- **#5 Samples** — LLP registry sample = every LLP_Registry column (Unit_Kind, Counter, SLSV, Expected_Date …) and
  the reader takes Unit_Kind / Counter; `GET /db/movements/template` = every Unit_Movements column; the
  installations reader (`_read_movements`) reads Installed_TSN / Installed_CSN (and Removed_TSN / Removed_CSN; TSN
  as h:mm or hours). Test: each table sample's columns ⊇ the sheet's column registry (LLP_Catalog Price_History
  is kept by the app). The full sample / template workbooks (assets/, built by scripts/) are not rebuilt here.
