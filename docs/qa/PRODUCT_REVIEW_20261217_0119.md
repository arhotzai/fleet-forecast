# Fleet Forecast: product review, round 2 (2026-12-17 01:19)

Scope: TAT in the projection and in finance, the spare engine question, specs for F5 / F7 / F10, and a re-check of F9.
Method: code reading and hand-worked scripts run against `technical/engine._project_unit` and `financial/engine.run`. No browser was used. `pytest tests/technical/test_apu_hours.py tests/finance/test_engine.py`: 32 passed.
Scripts: `/private/tmp/claude-501/s/471337700270/scratchpad/t1.py` (projection) and `t2.py` (finance).

## 1. TAT: what the hand checks show

| # | Case (input) | Hand result | App | Verdict |
|---|---|---|---|---|
| A | Engine, FH limit 3,000, 2,900 used, 300 FH/month, TAT 92, SV month Jan-27 | Off wing 31 Jan → 3 May. Feb–Apr 0 FH, May 29/31 × 300 = 280.6. Next SV: 200 + 280.6 + 300 × 9 ≥ 3,000 → **Feb-28** (without TAT: Nov-27) | Feb-28; series 200 / 200 / 200 / 200 / 480.6 | OK |
| B | Finance, 100 USD/FH, 304.17 FH/month, SV 31 May-25, TAT 45 → back 15 Jul | May 304.17 × 30/31 = 294.35; June 0; July 304.17 × 17/31 = 166.80; claim in July = 4 × 30,416.67 + 29,435.48 + 16,680.11 = **167,782.27** | 294.35 / 0 / 166.80 / −167,782.27 | OK |
| C | Airframe C-check TAT 61 grounds an engine on the same tail | Jan 30/31 × 300 = 290.3; Feb, Mar 0; Apr 1–2 off → 290 | 290.3 / 0 / 0 / 290 | OK |
| D | SV starts 30 Nov-25 inside the lease, TAT 45 → back 14 Jan-26, redelivery 31 Dec-25 | Lessee claims the reserve (333,569) after the SV is done | **No claim. 333,569.48 "retained by lessor"** | **WRONG (T1)** |
| E | HARD link A (TAT 30) → B (TAT 90), same engine, same date | Engine off wing 90 days (until B returns on 1 May) | Projection: off 30 days only, flies 290 FH in March. Finance: off 90 days (max of the two). **Two answers.** | **WRONG (T2)** |
| F | LLP reaches its limit (engine SV TAT 60 exists) | An LLP replacement is a shop visit, so the engine is off wing | TAT 0: the engine keeps flying | **WRONG (T3)** |
| G | 24-month calendar C-check, TAT 61, starts 31 Jan-27 | Next due 24 months after release (2 Apr-27) → Apr-29 | Jan-29 (counted from the start) | WRONG (T4) |

## Findings

