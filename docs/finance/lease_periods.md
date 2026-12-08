# Contract structure — Leases header + Lease_Periods

Schema v0.2 §5.4. Data rule used by RENT, MR and EOL. All numbers fictional.

## Description
A lease can change during its life. Period 1 is the original term. Period 2, 3 … can be an
extension (the lease runs longer) or an amendment (same lease, new terms from a date). Each period
has its own monthly rent and rent escalation, and each maintenance-reserve event can have different
rates per period. The reserve balance belongs to the lease, not to the period, so it carries over.

## Inputs
| Field | Sheet.Column | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Lease_ID | `Leases.Lease_ID`, `Lease_Periods.Lease_ID` | text | — | yes | — |
| Delivery_Date / Redelivery_Date | `Leases` | date | — | yes | — |
| Currency (lease) | `Leases.Currency` | text | — | no | Config Base_Currency |
| Period_No | `Lease_Periods.Period_No` | int ≥ 1 | — | yes | — |
| Period_Start / Period_End | `Lease_Periods` | date, both inclusive | — | yes | — |
| Monthly_Rent | `Lease_Periods.Monthly_Rent` | number ≥ 0 | currency / month | yes | — |
| Currency (period) | `Lease_Periods.Currency` | text | — | no | lease Currency |
| Rent_Escalation_Pct | `Lease_Periods` | number | % / year | no | 0 |
| Rent_Escalation_Date | `Lease_Periods` | date (repeats yearly) | — | no | Period_Start + 1 year |
| Reason | `Lease_Periods.Reason` | Original / Extension / Amendment | — | no | Original (No 1), Extension (others) |
| Period_No (event) | `Lease_Events.Period_No` | int or blank | — | no | blank = all periods |
| Legacy rent | `Leases.Monthly_Rent`, `Rent_Escalation_Pct`, `Rent_Escalation_Date` | — | — | no | used only if no Lease_Periods rows |

## Formula
1. **Periods.** Rows of `Lease_Periods` for the lease, sorted by Period_No. If there are none:
   one implicit Period 1 = [Delivery_Date, Redelivery_Date] with the legacy rent columns of `Leases`.
2. **Validation (C06).** Period_No must be 1…n without holes (error). Period_Start ≤ Period_End
   (error). Overlap: Start(n+1) ≤ End(n) → error, no cash flows for the lease. Gap:
   Start(n+1) > End(n) + 1 day → warning; gap days are off-lease (no rent, no MR accrual).
   Header mismatch: Delivery_Date ≠ Start(1) or Redelivery_Date ≠ End(last) → warning; the periods
   win (lease window = [Start(1), End(last)]).
3. **Slices.** For each calendar month M (first day M₁, last day Mₑ, `dim` days) and each period p:
   `days_p = days of [max(M₁, Start_p), min(Mₑ, End_p)]` (0 if empty) and `f_p = days_p / dim`.
   A month that contains a period boundary produces one slice per period.
4. **Rent per slice.** `rent_full_p(M) = Monthly_Rent_p × (1 + Rent_Escalation_Pct_p/100)^k`, where
   k = number of escalation dates Dₙ = Rent_Escalation_Date_p + n years with
   `Period_Start_p < Dₙ ≤ M₁` (escalation.md rule: a mid-month date takes effect next month).
   Each period's rent is in its own Period_Start money; escalation does NOT carry over from the
   previous period. `RENT = round(rent_full_p(M) × f_p, 2)` half-up — one RENT line per slice,
   tagged with Period_No.
5. **MR / EOL terms per slice.** For each (Event_ID, Unit_ID): use the `Lease_Events` row whose
   Period_No = p; if none, the row with blank Period_No; if none, the event is not covered in
   that period (no accrual). Rate, escalation, cap and Reimbursable come from that row (and from
   `rate_history.md`, which takes precedence).
6. **MR accrual per slice.** `units_p = units_M × f_p` (units_M = FH, FC, APU hr or 1 for MONTH),
   `MR_ACCRUAL = round(rate_p(M) × units_p, 2)`. Each slice is a separate line (rounding per line).
7. **Balance carry-over.** One reserve balance per (Lease_ID, Event_ID, Unit_ID) across all
   periods. A period boundary never resets, pays out or retains the balance. Claims use the cap of
   the row governing the slice in which the visit date falls.
8. **EOL** is settled once, at the end of the last period, using the EOL row governing the last
   period (its Delivery_Condition, rate and direction). No EOL at intermediate boundaries.

