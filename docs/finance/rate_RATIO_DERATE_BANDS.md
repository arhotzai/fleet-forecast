# RATE method — RATIO_DERATE_BANDS

Registry id: `RATIO_DERATE_BANDS` · category `RATE` · all numbers fictional.

## Description
Engine reserve rates often depend on both flight length (FH:FC ratio) and how hard the engine is
pushed at take-off (derate %: more derate = less wear = lower rate). Here derate is grouped into
bands (e.g. 0–10 %, 10–15 %, 15 %+). Each month the band containing the actual derate is picked —
no blending between bands — then the rate is interpolated on the ratio inside that band's column.
Both axes clamp at the table edges.

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Rate_Table_ID | `Lease_Events` | text → `Rate_Tables` | — | yes | — |
| Table rows | `Rate_Tables.Ratio, Derate (band from), Derate_To (band to), Rate` | numbers | ratio, %, %, currency/unit | yes | — |
| Basis | `Lease_Events.Basis` | FH / FC / MONTH / APU_HR | — | yes | — |
| Monthly derate | `Derate` sheet (see `historical_vs_projected.md`) | number | % | no | — |
| default_derate | `Params` JSON | number | % | no | lower bound of the lowest band |
| Rate_Start_Date, Escalation_* | `Lease_Events` | see `escalation.md` | — | yes / no | — |

## Formula
1. Ratio `r = FH_m / FC_m` (FC = 0 rules as in `rate_RATIO_CURVE.md`).
2. Derate `d` for the month (actual, assumed, average or default_derate — see historical spec).
3. **Pick band**: bands are [Derate, Derate_To) — lower bound inclusive, upper exclusive; the
   highest band includes its upper bound. If d < lowest lower bound → lowest band; if d ≥ highest
   upper bound → highest band (clamp). If d falls in a gap between bands → the band with the
   nearest bound (ties → lower band).
4. **Interpolate on ratio** inside that band's points exactly as RATIO_CURVE steps 2–4 (clamp).
5. `rate_m = R × escalation_factor(m)`. Line records `ratio = r`, `derate = d`.

## Edge cases
- Overlapping bands → validation error. A band with a single ratio point → that rate for any ratio.
- Bands may have different ratio points; each band interpolates on its own points.
- No derate data and no default → lowest band, note "derate assumed".
- Zero-flying month → amount 0 (units 0).

## Table used in the examples (per FH)
| Band (Derate → Derate_To) | Ratio 1.5 | Ratio 2.0 |
|---|---|---|
| 0 → 10 % | 140.00 | 120.00 |
| 10 → 15 % | 130.00 | 110.00 |
| 15 → 25 % | 120.00 | 102.00 |

## Worked examples
**Example 1 — inside.** Ratio 1.8 (FH 360, FC 200), derate 12 %.
- band: 10 ≤ 12 < 15 → band 10–15 %
- weight = (1.8 − 1.5) / (2.0 − 1.5) = 0.3 / 0.5 = 0.6
- R = 130.00 + 0.6 × (110.00 − 130.00) = 130.00 − 12.00 = **118.00 /FH**
- accrual = 118.00 × 360 = **42,480.00**

**Example 2 — outside on both axes.** Ratio 1.2 (FH 240, FC 200), derate 30 %.
- derate 30 ≥ 25 → highest band 15–25 % (clamp)
- ratio 1.2 ≤ 1.5 → R = 120.00 (clamp) → **120.00 /FH**
- accrual = 120.00 × 240 = **28,800.00**

**Example 3 — on a band boundary.** Ratio 2.0, derate exactly 10 %.
- 10 is the lower bound of 10–15 % (inclusive) → band 10–15 %; ratio 2.0 on point → **110.00 /FH**

**Example 4 — below the lowest band.** Ratio 1.75, derate −2 % (input error / flex take-off off)
→ clamp to band 0–10 %; weight 0.5; R = 140.00 + 0.5 × (−20.00) = **130.00 /FH**.

## CONFIRM
- CONFIRM: band boundary rule — lower inclusive / upper exclusive (some contracts say "up to and
  including 10 %").
- CONFIRM: derate measured per month vs averaged over the contract year (annual true-up variant).
- CONFIRM: derate source — engine-reported average take-off derate per month (vs per flight).