| id | sev | area | checked | wrong / missing | proposed fix | files | effort |
|---|---|---|---|---|---|---|---|
| T1 | HIGH | TAT · claims at lease end | Case D | A SV that **starts inside the lease** and returns after redelivery gives no claim. The whole reserve shows as retained by the lessor. This also hits every redelivery-condition SV with TAT > 0: it is dated in the redelivery month, so its Return_Date always falls after the lease end. | Decide eligibility on the SV **start** (removal) date. Book the claim in the return month even when that month is after redelivery, and add a "post-lease claim" line. Place redelivery-condition SVs so they **finish** by redelivery: start = redelivery − TAT. | financial/engine.py `_done`, `_sv_months`, balance loop near 1130; technical/engine.py redelivery block in `_project_unit` | M |
| T2 | HIGH | TAT · linked events | Case E | The projection uses `max(TAT)` over `reset_now` only. Events pulled in by a hard link or soft bundle are ignored. Finance uses all events of the unit. The SV Dashboard and MR then disagree, and the next SV is projected too early. | Take the TAT over `reset_now ∪ cascaded` (the longest workscope sets the downtime). Return the chosen TAT from `_apply_resets`. | technical/engine.py `_apply_resets`, `_project_unit` (~664) | S |
| T3 | MED | TAT · LLP replacement | Case F | LLP events have no `tat`, so an LLP at its limit grounds nothing. In practice an LLP change needs a shop visit, usually 45–90 days. | Give an LLP event the TAT of the engine's LLP link event (the `llp_rule` event), or add an Events row "LLP_REPLACEMENT" with its own TAT_Days. | technical/engine.py LLP `live[...]` build | S |
| T4 | MED | TAT · calendar intervals | Case G | Calendar events restart at the SV start, not at release. The next C-check comes about TAT earlier than the MPD says. | For CALENDAR drivers, set `slsv = −TAT/30.44` after the reset, so the count starts at Return_Date. Optional per-event "interval from: start / release" (default release). | technical/engine.py `_apply_resets` | S |
| T5 | MED | TAT · removal date | Case A | The SV is dated at month-end and the in-month overflow (200 FH) is carried as if flown after the SV. With TAT this starts downtime about half a month late and books flying the engine never did. | When TAT > 0: removal day = month start + days × (limit − SLSV_before) ÷ month usage. Start the downtime there, and set the post-SV SLSV to 0, not to the overflow. Keep current behaviour when TAT = 0. | technical/engine.py `_project_unit`, `_apply_resets` | M |
| T6 | LOW | TAT · overlap rule | Code | Overlapping downtimes combine differently. The projection multiplies them ((1−a)(1−b)), finance takes the max. Example: engine off 1–15 Jun and aircraft off 10–25 Jun. The union is 25/30, so 16.7 % flies. The projection gives 23.3 %, finance 46.7 %. | Use one helper for both: the union of intervals per unit and month (merge the intervals, then sum the days). | technical/engine.py `downtime_fraction`; financial/engine.py `off_share` | S |
| T7 | LOW | TAT · event month | Case A vs B | The projection counts the full event month (`k[:i+1] = 1`), but finance takes off the last day (1/31). The FH on the dashboard and the MR differ slightly. | Same helper as T6; it is resolved together with T5. | same | S |
| T8 | LOW | TAT · claim amount | Case B | The claim in the return month includes MR accrued after the return (166.80 FH in July). Many leases cap the reimbursement at the reserve **at removal** and put later payments toward the next SV. | Add an option "claim from balance at: removal / return (default return)". | financial/engine.py claim block | S |
| T9 | MED | F9 + TAT | Code | `is_replaced` tests the **claim** month (return), not the removal month. A removal inside the replacement window that returns after End_Date is then claimed. | Test the removal (start) month. | financial/engine.py ~937, provisions.py `is_replaced` | S |
| F9 | MED | Replacement engine (re-check) | provisions.py 170–200, engine.py 933–943 | **Unchanged.** The SV is still projected on the original ESN (its counters reset as if restored), MR keeps accruing on the original ESN at the aircraft's FH, and no claim is made. The physical swap is not modelled: the replacement ESN, its condition and its MR are all missing. At lease end the reserve shows as retained, with no note that it relates to a swapped engine. | See section 3. | provisions.py, financial/engine.py, technical/engine.py | M |
| S1 | MED | Spare engine (not modelled) | Design | The current model implicitly assumes a spare is always there: the airframe, APU and other engine keep flying, and only the removed ESN stops. For a lessor (single-aircraft leases) that is right for MR. For an airline it misses the FH and SV cost of the spare, the spare count needed, and the rent reduction when a lessee spare sits on a leased aircraft. | See section 2. | technical/engine.py, provisions.py | L |

## 2. Spare engine: does it matter, and how to model it

It matters for airline fleet planning: spare FH pull its SVs forward, spare coverage (spares needed for N removals a year × TAT) has to be planned, and short-term lease-engine cost has to be budgeted. It also matters for the lessor link: the Special provisions rent reduction only uses the Engines location history today, not the projected removals. MR on the leased engine is right without it.

