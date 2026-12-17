# Cash flow by asset, Event Costs, Invoice Controlling — implementation spec

Implements `docs/finance/CASHFLOW_INVOICE_PLAN.md` (approved 2026-12-17). Builds on SCHEMA §B4.9
(TAT), §B5.3–B5.8 (escalation, MR, LLP, rent), §B5.12 (claim checks), Part A §7 (invoices).
All names, serials and numbers are fictional. Every worked example is an acceptance test (§14).

**Conventions** (unchanged from §B5.1): months keyed by their first day; amounts rounded to 2 dp
half-up per line, factors and rates kept at full precision; balances add the rounded amounts.
Sign: **+ = cash out for the lessee/operator** (rent, MR, event cost); **− = cash in** (claim,
lessor contribution, credits). Never mix currencies in a total.

---

## 1. Event_Costs

**What it is.** A price list of shop visits per unit type and event (e.g. "PRSV on a CFM56-5B4
costs 5.0 M USD in 2025 money, +4 % a year"). The Cash Flows page uses it to show what each
visit costs, and the claim uses it when the lease pays the lesser of cost and reserve.

### 1.1 Inputs (sheet `Event_Costs`, table `wb_eventcosts`)
| Field | Type | Req. | Default | Rule |
|---|---|---|---|---|
| Unit_Kind | choice (AIRFRAME / ENGINE / APU / LANDING_GEAR / PROPELLER …) | yes | — | key |
| Unit_Type | text (from Unit_Types) | no | blank = any type of that kind (fallback row) | key |
| Event_ID | choice (from Events of that type) | yes | — | key |
| Cost | number ≥ 0 | yes | — | in `Currency`, in `Cost_Year` money |
| Currency | text (ISO, upper-cased) | no | USD | |
| Cost_Year | integer year | yes | — | year the Cost is priced in |
| Escalation_Pct | % per year, > −100 | no | 0 | compounding, calendar years |
| Active_From_Year | integer year | no | = Cost_Year | key; row applies to visits from this year until the next row |
| Notes | text | no | — | |

### 1.2 Lookup and escalation (visit started in year Y = year of the visit start date)
1. Candidate rows: (Unit_Kind, Unit_Type) of the visited unit, same Event_ID (case-insensitive).
   If none, the rows with blank Unit_Type for that kind.
2. Row = the one with the **largest Active_From_Year ≤ Y**. None → no Event_Costs cost.
3. `cost = round2(Cost × (1 + Escalation_Pct/100)^(Y − Cost_Year))`. Integer exponent; a negative
   exponent (Y < Cost_Year) discounts.
4. LLP parts (`LLP_<sn>`) never use Event_Costs: their cost is the LLP catalogue (§B5.5).

### 1.3 Which cost a visit uses (one cost per event per visit, used for the EVENT_COST line, lesser-of claim and own share)
| Order | Source | Escalation | `note` |
|---|---|---|---|
| 1 | Event_History.Cost (performed visit) | none | "actual cost" |
| 2 | the lease's Lease_Events Params `event_cost` for this event (lease asset or its installed unit) | `escalate(event_cost, event_cost_date (else Rate_Start_Date, else Delivery_Date), Annual anniversaries, event_cost_escalation_pct (else the rate's Escalation_Pct), visit month)` | "lease event cost" |
| 3 | Event_Costs (§1.2) | calendar years from Cost_Year | "Event Costs <Active_From_Year>" |
| 4 | none | — | flag `no_event_cost`; no EVENT_COST line; own share unknown |

**Currency.** EVENT_COST carries its source's currency (Event_History.Currency, the rate currency
for order 2, Event_Costs.Currency). If it differs from the reserve currency: no conversion, flag
`cost_currency_differs`, and a lesser-of-cost claim falls back to the full balance (as for an
unknown cost today).

### 1.4 Example E1 — lookup inside and outside the rows
Rows (ENGINE, CFM56-5B4, PRSV): A = {Active_From 2020, Cost 4,200,000, Cost_Year 2020, 3.0 %, USD};
B = {Active_From 2025, Cost 5,000,000, Cost_Year 2025, 4.0 %, USD}; C (only in E1-e) =
{Active_From 2028, Cost 5,800,000, Cost_Year 2029, 4.0 %}.
| Case | Visit start | Row | Factor | Cost |
|---|---|---|---|---|
| a | 2024-06-30 | A | 1.03^4 = 1.12550881 | **4,727,137.00** |
| b | 2027-03-15 | B | 1.04^2 = 1.0816 | **5,408,000.00** |
| c (after last row) | 2031-05-31 | B | 1.04^6 = 1.265319018496 | **6,326,595.09** |
| d (before first row) | 2019-10-31 | none | — | no line, flag `no_event_cost` |
| e (Y < Cost_Year) | 2028-04-30 | C | 1.04^−1 | **5,576,923.08** |

### 1.5 Example E2 — the lease's own cost wins
Same as E1-b, plus lease L-EXA PRSV Params `{"event_cost": 5200000, "event_cost_date": "2026-07-01",
"event_cost_escalation_pct": 3.0}`. Visit 2027-03-15: anniversaries after 1 Jul 2026 up to
1 Mar 2027 = 0 → **5,200,000.00**. Visit 2027-08-31: 1 anniversary (1 Jul 2027) →
**5,356,000.00**. A unit of another lease / owned → Event_Costs (5,408,000.00).

---

## 2. Per-asset cash flow API

`GET /finance/cashflows/asset?kind=AIRCRAFT|ENGINE|APU&asset=<tail|serial>&mode=performed|projection|combined&from=YYYY-MM&to=YYYY-MM&rates=<label>,<label>`
(`rates` blank = all). Everything is computed over the whole lease (balances need every earlier
month), then filtered: **from/to and rate filters never change amounts or balances**; a hidden
rate is removed from `lines` and `totals`. An aircraft returns its own rates plus those of the
engines / APU installed on it (Fleet LHENG_ESN, RHENG_ESN, APU_SN), including their own leases;
an engine or APU returns its own.

### 2.1 Response
```json
{"asset": "TS-EXA", "kind": "AIRCRAFT", "mode": "combined",
 "status_month": "2026-11-01", "last_utilisation_month": "2026-11-01",
 "lines": [ ...line objects... ],
 "visits": [{"visit_id": "900111|2027-03-15", "unit_id": "900111", "serial": "900111",
             "event_ids": ["PRSV"], "start": "2027-03-15", "tat_days": 60, "return": "2027-05-14",
             "cost": 5408000.00, "claim": -1538400.00, "lessor_contribution": 0.00,
             "own_share": 3869600.00, "currency": "USD", "source": "projected", "flags": []}],
 "totals": [{"month": "2027-03-01", "currency": "USD", "rent": 300000.00, "mr": 16800.00,
             "event_costs": 5408000.00, "claims": 0.00, "own_share": 5408000.00, "total": 5724800.00}],
 "missing_status": [ ... ], "skipped": [ ... ], "issues": [["WARNING", "..."]]}
