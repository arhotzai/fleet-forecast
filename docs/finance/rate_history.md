# Data rule — Rate_History precedence

Schema v0.2 §5.4. Used by every MR and EOL rate. All numbers fictional.

## Description
The contract gives a starting rate and an escalation rule, but the rates actually billed can
differ: the lessor rounds an escalated rate, an amendment changes it, a true-up resets it. Rate_History
records the rates that actually applied, each from a date. For any month the latest recorded rate
on or before that month wins; after the last record, the contract's escalation continues from that
recorded rate. Without any record, the contract rate and escalation apply as before.

## Inputs
| Field | Sheet.Column | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Lease_ID, Event_ID, Unit_ID | `Rate_History` (key) | text | — | yes / yes / no | Unit_ID blank = matches the Lease_Events row with blank Unit_ID |
| Effective_From | `Rate_History` (key) | date | — | yes | — |
| Period_No | `Rate_History.Period_No` | int or blank | — | no | blank = any period |
| Rate | `Rate_History.Rate` | number ≥ 0 | currency / Basis unit | one of Rate / Rate_Table_ID | — |
| Rate_Table_ID | `Rate_History.Rate_Table_ID` | text → `Rate_Tables` | — | one of | — |
| Basis, Currency | `Rate_History` | must equal the governing Lease_Events row / lease | — | no | from Lease_Events / Leases |
| Reason | `Rate_History.Reason` | Contract / Escalation / True-up / Amendment | — | no | Contract |
| Source | `Rate_History.Source` | Invoice / Letter / Calculated | — | no | — |
| Contract terms | `Lease_Events`: Method, Rate, Rate_Table_ID, Rate_Start_Date, Escalation_Pct, Escalation_Date, Adjustment_* | see rate_*.md, escalation.md | — | yes | — |

## Formula (per lease × event × unit, per month slice s of `lease_periods.md`)
Let `d` = slice start = max(M₁, period start, Delivery_Date); p = the slice's period; G = the
governing Lease_Events row for p (lease_periods.md step 5); Dₙ = G.Escalation_Date + n years.
1. **Candidates**: Rate_History rows for the key with Period_No blank or = p, and Effective_From
   E ≤ d. Rows failing validation (below) are excluded.
2. **None** (before the first row, or no rows) → contract: base = G.Rate (FLAT) or table lookup on
   G.Rate_Table_ID; factor = escalation.md from G.Rate_Start_Date. Unchanged behaviour.
3. **Latest row H** (max E). Escalation continues from H:
   `k_H = #{Dₙ : E_H < Dₙ ≤ d}`, `factor_H = (1 + G.Escalation_Pct/100)^k_H`.
   (A row dated exactly on an escalation date already includes that escalation: strict `<`.)
   a. H.Rate_Table_ID set → base = lookup in that table with G.Method at the slice's ratio/derate
      (clamp rules of the method); table values are in E_H money. `rate = base × factor_H`.
   b. H.Rate set and G.Method = FLAT → `rate = H.Rate × factor_H`.
   c. H.Rate set, G.Method table-based, G.Adjustment_Method = ANNUAL_TRUE_UP → H.Rate is the
      **billed provisional rate** of the contract year containing E_H: it applies (× factor_H) only
      until the day before the next Adjustment_Date; after that, step 3 looks at earlier rows with
      a Rate_Table_ID or falls back to step 2 (projected provisional per the true-up spec).
   d. H.Rate set, G.Method table-based, no true-up → warning "table-based event needs
      Rate_Table_ID; record billed amounts in MR_Ledger"; row ignored (step 1).
   e. Both Rate and Rate_Table_ID set → G.Method decides (FLAT uses Rate, table methods use the
      table); warning.
4. **Mid-month Effective_From** (E between M₁ and Mₑ, not a period start) applies from the next
   month (same convention as escalation). A row dated on a period start applies to that slice.
5. **EOL rows**: the rate "escalated to the EOL year" = steps 1–3 evaluated with d = Redelivery_Date.
6. **True-up** (adjustment_ANNUAL_TRUE_UP.md, generalised): for each month m of the contract year,
   `billed_m` = the rate used for the accrual (from step 3c if a row exists, else the computed
   provisional × factor). `ADJ = round(Σ_m (R_act × factor_m − billed_m) × units_m, 2)` where
   factor_m is the escalation of the table that produced R_act. If `MR_Ledger` holds an
   Adjustment row dated in the adjustment month, the ledger amount replaces ADJ (actual wins).