## Edge cases
- No Lease_Periods and no legacy Monthly_Rent → no RENT lines (MR/EOL still run).
- Period currency ≠ lease currency → error (no FX in phase 1).
- Months outside [Start(1), End(last)] or inside a gap → no RENT/MR lines.
- Event dated before Delivery_Date (or in a gap) → no claim, note on the line.
- Event row exists only for Period 2 (MR starts at an amendment) → balance starts at 0 on
  Start(2) unless `MR_Opening_Balances` says otherwise.
- MR row in Period 1, EOL (or no row) in Period 2 for the same event → accrual stops; the balance
  stays claimable for a visit during the lease (Reimbursable/cap of the last MR row) and is retained
  by the lessor at final redelivery.
- Extension booked as a NEW Lease_ID (lessor issued a new agreement) → the old lease ends; carry the
  balance with an `MR_Opening_Balances` row on the new Lease_ID.

## Worked examples
**Example 1 — amendment inside the lease window, boundary month (rent).** L-PIE-01, header
2024-10-01 → 2030-10-25.
P1 2024-10-01 → 2027-03-14, 270,000.00, 2.5 %, Rent_Escalation_Date 2025-10-01.
P2 2027-03-15 → 2030-10-25 (Amendment), 255,000.00, 2.0 %, Rent_Escalation_Date 2028-03-15.
Month 2027-03 (dim 31):
- P1: f = 14/31; k: 2025-10-01, 2026-10-01 ≤ 2027-03-01 → k = 2; factor 1.025² = 1.050625;
  full = 270,000.00 × 1.050625 = 283,668.75; × 14/31 = 128,108.467742 → **128,108.47**
- P2: f = 17/31; k = 0 (first date 2028-03-15); 255,000.00 × 17/31 = 139,838.709677 → **139,838.71**
- Month total **267,947.18** (two RENT lines, Period_No 1 and 2)
- 2028-03: 2028-03-15 > 2028-03-01 → k = 0 → **255,000.00**; 2028-04: k = 1 → **260,100.00**
- 2030-10 (last month, f = 25/31): k = 3 (2028-, 2029-, 2030-03-15); 1.02³ = 1.061208;
  full 270,608.04 × 25/31 → **218,232.29**. 2030-11: outside → no line.

**Example 2 — MR across the boundary, period-specific rate, balance carried.** L-PIE-01 MLG_RH,
Basis FC. Row Period_No blank: 18.00 /FC, Rate_Start 2024-10-01, 2.5 % from 2025-10-01. Row
Period_No 2: 20.00 /FC, Rate_Start 2027-03-15, 2.0 % from 2028-03-15. 2027-03 FC = 155; balance at
end of 2027-02 = 52,400.00.
- P1 slice: no Period_No 1 row → blank row; k = 2; rate 18.00 × 1.050625 = 18.91125;
  units 155 × 14/31 = 70.0; accrual 1,323.7875 → **1,323.79**
- P2 slice: Period_No 2 row; k = 0; rate 20.00; units 155 × 17/31 = 85.0; accrual **1,700.00**
- Balance end 2027-03 = 52,400.00 + 1,323.79 + 1,700.00 = **55,423.79** (no reset)

**Example 3 — implicit period (legacy header) and outside the window.** L-CBP-01 has no
Lease_Periods rows → P1 = 2023-11-01 → 2030-10-25, 285,000.00, 2 % from 2024-11-01.
- 2026-11: k = 3 (2024-, 2025-, 2026-11-01); 1.02³ = 1.061208 → **302,444.28**
- 2030-10: k = 6; 1.02⁶ = 1.126162419264; 320,956.289490 × 25/31 → **258,835.72**
- 2030-11 and 2023-10: **no line**.

**Example 4 — extension (header updated).** L-APU-01 P1 2025-01-01 → 2028-12-31 18,000.00, 3 %
from 2026-01-01; P2 2029-01-01 → 2030-12-31 (Extension) 16,500.00, 2 % from 2030-01-01;
Leases.Redelivery_Date = 2030-12-31.
- 2028-12: P1 k = 3, 1.03³ = 1.092727 → **19,669.09**; 2029-01: P2 k = 0 → **16,500.00**;
  2030-01: k = 1 → **16,830.00**. No gap, no C06.

## CONFIRM
- CONFIRM: rent prorated by calendar days in boundary months (default). Many leases run rent on
  "rent periods" anchored on the delivery day-of-month, paid monthly in advance — then only the
  first and last rent periods are partial and cash timing differs by up to one month.
- CONFIRM: each period's rent escalation restarts from Period_Start (default) vs continuing the
  Period 1 escalation schedule.
- CONFIRM: MR balance carries across periods unchanged (default) vs settled/transferred at an
  extension.
- CONFIRM: gap between periods = off-lease (warning) vs error.
- CONFIRM: EOL settled once at final redelivery (default) vs at the end of each period.
