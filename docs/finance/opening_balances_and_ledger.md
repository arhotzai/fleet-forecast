# Data rule — MR_Opening_Balances and MR_Ledger

Schema v0.2 §5.4 and §6. Extends `mr_accrual_and_claims.md`. All numbers fictional.

## Description
Most leases did not start yesterday. Instead of rebuilding years of reserves, you can enter the
balance from the lessor's latest reserve statement; the calculation starts from there. Where you
also have the actual invoices, claims and reimbursements (the ledger), those real amounts replace
our computed history month by month. After the snapshot date everything is projected as before.

## Inputs
| Field | Sheet.Column | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Lease_ID, Event_ID, Unit_ID | both sheets (key) | text | — | yes / yes / no | as Lease_Events |
| Balance date B | `MR_Opening_Balances.As_Of_Date` | date (end of day) | — | yes | — |
| Balance | `MR_Opening_Balances.Balance` | number (may be 0) | currency | yes | — |
| Currency | both sheets | text = lease currency | — | no | lease Currency |
| Date | `MR_Ledger.Date` | date; Accrual = first day of the utilisation month it bills | — | yes | — |
| Type | `MR_Ledger.Type` | Accrual / Payment / Claim / Reimbursement / Adjustment | — | yes | — |
| Reference | `MR_Ledger.Reference` | text (invoice / claim no.) | — | yes | — |
| Amount | `MR_Ledger.Amount` | number | currency | yes | — |
| Snapshot | `Config.As_Of_Date` | date | — | yes | — |

## Sign and effect of ledger types
| Type | Stored sign | Reserve balance | Cash line |
|---|---|---|---|
| Accrual | + (− = credit note, warning) | + Amount | MR_ACCRUAL, tag actual |
| Adjustment | ± as entered | + Amount | ADJ_DEBIT / ADJ_CREDIT, actual |
| Claim | any; used as −abs(Amount) | − abs(Amount) | MR_CLAIM, actual |
| Payment | + | none (cash only) | informational |
| Reimbursement | any; used as −abs(Amount) | none if a Claim with the same Reference exists for the key; otherwise treated as Claim + Reimbursement (info) | informational |

## Formula (per lease × event × unit)
1. **Start point.** OB = the `MR_Opening_Balances` row with the latest B ≤ Config As_Of_Date
   (rows with B > As_Of_Date → warning, ignored). If none: B₀ = Delivery_Date − 1 day, balance 0.
   If B < Delivery_Date − 1 day: balance stands at delivery (info).
2. **First month.** Accrual starts the day after B. If B is not a month end, the month containing
   B is a partial slice with `f = (days in month − day(B)) / days in month`, combined with lease
   period fractions (`lease_periods.md`).
3. **Ledger scope.** Ledger rows dated ≤ B are ignored (already in the opening balance; info).
   Rows dated after the As_Of month → warning, ignored.
4. **History months** (start month … As_Of month), month M:
   - Accrual: if ≥ 1 ledger Accrual row dated in M → Σ ledger (tag actual), computed accrual
     suppressed; else computed accrual (tag computed, warning "ledger gap M" if the key has any
     ledger rows).
   - Adjustment: ledger Adjustment rows in M; a computed true-up ADJ for M is suppressed if the
     ledger has an Adjustment row in M.
   - Claims: if the key has ANY ledger rows after B → only ledger Claims (and unmatched
     Reimbursements) count; computed claims from Event_History visits are suppressed for all
     history months. Otherwise computed claims per mr_accrual_and_claims.md.
   - Order inside M: accrual → adjustment → claims → end balance.
5. **Projection months** (after the As_Of month): computed exactly as mr_accrual_and_claims.md,
   starting from the history end balance; computed claim = min(balance, Reimbursement_Cap)
   (forfeit above cap, balance → 0).
6. Each line's amount rounded 2 dp half-up; ledger amounts used as entered.

## Edge cases
- Ledger claim larger than the balance → allowed (it happened); balance goes negative, warning
  (proposed **C10**). Next computed claim is min(balance, cap) with balance floored at 0.
