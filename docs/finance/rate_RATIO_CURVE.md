# RATE method — RATIO_CURVE (FH:FC ratio, 1-D)

Registry id: `RATIO_CURVE` · category `RATE` · all numbers fictional.

## Description
The rate depends on how long the average flight is. The lessor quotes rates at a few FH:FC ratio
points (short sectors wear engines faster per hour, so the per-FH rate is higher at low ratios).
Each month the actual ratio is computed and the rate is read off the curve by straight-line
interpolation between the two nearest points. Outside the table the nearest edge rate is used
(clamp) — never extrapolated.

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Rate_Table_ID | `Lease_Events` | text → `Rate_Tables` | — | yes | — |
| Table rows | `Rate_Tables.Ratio`, `.Rate` (Derate blank) | number pairs, ≥ 1 row | ratio / currency per Basis unit | yes | — |
| Basis | `Lease_Events.Basis` | FH / FC / MONTH / APU_HR | — | yes | — |
| Rate_Start_Date, Escalation_* | `Lease_Events` | see `escalation.md` | — | yes / no | — |
| default_ratio | `Params` JSON | number | FH/FC | no | first table point's ratio |

## Formula
1. **Monthly ratio** `r = FH_m / FC_m` of the unit for that month (HISTORICAL or PROJECTED per
   `historical_vs_projected.md`). Use full precision.
2. **Sort** table points by Ratio: (r₁,R₁) < … < (rₙ,Rₙ). Duplicate ratios → validation error.
3. **Clamp**: if r ≤ r₁ → R = R₁; if r ≥ rₙ → R = Rₙ. Only one point → that rate always.
4. **Interpolate** otherwise: find i with rᵢ ≤ r < rᵢ₊₁;
   `R = Rᵢ + (r − rᵢ) / (rᵢ₊₁ − rᵢ) × (Rᵢ₊₁ − Rᵢ)`.
5. `rate_m = R × escalation_factor(m)` (table values are in Rate_Start_Date money).
6. No rounding of rate; amount rounded 2 dp by the payment mechanism. Line records `ratio = r`.

## Edge cases
- **FC = 0 and FH = 0** (no flying): units are 0 so amount is 0; report rate at the previous
  month's ratio (or default_ratio) for information.
- **FC = 0 but FH > 0** (data error / ferry hours only): ratio undefined → use previous month's
  ratio for the same unit, else `default_ratio`; note "ratio undefined" on the line.
- Missing table or empty table → row invalid, no output, one validation issue.
- Partial months (lease start/end mid-month): ratio uses the whole month's FH/FC (the ratio is the
  same for any slice of the month); only units are prorated.

## Table used in the examples (per FH, 2025-01-01 money, no escalation)
| Ratio | 1.0 | 1.5 | 2.0 | 3.0 |
|---|---|---|---|---|
| Rate | 320.00 | 280.00 | 250.00 | 220.00 |

## Worked examples
**Example 1 — inside the table.** FH 350, FC 200.
- r = 350 / 200 = 1.75 → between 1.5 and 2.0
- weight = (1.75 − 1.5) / (2.0 − 1.5) = 0.25 / 0.5 = 0.5
- R = 280.00 + 0.5 × (250.00 − 280.00) = 280.00 − 15.00 = **265.00 /FH**
- MR accrual = 265.00 × 350 = **92,750.00**

**Example 2 — above the table (clamp).** FH 360, FC 100.
- r = 3.60 ≥ 3.0 → R = **220.00 /FH** (no extrapolation; slope would have given 190.00)
- accrual = 220.00 × 360 = **79,200.00**

**Example 3 — below the table (clamp).** FH 240, FC 300.
- r = 0.80 ≤ 1.0 → R = **320.00 /FH**; accrual = 320.00 × 240 = **76,800.00**

**Example 4 — exactly on a point.** FH 300, FC 150 → r = 2.00 → R = **250.00 /FH**.

## CONFIRM
- CONFIRM: ratio measured per month. Many contracts measure it per contract year with a provisional
  rate and true-up — that is handled by `adjustment_ANNUAL_TRUE_UP.md`, not here.
- CONFIRM: aircraft-level vs engine-level FH/FC for the ratio (default: the unit the row is for;
  engines inherit the tail's FH/FC unless they have their own history).
- CONFIRM: fallback ratio when FC = 0 (previous month, else default_ratio).
