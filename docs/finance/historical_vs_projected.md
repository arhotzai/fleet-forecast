# Data source rule — historical vs projected utilisation and derate

Shared input resolver used by every RATE, MR, EOL and ADJUSTMENT calculation. Fictional numbers.

## Description
Past months are billed on what actually happened; future months on the forecast. For each unit
and month the resolver returns FH, FC, (APU hours), derate and a `source` flag (HISTORICAL /
PROJECTED) that is copied onto every cash-flow line. The switch point is the Config `As_Of_Date`.

## Inputs (form fields / sheets)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| As_Of_Date | `Config` | date | — | no | today (engine rule: normalised to month end) |
| Historic_Utilization | new sheet: `Unit_ID` (tail or ESN/APU), `Year`, `Month`, `FH`, `FC`, `APU_HR` (opt.) | rows | hours / cycles | no | — |
| Derate_Pct | `Derate` sheet (Unit_ID, Year, Month) | number | % | no | — |
| Assumed_Derate_Pct | `Derate` sheet (Year/Month blank) | number | % | no | — |
| default_derate | method `Params` | number | % | no | method default |
| Projected FH/FC | engine projection (`Utilization` sheet → engine) | per month | — | — | — |

## Rule
1. **Historical month**: month M is historical if its last day ≤ As_Of_Date (complete months only;
   the engine already normalises As_Of_Date to month end, so the As_Of month itself is historical).
2. **Utilisation, historical month**:
   a. a `Historic_Utilization` row for the unit itself (ESN/APU) → use it;
   b. else for an engine/APU: the row of the tail it was installed on in month M (installation
      from the engine projection) → inherit that tail's FH/FC;
   c. else (no row): use projected FH/FC, `source = PROJECTED`, warning "missing history M".
   Found → `source = HISTORICAL`.
3. **Utilisation, month ≥ As_Of month+1, or asset without any history**: projected FH/FC from the
   engine, `source = PROJECTED`.
4. **Derate, historical month**: `Derate_Pct` for (ESN, Year, Month); missing → treat as future rule.
5. **Derate, projected month** (first match): ESN's `Assumed_Derate_Pct` → mean of the ESN's last
   12 actual monthly Derate_Pct values (fewer if fewer exist) → the method's `default_derate`.
6. Derate on an aircraft-level row: mean of its installed engines' derate that month.
7. The rate method then clamps the derate to its table (it is never clamped here).

## Edge cases
- Engine uninstalled (spare / in shop) in a historical month with no own history → FH = FC = 0.
- History after As_Of_Date is ignored (warning) — the snapshot defines the cut.
- Lease starts before the earliest history → early months projected backwards are NOT invented:
  no FH/FC → amounts 0, warning (or use Opening_Balance in MR, see mr_accrual_and_claims.md).
- No history at all for the whole fleet → everything PROJECTED; output still produced.

## Example 1 — engine inheriting tail history (RATIO_DERATE_POINTS table of its spec)
Table: (1.5,10%)=130, (1.5,15%)=120, (2.0,10%)=110, (2.0,15%)=102 per FH. As_Of_Date 2026-10-31.
ESN E-901 on tail T-01 all of 2026; no ESN utilisation history; ESN derate history Nov-25…Oct-26 =
12, 12, 13, 13, 13, 14, 14, 14, 14, 14, 14, 15 %; no Assumed_Derate_Pct.
- **Sep 2026 (historical)**: T-01 history FH 310, FC 160 → ratio 1.9375; derate actual 14 %
  - ratio weight (1.9375 − 1.5)/0.5 = 0.875; 10 %: 130 − 0.875 × 20 = 112.50; 15 %: 120 − 0.875 × 18 = 104.25
  - derate weight (14 − 10)/5 = 0.8 → R = 112.50 − 0.8 × 8.25 = 105.90; accrual 105.90 × 310 = **32,829.00**, HISTORICAL
- **Nov 2026 (projected)**: engine FH 300, FC 150 → ratio 2.00; derate = mean of last 12 = 162/12 = 13.5 %
  - ratio on point 2.0 → 10 %: 110.00; 15 %: 102.00; weight (13.5 − 10)/5 = 0.7
  - R = 110.00 − 0.7 × 8.00 = 104.40; accrual 104.40 × 300 = **31,320.00**, PROJECTED

## Example 2 — mid-month As_Of_Date, assumed derate outside the table
As_Of_Date 2026-10-15 (Config) → normalised 2026-10-31 by the engine → Oct historical.
CONFIRM point below if the raw date should be used instead, in which case Oct is projected
(Oct-15 < Oct-31). ESN E-902 newly delivered, no history; Assumed_Derate_Pct 18 %.
- Every month PROJECTED. Projected FH 280, FC 200 → ratio 1.40 → clamp 1.5.
- derate 18 % → resolver returns 18; rate method clamps to 15 % → R = (1.5, 15 %) = **120.00 /FH**
- accrual 120.00 × 280 = **33,600.00**, PROJECTED, line derate = 18 (actual input recorded).

## Example 3 — missing historical month
As_Of_Date 2026-10-31; T-01 has no Historic_Utilization row for 2026-06. Projected June FH 290,
FC 150 → used, `source = PROJECTED`, warning "missing history 2026-06".

## CONFIRM
- CONFIRM: `Historic_Utilization` sheet and columns (not yet in FINANCIAL_PLAN.md — coordinator to add).
- CONFIRM: As_Of month counted as historical (engine normalises to month end) vs raw date.
- CONFIRM: engines without own history inherit the installed tail's FH/FC 1:1 (no engine-specific
  ferry/APU differences).
- CONFIRM: last-12-month derate average = simple mean (vs FH-weighted).
- CONFIRM: missing historical month falls back to projection (vs 0 / error).
