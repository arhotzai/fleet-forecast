# Engine / APU replacement, Record_From, EOL ↔ MR by date (plan 2026-12-18, step 1)

All numbers are fictional. Tests: tests/finance/test_plan_20261218.py, tests/store/test_plan_20261218_routes.py.

## Storage choices
| What | Where |
|---|---|
| Rate charged from a date (installed unit) | `Lease_Events.Charge_From_Date` (escalation still runs from `Rate_Start_Date`) |
| Rate ends (removed unit) | `Lease_Events.Rate_End_Date` |
| Unit back on the lease (gap not charged) | `Params.paused = [{from, to}]` |
| Payment type changes from a date | `Params.type_change_date`, `Params.type_change_to` (MR / EOL) |
| "EOL paid becomes MR reserve" | `Params.eol_to_reserve = true` |
| EOL amount actually paid | `Params.eol_paid_amount`, `Params.eol_paid_date` |
| Nothing recorded before | `Leases.Record_From` |
| Carry a balance (all or part) | `MR_Ledger` Transfer pair on the date: −X old unit, +X new unit, Reference `CARRY-<from>-<to>-<date>` (no cash; old unit keeps balance − X; more than the balance refused) |
| Close a balance (all = default, or part) | one `MR_Ledger` row "Close paid" (lessor pays airline, cash, line BALANCE_CLOSED) or "Close kept" (no cash, BALANCE_KEPT), Reference `CLOSE-<unit>-<date>`; never a claim; any rest stays with the old unit |
| MR → EOL: MR balance at redelivery | `Params.mr_balance_at_eol` = offset_against_eol (default, line EOL_OFFSET) \| retained_by_lessor (line MR_RETAINED, no cash) |

An all-units rate is split into one row per unit when a unit of it is replaced, so a balance never moves on its own. A unit's flying in a month follows its Unit_Movements installation that month.

## §1 Replacement — worked example
Lease 1 Jan 2025 – 31 Dec 2027, PRSV FLAT 100.00/FH, 3 % on 1 Jan 2026, aircraft 310 FH a month. E1 (LH) is removed on 14 Mar 2026 and E2 is installed on 15 Mar 2026 with the same rate.
- E1 March: 14/31 × 310 = 140 FH × 103.00 = 14,420.00. E2 March: 170 FH × 103.00 = 17,510.00. April for E2: 31,930.00.
- E1 balance on 14 Mar 2026: 12 × 31,000.00 + 2 × 31,930.00 + 14,420.00 = **450,280.00**.
- Default: the balance stays with E1 (claimable), and E2 starts at 0.
- Carry: E2 = 450,280.00 + 17,510.00 = 467,790.00 (March), then 499,720.00 (April).
- Close (default amount = the balance): one BALANCE_CLOSED of −450,280.00 in March 2026 ("Lessor pays airline 450,280.00 on 14 Mar 2026"), and E1's balance is 0. A part close of 400,000.00 leaves 50,280.00 with E1.
- E1 back on 1 May 2026: its own rate continues; 15 Mar – 30 Apr are not charged; May balance = 450,280.00 + 31,930.00 = 482,210.00.

## §2 Record_From — worked example
Lease 1 Oct 2024, rent 270,000.00 with 2.5 % on 1 Oct 2025, Record_From 15 Mar 2026, balance 50,000.00 on 15 Mar 2026, 6Y 2,000.00 a month.
- Rent March 2026: 276,750.00 × 17/31 = 151,766.13.
- MR March: 2,000.00 × 17/31 = 1,096.77. The balance is 51,096.77 (opening on the record start), then 53,096.77 in April.
- Ledger rows, claims and invoice-check months before Record_From are not recorded.

## §3 EOL ↔ MR — worked example
PRSV FLAT 50.00/FH, delivery condition 2,000 FH, ONE_WAY, condition 9,500 FH at 31 Dec 2026, +310 FH a month.
- EOL → MR from 1 Jan 2027: EOL is settled on the change date. (9,500 − 2,000) × 50.00 = 375,000.00, then MR 15,500.00 a month.
  - Switch on: added to the reserve, so the balance is 390,500.00 (Jan) and 406,000.00 (Feb).
  - Switch off: one-off cash item, and the reserve starts at 15,500.00.
- EOL → MR on 15 Jan 2027: condition on 14 Jan = 9,500 + 310 × 14/31 = 9,640 → 382,000.00; MIRROR below 0 is cash to the airline and the reserve starts at 0.
- MR → EOL from 1 Jan 2027: MR stops on 31 Dec 2026; the 46,500.00 MR balance stays (claimable) until redelivery, then is set against the EOL payment (default) or kept by the lessor. At redelivery, only the 36 × 310 = 11,160 FH flown since the change is compensated: 558,000.00, not 933,000.00. If a shop visit follows the change, the normal condition rule applies.
