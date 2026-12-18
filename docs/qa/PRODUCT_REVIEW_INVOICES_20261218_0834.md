# Invoice Controlling + Cash Flows — product review (head of fleet finance, airline side)

Date 2026-12-18 08:34. Backend `~/fleet-erp` 7f1f4e0, frontend `~/fleet-forecast-ui` 30c95bc. Fake data only.

## How it was tested
- **No browser sign-in** (password needed). The UI was judged from the code of `src/components/invoices/*`,
  `cashflow/*`, `lib/invoice-control.ts`, `lib/hints.ts`, `lib/db.ts` (bell).
- **Backend in-process**: FastAPI `TestClient`, `SQLiteStore(":memory:")`, fake user, `ANTHROPIC_API_KEY`
  unset, `extract.extract_invoice_lines` and `extract.parse_invoice_search` stubbed (the real API was never
  called). Scripts: `/private/tmp/claude-501/s/471337700270/scratchpad/ic/` (`sheets.py` fake workbook,
  `harness.py`, `docs_def.py` lessor wordings, `s1.py` … `s8.py` scenarios).
- Existing tests: backend IC + close 68/68 pass; frontend invoices + cashflow 43/43 pass.
- **Fake workbook**: TS-QIC (A320X, MSN 9911), LH QE201, RH QE202 (CFM56-5B4), APU QA801. Lease L-QIC,
  "Fictional Aero Lessor DAC", 1 Jul 2025 – 31 Dec 2029, USD, rent 250,000 +2 % every 1 Jul (255,000 from
  Jul 2026). PRSV FLAT FH 110.00 all engines, +3 % every 1 Jan from 2026 (113.30), lesser of cost; LLP FC
  60.00 on QE201 and on QE202; APU APU_HR 25.00; 6Y MONTH 8,000 (cap 400k). Tail 310 FH / 155 FC a month;
  own Oct 2026 rows QE201 305/150, QE202 310/155, APU 200 h. Recorded PRSV visit QE202 10 Mar 2026, cost
  4.8 M, TAT 60 (back 9 May). Entered PRSV QE202 balance 1,000,000 at 28 Feb 2026. Event_Costs set. Config
  As_Of 30 Nov 2026, `Close_Working_Day` 4, `Close_Reminder_Working_Days` 3; Accounting_Calendar 2026-11 →
  9 Dec 2026.

## What is right (hand-checked)
| Check | Hand figure | App |
|---|---|---|
| Oct 2026 estimates | PRSV QE201 305 × 113.30 = 34,556.50; QE202 35,123.00; LLP 9,000 / 9,300; APU 5,000; 6Y 8,000; rent 255,000 | same |
| Shop months QE202 | Mar 9/31 × 310 = 90 FH → 10,197.00; Apr 0 (status "none"); May 23/31 → 230 FH → 26,059.00 | same (previous P1-3 fixed) |
| Lessor wording → rate | "No. 1 Engine (ESN QE201) Performance Restoration Reserve" → PRSV QE201 (1.0, serial); "Engine Pos. 2 PR Reserve" → PRSV QE202 (0.95, position); "LLP Reserve Eng #2" → LLP QE202; "APU Reserve 210 APU Hrs" → APU; "Airframe Heavy Check Reserve (6Y)" → 6Y; "Late payment interest" → other | same |
| Explanations | rate 110 vs 113.30 × 305 = −1,006.50 "Escalation not applied"; LLP 165 vs 155 FC × 60 = +600 "Utilisation differs"; rent 250,000 vs 255,000 "Escalation not applied (rate −5,000.00)" | same |
| Approve → ledger | Accrual rows INV-QIC-2610/1…/6 dated 2026-10-01 | same; Historic_Utilization untouched |
| Cash flow after approval | Oct PRSV QE201 shows 33,550.00 "Approved", estimate 34,556.50 on hover; Nov stays estimate; balances carry | same; QE201 Dec balance 624,503.00 = 589,380 + 35,123 |
| Credit note netting | 9,900 − 600 = 9,300 = estimate → Approved; ledger Accrual −600 | same; cash-flow LLP QE202 Oct balance 130,500 |
| Debit / additional | APU 5,250 + additional 250 → 5,500 (approve_additional), Approved with difference | same |
| Duplicate | resent RNT-QIC-2610 → "Possible duplicate (same period and lessor…)", plain approve 409, reject_duplicate ok | same |
| Replacement after approval | INV-QIC-2610-REV refers INV-QIC-2610 → reversal Accrual −33,550 + 34,556.50 | same |
| Replacement after rejection | RNT-QIC-2610 rejected → RNT-QIC-2610R becomes the counted invoice, 255,000 Approved | same |
| Claim vs visit | visit QE202 claimed in return month May 2026; claim invoice dated June lands in May row | same |
| Close dates | Oct → 5 Nov (WD 4); Nov → override 9 Dec; Dec → 6 Jan 2027; reminder from 4 Dec | same |
| Errors | empty 400, .txt 415, bad today 400, bad format 400, unknown filter 400 | clean messages |