```

### 2.2 Line object (one per month × line)
| Field | Type | Meaning |
|---|---|---|
| month | `YYYY-MM-01` | |
| asset | text | the selected asset |
| lease_id | text / null | null for event costs of an owned asset |
| unit_id | text | unit carrying the line (tail for rent and airframe events) |
| serial | text | display serial: MSN (rent, airframe), ESN, APU S/N, component S/N |
| event_id | text / null | null for RENT |
| rate_label | text | `Rent`; `<Event_ID>` (airframe); `<Event_ID> ESN <sn>` (engine); `<Event_ID> S/N <sn>` (APU, components); combined rate = its name. One label = one reserve |
| line_type | enum §2.3 | |
| quantity | number / null | FH, FC, APU hours, or month fraction (MONTH basis, RENT); null for EVENT_COST, MR_CLAIM, MR_BALANCE |
| quantity_unit | FH / FC / APUH / MONTH / null | |
| rate | number / null | rate in force, full precision (MR, GAP); escalated monthly rent (RENT) |
| amount | number (2 dp) | signed (MR_BALANCE: the balance, never totalled) |
| currency | text | |
| balance_after | number / null | reserve balance after this line (MR_ACCRUAL, GAP, ADJ, MR_CLAIM, LESSOR_CONTRIBUTION, MR_BALANCE) |
| source | `invoiced` / `estimate` / `projected` / `actual_visit` | §2.3 |
| estimate_amount | number / null | our estimate, only when `source = invoiced` and \|amount − estimate\| ≥ 0.01 |
| in_shop_days | int / null | MR lines: days of the month the unit is off (own visits ∪ tail airframe visits, overlaps once); EVENT_COST: the visit's TAT |
| visit_id | text / null | `<unit_id>\|<start YYYY-MM-DD>` on EVENT_COST, MR_CLAIM, LESSOR_CONTRIBUTION |
| flags | list of text | §2.4 |
| note | text | method, cost source, reasons |

### 2.3 Line types and source
| line_type | Order in month | Source rule |
|---|---|---|
| RENT, RENT_REDUCTION | 0, 0.5 | approved invoice → `invoiced`; else month ≤ status month → `estimate`; else `projected` |
| MR_ACCRUAL | 1 | same as RENT, per reserve |
| GAP | 1.5 | `estimate` (Combined, status month only, §6) |
| ADJ_DEBIT / ADJ_CREDIT | 2 | as today (ledger → `invoiced`, else estimate / projected) |
| EVENT_COST | 2.5 | Event_History → `actual_visit`; projection → `projected` |
| LESSOR_CONTRIBUTION, MR_CLAIM | 2.9, 3 | MR_Ledger Claim → `actual_visit`; approved invoice claim line → `invoiced`; computed at an Event_History visit → `actual_visit`; at a projected visit → `projected` |
| MR_BALANCE | 4 | `projected` after the status month, else `estimate` (`balance_entered` flag when reset) |
| EOL_COMP | 5 | `projected` |
Within a month, lines sort by order, then unit_id, then rate_label.

### 2.4 Flags
`part_month` (delivery / redelivery proration) · `in_shop` · `no_utilisation` · `ratio_undefined` ·
`gap_negative` · `gap_unknown` · `balance_entered` · `invoice_difference` · `no_event_cost` ·
`cost_currency_differs` · `cap_binding` · `above_cap_forfeited` · `claimed_at_redelivery` ·
`status_date_differs` · `no_opening_balance` · `opening_from_history`.

### 2.5 missing_status and skipped
- `missing_status`: `[{unit_id, serial, unit_kind, event_ids, text}]`, text e.g. `ESN 900222: no
  current status for PRSV, LLP — shop visits not projected.` Shown on the page.
- `skipped`: `[{unit_id, event_id|null, reason}]`, reasons `no status, no rate, no cost` /
  `no rate or cost`. Not shown on the page (hover on a small "n skipped" count only).

---

## 3. Modes

S = **status month** = month of Config As_Of_Date (blank = today), the month the technical
projection treats Unit_Status as current. B = **last utilisation month** = latest month ≤ S with
a Historic_Utilization row for the unit (own row, else its tail's). Historic_Utilization after S
is ignored (WARNING, as today).

| | Performed | Projection | Combined |
|---|---|---|---|
| Months | first lease month (and each rate from its Rate_Start_Date / Rate_History Effective_From) … S | S+1 … redelivery | Performed months, then Projection months |
| Utilisation | Historic_Utilization (+ Derate). No row → no accrual, flag `no_utilisation` (months B+1…S) | Utilization projection × (1 − shop share) | each part as its mode |
| Rent | rent schedule (Lease_Periods, else lease / Fleet rent); approved invoice wins | same | same |
| Rates | Lease_Events + Rate_History in force, escalation §B5.3 | same | same |
| Visits | Event_History with Event_Date ≤ end of S: date and cost as recorded; claim in the Event_Date month | technical projection events with Date > end of S (§5) | both |
| Status needed | no | yes | yes (projection part) |
| Opening balance | 0 at the reserve start; entered rows reset (§7) | latest entered row ≤ end of S; else the Performed balance at end of S (computed, not shown, flag `opening_from_history`); else 0 (`no_opening_balance`); later entered rows reset | Performed balance at end of S **+ Gap** carried into S+1; entered rows reset |
| Gap | no | no | yes, in S (§6) |

Boundary: the last Performed month is S, the first Projection month is S+1. Months B+1…S carry
rent and actual visits but no accrual; their flying reaches the reserve through the Gap line.

---

## 4. Inclusion (per unit of the asset, per event)
"Rate" = a Lease_Events MR or EOL row that applies to the unit and event (unit row, all-units row,
or a combined rate whose `covers` names the event). "Cost" = an Event_Costs row for the unit's
kind/type and event (any year), or a lease `event_cost`. "Status" for an event = a Unit_Status
row (Unit_ID, Event_ID) with a counter, or an Event_History row for it (§B4.8); LLP parts =
LLP_Registry SLSV.

| Situation | Result |
|---|---|
| Unit has no status at all and none of its events has a rate or a cost | skipped quietly (`skipped`, reason `no status, no rate, no cost`) |
| Event has neither a rate nor a cost | skipped quietly (`no rate or cost`); its downtime still reduces flying |
| Event has a rate or a cost, status present | included: accrual, cost out, claim back |
| Event has a rate or a cost, status missing (Projection / Combined) | named in `missing_status`; that event: accrual still computed, no projected visit, cost, claim or Gap; other events run |
| Same, Performed mode | included (Performed needs no status); not named |

---

## 5. Projected shop visit with TAT

Visits come **only** from the technical projection's event log (`technical/engine.py` run on the
same dataset); the finance step never re-derives dates.

| Item | Rule |
|---|---|
| Visit | events of one unit with the same `Date` = one visit. `start = Date`, `tat_days = max(TAT_Days)` of those events (LLP events carry the engine SV TAT, §B4.9), `return = start + tat_days` days |
| Cost out | one EVENT_COST line per event of the visit (§1.3), month of `start`, escalated to that year |
| In the shop | interval `[start, return)`. Flight-based MR (FH / FC / APUH) quantity = monthly utilisation × lease-month fraction × (1 − off share); off share = `off_union` of the unit's own intervals and its tail's AIRFRAME intervals (overlaps once). `in_shop_days` = merged days in the month. MONTH-basis MR and rent continue |
| Airframe event | grounds every unit on the tail for its TAT (engines, APU, landing gear, propellers) |
| Calendar checks | restart from `return` (technical engine, T4) |
| Claim back | month of `return`, lease rules as today: balance, cap, Reimbursable, lesser-of-cost (§1.3 cost), lessor contribution, LLP per-part / pooled. Accrual of that month is posted first, then the claim (T8 open) |
| Back after redelivery | `month(start) ≤ redelivery month < month(return)` → claimed in the redelivery month, flag `claimed_at_redelivery` |
| Visit before delivery / after redelivery (leased asset) | no EVENT_COST, no claim (owned asset: cost shown) |
| Own share | `cost − |claim| − |lessor contribution|` per visit (may be negative; then flag) |

### Example T1 — PRSV, 60-day TAT, starting 15 Mar 2027 (Combined)
Inputs: Config As_Of 2026-11-30. Fleet TS-EXA (MSN 9001, LHENG_ESN 900111, RHENG_ESN 900222,
APU_SN 7001). Lease L-EXA AIRCRAFT TS-EXA, 2026-01-01 → 2029-12-31, USD, rent 300,000.00, no
escalation. Utilization TS-EXA: Annual_FH 3,720, Annual_FC 1,860, no month columns → 310.0 FH /
155.0 FC a month. Lease_Events: PRSV, MR, FLAT, FH, Rate 120.00, Unit_ID 900111, Rate_Start
2026-01-01, no escalation, Reimbursable Yes, no cap, Params `{"reimbursement": "lesser_of_cost"}`.
Events ENGINE CFM56-5B4 PRSV TAT_Days 60. Event_Costs row B (E1). Unit_Status 900111 PRSV present.
MR_Opening_Balances (L-EXA, PRSV, 900111, 2027-02-28) = 1,500,000.00. Projection event (test
input; today the engine dates visits at month end, open T5): Unit 900111, PRSV, Date 2027-03-15,
TAT_Days 60, Return_Date 2027-05-14.

| Month | Off days / flying share | MR_ACCRUAL qty × rate = amount | Other lines | balance_after | Month total |
|---|---|---|---|---|---|
| Mar 2027 | 17 / 14⁄31 | 140.0 × 120.00 = **16,800.00** | RENT 300,000.00; EVENT_COST **5,408,000.00** (in_shop_days 60) | **1,516,800.00** | **5,724,800.00** |
| Apr 2027 | 30 / 0 | 0.0 × 120.00 = **0.00** | RENT 300,000.00 | **1,516,800.00** | **300,000.00** |
| May 2027 | 13 / 18⁄31 | 180.0 × 120.00 = **21,600.00** | RENT 300,000.00; MR_CLAIM **−1,538,400.00** (lesser of cost 5,408,000.00 and balance 1,538,400.00) | **0.00** | **−1,216,800.00** |
| Jun 2027 | 0 / 1 | 310.0 × 120.00 = **37,200.00** | RENT 300,000.00 | **37,200.00** | **337,200.00** |
Visit: cost 5,408,000.00, claim −1,538,400.00, **own share 3,869,600.00**. Flags: Mar, Apr, May
MR lines `in_shop`. Feb 2027 MR_BALANCE = 1,500,000.00 with `balance_entered`.

- **T1-b (lease cost, E2):** EVENT_COST **5,200,000.00**, claim −1,538,400.00, own share **3,661,600.00**.
- **T1-c (redelivery 30 Apr 2027):** Mar as T1; Apr RENT 300,000.00, accrual 0.00, MR_CLAIM
  **−1,516,800.00** in April, flag `claimed_at_redelivery`, balance 0.00; no May lines; own share
  **3,891,200.00**.
- **T1-d (airframe grounding):** the visit is an AIRFRAME 12Y on TS-EXA, Date 2027-03-15, TAT 60;
  no PRSV visit. PRSV 900111 accruals are still 16,800.00 / 0.00 / 21,600.00 (engine on a grounded
  tail), no PRSV claim; a MONTH-basis 6Y rate of 10,000.00 stays 10,000.00 each month; rent
  300,000.00 each month.

---

## 6. Gap (Combined only)

Per unit and reserve with basis FH, FC or APUH, in month S:
1. Reading: the unit's **own** latest Historic_Utilization row ≤ B with TSN (CSN) filled, month R
   (a tail's TSN is never used for an engine / APU). None → flag `gap_unknown` (info), no Gap.
2. `expected = TSN_R + Σ FH of months R+1…B` (own rows, else tail rows; same for CSN / FC, APU hours).
3. `gap = status TSN − expected` (status = Unit_Status of that unit and event, else any row of the unit).
4. `gap ≥ 1.0` → one **GAP** line in S: `quantity = gap`, `rate` = the rate in force in S (ratio /
   derate of month S, else of month B), `amount = round2(gap × rate)`, added to the reserve after
   the S accrual. `gap ≤ −1.0` → no line, flag `gap_negative` on the S accrual with the numbers.
   |gap| < 1.0 → nothing. MONTH-basis reserves never get a Gap.

### Example G1 — positive gap
Inputs: fixture of T1 without the projection event, plus Lease_Events LLP MR FLAT FC 85.50 Unit
900111 from 2026-01-01. Historic_Utilization Tail 900111: Sep 2026 310.0 FH / 155 FC, TSN 45,050.0,
CSN 22,530; Oct 310.0 / 155; Nov 300.0 / 150. Unit_Status 900111: TSN 45,820.0, CSN 22,915.
MR_Opening_Balances 2026-10-31: PRSV 800,000.00, LLP 400,000.00.
Expected = 45,050.0 + 310.0 + 300.0 = 45,660.0 FH → gap **160.0 FH**; 22,530 + 155 + 150 = 22,835
FC → gap **80 FC**.
| Nov 2026 line | qty × rate | amount | balance_after |
|---|---|---|---|
| PRSV 900111 MR_ACCRUAL | 300.0 × 120.00 | 36,000.00 | 836,000.00 |
| PRSV 900111 GAP | 160.0 × 120.00 | **19,200.00** | **855,200.00** |
| LLP 900111 MR_ACCRUAL | 150 × 85.50 | 12,825.00 | 412,825.00 |
| LLP 900111 GAP | 80 × 85.50 | **6,840.00** | **419,665.00** |
Dec 2026 (projected, inherits 310 / 155): PRSV 37,200.00 → **892,400.00**; LLP 13,252.50 → **432,917.50**.

### Example G2 — negative gap
G1 with Unit_Status TSN 45,600.0, CSN 22,835 → FH gap −60.0, FC gap 0. No GAP lines. PRSV Nov
accrual flag `gap_negative`, note `status TSN 45,600.0 is 60.0 FH below 45,660.0 — not credited`.
Balances: PRSV **836,000.00**, LLP **412,825.00**.

---

## 7. Entered reserve balance resets the running balance

Every MR_Opening_Balances row of a reserve (not only the latest ≤ As_Of) resets it, **also when
dated after Config As_Of_Date** (the WARNING "after As_Of_Date — ignored" goes). Row dated D:
- Balance at end of day D = the entered Balance. The month containing D shows an MR_BALANCE line
  with `balance_entered`, note `entered X; computed Y; difference X − Y`.
- D not a month end: the month's MR_ACCRUAL keeps its full amount (cash), but only the share
  `(days in month − day(D)) ÷ days in month` of it is added to the balance after D.
- Ledger rows and claims dated ≤ D do not move the balance again (inside the entered figure).
- D before delivery → stands at delivery (INFO, as today). Currency ≠ reserve currency → C11, excluded.

### Example B1 (Combined, fixture of T1 without the projection event; Historic_Utilization Tail TS-EXA Jan–Nov 2026, 310.0 FH / 155 FC each, no TSN → `gap_unknown`)
MR_Opening_Balances PRSV 900111: 2026-08-31 = 1,000,000.00; 2027-01-31 = 1,200,000.00.
| Month end | Computed | Entered / result | balance_after |
|---|---|---|---|
| Aug 2026 | 8 × 37,200.00 = 297,600.00 | 1,000,000.00 (+702,400.00) | **1,000,000.00** |
| Sep / Oct / Nov 2026 | +37,200.00 each | — | **1,037,200.00 / 1,074,400.00 / 1,111,600.00** |
| Dec 2026 (projected) | +37,200.00 | — | **1,148,800.00** |
| Jan 2027 | 1,186,000.00 | 1,200,000.00 (+14,000.00) | **1,200,000.00** |
| Feb 2027 | +37,200.00 | — | **1,237,200.00** |
**B1-mid:** the 2027-01-31 row replaced by 2027-02-15 = 1,250,000.00 → Jan 2027 **1,186,000.00**;
Feb MR_ACCRUAL amount **37,200.00**, balance_after = 1,250,000.00 + 310.0 × 13⁄28 × 120.00
(= 17,271.43) = **1,267,271.43**; Mar **1,304,471.43**.

---

## 8. Approved invoice amounts replace the estimate

For each (lease, month, line) with approved Invoice_Lines (Approved = Yes):
- **Rent:** `amount` = Σ approved Rent lines of the month, compared with and replacing RENT +
  RENT_REDUCTION of that month (net); `source = invoiced`.
- **MR (each rate):** the approved line is posted to MR_Ledger (Accrual, Reference
  `<Invoice_No>/<Line_No>`, as today); that reserve's MR_ACCRUAL of that month takes the invoiced
  amount and the balance moves with it. Only that month and reserve are replaced: other months stay
  estimates, and computed claims at Event_History visits stay unless a Claim is in the ledger.
- `quantity` and `rate` stay ours (utilisation never changes); `estimate_amount` = our amount when
  different; flag `invoice_difference` when the §9.3 threshold is exceeded.
- Applies in any month, also after S (rent invoiced in advance). Rejected / pending lines → estimate.

### Example B2 — B1 plus approved invoice lines for Oct 2026
Rent 300,000.00; PRSV ESN 900111: 315.0 FH × 120.00 = 37,800.00.
- Oct RENT: amount **300,000.00**, source `invoiced`, estimate_amount null.
- Oct PRSV MR_ACCRUAL: quantity 310.0, rate 120.00, amount **37,800.00**, source `invoiced`,
  estimate_amount **37,200.00**, flag `invoice_difference` (600.00 > 186.00).
- Balances: Oct **1,075,000.00**; Nov **1,112,200.00**; Dec **1,149,400.00**; Jan 2027 computed
  1,186,600.00 → entered **1,200,000.00** (+13,400.00); Feb **1,237,200.00**.
- Same line rejected → Oct 37,200.00 `estimate`, balances as B1.

---

## 9. Invoice Controlling (Lease Manager tab after "Reserves & claims")

**What it is.** One screen per lease to check each lessor invoice against what the lease and our
utilisation say, line by line, and approve or reject it. Approved amounts then become the cash
flow history; utilisation is never changed.

### 9.1 Grids (`GET /invoice-control/{lease_id}?tab=rent|maintenance&from&to`)
Estimates are computed without the ledger (`run_full(..., use_ledger=False)`, Combined mode) so an
approved amount never becomes its own estimate. Rows = months from delivery to the later of S and
the last invoiced month.
| Sub-tab | Row | Columns |
|---|---|---|
| Rent | one per month | Estimate (RENT + RENT_REDUCTION), Invoiced, Difference (= Invoiced − Estimate), Diff %, Status, Invoice no., Explanation |
| Maintenance | one per month | per column group = one reserve (`rate_label`, order: airframe events, engine LH, engine RH, APU, landing gear / combined): Estimate (MR_ACCRUAL + GAP), Invoiced, Difference, Status; then Total estimate, Total invoiced, Total difference |
Cell JSON: `{estimate, invoiced, difference, difference_pct, status, flagged, explanation:
{category, text, utilisation_part, rate_part, residual}, lines: [{doc_id, invoice_no, line_no}]}`.
Status: `—` (no invoice) / `Pending` / `Approved` / `Rejected`; `flagged` shown as a mark.
Claim, Adjustment and EOL lines and lines not assigned are listed under the grid ("Other lines").

### 9.2 Matching invoice lines to rates
The extraction (`store/extract.py`) gets the lease's candidates for the invoice month:
`[{candidate_id, rate_label, event_id, event_name, unit_id, serial, position (LH=1, RH=2), basis,
rate_in_force, estimate_quantity, estimate_amount}]` and returns per line `candidate_id | null`.
The app then checks, in order: (1) a serial in the text must equal the candidate's serial;
(2) a position (#1, No. 1, Pos 1, LH, Left → LH; #2, No. 2, RH, Right → RH) must be the
candidate's position in that month (Unit_Movements, else Fleet); (3) the quantity unit word (EFH,
FH, HRS → FH; CYC, Cycles, FC → FC; APU HRS → APUH; monthly / month → MONTH) must equal the
candidate's basis. A failed check, or two candidates left, → not assigned (user picks).
| Invoice wording (example) | Maps to | Why |
|---|---|---|
| "Eng #2 Perf. Restoration" | PRSV ESN 900222 | performance restoration = PRSV; #2 = RH = RHENG_ESN |
| "No. 1 Engine Restoration Reserve – 300.0 EFH" | PRSV ESN 900111 | restoration = PRSV; No. 1 = LH; EFH = FH basis |
| "ENGINE LLP RESERVE – ESN 900111 (158 CYC)" | LLP ESN 900111 | LLP + serial; CYC = FC basis |
| "APU Hourly Reserve 250.0 APU HRS" | APU S/N 7001 | the lease's only APU rate; APUH basis |
| "Airframe 6 Year Check Reserve" | 6Y | 6 year = 6Y; monthly |
| "Landing Gear Overhaul Reserve (NLG/MLG)" | LG (combined rate) | landing gear → the combined rate covering NOSE_LG, MLG_LH, MLG_RH |
Not assigned: "Engine Reserves – Oct 2026" (two engine candidates, no serial or position).
Type Other, never matched: "Late payment interest".

### 9.3 Difference flag
`flagged = |Invoiced − Estimate| > max(0.005 × |Estimate|, 1.00)` (strictly greater, 2 dp). This
replaces the "every difference ≥ 0.01" setting (`reconcile.FLAG_MIN_DIFF`) for this tab.
Boundary: estimate 0.00 (unit in the shop), invoiced 1.00 → not flagged; 1.01 → flagged.

### 9.4 Explanation (first that fits; with both parts, the larger |part| is the category and both are listed)
Q = quantity, R = rate; i = invoice, c = ours. Parts: utilisation `(Q_i − Q_c) × R_c`, rate
`(R_i − R_c) × Q_i`, residual = difference − both.
| Category | Rule |
|---|---|
| Utilisation differs | Q_i given and `|Q_i − Q_c| > max(1, 0.005 × Q_c)` |
| Escalation not applied | R_i given and `|R_i − R_prev| ≤ 0.005`, R_prev = the rate before the latest escalation date ≤ month (rent: invoiced = previous-step rent × fraction, within the §9.3 threshold) |
| Wrong rate | R_i given, `|R_i − R_c| > 0.005`, not the case above |
| Unknown | none of the above (no quantity or rate on the line, or both match) |

### 9.5 Approve / reject
- Per line: Approve (assigned lines only) / Reject (reason required). Per invoice: Approve all
  pending assigned lines / Reject all pending lines (one reason). Other lines need no decision.
- Approve: Invoice_Lines.Approved = Yes; MR ≥ 0 → MR_Ledger Accrual, MR < 0 → Claim, Adjustment
  with Event_ID → Adjustment (existing `approved_invoice_effects`); Rent stays in Invoice_Lines
  and is read by the cash flow. The dialog previews the balance change per reserve first.
- Reject: Approved = No, Notes `Rejected: <reason>`; nothing posted. Undo approval deletes the
  ledger rows with that Reference.
- Invoice status: `pending_approval` while any assigned line is pending; then `rejected` if all
  rejected; `approved_with_difference` if any approved line is flagged or any line rejected;
  else `approved`. A flag stays after approval.

### Example I1 — invoice INV-0001, Oct 2026, lease L-INV (TS-INV; 900111 LH, 900222 RH, APU 7001)
Rates: PRSV all engines FLAT FH 100.00 from 2025-01-01, +4 % Annual, Escalation_Date 2026-01-01
→ 2026 rate 104.00 (R_prev 100.00); LLP 900111 FLAT FC 60.00; APU FLAT APU_HR 30.00; 6Y FLAT
MONTH 12,480.00; rent 300,000.00; no escalation except PRSV. Oct 2026 Historic_Utilization (own
rows): 900111 300.0 FH / 150 FC; 900222 290.0 FH / 145 FC; 7001 250.0 FH.
| # | Wording → rate | Estimate | Invoiced | Diff | Threshold | Flag | Explanation (parts) |
|---|---|---|---|---|---|---|---|
| 1 | "Eng #1 Perf. Restoration 300.0 EFH @ 100.00" → PRSV ESN 900111 | 31,200.00 | 30,000.00 | −1,200.00 | 156.00 | yes | Escalation not applied (rate −1,200.00) |
| 2 | "Eng #2 Perf. Restoration 300.0 EFH @ 100.00" → PRSV ESN 900222 | 30,160.00 | 30,000.00 | −160.00 | 150.80 | yes | Escalation not applied (rate −1,200.00); utilisation differs (+1,040.00); residual 0.00 |
| 3 | "ENGINE LLP RESERVE – ESN 900111 158 CYC @ 60.00" → LLP ESN 900111 | 9,000.00 | 9,480.00 | 480.00 | 45.00 | yes | Utilisation differs (+480.00) |
| 4 | "APU MR 250.0 APU HRS @ 32.50" → APU S/N 7001 | 7,500.00 | 8,125.00 | 625.00 | 37.50 | yes | Wrong rate (+625.00) |
| 5 | "Airframe 6 Year Check Reserve" → 6Y | 12,480.00 | 12,500.00 | 20.00 | 62.40 | no | — |
| 6 | "Basic Rent October 2026" → Rent | 300,000.00 | 302,000.00 | 2,000.00 | 1,500.00 | yes | Unknown |
| 7 | "Late payment interest" → Other | — | 412.50 | — | — | — | not matched |
Approve 1–5, reject 6 ("Rent amount not agreed") → status `approved_with_difference`. Ledger rows
dated 2026-10-01, Type Accrual: PRSV/900111 INV-0001/1 30,000.00; PRSV/900222 INV-0001/2
30,000.00; LLP/900111 INV-0001/3 9,480.00; APU/7001 INV-0001/4 8,125.00; 6Y/TS-INV INV-0001/5
12,500.00. Cash flow Oct 2026: those five MR lines `invoiced` (estimate_amount 31,200.00,
30,160.00, 9,000.00, 7,500.00, 12,480.00); RENT 300,000.00 `estimate`.

---

## 10. Consistency test — cash-flow visits equal the technical projection

`tests/finance/test_cashflow_by_asset.py::test_visit_dates_equal_the_technical_projection`, on a
fixture with one aircraft (two engines, APU, landing gear) whose Unit_Status puts, within 6 years:
a PRSV on each engine, an LLP replacement, an APU visit, a calendar 6Y, a HARD-linked pair (TAT
30 / 90), an airframe 12Y (TAT 45), and a visit that returns after redelivery; every event has a
rate or an Event_Costs row. Also run on the sample workbook used by the Events page tests.
1. `proj = technical.engine.run(ds)`; `events = GET /forecast/events` on the same session.
2. `cf = cashflow_by_asset(ds, asset, mode)` for `projection` and `combined`.
3. Assert, for units of the asset and included events, with Date in the lease window:
   - set of `(unit_id, event_id, start)` from `cf.visits` (source projected) == set of
     `(Unit_ID, Event_ID, Date)` in `proj.events` == the same from `/forecast/events` (exact dates);
   - EVENT_COST month = month(start); MR_CLAIM month = month(start + max TAT of that unit's events
     with that Date), or the redelivery month when it returns after redelivery;
   - `tat_days` = max TAT_Days of the visit; MR `in_shop_days` per month = merged days of the
     intervals from `proj.events` (own + tail airframe);
   - Projection and Combined give the same projected visits.
4. On failure print the rows only on one side. (FH per month may differ in the visit month —
   open T7; the test checks dates and days only.)

---

## 11. Edge cases
| Case | Rule |
|---|---|
| FC = 0 in a month | ratio = previous month's, else the table's lowest ratio; flag `ratio_undefined` when FH > 0 |
| Lease start / end mid-month | rent and MR × days fraction (`part_month`); visits outside the lease give no claim |
| No utilisation in a past month | no accrual, `no_utilisation`; MONTH basis accrues only with Config `MR_Without_Utilisation` = Yes |
| Event before delivery (Event_History) | no claim, no cost on a leased asset |
| Several events in one visit | one downtime (longest TAT), one claim month, one EVENT_COST line per event |
| Cap | `claim = min(balance, cap)`; excess forfeited, balance 0 (`above_cap_forfeited`), unless lesser-of-cost (rest stays) |
| Negative gap / negative EOL | gap: flag only; EOL MIRROR pays both ways, ONE_WAY floors at 0 (§B5.7) |
| Unit_Status TSN_CSN_As_Of month ≠ S | `status_date_differs` (info); S still used |
| Status for an event missing | §4 |
| Reserve currency ≠ lease currency | separate totals per currency, no conversion |

## 12. Changes from today's code (for the implementer)
| Today | This spec |
|---|---|
| Only the latest MR_Opening_Balances row ≤ As_Of is used; later rows ignored with WARNING; months before it give no lines | every row resets from its date (§7); history computed from the reserve start |
| Any MR_Ledger Accrual makes the ledger the whole history: computed history claims dropped, "ledger gap" WARNING | replacement per month and reserve (§8); no warning for estimate months |
| Ledger rows after the As_Of month ignored (except claims) | approved invoice rows apply in any month |
| Each event claimed at its own Return_Date | claim at the visit's return (longest TAT) |
| Lease `event_cost` escalated to the claim month | escalated to the visit month |
| No Event_Costs, no EVENT_COST / GAP lines, no rent from invoices | §1, §5, §6, §8 |
| Invoice flag at ≥ 0.01 | §9.3 threshold for Invoice Controlling |

## 13. CONFIRM
| # | Point | Default in this spec |
|---|---|---|
| 1 | Visit year before Cost_Year | discount (negative exponent) |
| 2 | Lease `event_cost` also drives the EVENT_COST line, not only the claim | yes, one cost per visit |
| 3 | Event_History visits: claim month | Event_Date month (no TAT) |
| 4 | Claim includes the accrual of the return month (T8) | yes (as today) |
| 5 | Status month from Config As_Of_Date, not Unit_Status TSN_CSN_As_Of | Config |
| 6 | Gap below 1.0 FH / FC / APUH ignored | yes |
| 7 | Projection mode without an entered balance | Performed balance at end of S |
| 8 | Mid-month entered balance: full cash, partial balance | yes |
| 9 | Lessor rent invoices net of rent reductions | net compare |
| 10 | Event costs on a leased asset only inside the lease | yes |
| 11 | Gap included in the status-month estimate of Invoice Controlling | yes |
| 12 | Cost in another currency than the reserve | full balance claimed, flag |

## 14. Acceptance tests (`tests/finance/test_cashflow_by_asset.py`, `tests/finance/test_event_costs.py`, `tests/finance/test_invoice_control.py`)
| Example | Test |
|---|---|
| E1 a–e, E2 | `test_event_cost_row_active_in_visit_year`, `test_lease_event_cost_wins` |
| T1, T1-b, T1-c, T1-d | `test_prsv_60_day_tat_from_15_march`, `…_lease_cost`, `…_back_after_redelivery`, `test_airframe_visit_grounds_the_engines` |
| G1, G2 | `test_positive_gap_one_line_in_status_month`, `test_negative_gap_flag_only` |
| B1, B1-mid | `test_entered_balance_resets_also_after_as_of`, `test_entered_balance_mid_month` |
| B2 | `test_approved_invoice_replaces_the_estimate` |
| I1, §9.3 boundary | `test_invoice_control_grid_and_explanations`, `test_difference_threshold_boundary` |
| §10 | `test_visit_dates_equal_the_technical_projection` |

## 13a. Decisions (main session, 2026-12-17)
All §13 defaults accepted, except #3: an Event_History visit is claimed in its return month
(Event_Date + the visit's longest TAT), the same as a projected visit, so TAT is applied the
same way to past and future visits. Claims already entered in MR_Ledger for that visit win
(no double claim).
