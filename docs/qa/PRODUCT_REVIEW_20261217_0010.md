# Fleet Forecast: product review (fleet-finance view), 2026-12-17

Scope: Lease Manager (Rates: Add an event rate incl. combined, per-engine and LLP rate; Reserves & claims; Special provisions) and My Database (Fleet, LLP registry, LLP catalogue, Thrust map, Engines location, Utilisation, Derate, Events). TAT is covered as advice only.

How it was tested: the UI could not be driven (see F1, F2). The local store was empty ("Session only, nothing saved"), and nothing was uploaded because the app was not reachable from a signed-in origin. The LLP maths was checked from code with the dummy files: `read_llp_registry` on `LLP_registry_SX-DVS_1_Nov2026.xlsx` returns 30 rows for engines V13090 and V13100. `tech.llp_rate` with `LLP_catalogue_dummy_price_years.xlsx` gives the results below. `pytest -k llp` passes 15 of 15.

Hand check for engine V13090 (15 LLPs, USD, catalogue years 2024–2027):
- 2026: Σ price ÷ limit = **279.00 per cycle**. The app gives 279.00.
- With a 10 % stub: 279 ÷ 0.9 = **310.00**. The app gives 310.00.
- 2027: 294.35 (catalogue +5.50 %). Years after 2027 stay at 2027 prices, and the default Escalation % then applies.

## Findings

