# Escalation (applies on top of every RATE method, and to rent)

Not a registry method — a shared helper `escalation_factor(row, date)`. All numbers fictional.

## Description
Quoted rates are in the money of `Rate_Start_Date`. Every year, on the escalation date, the rate
goes up by `Escalation_Pct`, compounding on the previous year's rate. The same factor multiplies a
FLAT rate or every cell of a rate table. Rent uses the same rule with `Rent_Escalation_Pct`,
`Rent_Escalation_Date` and `Delivery_Date` as base.

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Rate_Start_Date | `Lease_Events` | date | — | yes | Delivery_Date |
| Escalation_Pct | `Lease_Events` | number | % per year | no | 0 |
| Escalation_Date | `Lease_Events` | date | — | no | Rate_Start_Date + 1 year (anniversary) |
| escalation_timing | `Params` JSON | choice FROM_MONTH_START / NEXT_MONTH | — | no | FROM_MONTH_START |

"Anniversary or 1 Jan" is the user's choice simply by what they enter as Escalation_Date
(e.g. 2026-01-01 vs 2026-03-15).

## Formula
1. Escalation dates: Dₙ = Escalation_Date + n years, n = 0, 1, 2 … (29 Feb → 28 Feb in non-leap
   years). Only dates strictly after Rate_Start_Date count.
2. For a month M (first day M₁): **k = number of Dₙ with Rate_Start_Date < Dₙ ≤ M₁**.
   Effect: an escalation dated the 1st applies to that whole month; a mid-month date takes effect
   from the next month (no day-proration inside a month).
3. `factor = (1 + Escalation_Pct/100)^k` — compounding.
4. `escalated_rate = base_rate × factor`; full precision, amounts rounded 2 dp downstream.
5. For a one-off date (EOL at Redelivery_Date, true-up at Adjustment_Date) use the same rule with
   that date in place of M₁: k = count of Dₙ ≤ that date.
6. Months before Rate_Start_Date: k = 0 (no de-escalation).

## Edge cases
- Escalation_Pct = 0 or blank → factor 1. Negative % → allowed (de-escalation), warn.
- Escalation_Date before Rate_Start_Date → its earlier repeats are ignored (step 1).
- Escalation_Date blank but Escalation_Pct > 0 → anniversary of Rate_Start_Date.

## Worked examples
**Example 1 — 1 January escalation, month by month.** Base 250.00 /FH, Rate_Start_Date
2024-01-01, Escalation_Pct 3 %, Escalation_Date 2025-01-01.
| Month | Dates passed (≤ month start) | k | factor | rate /FH |
|---|---|---|---|---|
| 2024-11 | — | 0 | 1.000000 | 250.000 |
| 2024-12 | — | 0 | 1.000000 | 250.000 |
| 2025-01 | 2025-01-01 | 1 | 1.030000 | 257.500 |
| 2025-02 | 2025-01-01 | 1 | 1.030000 | 257.500 |
| 2025-12 | 2025-01-01 | 1 | 1.030000 | 257.500 |
| 2026-01 | +2026-01-01 | 2 | 1.060900 | 265.225 |
With 300 FH in 2026-01: accrual = 265.225 × 300 = 79,567.50.

**Example 2 — mid-month anniversary.** Base 100.00 /FC, Rate_Start_Date 2023-07-15,
Escalation_Pct 4 %, Escalation_Date 2024-07-15.
| Month | Month start | k | factor | rate /FC |
|---|---|---|---|---|
| 2024-06 | 2024-06-01 | 0 | 1.0000 | 100.00 |
| 2024-07 | 2024-07-01 (< 07-15) | 0 | 1.0000 | 100.00 |
| 2024-08 | 2024-08-01 | 1 | 1.0400 | 104.00 |
| 2025-07 | 2025-07-01 (< 07-15) | 1 | 1.0400 | 104.00 |
| 2025-08 | 2025-08-01 | 2 | 1.0816 | 108.16 |

**Example 3 — one-off date (EOL).** Base 90.00 /FC, Rate_Start_Date 2022-01-01, 3 %,
Escalation_Date 2023-01-01, Redelivery_Date 2027-06-30.
- dates ≤ 2027-06-30: 2023-, 2024-, 2025-, 2026-, 2027-01-01 → k = 5
- factor = 1.03^5 = 1.159274; rate = 90.00 × 1.159274 = 104.334667 /FC

## CONFIRM
- CONFIRM: compounding (default) vs simple (1 + k·e) escalation.
- CONFIRM: mid-month escalation date takes effect from the next month (default) vs day-prorated
  within the month (`escalation_timing` could add a PRORATE option).
- CONFIRM: escalated rate rounded to 2 dp each year (some lessors publish rounded annual rates);
  default no rounding.
- CONFIRM: escalation index — fixed % only in phase 1; some contracts use a published index or a
  cap/floor on the index.
