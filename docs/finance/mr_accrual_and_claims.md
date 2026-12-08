# Payment type MR — monthly accrual, reserve balance and claims

Applies to `Lease_Events` rows with `Payment_Type = MR`. All numbers fictional.

## Description
Each month the lessee pays maintenance reserves for each covered event: the (escalated) rate × the
units flown that month. The payments build a reserve balance per lease and event. When the engine
projection (or history) shows a shop visit of that event during the lease, the lessee claims the
balance back (up to the cap) to fund the visit; the balance then starts again from zero. Whatever
is left at redelivery is kept by the lessor.

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Lease_ID, Event_ID, Unit_ID | `Lease_Events` | text | — | yes / yes / no | Unit_ID = Asset_ID |
| Delivery_Date, Redelivery_Date | `Leases` | date | — | yes | — |
| Method + rate inputs | `Lease_Events` | see rate_*.md | — | yes | — |
| Basis | `Lease_Events` | FH / FC / MONTH / APU_HR | — | yes | — |
| Reimbursable | `Lease_Events` | Yes / No | — | no | Yes |
| Reimbursement_Cap | `Lease_Events` | number | currency per claim | no | none |
| Opening_Balance | `Params` JSON | number | currency | no | 0 (balance at Delivery_Date or As_Of_Date) |
| apu_hr_per_fh | `Params` JSON | number | APU hr / FH | no | 1.0 (only if no APU hours data) |

## Formula (per lease × event, month by month from the delivery month to the redelivery month)
1. **Lease fraction** of month M: `f = days of M inside [Delivery_Date, Redelivery_Date] / days in M`
   (both dates inclusive). Full months f = 1.
2. **Units**: FH → FH_m × f; FC → FC_m × f; MONTH → f; APU_HR → APU hours_m × f (or FH_m ×
   apu_hr_per_fh × f). Unrounded. FH/FC per `historical_vs_projected.md`.
3. **Rate**: `rate_m` from the rate method × escalation factor (escalation.md).
4. **MR_ACCRUAL** = round(rate_m × units, 2). Balance += accrual.
5. **Claim**: for every shop visit of this Event_ID on this unit with date in
   [Delivery_Date, Redelivery_Date], in the visit's month and *after* that month's accrual:
   `MR_CLAIM = min(balance, Reimbursement_Cap)` if Reimbursable = Yes (phase 1 ignores visit cost).
   Written as a negative amount (cash back to lessee). Balance → 0 (any amount above the cap is
   forfeited to the lessor, not carried).
6. **MR_BALANCE** line = end-of-month balance (informational).
7. At redelivery the remaining balance stays with the lessor: no cash line; note on the last
   MR_BALANCE line "retained by lessor".

## Edge cases
- Shop visit before Delivery_Date or after Redelivery_Date → no claim (note on line).
- Two visits of the same event in one month → second claim = 0 (balance already reset).
- Reimbursable = No → accrue only, never claim.
- Zero-utilisation months → FH/FC accrual 0, MONTH basis still accrues.
- Owned asset (`Leased_Owned = Owned`) → no MR lines.
- Lease starting before As_Of_Date: historic accruals computed from actuals unless Opening_Balance
  is given, in which case accrual starts at As_Of_Date from that balance.

## Example 1 — 14 months, one claim (engine PRSV, FLAT per FH)
Rate 200.00 /FH, Rate_Start_Date 2025-01-01, Escalation 3 % on 2026-01-01. Delivery 2025-03-16,
Redelivery 2026-04-20, cap 800,000.00. Engine flies 300 FH every month. PRSV visit 2026-02-10.
| Month | f | units FH | rate | accrual | claim | end balance |
|---|---|---|---|---|---|---|
| 2025-03 | 16/31 | 154.8387 | 200.00 | 30,967.74 | | 30,967.74 |
| 2025-04 | 1 | 300 | 200.00 | 60,000.00 | | 90,967.74 |
| 2025-05 … 2025-12 (8 m) | 1 | 300 | 200.00 | 60,000.00 each | | 570,967.74 at Dec |
| 2026-01 | 1 | 300 | 206.00 | 61,800.00 | | 632,767.74 |
| 2026-02 | 1 | 300 | 206.00 | 61,800.00 | −694,567.74 | 0.00 |
| 2026-03 | 1 | 300 | 206.00 | 61,800.00 | | 61,800.00 |
| 2026-04 | 20/30 | 200.0000 | 206.00 | 41,200.00 | | 103,000.00 |
Checks: Mar-25 300 × 16/31 = 154.8387 × 200 = 30,967.74. Balance before claim = 30,967.74 +
9 × 60,000.00 + 2 × 61,800.00 = 694,567.74 < cap → claim 694,567.74. Final 103,000.00 retained
by lessor. Total paid by lessee 797,567.74; claimed 694,567.74.

## Example 2 — cap binding, MONTH basis (APU)
Rate 15,000.00 /month, no escalation, Delivery 2025-01-01, cap 100,000.00, APU shop visit
2025-08-20, Redelivery 2025-12-31.
- Jan–Aug: 8 × 15,000.00 = 120,000.00 balance (Aug accrual before claim)
- claim = min(120,000.00, 100,000.00) = **−100,000.00**; 20,000.00 forfeited; balance 0.00
- Sep–Dec: 4 × 15,000.00 = 60,000.00 → retained by lessor at redelivery.

## Example 3 — visit outside the lease
Same as Example 2 but the visit is projected 2026-02-05 (after redelivery): no claim; 180,000.00
(12 × 15,000.00) retained by lessor.

## CONFIRM
- CONFIRM: leftover balance at redelivery stays with lessor (no refund to lessee).
- CONFIRM: partial first/last month prorated by days (both dates inclusive).
- CONFIRM: amount above the cap forfeited (default) vs carried forward for the next visit.
- CONFIRM: claim in the visit month after that month's accrual (vs claim in the following month,
  i.e. when the invoice is paid).
- CONFIRM: claim = full balance; real contracts reimburse actual qualifying cost (phase 2: min with
  the event's cost from the engine projection) and may apply LLP vs performance split.