| id | sev | area | checked | wrong / missing | proposed fix | files | effort |
|---|---|---|---|---|---|---|---|
| F1 | HIGH | Environment / API | Opened http://127.0.0.1:8080 | The backend CORS list allows `http://localhost:8080` only. At 127.0.0.1:8080, every `/db/status` call is blocked: My Database shows a skeleton forever, and Lease Manager wrongly says "You have no database yet. Start one…". At localhost:8080 the user is signed out (each origin has its own session). | Add `http://127.0.0.1:8080` to the default `ALLOWED_ORIGINS`. In the UI, show "Cannot reach the API" instead of "no database" when the status call fails. | api/main.py:56, UI data-editor.tsx / database.tsx status query | S |
| F2 | MED | UI error handling | Same | A network or CORS failure looks the same as an empty database. "Start my database" is offered on top of a failed status call. | Add a separate error state with a Retry button. Hide "Start my database" unless the status call returned 200. | routes/_authenticated/data-editor.tsx, database.tsx | S |
| F3 | HIGH | LLP rate · catalogue escalation | `escalate()` with a catalogue schedule {2027: 5.5 %} on 279.00 | The yearly catalogue % is applied at **every** escalation date in that year. At Dec 2027 the results are: Annual 294.34 (right), **Semi-annual 310.53, Quarterly 345.63** (wrong, the % compounds 2× or 4×), **None 279.00** (the catalogue change is ignored). The wizard still shows the Frequency selector when "Catalogue prices, year on year" is picked. | For llp_escalation = catalog, apply each year's catalogue % once per year, either at the first escalation date in that year or on 1 Jan, whatever the frequency. Alternatively, lock Frequency to Annual in the wizard and show the reason. Add a test for Semi-annual and None. | financial/interp.py `escalate`, financial/engine.py ~767, RateTableWizard.tsx ~526 | S |
| F4 | MED | LLP rate · timing | Catalogue % is keyed by year but applied at the lease escalation date | With a June anniversary, Jan–May 2027 still uses 2026 prices, while the claim cost uses 2027 prices from January. The rate and the claim cost are then out of step for 5 months. | Show the date each catalogue step applies in the LLP table ("2027 prices from 01 Jun 2027"). Add an option "catalogue applies from 1 Jan / from escalation date". | engine.py 767–776, wizard LLP table | S |
| F5 | MED | LLP per-LLP reserve | `share = weight × total accrued − claimed` | The weights are fixed at the start-year prices. Parts escalate at different catalogue rates, so the per-LLP shares drift from what was actually paid in each year. | Accrue per LLP each month (rate_i(year) × FC) and keep a sub-ledger per S/N. Show it in Reserves & claims as an expandable row. | financial/engine.py 779, 1041–1047 | M |
| F6 | MED | LLP stub life | Stub = % cut of the limit | Lessors often state the stub in **cycles** (for example "replace when < 3,000 FC remain") or per part. A single % cannot express that. | Add a stub mode: % (current) / cycles per part / from the registry (ToGo at planned removal). Keep % as the default. | technical/engine.py `llp_rate`, wizard | M |
| F7 | MED | LLP claims | Projected replacement cost | A projected LLP replacement claims at catalogue price. Lessors normally reimburse the lesser of the invoiced cost and the reserve, and only for the **life consumed during the lease**, prorated when the part was delivered partly used. Currently only the reserve or share caps the claim. | Add an "LLP reimbursement: full cost / prorated by cycles used in lease" option. Show the delivery-condition cycles per LLP. | engine.py 1022–1058 | M |
| F8 | LOW | LLP registry upload | Registry uses `Life_Limit`; the engine reads `Limit_Cycles` | The dummy file maps correctly through `read_llp_registry`. The legacy `ingestion/loader.py` reads columns by position, so a sheet with a Position column would put "LH"/"RH" into Unit_ID. | Route all LLP registry uploads through the header-mapping reader. | ingestion/loader.py 70–96 | S |
| F9 | MED | Special provisions · replacement engine | `replacement.on`: MR keeps accruing on the removed engine and no claim is made | In practice, while the lessor's replacement engine is on wing, the removed engine flies **zero** cycles and accrues no MR. MR is paid on the replacement engine (often to the lessor directly) and the original reserve is frozen. | Add an option: "MR during replacement: accrues on original (current) / paid on replacement, original frozen". Default to current behaviour. | financial/provisions.py | M |
| F10 | MED | Reserves & claims | Manual claim form (Event, date, amount, reference) | There is no check of the claim against the reserve balance or the cap, and no "reimbursable / not reimbursable" status. The form does not show what the balance will be after the claim. | Show the balance at the claim date and the balance after the claim. Warn when the claim is above the balance or the cap. Add a Status field (Submitted / Approved / Paid). | components/db/ReservesClaims.tsx, financial/engine.py | S |
| F11 | MED | Combined rates | Wizard "+ Combined rate" | There is no visible rule for how a combined reserve is split at a claim (first event that happens takes everything?). The pooled visit logic `_pool_visits` exists, but the wizard does not explain it. | Add a line under the combined name: "One reserve for all chosen events; any of them claims from it." Optionally add a split % per event. | RateTableWizard.tsx ~401, engine.py 377 | S |
| F12 | LOW | Per-engine rates | Unit pills ("Same rate for each, each with its own reserve") | Correct. The LH and RH positions are not shown when the same rate is applied to both, and a spare engine swap is not reflected. | Show the position next to the ESN in the pill. Warn when the ESN on the rate is no longer on the aircraft (from Engines location). | RateTableWizard.tsx 428–436 | S |
| F13 | MED | Currency | LLP catalogue currency ≠ lease currency | The app only warns ("no conversion"). The rate is then wrong in amount. | Add an FX setting per currency pair (fixed rate or a rate per year) used for catalogue-based rates. | engine.py 757–760 | M |
| F14 | MED | TAT (advice) | Events.TAT_Days (being added) | See the section below. | — | technical/engine.py, financial/engine.py | M |
| F15 | LOW | My Database · Thrust map / LLP catalogue | Proration switch "LLP life used prorated by aircraft type" | Correct industry logic (mixed-thrust cycles). There is no preview of which limit applies per engine after the thrust map. | In the LLP registry, add a column "Limit used (source: registry / catalogue / thrust)". | LlpCatalog.tsx, technical/engine.py 833–840 | S |

## TAT: how it should work (advice, not tested)

