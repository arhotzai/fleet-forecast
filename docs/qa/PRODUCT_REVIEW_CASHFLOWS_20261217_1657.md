# Cash Flows page — product review (head of fleet finance, airline side)

Date 2026-12-17 16:57. Frontend `~/fleet-forecast-ui` 964445f, backend `~/fleet-erp` 078b819 + the
uncommitted Invoice Controlling work (not touched). Fake data only.

## How it was tested
- **Browser: blocked.** Both http://127.0.0.1:8080 and http://localhost:8080 open on the sign-in
  screen. I did not sign in (no passwords). The look, hover and click checks were done by reading
  the code and running the page's own logic on real backend output (below), not on screen.
  To finish the visual pass, sign in once and re-run this review.
- Servers already running: API 127.0.0.1:8000 (uvicorn --reload, SQLite store), UI 8080 (vite dev).
- Tests: frontend `src/components/cashflow` 13/13 pass; backend `test_cashflow_by_asset.py` +
  `test_event_costs.py` 33/33 pass.
- Fake workbook built for hand checks:
  `/private/tmp/claude-501/s/471337700270/scratchpad/qa/QA_CASHFLOW_sample_fake2.xlsx`
  (builder `.../qa/build2.py`). TS-QAX (A320X): LH QE101, RH QE102 (CFM56-5B4), APU QA701.
  Lease L-QAX 2025-07-01 → 2029-12-31, USD, rent 250,000, +2 % every 1 Jul from 2026.
  PRSV FLAT FH 110.00 (all engines, +3 % every 1 Jan from 2026, lesser of cost); LLP QE101 FLAT FC
  60.00; APU FLAT APU_HR 25.00; 6Y MONTH 8,000 (cap 400,000). Events TAT: PRSV 60, APU_SV 30, 6Y 21.
  Event_Costs PRSV 5.0 M (2025, 4 %), APU 450 k (2026, 3 %), 6Y 700 k (2026, 3 %). Entered balances
  30 Jun 2026. Event_History QE102 PRSV 10 Mar 2026, cost 4.8 M. As_Of 30 Nov 2026. Approved invoice
  INV-QA-2610 (Oct 2026: rent, PRSV QE101 = estimate, PRSV QE102 315 FH ≠ estimate), APU line pending.
  The backend ran in-process (`cashflow_by_asset`, `export_xlsx`, `export_csv`) and the frontend
  helpers (`monthRows`, `chartMonths`, `kpis`) ran with `tsx` on that output.

## What is right (hand-checked, all match to the cent)
| Check | Hand figure | App |
|---|---|---|
| PRSV rate 2026 / 2027 | 110 × 1.03 = 113.30; × 1.03 = 116.699 | same |
| Rent Jul 2026 / Jul 2029 | 255,000.00 / 270,608.04 | same |
| PRSV QE101 visit (projection 31 Jan 2027, TAT 60, back 1 Apr) | Jan 300 FH (30/31) × 116.699 = 35,009.70; Feb/Mar 0; Apr 36,176.69 | same, flag Shop |
| Event cost Jan 2027 | 5,000,000 × 1.04² = 5,408,000.00 | same, in visit month |
| PRSV QE101 claim Apr 2027 (return month) | min(5,408,000; 1,490,988.39) | −1,490,988.39, balance 0 |
| Gap Nov 2026 PRSV QE101 | 40,700 − (40,000 + 310 + 310) = 80 FH × 113.30 = 9,064.00 | same, one line |
| Gap Nov 2026 LLP QE101 | 20,350 − 20,310 = 40 FC × 60 = 2,400.00 | same |
| Entered balance 30 Jun 2026 resets | 1,200,000.00 (computed 415,338.00) | same, flag Entered |
| Approved invoice Oct 2026 | QE102 35,689.50 replaces 35,123.00, estimate kept, Diff flag | same; pending APU line stays estimate |
| 6Y visit 30 Nov 2027, TAT 21 | engines Dec 2027 11/31 × 310 = 110 FH; 6Y MONTH still 8,000; rent continues | same |
| 6Y claim Dec 2027 | 96,000 + 18 × 8,000 = 240,000 (cap 400k not hit) | same; own share 481,000 |
| Visit dates vs technical projection | proj.events | identical (start, TAT, return) |
| APU visit back after redelivery | claimed Dec 2029, flag Redel. | same |
| Month totals = Σ lines | | 0 mismatches over 54 months |
| Modes | Actual ≤ Nov 2026 only; Projected ≥ Dec 2026, opens from history (flag Hist.); combined both | as described |
| Cash chart | rent, MR paid, end of lease, event costs, claims only — no MR balance; tooltip rows only when ≠ 0; MR split per rate | as the user asked |
| Wording on screen | no "computed / performed / accrual / correction" in page text | clean (see P3-9 for notes and exports) |