Proposed model (opt-in; today's behaviour is the default "spare assumed, not tracked"):
1. Config `Engine_Removal_Cover` = `Spare assumed` (current) | `Spare pool` | `Aircraft grounded`.
2. Spare pool = Fleet / Components units with Tail = SPARE of the same Unit_Type (thrust-compatible via Thrust map), plus an optional `Spare_Lease` row (daily rent, use fee per FH, swap days).
3. At each projected engine removal with TAT > 0, pick the first spare that is free on the removal date (earliest available, then the lowest SLSV). The spare flies the tail's FH/FC from removal + swap days to the return date, so its counters advance and its own SVs and MR follow. The original ESN reinstalls on return ("loan" mode, the simple and usual planning view).
4. If no spare is free: use `Aircraft grounded` → every unit on the tail stops (the same mechanism as AIRFRAME grounding), and list the AOG days. Alternatively use a short-term lease engine, cost = days × daily rent + FH × use fee.
5. Outputs: spare utilisation per month, "removals not covered", AOG days per tail, and lease-engine cost. When a lessee spare sits on a leased aircraft, feed the Rent reduction provision from these projected installs.

## 3. F9: how the replacement-engine provision should accrue

At the swap date D (= the projected removal of engine X in the window):
- **Original X**: leaves the tail. In the projection it goes to the lessor (stop projecting it on this tail, no SV cost for the lessee). Its reserve is handled by a new Params `reserve_at_swap` = `retained by lessor` (default) | `transferred to replacement` | `refunded to lessee`, with one ledger line on D.
- **Replacement R**: new optional fields `replacement.esn`, `replacement.tslsv_fh`, `replacement.llp_cycles_used` (blank = zero-time). R flies the tail's FH/FC from D + swap days. The MR on R uses the same rates and a new ledger key `lease|event|R` (or X's key when `transferred`).
- Window test on D (the removal month), not on the return month (T9).
- Worked example: rate 100 USD/FH, 300 FH/month, swap 1 Jul-27, X balance 1.2 M, `retained`. June: X +30,000 → 1,230,000. On 1 Jul a line "X reserve 1,230,000 retained by lessor (replacement engine)" takes X to 0. July: R +30,000. No claim for X.

## 4. Spec F5: per-LLP sub-ledger

**Data**: no new input is needed. It uses LLP_Registry (Unit_ID, LLP_SN, LLP_PN, Life_Limit, SLSV), LLP_Catalog (Price_History by year) and the lease LLP rate (Params `llp_source=catalog`, `llp_reserve=per_llp`). Optional: `LLP_SN` column in MR_Opening_Balances and MR_Ledger for a per-part opening or an actual figure.

**Formulas** (part i, month m, year y = year of m):
- `L_i` = effective limit (registry limit, or the thrust-prorated limit when proration is on) × (1 − stub %).
- `r_i(y)` = price_i(y) ÷ L_i. After the last catalogue year: r_i(last) × (1 + Esc %)^(y − last). For non-catalogue escalation: r_i(y0) × factor(m).
- `acc_i(m)` = r_i(y) × FC(m) × (1 − off_share) × lease-day fraction. Σ_i acc_i(m) must equal the engine LLP accrual of that month; put the rounding residual on the largest part.
- `B_i(m)` = B_i(m−1) + acc_i(m) − claim_i(m).
- Opening balance: split by `acc_i` share of the opening month, unless a per-SN opening is given.
- Actual MR_Ledger accrual (engine-level invoice): split pro rata to the computed acc_i of that month.
- Claim at the replacement of part i: `claim_i = min(cost_i, B_i, cap_left, engine LLP balance)`. When F7 is on, also ≤ `E_i` (see F7).
- New part: the old S/N row closes. A new row starts at B = 0 with the new part's r_i (new P/N → new limit and price). The removed part's leftover B_i stays in the engine reserve (Params `llp_leftover` = `stays in pool` (default) | `retained`).

