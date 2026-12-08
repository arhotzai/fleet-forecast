# Payment type EOL — end-of-lease compensation

Applies to `Lease_Events` rows with `Payment_Type = EOL`. All numbers fictional.

## Description
Instead of monthly reserves, the parties settle once at redelivery: the asset's condition for that
event (life used since its last shop visit) at return is compared with its condition at delivery.
If it comes back more "used", the lessee pays the difference × the rate; if it comes back
fresher, under a MIRROR clause the lessor pays the lessee, under ONE_WAY nobody pays.

## Inputs (form fields)
| Field | Source | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Redelivery_Date | `Leases` | date | — | yes | — |
| Event_ID, Unit_ID | `Lease_Events` | text | — | yes / no | Unit_ID = Asset_ID |
| Delivery_Condition | `Lease_Events` | number ≥ 0 | event driver unit (FH, FC or months) | yes | — |
| Method + rate inputs | `Lease_Events` | see rate_*.md | currency per driver unit | yes | — |
| Basis | `Lease_Events` | FH / FC / MONTH / APU_HR | must equal the event's driver unit | yes | — |
| EOL_Direction | `Lease_Events` | MIRROR / ONE_WAY | — | yes | ONE_WAY |
| Rate_Start_Date, Escalation_* | `Lease_Events` | see escalation.md | — | yes / no | — |

Driver unit = the unit the event's interval is tracked in (`Events` sheet): e.g. PRSV → FC or FH,
LLP → FC, 6Y/12Y → MONTH, APU → APU_HR.

## Formula
1. `used_at_return` = life used since the last shop visit of the event at Redelivery_Date, in the
   driver unit, from the engine projection (actuals for past dates). If no shop visit has ever been
   recorded, it is time since new.
2. `delta = used_at_return − Delivery_Condition`.
3. Rate: rate method at the ratio/derate of the period from max(Delivery_Date, last SV) to
   Redelivery_Date (ratio = ΣFH / ΣFC of that period; derate = mean of its monthly values), then ×
   escalation factor at Redelivery_Date (escalation.md, one-off date rule) = "rate escalated to the
   EOL year".
4. `comp = delta × rate`; MIRROR → keep sign; ONE_WAY → max(comp, 0). Round 2 dp.
5. One `EOL_COMP` line in the redelivery month: + = lessee pays lessor, − = lessor pays lessee.

## Shop visit during the lease
A visit of this event between delivery and redelivery resets "used since last SV" to 0, so
used_at_return counts only from that visit. Typically delta becomes negative (the asset returns
fresher than delivered): MIRROR → lessor pays the lessee for the better condition; ONE_WAY → 0.
The engine still records the visit; under EOL the lessee bore its cost (no MR claim exists).

## Edge cases
- Redelivery_Date beyond the projection horizon → no line, warning.
- Delivery_Condition blank → row invalid (cannot assume 0 silently), validation issue.
- Basis ≠ event driver unit → validation error.
- delta = 0 → line with amount 0.00.
- Owned asset → no EOL.

## Worked examples (common data)
Event PRSV, driver FC. FLAT rate 90.00 /FC, Rate_Start_Date 2022-01-01, Escalation 3 % every
1 Jan from 2023-01-01. Redelivery_Date 2027-06-30 → k = 5, factor 1.03^5 = 1.159274,
escalated rate = 90.00 × 1.159274 = 104.334667 /FC. Delivery_Condition = 2,000 FC.

**Example 1 — returned more used (lessee pays).** No SV in lease; used_at_return = 5,500 FC.
- delta = 5,500 − 2,000 = 3,500 FC
- comp = 3,500 × 104.334667 = **+365,171.33** (MIRROR and ONE_WAY identical)

**Example 2 — SV during the lease (returned fresher).** PRSV 2025-04; 1,200 FC flown since.
- used_at_return = 1,200 FC; delta = 1,200 − 2,000 = −800 FC
- raw comp = −800 × 104.334667 = −83,467.73
- MIRROR → **−83,467.73** (lessor pays lessee); ONE_WAY → **0.00**

**Example 3 — table rate, outside range.** Same as Example 1 but RATIO_CURVE table
{1.0: 100.00, 2.0: 80.00} per FC and period ratio ΣFH/ΣFC = 9,350 / 5,500 = 1.70.
- R = 100.00 + 0.7 × (80.00 − 100.00) = 86.00; escalated = 86.00 × 1.159274 = 99.697570
- comp = 3,500 × 99.697570 = **+348,941.50**
- If the period ratio were 2.6 → clamp 80.00 → 80.00 × 1.159274 = 92.741926 × 3,500 = **+324,596.74**

## CONFIRM
- CONFIRM: escalation counted to Redelivery_Date (vs the escalation year in which return falls
  measured from 1 Jan, or the rate at the last anniversary only).
- CONFIRM: under MIRROR, a shop visit during the lease makes the lessor pay for the fresher return
  (some contracts cap the lessor payment, or replace it by "zero time" redelivery).
- CONFIRM: ratio/derate for a table-based EOL rate = average of the period since max(delivery, last SV).
- CONFIRM: for LLPs, condition is per LLP (cycles used of the most-limiting part) — phase 1 treats
  the LLP event as one item.