- Opening balance for a non-MR (EOL) row or without a matching Lease_Events row → warning, ignored.
- Currency ≠ lease currency → error (proposed **C11**), row excluded.
- Two OB rows with the same B → duplicate key error. Several dates → latest ≤ As_Of_Date wins.
- Opening balance after a shop visit in Event_History but dated before it → the visit's computed
  claim applies only if no ledger rows exist (step 4).
- Owned asset → OB/ledger rows ignored, warning.

## Worked examples
**Example 1 — opening balance + ledger overriding history (acceptance).** L-CBP-01 / 24MT,
MONTH basis, 2,100.00 /month, Rate_Start 2023-11-01, 3 % on 2024-11-01; no cap.
Config As_Of_Date 2026-10-14 → history months Jul–Oct 2026. Contract rate in these months:
k = 2 → 2,100.00 × 1.0609 = 2,227.89. Nov 2026: k = 3 → 2,100.00 × 1.092727 = 2,294.7267.
OB: B = 2026-06-30, Balance 61,250.00. Ledger:
(2026-06-01 Accrual INV-7006 2,227.89), (2026-07-01 Accrual INV-7007 2,227.89),
(2026-08-01 Accrual INV-7008 2,228.00), (2026-08-20 Claim CLM-24-001 40,000.00),
(2026-09-15 Reimbursement CLM-24-001 40,000.00), (2026-09-20 Payment PAY-7008 2,228.00),
(2026-10-01 Accrual INV-7010 2,227.89). No ledger row for Sep accrual.
| Month | accrual | source | claim | end balance |
|---|---|---|---|---|
| 2026-06 | — | ledger row ≤ B, ignored (info) | | 61,250.00 (OB) |
| 2026-07 | 2,227.89 | actual | | **63,477.89** |
| 2026-08 | 2,228.00 | actual (lessor rounding) | −40,000.00 | **25,705.89** |
| 2026-09 | 2,227.89 | computed, warning "ledger gap 2026-09" | (reimb. matched → cash only) | **27,933.78** |
| 2026-10 | 2,227.89 | actual | | **30,161.67** |
| 2026-11 | 2,294.73 | projected | | **32,456.40** |

**Example 2 — cap binding in projection (outside the history).** L-CBP-01 / 48MT, 3,400.00 /month,
cap 150,000.00. OB B = 2026-09-30, Balance 140,000.00; no ledger. A 48MT visit is injected in the
test projection on 2027-01-20.
- 2026-10 (history, computed): 3,400.00 × 1.0609 = 3,607.06 → 143,607.06
- 2026-11, 12, 2027-01 (projected): 3,400.00 × 1.092727 = 3,715.2718 → 3,715.27 each →
  147,322.33 → 151,037.60 → 154,752.87 (Jan, before claim)
- claim = min(154,752.87, 150,000.00) = **−150,000.00**; forfeited **4,752.87**; balance **0.00**
- 2027-02: **3,715.27**

**Example 3 — mid-month opening balance.** L-APU-01 / FH / APU2029. OB B = 2026-10-14,
Balance 41,870.00. Rate Oct 2026 = 40.00 /FH (Rate_History row 2026-07-01, see rate_history.md).
Oct FH (projected, spare APU) = 124.
- f = (31 − 14)/31 = 17/31; units 124 × 17/31 = 68.0; accrual 40.00 × 68 = **2,720.00**
- end Oct balance **44,590.00**

## CONFIRM
- CONFIRM: the reserve builds on invoiced amounts (Accrual), not on cash received (Payment).
  Some lessors credit the reserve only when paid.
- CONFIRM: ledger Accrual dated to the utilisation month it bills (not the invoice date).
- CONFIRM: any ledger row for a key switches its history claims to ledger-only.
- CONFIRM: mid-month opening balance → remaining days of that month accrue (prorated).
- CONFIRM: add C10 (ledger claim exceeds balance, warning) and C11 (OB/ledger currency mismatch,
  error) to the schema's check list.