---

## P1 — bugs / wrong numbers
| # | Area | What is wrong | Proposed fix | Files | Effort |
|---|---|---|---|---|---|
| P1-1 | Utilisation, engines | An engine without its own Utilization row gets **0 FH in the technical projection** (`util_map.get(uid)`), but the finance run uses the **tail's** FH for its MR. Result in the first fake workbook: PRSV QE101 (21,400 of 22,000 FH used) gets **no shop visit**, the reserve grows to 2.74 M "retained by lessor", no warning. The test fixture T1 hides this by injecting the visit. | Technical engine: an installed engine / APU without its own Utilization row inherits its tail's (same rule as finance). Until then, a WARNING on the page: "ESN QE101: no utilisation forecast — shop visits not projected". | `technical/engine.py` (~l.950), `financial/cashflow_asset.py` (missing_status) | S |
| P1-2 | APU MR | APU_HR basis in projected months uses the APU row's **Annual_FH** (310 h/month) instead of **Annual_APU_Hours** (200 h/month) that the technical projection uses. APU MR is 55 % too high (7,750 vs 5,000 a month) and the APU claim too (143,991.67 vs ≈130,156). | `ctx.util` / `_month_rows`: for APU_HR take the projection's `apuh` series. | `financial/engine.py` (`util`, `_month_rows`) | S |
| P1-3 | Shop months in history | Months ≤ status month are "never reduced". When an engine borrows its **tail's** history rows (no own rows), it is billed full aircraft FH while in the shop: QE102 Mar–May 2026 shows 310 FH each month with the Shop flag (22 / 30 / 8 days). Over-states MR by ≈69,100 and the claim by the same. The flag text even says "less flying, less MR". | Reduce by the off share when the row is the tail's (inherited); keep own-unit rows as reported. | `financial/engine.py` (`util`) | S |
| P1-4 | Missing status | A rate whose event is not tracked on the unit is never named. LLP QE101 has an MR rate but no LLP_Registry → no LLP visit ever, reserve 479 k "retained", `missing_status` empty. Same for a rate on an event missing from the Events sheet. | Add every event that has a rate on the unit (`_levs_for`) to `_unit_events`; LLP without registry → "ESN QE101: no LLP list — LLP replacements not projected." | `financial/cashflow_asset.py` (`_unit_events`, `_inclusion`) | S |
| P1-5 | Own share per month | Month total "Own share" = event costs + claims of that month, so it mixes visits: Apr 2027 shows **−1,027,488.39** (APU cost 463,500 minus the PRSV claim of another visit). A negative "own share" is meaningless; a window cutting a visit in two is also wrong in the KPI. | Keep the column but rename to "Shop net (cost − claims)"; show true own share per visit only (Visits table, KPI = Σ visits whose start is in the window). | `cashflow-asset.ts` (`kpis`), `CashFlowTable.tsx` (TOT_KEYS label), `cashflow_asset.py` (`_totals` key name kept) | S |
| P1-6 | Excel export | Sheet "Cash flow", per-rate **Amount = all lines of the rate**, so the event cost and the claim land in the MR column: PRSV QE101 Jan 2027 = **5,443,009.70** (35,009.70 MR + 5,408,000 cost); Apr 2027 = −1,454,811.70. Screen shows 35,009.70 / 36,176.69. | Amount = MR paid + Gap + adjustments only (same as screen); add columns "Event cost" and "Claim" per rate. | `cashflow_asset.py` (`export_xlsx`) | S |
| P1-7 | Export vs screen | With a rate hidden, Export sends `rates=` and the API drops that rate from **totals**; the screen's Month total keeps every rate. The file's totals then differ from the screen. | Either always export full totals (as the screen) or show the same reduced totals on screen; pick one rule and say it under the chips. | `AssetCashFlow.tsx` (`doExport`), `cashflow_asset.py` (`_totals`) | S |
| P1-8 | Utilisation chart | FH / FC / APU h per month = the **max quantity of the reserves**, not the aircraft's flying. Feb 2027: FH 310 (other engine), **FC 0** (LLP on the engine in shop), APU h 310 (P1-2). The chart looks like the aircraft flew 310 FH and 0 cycles. | Return the tail's FH / FC / APU hours per month in the API (`utilisation[]`), plot those; mark shop days per unit in the tooltip. | `cashflow_asset.py`, `cashflow-asset.ts` (`monthRows`), `CashFlowCharts.tsx` | M |