---

## P1 — wrong numbers / bugs
| # | Area | What I did | What is wrong | Proposed fix | Files | Effort |
|---|---|---|---|---|---|---|
| P1-1 | Claims | Approved a claim invoice of 5,200,000 on PRSV QE202 (shop cost 4.8 M, computed claim 1,036,256) | Approved without any stop; ledger Claim 5.2 M; **reserve balance goes to −4,128,621** in Cash Flows. A reserve can never pay more than its balance or the cost. The existing claim check (§B5.12) is not used. Why = "Unknown". | On a claims line: run `check_claim` before approve; when invoiced > balance or > cost (or > cap / lessor share), block plain Approve with "Claim 5,200,000.00 is over the reserve balance 1,036,256.00 — approve the balance only, or approve anyway with a reason". Why text: "Over balance (+4,163,744.00)" / "Over cost". | `api/db_routes.py` (decide), `financial/claim_check.py`, `financial/invoice_control.py` (`_explain` for claims) | M |
| P1-2 | Currency | Uploaded a EUR rent invoice of 255,000 on the USD lease | Difference 0.00, not flagged, approvable; would post EUR into a USD reserve. | Line currency ≠ column currency → not matched, note "invoice in EUR, lease in USD"; never sum mixed currencies in a cell. | `invoice_control.py` (`match_line`, `_cell`) | S |
| P1-3 | Estimates for close totals | Close list for May 2026 | **Total USD 1,376,638.00 = payables + the 1,036,256 claim** (money *back*) added with the same sign. | Totals per currency **and direction**: "To pay" (rent + MR) and "To receive" (claims); export the same two rows. | `financial/accounting_close.py` (`close_estimates`, `export_xlsx`), `CloseEstimates.tsx` | S |
| P1-4 | Estimates for close, approved with difference | Oct close after approving PRSV QE201 (33,550 invoiced) | The line stays with its **full estimate 34,556.50 in the total**, while the invoice is already booked → double count. Total 311,856.50 includes 34,556.50 + 9,300 of approved lines. | For approved-with-difference: amount to book = 0 (show the difference only, as "Disputed"); for "To review": show the invoiced amount next to the estimate and total "Not received" separately. | `accounting_close.py`, `CloseEstimates.tsx` | S |
| P1-5 | Lease found from the invoice | `resolve_lease` with asset_ref "MSN 9911", "ESN QE202", "S/N QA801" | **All "asset not identified"** (only bare "9911" / "QE202" work). The extraction prompt asks for "MSN / ESN / APU S/N", so this is the common case. My credit note (asset "MSN 9911", wording "Eng #2", refers to INV-QIC-2610) and debit note (asset "ESN QE201") both landed in "Which lease?". | Strip prefixes MSN / ESN / S/N / SN / Tail / Reg before lookup; when `refers_to_invoice_no` is a known invoice, take its lease. | `invoice_control.py` (`resolve_lease`) | S |
| P1-6 | Month parsing | `month=Oct-26` on upload | Accepted as **2001-10** (also "26-10" → 2001-10). Invoice silently filed 25 years back. | `_ms`: accept only YYYY-MM / YYYY-MM-DD; else 400. | `invoice_control.py` (`_ms`), `db_routes.py` (`_ic_month`) | S |
| P1-7 | Decide response balances | Approved credit note −600 on LLP QE202 | `balances`: before 9,900 → **after 10,500 (+600)**: `abs(amount)` makes a negative Accrual add. Also "before" = opening + ledger only (PRSV QE201 "before 0" when the real balance is ~520k). Not shown in the new drawer, but returned and used by the older Documents flow. | Use the signed amount for Accrual / Adjustment; take "before" from the finance run's balance (as Reserves). | `store/invoices.py` (`balances`) | S |
| P1-8 | Claim estimate | Claim invoice 1,010,197 = balance at end of April | App estimate 1,036,256 = balance **including May reserves (26,059) for hours flown after the return** → flagged −26,059 "Unknown"; the lessor was right. Most leases pay up to the balance paid in at the claim (or removal) date. | Lease setting "Claim limited to balance at: removal / return / claim date (default: end of month before return)"; Why text "Balance date differs (−26,059.00)". | `financial/engine.py` (claim), `cashflow_asset.py`, `invoice_control.py` | M |
| P1-9 | Bell duplicates and raw ids | Bell on 4 Dec after one partial approval | The same invoice shows 3 ways: "Invoice c134548b-… waits for approval" (**UUID in the title**), "Invoice INV-QIC-2611 waiting for approval", plus old "Invoice differs from calculation (**L-QIC\|PRSV\|QE201\|2026-10\|MR**)" for each line, plus "Invoice INV-QIC-2610 approved with 2 difference(s)" while it is still to review. Old `invoice_difference` links to /documents. | Drop the legacy Track A `invoice_pending_approval` and C09 `invoice_difference` when Invoice Controlling is active (de-duplicate by doc_id); never show keys or UUIDs; link to the review drawer. | `fleet_erp/notifications.py` (l.108–141), `db_routes.py` (`_computed_notifications`), `lib/db.ts` | S |
| P1-10 | Interest / fee line assigned to Rent | Assigned "Late payment interest 120.00" to Rent, then "Approve all" | Allowed with no warning; **rent Oct = 120.00 "Approved"** in Cash Flows; the real rent invoice then became "Possible duplicate". | When an assigned line is < 10 % or > 10× the cell estimate, ask "Line is 120.00 against an estimate of 255,000.00 — assign anyway?"; Approve all skips lines with confidence < 0.9 that were not assigned by the user. | `ReviewDrawer.tsx`, `db_routes.py` (assign) | S |