- **Projection**: an event with TAT_Days takes the unit off wing from the removal date to removal + TAT. During that time the engine or APU accrues **no FH/FC**, and its counters stay frozen. The next shop visit moves later by the TAT, plus any lost utilisation if no spare is used. Blank TAT means instant (current behaviour).
- **Aircraft-level events** (airframe C-check, landing gear): the aircraft is on ground for the whole TAT. Every component on it accrues nothing, and fleet capacity drops (this should appear in the Utilisation and fleet availability views).
- **Engine events with a spare installed**: the aircraft keeps flying on the spare. Utilisation moves to the spare's ESN (Engines location), and the removed engine's MR stops. A link to the Special provisions rent reduction or replacement-engine clause is expected.
- **Finance**: (a) FH/FC-based MR is zero for the off-wing days, prorated by days in the month. MONTH-basis MR keeps running unless the lease says otherwise; add a flag "monthly MR suspended during shop visit". (b) The claim date is the **shop visit completion / invoice date** (removal + TAT), not the removal date. The balance at claim time therefore includes accruals until then, which changes "lesser of cost and reserve". (c) Rent continues; there is no relief unless a provision says so. (d) A redelivery inside a TAT window is a return-condition risk: flag it.
- Show TAT in the SV Dashboard as a bar (removal → return) and add "Aircraft on ground days per year".

## Info-icon (ⓘ) hover texts