## P2 — missing industry logic
| # | What is missing | Proposed addition | Effort |
|---|---|---|---|
| P2-1 | **End-of-lease position.** 3.41 M of reserves is "retained by lessor" at redelivery in the fake case; the page only shows it as the last balance. | KPI "Left with lessor at redelivery" + one row per reserve (balance, EOL comp, return-condition hint). | S |
| P2-2 | **Claim basis.** The claim includes MR paid after the unit is back (T8: April accrual in the April claim). Many leases pay from the balance at induction. | Lease_Events Params `claim_balance_at` = `return` (default) / `induction`. | S |
| P2-3 | **Visit date at month end** (T5): QE101 crosses 22,000 FH on ~30 Jan, dated 31 Jan; 6Y dated 30 Nov. Shifts TAT, claim month and in-shop days. | Interpolate the day inside the month (FH-driven), keep month end for calendar checks with no day. | M |
| P2-4 | **Cost cash timing.** Event cost is out in the start month in one amount. Shops invoice on completion or in milestones (e.g. 30 % induction / 70 % return). | Event_Costs column `Payment_Profile` (start / return / split %). | M |
| P2-5 | **Claims on recorded visits are our estimate**, yet the source reads "Recorded visit" (looks booked). | Source "Estimate" until an MR_Ledger claim or approved invoice exists; "Recorded visit" only for the cost. | S |
| P2-6 | **MR_Ledger rows show as "Approved"** even if never checked in Invoice Controlling. | Separate marker "From ledger" vs "Approved invoice". | S |
| P2-7 | **Workscope / first-run vs mature cost.** Event_Costs has one cost per event and year. | Optional `Workscope` / `Run_No` key (first run, mature) in Event_Costs. | M |
| P2-8 | **Reporting currency.** Totals are split per currency; no USD view of a EUR lease. | Config FX rates per year + "Show in USD" toggle (no change to lease currency). | M |
| P2-9 | **Payment terms.** Everything is in the invoice month; treasury needs the pay month (e.g. MR due 10 days after month end, rent in advance). | Lease Params `rent_in_advance`, `mr_pay_days`; a "Paid in" month view. | M |
| P2-10 | **Sensitivity.** No utilisation ± % or cost escalation ± % what-if. | Two sliders on the page, recompute in session only. | M |
| P2-11 | **Ratio noise on APU.** APU rows have FC 0 → every APU month carries `ratio_undefined` ("ratio undefined (FC = 0)" in the hover) though the rate is FLAT per APU hour. | Skip the ratio note for FLAT and APU_HR rates. | S |

## P3 — UI / wording
| # | Where | What | Fix | Effort |
|---|---|---|---|---|
| P3-1 | Monthly table, Month total | No **MR** column; Total = rent + MR + costs + claims but MR is not shown, so a row can't be added up (worse with hidden rates). | Add "MR paid" between Rent and Event costs. | S |
| P3-2 | Monthly table, rate cell | In the status month Amount = MR + Gap (44,187.00) while Qty × Rate = 310 × 113.30 = 35,123.00. | Show qty "310 + 80" or a second line "Gap 9,064.00". | S |
| P3-3 | Visits table | Shows Return month but not the **claim month** (APU visit 31 Dec 2029: Return Jan 2030, claimed Dec 2029); no flags (Redel., Cap), no lessor contribution, no exact dates, no Source column (the export has one). | Add Start date, Claim month, Contribution, Flags, Source. | S |
| P3-4 | KPI tiles | "Claims back" positive, the table shows claims negative (green). "Reserve balance" has no date. "Rent + MR paid" includes end-of-lease compensation. | "Reserve balance at Dec 2029"; sign rule noted in hover; EOL in its own tile when ≠ 0. | S |
| P3-5 | Missing-status box | Serial and events are printed twice ("QA701 · APU_SV — APU S/N QA701: no current status for APU_SV …"). | Print `text` only. | S |
| P3-6 | Flag "Shop" on MONTH rates | 6Y (per month) carries the Shop flag and the text "less flying, less MR", but its amount does not change. | No `in_shop` badge on MONTH basis, or text "In the shop; per-month rate continues". | S |
| P3-7 | Legend | "Approved — invoice checked in Invoice Controlling": that tab is not live yet. | "Approved — from an approved invoice" until the tab ships. | S |
| P3-8 | Exports | Two different exports: panel menus (client side) and the main Export (server). Server file says "combined", "invoiced / estimate / projected", MR_ACCRUAL, number format General (no 2 dp, no thousands). | Use screen words (Actual & projected, Approved, Estimate · not checked yet, MR paid), format `#,##0.00`, add a "Visits" sheet. | S |
| P3-9 | Notes shown on hover / in exports | "entered … ; **computed** 415,338.00; difference …", "MR_Ledger **Accrual**; INV-QA-2610/2", "FLAT per FH", "lesser of event cost (Event_Costs) 5408000.00 and reserve 1490988.39" (no thousands separators), "EOL not **computed**". | "entered 1,200,000.00 on 30 Jun 2026; our figure 415,338.00; difference 784,662.00"; "Approved invoice INV-QA-2610 line 2"; format numbers. | S |
| P3-10 | Quick picks | "Last 12 months" / "Next 5 years" use the browser's today, not the status month; with an older As_Of, "Last 12 months" includes projected months. | Anchor on the status month; label "Last 12 months (to Nov 2026)". | S |
| P3-11 | Lines table | No Flags and no Note columns (note only as row hover); no rate label column. | Add Flags (badges) and Note (truncated) columns. | S |
| P3-12 | Sign-in | Could not view the page (signed out on both hosts). | — (re-run visual pass after sign-in) | — |