**Worked example** (2 LLPs, 100 FC/month, lease 1 Jan-25 → 31 Dec-26, no stub):
- PA: limit 20,000, price 400,000 (2025) / 440,000 (2026) → 20.00 / 22.00 per FC.
- PB: limit 10,000, price 100,000 / 120,000 → 10.00 / 12.00 per FC.
- At 30 Jun-26: PA = 12 × 100 × 20 + 6 × 100 × 22 = **37,200**. PB = 12 × 100 × 10 + 6 × 100 × 12 = **19,200**. Total 56,400.
- Today (fixed start-year weight 2/3 : 1/3): PA 37,600, PB 18,800. **PB is short-changed by 400** (2.1 %). The gap grows each year in which the parts escalate differently.
- Claim for PB replaced in Jun-26 at 120,000: claim = min(120,000, 19,200) = **19,200**. PB restarts at 0 and the PA sub-balance stays 37,200.

**Edge cases**: a part without price or limit is excluded from the rate and the sub-ledger (warning; this exists today). Catalogue in another currency: skip, with a warning (F13). Two parts with the same S/N: key on (P/N, S/N). Pooled mode: the sub-ledger is shown for information only, and claims draw on the total. A combined LLP + engine rate cannot be per-LLP (warn).

**UI**: Reserves & claims, LLP row → expand "By part": S/N, P/N, description, limit, rate/FC this year, accrued, claimed, balance, cycles left. The footer total equals the engine row.

## 5. Spec F7: LLP reimbursement prorated by life used during the lease

**New Params** `llp_reimb` = `full` (current, default) | `prorated_lease_life`.

**Data**: cycles used by each part at delivery. Preferred source: a new optional column `LLP_Registry.CSN_At_Delivery` or a sheet `Lease_LLP_Delivery` (Lease_ID, LLP_SN, Cycles_Used_At_Delivery). Fallback: registry cycles used at its as-of date − FC flown on the engine between delivery and that date (from history), with an INFO note. A part installed during the lease uses its cycles at installation (0 when new).

**Formula** for part i removed at date R:
- `used_i` = cycles used at R − cycles used at max(delivery, installation). Count against the full limit; the stub is not part of life used.
- `E_i` = cost_i(R) × used_i ÷ Limit_i. cost_i is the invoice when known, else the catalogue price of year(R) (escalated after the last year).
- `claim_i = min(E_i, B_i or the engine balance, cap_left)`.
- The lessee pays `cost_i − claim_i`. Add an optional auto lessor contribution = cost_i × used_before_delivery ÷ Limit_i, when the lease says so (use the existing Lessor contribution, mode "LLP pre-delivery life").
- Thrust proration on: use the **life fraction** consumed, Σ cycles_at_thrust_k ÷ Limit_k, instead of used_i ÷ Limit_i.

**Worked example**: PA limit 20,000, delivered with 8,000 used, replaced at its limit in 2033, catalogue 2033 = 500,000, rate 25/FC (2033 price ÷ limit), so roughly 12,000 FC were paid.
- E = 500,000 × 12,000 ÷ 20,000 = **300,000**. If the PA sub-balance is 290,000 (earlier, cheaper years), the claim is **290,000**.
- The lessee pays 210,000. Of this, 200,000 (8,000 ÷ 20,000 × 500,000) is pre-delivery life, the lessor's share when a contribution clause exists.
- Today the app claims min(500,000, sub-balance) = 290,000. That is the same here, but it overpays whenever the reserve exceeds E. Example: with an opening balance transferred in, a sub-balance of 380,000 gives 380,000 today versus 300,000 by the formula.
- Soft-bundled early removal at 18,000 used: E = 500,000 × 10,000 ÷ 20,000 = 250,000.

**Edge cases**: delivery cycles unknown → fall back to `full`, with a warning per part. used_i ≤ 0 → no claim. A part replaced twice in the lease → each removal uses its own install point. An actual Event_History invoice beats the catalogue.

## 6. Spec F10: claim checks in Reserves & claims

On the Add claim form and on each MR_Ledger CLAIM row, compute and show: **Balance before · Claim · Balance after · Max claimable (and which limit binds)**.