## P2 — missing industry logic
| # | Area | What is missing | Proposed addition | Files | Effort |
|---|---|---|---|---|---|
| P2-1 | Undo | An approved line can never be reopened (409). A wrong approval is only fixable by a fake replacement invoice. | "Reopen line" (reason required) → posts the reversal rows that replacement already builds; status back to To review. | `store` (`decide_invoice_lines`), `ReviewDrawer.tsx` | M |
| P2-2 | Combined lines | Lessors often bill "Engine Reserves – Nov 2026 (2 × 310 EFH)" or "LLP reserves both engines". One line can map to one rate only → stuck in "Lines without a rate". | "Split line" across rates (by quantity or amount), each part matched and approved alone. | `invoice_control.py`, `db_routes.py` (assign), `ReviewDrawer.tsx` | M |
| P2-3 | Matching fallback | "LLP Reserve Eng #1 150 Cycles" with no model pick: two LLP rates → "not recognised", although "Eng #1" = LH = LLP QE201 is certain. | In the Event_ID fallback, narrow the hits by serial / position / basis found in the text before giving up; note "2 LLP rates fit (LH, RH) — pick one" instead of "not recognised". | `invoice_control.py` (`match_line` l.412–417) | S |
| P2-4 | When an invoice is due | "Not received" fires the day after month end for both rent and MR (6 items on 3 Dec). Rent is billed in advance; MR in arrears after the utilisation report (typically 10–15 days). | Per lease: "Rent invoice expected: N days before the month" and "MR invoice expected: N days after month end" (defaults −15 / +15); not-received only after that date. | `accounting_close.py` (`invoice_notifications`), Leases / Config | S |
| P2-5 | Where control starts | The board shows every month since delivery as "Awaiting invoice" (17 months here, Jul 2025 on). | Config `Invoice_Control_From` (YYYY-MM): earlier months show "Before control" and are never reminded. | `invoice_control.py` (`months`), Config | S |
| P2-6 | Claims direction | A claim is money the airline asks back; the board says "Awaiting invoice" and the bell "Invoice not received: Maintenance claims May 2026". | Claims words: "Claim not sent" / "Payment not received"; add claim sent date, paid date and amount paid; reminder N days after the return date. | `accounting_close.py`, `invoice_control.py`, `lib/invoice-control.ts` | M |
| P2-7 | Payment | No due date, paid date, payment reference or AP ageing. Finance needs "approved but unpaid" for cash planning. | Document fields Due_Date (read by Claude), Paid_Date, Paid_Amount; Find invoices filter "unpaid / overdue". | `extract.py`, `store`, `FindInvoices.tsx` | M |
| P2-8 | Same file twice | Uploading the identical PDF again is read again (AI cost) and only caught line by line. | Hash the file at upload; same hash → "Already uploaded on <date> as INV-…" with Open. | `db_routes.py` (`_ic_ingest`), store `doc_put` | S |
| P2-9 | No AI / AI down | 503 deletes the document and the toast says "…save them with POST /documents/{id}/lines". No way to enter the lines by hand in Invoice Controlling. | Keep the document; open the review with "Add line" (description, rate, month, quantity, amount). | `db_routes.py`, `ReviewDrawer.tsx` | M |
| P2-10 | Line month | The drawer has no month control; assign needs a month and the global upload has none. An Oct rent invoice dated 25 Sep without a line month lands in Sep. | Month picker per line in the drawer (prefilled); flag "invoice date before the period" as normal for rent. | `ReviewDrawer.tsx` | S |
| P2-11 | Claims cash flow | After a claim is approved the computed claim disappears (and moves from May to June); the estimate is no longer visible. | Keep `estimate_amount` on the invoiced MR_CLAIM line (= computed claim of that visit), as for MR. | `cashflow_asset.py` | S |
| P2-12 | Holidays | Close dates count only weekends (1 Jan 2027 counted as working day 1). | Optional holiday list in Accounting_Calendar (Date, Notes) skipped by the working-day count. | `accounting_close.py` | S |
| P2-13 | Unassigned invoices | An invoice left at "Which lease? → Later" has no lease: it is missing from the board, from Documents → Invoices of the asset, and only visible under Find invoices → All assets. | A small "Not filed yet (n)" banner on Invoice Controlling listing invoices without a lease. | `InvoiceControl.tsx`, `FindInvoices.tsx` | S |

