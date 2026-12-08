# Invoice reconciliation — Invoice_Lines vs calculated cash flows (C09)

Schema v0.2 §5.5 and §7. All numbers, lessors and invoice numbers fictional.

## Description
Each month the lessor invoices rent and maintenance reserves. You load the invoice (PDF read by AI,
reviewed by you, or typed into Excel); every line is compared with what the app calculated for the
same lease, event and month. Lines that agree within a small tolerance are ticked; differences
show whether the lessor used other hours/cycles or another rate. Lines on the invoice that we do
not model, and calculated lines missing from the invoice, are listed too.

## What a typical lessor invoice contains
- Header: lessor, lessee, invoice no., invoice and due date, lease reference, aircraft MSN /
  registration (or ESN / APU serial), currency, bank details, period covered.
- **Rent** (usually monthly in advance): rent period dates, amount; prorated first/last period.
- **Maintenance reserves** (monthly in arrears, from the lessee's utilisation report): one line per
  reserve — airframe checks (per month), each engine performance restoration (FH × rate, ESN),
  each engine LLP (FC × rate), APU (APU hours × rate), landing gear (FC or month); quantity, rate
  (escalated), amount.
- Adjustments: annual ratio/derate true-up, rate corrections, credit notes.
- Other: late-payment interest, taxes/VAT, fees, security deposit — not modelled.
- Sometimes a reserve-balance statement (→ MR_Opening_Balances / MR_Ledger, not Invoice_Lines).

## Inputs
| Field | Sheet.Column | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Doc_ID / Invoice_No, Line_No | `Invoice_Lines` (key) | text, int | — | yes | — |
| Lease_ID | `Invoice_Lines.Lease_ID` | text → Leases | — | yes | from the document |
| Event_ID, Unit_ID | `Invoice_Lines` | text | — | MR/EOL/Adjustment: Event_ID yes | Unit_ID see step 2 |
| Year, Month | `Invoice_Lines` | int | — | yes | the month the line COVERS (not invoice date) |
| Line_Type | Rent / MR / EOL / Adjustment / Other | — | — | yes | — |
| Quantity, Quantity_Unit | `Invoice_Lines` | number; FH / FC / Month | — | no | — |
| Rate, Amount, Currency | `Invoice_Lines` | number, number, text | currency | Amount yes | lease Currency |
| Calculated lines | `/finance/cashflows` — COMPUTED values (contract + Rate_History + our utilisation), never the MR_Ledger override | — | — | — | — |

## Formula
1. **Type mapping** (invoice → calculated): Rent → RENT; MR with Amount ≥ 0 → MR_ACCRUAL; MR with
   Amount < 0 → MR_CLAIM; EOL → EOL_COMP; Adjustment → ADJ_DEBIT + ADJ_CREDIT; Other → never matched.
2. **Key normalisation**: blank Unit_ID → the Unit_ID of the single Lease_Events row for
   (Lease_ID, Event_ID); if 0 or > 1 rows → unmatched "ambiguous unit". Rent keys have blank
   Event_ID/Unit_ID. Key = (Lease_ID, Event_ID, Unit_ID, Year, Month, mapped type).
3. **Aggregate** both sides per key: Q = Σ quantity, A = Σ amount; effective rate = A / Q (Q ≠ 0).
   Boundary months (two period slices) and split invoice lines therefore compare as one.
4. **Compare** each key present on both sides (calculated = c, invoiced = i):
   - `ΔA = A_i − A_c`; `tol = max(1.00, 0.005 × |A_c|)`; `ΔA% = ΔA / |A_c| × 100` (blank if A_c = 0).
   - Rate check (only if both sides have exactly one line and the invoice Rate is given):
     differs if `|Rate_i − Rate_c| > 0.005`.
   - Quantity check (if invoice Quantity given): differs if `|Q_i − Q_c| > max(1, 0.005 × |Q_c|)`
     → message "lessor utilisation ≠ ours".
   - **C09 warning** if `|ΔA| > tol` OR the rate differs. Quantity-only differences inside the
     amount tolerance are info.
   - Explanation (exact identity): `Q_i·R_i − Q_c·R_c = (Q_i − Q_c)·R_c + (R_i − R_c)·Q_i`;
     reported as "utilisation part", "rate part" and "rounding residual" = ΔA − both parts.
5. **Unmatched invoice lines**: no calculated key (event not in Lease_Events, month outside the
   lease/periods, Line_Type Other, currency ≠ lease currency, ambiguous unit) → listed with reason.
6. **Calculated, not invoiced**: only for (Lease_ID, Year, Month) that have at least one invoice
   line; other months show "no invoice loaded".
7. Status per key: OK / C09 / UNMATCHED_INVOICE / NOT_INVOICED. Amounts compared at 2 dp.

## Utilisation reported by the lessor vs ours
The lessor's quantities come from the lessee's own monthly utilisation report, so a difference
usually means our `Historic_Utilization` (or the engine inheritance from the tail) differs from
what was reported: correction after the report, block vs flight hours, APU hours vs aircraft FH,
engine swapped mid-month. The app does NOT change utilisation from invoices; it flags the gap and
shows the utilisation part of ΔA. Fix the source data (or record the billed amount in MR_Ledger).

## Edge cases
- Invoice for a projected month (rent in advance) → compared with the projected line (tag shown).
- A_c = 0 (e.g. zero-flying month) → tol = 1.00; ΔA% blank.
- Same invoice loaded twice → duplicate key (Doc_ID, Line_No) error; a second document with lines
  for the same key → both aggregated, warning "key invoiced on 2 documents".
- Negative amounts compare on absolute calculated value for the tolerance.
- MONTH-basis lines: Quantity_Unit Month, Q = invoiced fraction (e.g. 0.4516 for 14/31).

## Worked examples (L-PIE-01, lessor "Sample Capital Partners", USD)
Calculated (lease_periods.md, Period 1): rent 2026-08/09 k = 1 → 270,000.00 × 1.025 =
276,750.00; MLG_RH 18.00 × 1.025 = 18.45 /FC. TS-PIE FC: Aug 2026 203.13, Sep 2026 158.72.

**Example 1 — inside tolerance (Sep 2026), INV-SCP-2609.**
| Line | Type | Event | Q | Rate | Amount | calculated | ΔA | tol | status |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Rent | — | 1 Month | 276,750.00 | 276,750.00 | 276,750.00 | 0.00 | 1,383.75 | **OK** |
| 2 | MR | MLG_RH | 159 FC | 18.45 | 2,933.55 | 18.45 × 158.72 = 2,928.384 → 2,928.38 | **5.17** (0.18 %) | **14.64** | **OK** (qty Δ 0.28 < 1) |
| 3 | Other | — | — | — | 412.50 (late interest) | — | — | — | **UNMATCHED_INVOICE** "not modelled" |
Line 2 explanation: utilisation part 0.28 × 18.45 = 5.166; rate part 0.00; residual 0.004.

**Example 2 — outside tolerance (Aug 2026), INV-SCP-2608.**
| Line | Type | Event | Q | Rate | Amount | calculated | ΔA | tol | status |
|---|---|---|---|---|---|---|---|---|---|
| 1 | MR | MLG_RH | 203.13 FC | 18.91 | 3,841.19 | 18.45 × 203.13 = 3,747.7485 → 3,747.75 | **93.44** (2.49 %) | **18.74** | **C09** amount + rate (Δ 0.46) |
| 2 | MR | 6Y | 1 Month | 1,000.00 | 1,000.00 | — | — | — | **UNMATCHED_INVOICE** "event not in Lease_Events" |
| — | Rent | — | — | — | — | 276,750.00 | — | — | **NOT_INVOICED** |
Line 1 explanation: utilisation part 0.00; rate part 0.46 × 203.13 = 93.4398; residual 0.0002
(lessor appears to have escalated twice: 18.00 × 1.025² = 18.91).

**Example 3 — boundary month aggregation (Mar 2027 rent in advance).** Calculated RENT lines
P1 128,108.47 + P2 139,838.71 = 267,947.18. Invoice one Rent line 267,947.18 → ΔA 0.00 → **OK**.
Invoice instead billing the old rent for the whole month: 270,000.00 × 1.050625 = 283,668.75 →
ΔA 15,721.57 > tol 1,339.74 → **C09**.

## CONFIRM
- CONFIRM: amount tolerance max(1 currency unit, 0.5 % of calculated) per key (schema), rate
  tolerance 0.005 per unit.
- CONFIRM: reconcile against computed values even when MR_Ledger holds actuals.
- CONFIRM: Quantity_Unit list gains APU_HR (APU reserves are billed per APU hour).
- CONFIRM: negative MR lines (reimbursement credits on an invoice) match MR_CLAIM.
- CONFIRM: invoice lines never update Historic_Utilization automatically.