## Info tips (ⓘ) — page / control / hover text
| Control | Hover text |
|---|---|
| Asset kind | Pick Aircraft, Engine or APU. An aircraft also shows its installed engines and APU. |
| Asset | The asset to show. Type to search, e.g. "TS-QAX" or "ESN QE101". |
| Mode | Actual = past months from reported flying. Projected = future from your current status; Actual & projected joins both and carries the balances. |
| From / To + quick picks | Limits the months shown; balances never change. Example: "Next 5 years" from the status month. |
| Rate chips | Click a reserve to hide it from charts and table. Totals stay for the whole asset. |
| Event / Asset-serial filter | Keeps only the reserves of these events or units. Example: PRSV on QE101 only. |
| Export | Excel = this screen plus every line; CSV = every line. Uses the same filters. |
| KPI Rent + MR paid | Rent and maintenance reserves billed in the window. Approved invoice amounts win over estimates. |
| KPI Claims back | Money the lessor pays back for shop visits in the window. Shown positive here, negative in the table. |
| KPI Event costs | Shop visit costs starting in the window, priced in the visit year. Example: 5.0 M × 1.04² = 5.41 M in 2027. |
| KPI Own share | Cost minus claim, per visit. What the shop visit really costs you. |
| KPI Reserve balance | Sum of reserve balances at the last month shown. At redelivery it is what the lessor keeps. |
| KPI Checked | Past months where every rent and MR figure comes from an approved invoice. |
| Cash chart | Bars = cash per month: up is paid out, down is received. Hatched = projected; click a bar to open the month. |
| Reserve balances chart | One line per reserve. Drops to zero at a claim, then builds again. |
| Utilisation chart | Aircraft flying per month. Shaded months = a unit in the shop. |
| Monthly table, Gap chip | Flying since the last report, found from the status TSN/CSN. Billed once in the status month. |
| Monthly table, Entered badge | Balance reset to the figure you entered. Example: 1,200,000 on 30 Jun 2026. |
| Monthly table, Diff badge | Approved invoice differs from our estimate. Hover the amount to see our figure. |
| Shop visits, TAT days | Days in the shop. No flying and no hourly MR for those days; rent continues. |
| Shop visits, Return / Claim | Claim is paid the month the unit comes back. Back after redelivery = claimed at redelivery. |
| Lines, Source | Approved = invoice approved; Estimate = utilisation × rate; Projected = future; Recorded visit = from Event History. |
| Missing status | A reserve without current TSN/CSN gets no projected shop visit. Add Unit_Status to fix. |

## Top 5 upgrades (value to a fleet-finance team)
1. **P1-1 + P1-2 + P1-3 utilisation fixes** — engines inherit tail flying in the projection, APU uses APU hours, shop months in history reduce inherited flying. Without these, visits and claims are missing or overstated.
2. **P1-4 missing rate status** — every reserve with a rate but no way to trigger a visit is named on the page.
3. **P1-6 / P1-7 / P3-8 export = screen** — Excel the CFO can use as is: same amounts, words, number format, plus Visits.
4. **P2-1 end-of-lease position** — reserves left with the lessor and EOL compensation per reserve, one tile.
5. **P1-5 + P3-1 + P3-3 shop net and visit detail** — true own share per visit, MR column in month totals, claim month and flags in Visits.