## P3 — UX / wording
| # | Screen | Issue | Proposed change | Effort |
|---|---|---|---|---|
| P3-1 | Review drawer | "Approve all" with only possible duplicates open → toast "No pending lines to decide." | Disable it in that case, or say "2 lines are possible duplicates: decide them one by one." Same for unassigned: "4 lines need a rate first." | S |
| P3-2 | Review drawer | Estimate / Invoiced / Difference per line are the **cell totals**; with a credit note or an additional invoice, two lines show the same 9,300 and the column does not add to the invoice total. | Add a "This line" amount column, keep the cell figures under a "Month total" header. | S |
| P3-3 | Review drawer | Replacement after a rejected original shows role "original", no link to what it replaces. | Role note "replaces RNT-QIC-2610 (rejected)". | S |
| P3-4 | Claims board | Columns for 6Y, PRSV QE201, APU appear with only "—" (no claim yet). | Show only reserves with a claim in the range. | S |
| P3-5 | Close list | Basis "claim worked out for the shop visit QE202\|2026-03-10" shows the raw id. | "PRSV visit QE202, 10 Mar – 9 May 2026". | S |
| P3-6 | Cell parts | Claims parts return "−0.0". | Round to 0.00 before sending. | S |
| P3-7 | Header upload | Hint says "Drop the lessor's PDF" but it is a click-only button; one file at a time. | Accept drag-and-drop and several files (each opens a tab in the drawer — already supported). | S |
| P3-8 | Hints | Lessor hint uses a real company name ("Aercap"); the cell hint says "amber = approved anyway" but amber also marks a small not-approved difference. | "Example: Fictional Lessor"; "Red = difference over the limit, to review; amber = approved with a difference." | S |
| P3-9 | Board totals | The Total column shows three unlabeled numbers. | Prefix "Est", "Inv", "Diff" in small grey text (as in the cells' title). | S |
| P3-10 | Labels | Column labels "APU_SV · S/N QA801" show the event id with underscore. | Use the event name when shorter ("APU · S/N QA801"). | S |

## Info tips to add (hover text, max 2 sentences)
| Page | Control | Hover text |
|---|---|---|
| Review drawer | Why | Our best guess for the difference: rate, hours or escalation. Example: "Escalation not applied (rate −1,006.50)". |
| Review drawer | Approve as additional | Counts this line on top of the earlier invoice. Example: a supplementary APU invoice for 10 extra hours. |
| Review drawer | Reject as duplicate | Drops this line; the earlier invoice stays. Example: the lessor sent INV-2610 twice. |
| Review drawer | Status chip "Possible duplicate" | Another invoice already covers this item and month. Decide which one counts. |
| Review drawer | Credit / debit note chip | A note nets against the invoice it refers to. Example: CN −600.00 on LLP #2 → invoiced 9,300.00. |
| Board | Flag over max(0.5 %, 1.00) | A difference is flagged only above this limit. Example: 0.5 % of 8,000.00 = 40.00. |
| Board, claims tab | Claim cell | Estimate = what the reserve should pay back for that shop visit, in its return month. Example: PRSV QE202 back 9 May → May 2026. |
| Estimates for close | Status "Approved with difference" | Invoice is booked; only the difference is open. Example: invoiced 33,550.00, estimate 34,556.50 → −1,006.50 open. |
| Estimates for close | Close date | Working day N of the next month, or the date set in the accounting calendar. Example: Nov 2026 → 9 Dec 2026. |
| Which lease? dialog | Lease reason | Why Claude picked or could not pick a lease. Example: "asset not identified" → choose from the list. |
| Cash Flows | Approved marker | Amount from an approved invoice; hover shows our estimate. Example: 33,550.00 (estimate 34,556.50). |

## Workflow verdict (invoice arrives by email)
Header "Upload invoice" → reading → Lease Manager → Invoice Controlling opens on the right asset with the
PDF beside the lines: 2 clicks plus the decision. Good. Where it breaks: (1) "MSN / ESN" in the header and
credit notes go to "Which lease?" (P1-5); (2) "Later" hides the invoice from the board (P2-13); (3)
combined lines cannot be split (P2-2); (4) a wrong approval cannot be reopened (P2-1).

## Top 5 upgrades (value to a fleet-finance team)
1. Claim guard: never approve a claim over balance / cost / cap without a reason (P1-1, P1-8).
2. Close list that books right: to pay vs to receive, approved lines out of the accrual (P1-3, P1-4).
3. Lease found from "MSN / ESN / S/N" and from the invoice a note refers to (P1-5) + currency check (P1-2).
4. Reopen an approval and split a combined line (P2-1, P2-2).
5. One clean bell: no legacy duplicates or ids, due-date rules per lease, control start month (P1-9, P2-4, P2-5).