| page | control | hover text |
|---|---|---|
| Lease Manager · Rates · Add an event rate | Asset | Pick the aircraft, engine or APU this rate belongs to. Example: TS-OIL shows the airframe, gear, both engines and the APU. |
| " | Event | Pick the maintenance event the reserve pays for. Example: "HSV" for an engine performance restoration. |
| " | + Combined rate | One rate and one reserve shared by several events; any of them can claim from it. Example: "LANDING GEAR" = NLG + MLG overhaul. |
| " | Units (per-engine pills) | Choose the engines this rate applies to; each keeps its own reserve. Example: one rate for LH and RH gives two separate balances. |
| " | Rate: Table / Single rate | Table = the rate changes with FH/FC ratio (and derate); Single = one number. Example: 95.50 USD per FH. |
| " | Rate: From LLP catalogue prices | The rate is the sum over the engine's LLPs of catalogue price ÷ life limit, per cycle. Example: 15 LLPs → 279.00 USD/FC. |
| " | Stub life % | Part of each LLP's life you expect to lose at removal; it makes the rate higher. Example: 10 % → 279 ÷ 0.9 = 310 USD/FC. |
| " | Reserve use: Per LLP / Pooled | Per LLP = each part can only use its own share; Pooled = any LLP can use the whole LLP reserve. Example: a fan disk at 20 % share claims at most 20 % of the balance. |
| " | Escalation (LLP): Catalogue / % | Catalogue = each year's rate follows that year's price list; % = the start rate grows by your %. Example: 2027 catalogue +5.5 % → rate 294.35. |
| " | Currency | Currency of this rate and of its reserve. Catalogue prices in another currency are not converted. |
| " | Rates apply from | First day this rate is charged; also picks the catalogue year for LLP rates. Example: 2026-01-01 uses 2026 prices. |
| " | Escalation % (default) | % added at each escalation date when no year-specific % is set. Example: 3 % Annual: 100 → 103 → 106.09. |
| " | First escalation | Date of the first increase; later ones follow the frequency. Example: lease anniversary 2027-04-24. |
| " | Escalation frequency | How often the % is applied. Example: Semi-annual at 1.5 % ≈ 3.02 % a year. |
| " | Different escalation in some years | Override the % for chosen years (for example the OEM's published escalation). Example: 2027 = 4.2 %, 2028+ = 3 %. |
| " | Rate adjustment: Monthly / Annually | Monthly = each month uses the rate of its actual FH/FC; Annually = a fixed applied rate, trued up once a year. Example: annual true-up each April. |
| " | Basis | What the rate is multiplied by. Example: FC for LLPs, FH for engine performance, Month for airframe checks. |
| " | Payment type: MR / EOL | MR = paid monthly into a reserve; EOL = settled once at redelivery from the condition. Example: EOL on landing gear at return. |
| " | Delivery condition | Life used at delivery, in the rate's unit. EOL pays for the change from this value. Example: 4,000 FH since last SV. |
| " | EOL direction: One way / Mirror | One way = only the lessee pays if returned worse; Mirror = the lessor also pays if returned better. |
| " | Reimbursable | How much the lessee gets back at the shop visit. Example: lesser of 4.2 M cost and 3.8 M reserve = 3.8 M. |
| " | Estimated event cost | Expected shop visit cost, used for "lesser of cost" and lessor contribution. Example: 5,500,000 USD. |
| " | Reimbursement cap | Maximum paid out per event, whatever the balance. Blank = no cap. |
| " | Current reserve balance / as of | Balance the lessor confirms on a date; the forecast starts from it. Example: 1,250,000 at 2026-11-30. |
| " | Lessor contribution | Lessor's share of the first shop visit for life used before delivery. Example: 600,000, escalated like the rate. |
| " | Rate running now / since | The rate actually invoiced today, if it differs from the contract after escalation. Example: 101.27 since 2026-04-24. |
| " | First-year FH/FC | Ratio used to pick the first year's applied rate before actuals exist. Example: 1.25. |
| Lease Manager · Reserves & claims | Balance as of | Show balances today, at the last invoice entered, or on any date. |
| " | Add claim | Record money drawn from a reserve for a shop visit. Example: HSV claim 3.1 M on 2027-05-10 with invoice. |
| " | Balance column | Entered balance + accruals − claims, from the forecast on your saved database. |
| Lease Manager · Special provisions | Rent reduction | Lower rent while your own spare engine or APU is fitted to the leased aircraft. Example: 25,000 USD per month per spare. |
| " | Reduction starts | From the installation date, or a set number of days after. Example: 30 days after installation. |
| " | Settled | Monthly = deducted on each rent invoice; End of lease = built up and paid at redelivery. |
| " | Further periods | Same clause with a new amount from a later date (amendment). Example: from 2028 the reduction is 20,000. |
| " | Replacement engine | The lessor provides an engine instead of a shop visit; no claim is made in that window. |
| My Database · Fleet | Fleet table | One row per aircraft with its engines and APU; the forecast and leases use these links. |
| My Database · LLP registry | Upload | Upload an engine's LLP status sheet (P/N, S/N, cycles used, limit). Example: SX-DVS file → 30 LLPs on V13090 / V13100. |
| My Database · LLP catalogue | Upload / Engine type | OEM life limits and prices per year; several years give year-by-year LLP rates. Example: Fan disk 2026 = 520,000 USD. |
| " | Prorate LLP life by aircraft type | Counts cycles at the limit of the thrust each aircraft type uses. Example: cycles on an A321 count against the 33K limit. |
| My Database · Thrust map | Upload | Which thrust an engine type runs at on each aircraft type. Example: PW1100G-JM on A321neo = 33K. |
| My Database · Engines location | Upload | Installation and removal log; tells which aircraft each engine flies on and for how long. |
| My Database · Utilisation | Table | FH and FC per aircraft per month; history comes from the past months, the projection from the average. |
| My Database · Derate | Table | Take-off derate % per engine and month; table-based MR rates read it. Example: 10 % derate → lower rate band. |
| My Database · Events | TAT_Days (new) | Days the unit is in the shop; no FH/FC and no flight-based MR during it. Blank = no downtime. |

## Top 5 upgrades (by value to a fleet-finance team)

1. **Fix catalogue LLP escalation with non-annual frequency (F3).** The numbers are wrong today, and the fix is small.
2. **Make the local app reachable at 127.0.0.1 and show a real API error (F1, F2).** At the moment "no database" can mislead the user into starting a new one.
3. **TAT in projection and finance (F14).** Off-wing days with no accrual, the claim at shop visit completion, AOG days, and a redelivery-in-shop flag.
4. **Per-LLP sub-ledger and prorated LLP reimbursement (F5, F7).** This is what lessors reconcile against, and it has the biggest effect on claims.
5. **Claim guard rails in Reserves & claims (F10), and FX for catalogue rates (F13).**
