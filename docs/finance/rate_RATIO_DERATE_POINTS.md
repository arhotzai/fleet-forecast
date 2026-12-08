# RATE method — RATIO_DERATE_POINTS (bilinear)

Registry id: `RATIO_DERATE_POINTS` · category `RATE` · all numbers fictional.

## Description
Like the band method, but derate is quoted at exact points (e.g. 10 %, 15 %, 20 %) and the rate is
blended smoothly between them. First interpolate on the FH:FC ratio inside each of the two derate
columns that bracket the actual derate, then interpolate between those two results on derate.
Both axes clamp at the table edges — never extrapolated.

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Rate_Table_ID | `Lease_Events` | text → `Rate_Tables` | — | yes | — |
| Table rows | `Rate_Tables.Ratio, Derate (point), Rate` (Derate_To blank) | numbers | ratio, %, currency/unit | yes | — |
| Basis | `Lease_Events.Basis` | FH / FC / MONTH / APU_HR | — | yes | — |
| Monthly derate | `Derate` sheet | number | % | no | — |
| default_derate | `Params` JSON | number | % | no | lowest derate point |
| Rate_Start_Date, Escalation_* | `Lease_Events` | see `escalation.md` | — | yes / no | — |

## Formula
1. Ratio `r = FH_m / FC_m` (FC = 0 rules as in `rate_RATIO_CURVE.md`); derate `d` for the month.
2. Derate points sorted d₁ < … < dₖ. **Clamp derate**: d' = min(max(d, d₁), dₖ).
3. Find bracketing columns dⱼ ≤ d' ≤ dⱼ₊₁ (if d' equals a point, or k = 1, use that single column).
4. **Ratio step** in each bracketing column: Rⱼ(r), Rⱼ₊₁(r) by 1-D interpolation with ratio clamp
   (RATIO_CURVE steps 2–4, each column on its own ratio points).
5. **Derate step**: `R = Rⱼ + (d' − dⱼ) / (dⱼ₊₁ − dⱼ) × (Rⱼ₊₁ − Rⱼ)`.
6. `rate_m = R × escalation_factor(m)`. No intermediate rounding. Line records actual `r`, `d`.

## Edge cases
- Columns with different ratio points are allowed (each interpolates on its own points).
- Missing cell in a rectangular grid is not required — only each column must have ≥ 1 point.
- Duplicate (Ratio, Derate) pair → validation error.
- No derate data → default_derate (see `historical_vs_projected.md`), note "derate assumed".

## Table used in the examples (per FH)
| Ratio \ Derate | 10 % | 15 % |
|---|---|---|
| 1.5 | 130.00 | 120.00 |
| 2.0 | 110.00 | 102.00 |

## Worked examples
**Example 1 — inside (acceptance test).** Ratio points 1.5/2.0, derate points 10%/15%,
rates (1.5,10%)=130, (1.5,15%)=120, (2.0,10%)=110, (2.0,15%)=102; actual ratio 1.8, derate 12%.
- ratio weight = (1.8 − 1.5) / (2.0 − 1.5) = 0.3 / 0.5 = 0.6
- 10 % column: 130 + 0.6 × (110 − 130) = 130 − 12.00 = **118.00**
- 15 % column: 120 + 0.6 × (102 − 120) = 120 − 10.80 = **109.20**
- derate weight = (12 − 10) / (15 − 10) = 2 / 5 = 0.4
- R = 118.00 + 0.4 × (109.20 − 118.00) = 118.00 − 3.52 = **114.48 /FH**
- with 400 FH in the month: accrual = 114.48 × 400 = **45,792.00**

**Example 2 — clamping on both axes.** Ratio 2.4, derate 8 %.
- derate 8 < 10 → d' = 10 % (single column)
- ratio 2.4 > 2.0 → use ratio 2.0 → R = **110.00 /FH**

**Example 3 — clamp on derate only.** Ratio 1.8, derate 20 %.
- d' = 15 % → single column 15 %: 120 + 0.6 × (102 − 120) = **109.20 /FH**

**Example 4 — clamp on ratio only.** Ratio 1.2, derate 12 %.
- ratio clamps to 1.5 → 10 %: 130.00; 15 %: 120.00
- derate weight 0.4 → R = 130.00 + 0.4 × (120.00 − 130.00) = 130.00 − 4.00 = **126.00 /FH**

## CONFIRM
- CONFIRM: order of interpolation (ratio first, then derate). For a full rectangular grid bilinear
  interpolation gives the same result either way; it differs only when columns have different
  ratio points.
- CONFIRM: derate measured per month vs contract-year average (true-up variant).
