# RATE method — FLAT

Registry id: `FLAT` · category `RATE` · all numbers below are fictional.

## Description
The simplest rate: one fixed amount per unit of use (per FH, per FC, per month or per APU hour),
regardless of how the asset is flown. The quoted rate is in `Rate_Start_Date` money; escalation
(see `escalation.md`) is applied on top. The payment mechanism (MR / EOL) multiplies it by units.

## Inputs (form fields)
| Field | Source column | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Rate | `Lease_Events.Rate` | number ≥ 0 | currency per Basis unit | yes | — |
| Basis | `Lease_Events.Basis` | choice FH / FC / MONTH / APU_HR | — | yes | — |
| Rate_Start_Date | `Lease_Events.Rate_Start_Date` | date | — | yes | Delivery_Date |
| Escalation_Pct / Escalation_Date | `Lease_Events` | number % / date | — | no | 0 / anniversary of Rate_Start_Date |

`Rate_Table_ID` must be blank. If it is set, the row is invalid for FLAT (validation warning; the
method still uses `Rate`).

## Formula
1. `base_rate = Rate`.
2. `rate_m = base_rate × escalation_factor(m)` (factor from `escalation.md`).
3. The method returns `rate_m`; it does not depend on ratio or derate. The cash-flow line still
   records `ratio` and `derate` for information when they are available.
4. Rounding: rate kept at full precision; the money amount produced by the payment mechanism is
   rounded to 2 decimals per cash-flow line (half-up).

## Edge cases
- `Rate` blank → row invalid; no output for that row, one validation issue.
- `Rate` = 0 → valid; produces zero accrual lines (useful to track a non-paying event).
- Zero FH/FC month → rate still defined; amount = 0 because units = 0.
- Negative `Rate` → rejected by validation.
- No table, so there is no "outside the table" case; ratio/derate never clamp.

## Worked examples
**Example 1 — FH basis, no escalation.**
Rate 250.00 /FH, Escalation_Pct 0. Month FH = 400, FC = 180 (ratio 2.22, ignored).
- base_rate = 250.00; factor = 1.000000; rate_m = 250.00
- amount (MR accrual) = 250.00 × 400 = **100,000.00**

**Example 2 — MONTH basis with one escalation passed.**
Rate 12,000.00 /month, Rate_Start_Date 2025-01-01, Escalation_Pct 3%, Escalation_Date 2026-01-01.
Month = 2026-05 (k = 1, one escalation date 2026-01-01 passed).
- factor = 1.03^1 = 1.030000; rate_m = 12,000.00 × 1.03 = 12,360.00
- units = 1 (full month) → amount = **12,360.00**

**Example 3 — zero-utilisation month (aircraft in storage).** Rate 90.00 /FC, FC = 0.
- rate_m = 90.00; amount = 90.00 × 0 = **0.00** (a line is still written with units 0).

## CONFIRM
- CONFIRM: a MONTH-basis rate is charged even when the asset does not fly (storage, AOG). Default yes.
- CONFIRM: rounding to 2 decimals per monthly line (not per invoice total).
