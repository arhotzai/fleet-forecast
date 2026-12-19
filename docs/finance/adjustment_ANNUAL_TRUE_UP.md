# ADJUSTMENT method — ANNUAL_TRUE_UP

Registry id: `ANNUAL_TRUE_UP` · category `ADJUSTMENT` · used with a ratio/derate RATE method on an
MR row (`Lease_Events.Adjustment_Method`). All numbers fictional.

## Description
The ratio and derate for a contract year are only known at year end. So during the year the lessee
pays a provisional rate based on last year's average ratio/derate. At each adjustment date the year
is recomputed with that year's actual average; the difference × units flown is invoiced
(ADJ_DEBIT, lessee pays more) or credited (ADJ_CREDIT, lessee overpaid).

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Adjustment_Method | `Lease_Events` | text = ANNUAL_TRUE_UP | — | yes | — |
| Adjustment_Date | `Lease_Events` | date, repeats yearly | — | yes | — |
| RATE method + table | `Lease_Events`, `Rate_Tables` | RATIO_CURVE / _BANDS / _POINTS | — | yes | — |
| initial_ratio | `Params` JSON | number | FH/FC | no | see edge cases |
| initial_derate | `Params` JSON | number | % | no | method default_derate |
| adj_to_reserve | `Params` JSON | bool | — | no | true (adjustment changes MR balance) |

## Formula
1. **Contract year** Yₙ = the 12 months ending the month before the n-th Adjustment_Date
   (Adjustment_Date 2026-01-01 → Jan–Dec 2025), clipped to the lease window.
2. **Year averages**: ratio = ΣFH / ΣFC over the year's months (lease-fraction-weighted units);
   derate = simple mean of the monthly derate values.
3. **Provisional rate** for Yₙ: `R_prov = rate_method(ratio(Yₙ₋₁), derate(Yₙ₋₁))` (clamped,
   unescalated). Every MR_ACCRUAL month in Yₙ uses `R_prov × factor_m × units_m` — the monthly
   ratio is NOT used when this adjustment is active.
4. **Actual rate** at the adjustment date: `R_act = rate_method(ratio(Yₙ), derate(Yₙ))`.
5. `ADJ = Σ_m (R_act − R_prov) × factor_m × units_m` over Yₙ's months (escalation per month).
   Round 2 dp. ADJ > 0 → `ADJ_DEBIT`; ADJ < 0 → `ADJ_CREDIT`; 0 → no line.
6. The line is dated the LAST month of the contract year Yₙ (the month before the Adjustment_Date's
   month: Adjustment_Date 2027-01-01 → year Jan–Dec 2026 → line dated December 2026), on the year's
   full utilisation including that last month. When that month has no utilisation entered yet the
   line uses the estimate (marked "Estimate · no utilisation entered"; the note says how many months
   of the year are projected) and is re-done when the actual utilisation arrives. With adj_to_reserve
   it is added to the event's MR balance (so a later claim includes it).
7a. The adjusted rate (escalated by the next year's escalation) is the rate charged from the
   Adjustment_Date (1 Jan 2027 in the example), unless a newer Rate_History row exists.
7. Next year's provisional = this year's actual average ratio/derate.

## Edge cases
- First contract year (no previous year in the lease): use the asset's previous 12 months of
  history if they exist, else initial_ratio/initial_derate, else the first month's ratio.
- Lease ends mid-year: a final true-up for the partial year at Redelivery_Date.
- Adjustment_Date = the rate's first day (e.g. Rate_Start_Date = Adjustment_Date = 2026-01-01): the
  first year is Jan–Dec 2026, its adjustment is dated December 2026, the adjusted rate applies from
  1 Jan 2027.
- Projected MR (no utilisation projection for the unit/aircraft): the average of the last 12 months of
  actual utilisation is used, so every year to redelivery is adjusted; shop visits / claims still need
  a current status.
- Year with ΣFC = 0 → no true-up; provisional carried forward.
- Projected years: provisional and actual both from projected data — usually a small or zero ADJ.

## Example 1 — inside table, credit (RATIO_CURVE per FH, no escalation)
Table {1.0: 320.00, 1.5: 280.00, 2.0: 250.00}. Adjustment_Date 2026-01-01 → year Jan–Dec 2025.
- 2024 average ratio 1.60 → R_prov = 280.00 + (0.1/0.5) × (250.00 − 280.00) = 280.00 − 6.00 = 274.00
- 2025 accruals: 300 FH/month × 274.00 = 82,200.00/month; year total 986,400.00
- 2025 actual: ΣFH 3,600, ΣFC 2,000 → ratio 1.80 → R_act = 280.00 + 0.6 × (−30.00) = 262.00
- ADJ = (262.00 − 274.00) × 3,600 = −12.00 × 3,600 = **−43,200.00 → ADJ_CREDIT** (dated 2025-12)
- check: actual-rate total 262.00 × 3,600 = 943,200.00; 943,200.00 − 986,400.00 = −43,200.00
- 2026 provisional = rate at 1.80 = 262.00.

## Example 2 — outside table, debit, escalation mid-year
Same table; Rate_Start_Date 2024-01-01, Escalation 2 %, Escalation_Date 2025-07-01. 250 FH/month.
- 2024 average ratio 2.20 > 2.0 → clamp → R_prov = 250.00
- 2025 actual: ΣFH 3,000, ΣFC 2,500 → ratio 1.20 → R_act = 320.00 + (0.2/0.5) × (280.00 − 320.00)
  = 320.00 − 16.00 = 304.00; difference 54.00 /FH
- Jan–Jun (k = 0, factor 1.00): 54.00 × 1.00 × 1,500 FH = 81,000.00
- Jul–Dec (k = 1, factor 1.02): 54.00 × 1.02 × 1,500 FH = 82,620.00
- ADJ = 81,000.00 + 82,620.00 = **+163,620.00 → ADJ_DEBIT** (dated 2025-12)

## CONFIRM
- CONFIRM: contract year = 12 months before the Adjustment_Date (vs the year starting on it).
- CONFIRM: year ratio = ΣFH / ΣFC (default) vs mean of monthly ratios; derate = simple mean vs
  FH-weighted mean.
- CONFIRM: provisional = previous year's actual (vs a fixed contractual assumed ratio).
- CONFIRM: adjustment amounts go into the MR reserve balance (default) vs straight cash.
- CONFIRM: final partial-year true-up at redelivery.