7. Rates full precision; amounts rounded 2 dp half-up per line.

## Validation
- Basis or Currency ≠ governing row / lease → error, row excluded.
- No Lease_Events row for the key → warning, row excluded.
- Effective_From outside its Period_No's [Period_Start, Period_End], or outside
  [Delivery_Date, Redelivery_Date] when Period_No blank → **C07** warning (row still used; a row
  dated before delivery governs from delivery; one dated after redelivery is never reached).
- Period_No that does not exist on the lease → C07 warning, row excluded.
- Duplicate key → error.

## Worked examples
**Example 1 — FLAT, history wins, escalation continues after the last row (acceptance).**
L-APU-01 / FH / APU2029, contract 38.00 /FH, Rate_Start 2025-01-01, 3 % on 2026-01-01 (yearly).
Rate_History: (2026-01-01, 39.20, Escalation, Invoice), (2026-07-01, 40.00, Amendment, Letter).
| Month | row H | k_H | rate /FH | note |
|---|---|---|---|---|
| 2025-06 | none | k = 0 (contract) | **38.00** | step 2 |
| 2026-03 | 2026-01-01 | 0 | **39.20** | contract would give 39.14 |
| 2026-09 | 2026-07-01 | 0 | **40.00** | |
| 2027-02 | 2026-07-01 | 1 (2027-01-01) | **41.20** | 150 FH → accrual **6,180.00** |
| 2028-02 | 2026-07-01 | 2 | **42.436** | |
| 2029-02 (Period 2, blank-Period row) | 2026-07-01 | 3 | **43.70908** | 120 FH → **5,245.09** |

**Example 2 — table switch, inside then outside the table.** L-CBP-01 / FC / EN10155,
RATIO_CURVE on RT-V25-CURVE {1.2: 125, 1.5: 110, 2.0: 98, 2.5: 92} per FH, Rate_Start 2023-11-01,
3 % on 2024-11-01. Rate_History: (2026-11-01, Rate_Table_ID RT-V25-CURVE-B, Amendment) with
RT-V25-CURVE-B {1.2: 120, 1.5: 106, 2.0: 95, 2.5: 89}.
- **2026-09 (no row ≤ d → contract, inside table)**: FH 275.74, FC 186.54, r = 1.478182;
  weight (r − 1.2)/0.3 = 0.927272; R = 125 − 0.927272 × 15 = 111.090919; k = 2 (2024-11-01,
  2025-11-01), factor 1.0609 → rate 117.856356; accrual 117.856356 × 275.74 = **32,497.71**
- **2027-03 (row H, outside table)**: ratio 2.80 → clamp 2.5 → 89.00; k_H = 0 → **89.00 /FH**;
  250 FH → **22,250.00**
- **2027-12**: k_H = 1 (2027-11-01) → 89.00 × 1.03 = **91.67 /FH**; 250 FH → **22,917.50**

**Example 3 — billed provisional rate and true-up.** Standalone fixture using
adjustment_ANNUAL_TRUE_UP.md Example 1 (table {1.0: 320, 1.5: 280, 2.0: 250} per FH, no escalation,
Adjustment_Date 2026-01-01). Computed provisional would be 274.00. Rate_History (2025-01-01,
275.00, True-up, Invoice).
- 2025 accruals use 275.00 × 300 FH = 82,500.00 /month; year 990,000.00
- R_act (ratio 1.80) = 262.00; ADJ = (262.00 − 275.00) × 3,600 = **−46,800.00 → ADJ_CREDIT** (2026-01)
  (without the row: −43,200.00)
- 2026: the 275.00 row expired at 2025-12-31 (step 3c) → provisional = 262.00 (computed).

## CONFIRM
- CONFIRM: a recorded rate dated exactly on an escalation date already includes that escalation.
- CONFIRM: mid-month Effective_From applies from the next month (vs day-prorated).
- CONFIRM: Rate-only history on a ratio/derate event is accepted only as a true-up provisional
  rate (valid for one contract year); otherwise billed amounts go to MR_Ledger.
- CONFIRM: a new rate table from an amendment is in Effective_From money (escalation restarts
  counting from that date on the original anniversary schedule).
