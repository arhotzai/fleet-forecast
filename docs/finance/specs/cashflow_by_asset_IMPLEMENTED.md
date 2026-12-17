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