`Max claimable = min(balance at the claim date, cap − already claimed for this SV, invoice cost − lessor contribution [lesser-of], per-LLP B_i [per_llp], E_i [F7])`. The balance at the claim date is the end of the previous month + the accruals of the claim month up to the date.

| check | rule | message (warning, not blocking) |
|---|---|---|
| C1 balance | amount > balance | "Claim 3,100,000 is above the reserve 2,850,000 on 10 May 2027." |
| C2 cap | amount > cap left | "Above the 2,500,000 cap for this shop visit." |
| C3 lesser-of | amount > invoice − contribution | "Above the invoice less lessor contribution (2,900,000)." |
| C4 reimbursable | event Reimbursable = No | "This reserve is not reimbursable under the lease." |
| C5 matching SV | no projected or history SV of this unit/event with start ≤ date ≤ return + 180 days | "No shop visit of HSV on V13090 near this date." |
| C6 lease window | SV start outside [delivery, redelivery] | "Shop visit started outside the lease." |
| C7 currency | ≠ lease currency | "Currency differs from the lease (USD)." (block) |
| C8 duplicate | same reference, or the same amount ± 1 within 30 days | "Looks like a duplicate of REF-123." |
| C9 LLP part | per_llp and no S/N chosen | "Choose the LLP S/N; the claim uses its own share." |

Add a **Status** column (Draft / Submitted / Approved / Paid / Rejected; only Approved and Paid reduce the balance) and **Not reimbursed = invoice − approved**.

**Worked example**: HSV, reserve 2,850,000 on 10 May 2027, cap 2,500,000, invoice 2,900,000, lessor contribution 600,000, claim entered 3,100,000.
- Max = min(2,850,000, 2,500,000, 2,300,000) = **2,300,000** (lesser-of binds).
- Show C1, C2 and C3. Balance after, if accepted as entered: −250,000 (shown red).
- At 2,300,000: balance after = 550,000, which stays in the reserve.

## Info-icon (ⓘ) hover texts (new items)

| page | control | hover text |
|---|---|---|
| My Database · Events | TAT_Days | Days from removal until the unit is back in service; it flies nothing in between and the claim falls on its return. Example: 60 → an SV on 31 Mar returns on 30 May. |
| Lease Manager · Reserves & claims | Max claimable | The most you can claim now: the smallest of the balance, the cap and the cost limits. The limit that binds is named. |
| " | Claim status | Only Approved or Paid claims reduce the reserve. Example: Submitted 2.3 M shows as pending. |
| " | By part (LLP) | Each LLP's own reserve: what it earned at its price, minus its claims. Example: PB 19,200 on 30 Jun-26. |
| Lease Manager · Rates (LLP) | LLP reimbursement: full / prorated | Prorated pays only the life used during this lease. Example: 12,000 of 20,000 FC used × 500,000 = 300,000. |
| " | Cycles at delivery | LLP cycles already used when the engine was delivered; the lessee does not pay for them. Example: 8,000. |
| Lease Manager · Special provisions | Reserve at swap | What happens to the removed engine's reserve when the lessor's engine goes on. Example: retained by lessor. |
| " | Replacement engine ESN / condition | The engine the lessor provides and its hours since last SV; MR then accrues on it. Blank = zero-time. |
| Config | Engine removal cover | What flies while an engine is in the shop: spare assumed, a spare from your pool, or the aircraft is grounded. |

## Top 5 upgrades (by value to a fleet-finance team)

1. **T1: claims for SVs that finish after redelivery, and redelivery SVs that finish by redelivery.** Today the full reserve looks forfeited, which is the biggest number error found.
2. **T2 + T3: one downtime per shop visit (the longest linked workscope, LLP changes included),** so the SV Dashboard and MR agree.
3. **F10: claim checks with Max claimable and Status.** These are the controls a lessor's claims desk works with every day.
4. **F5 + F7: per-LLP sub-ledger and prorated LLP reimbursement.** They stop the drift between parts and the overpayment when the reserve exceeds the life used during the lease.
5. **F9 + spare cover: model the physical swap** (the replacement ESN and its MR, the reserve at swap) and an optional spare pool with AOG days.
