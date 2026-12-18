# Alignment round — user requests 2026-12-18 (structured by the main session)

Live data facts (read-only check of lease 3714, SX-DVS):
- PRSV V13103 / V13105: Lease_Events RATIO_CURVE FH, tables 3714-PRSV-V13103-2026 / -V13105-2026
  (10 rows, 189.21–409.72), escalation 3.5 %; Rate_History "251 from 2026-01-01, Contract" for both.
  Rates tab shows "Rate charged now $251" but the list column shows $246.44 and Cash Flows charges
  the monthly interpolated table rate (409.72, 245.77, 233.04 …) — never 251. User: adjustment = Annually.
- Orphans: MR_Opening_Balances PRSV (unit blank) 2,220,131.82 and PRSV V13090 2,180,057.35 (no rate row for
  V13090 any more; Reserves still lists it); rate tables 3714-PRSV-2025/-2026/-V13090-2025/-2026 unused.
- LLP: one all-units row (unit blank) + one V13103 row, both 348.73/FC. Rates tab labels the blank row
  "LLP RH V13105"; Reserves labels it "LLP each unit — None (starts at 0) — $538,439". Labels must match.
- Engines V13103 / V13105 have no Unit_Type known → "PRSV not in the Events sheet (no unit type known)"
  although Events has V2500 PRSV. Aircraft is A320ceo (Thrust_Map / family → V2500).

## Requests
| # | Area | Request | Owner |
|---|---|---|---|
| 1 | Invoices | Upload failed: API 400 "too many union-type parameters" | DONE 092c3ba |
| 2 | Event Log | Airframe 24MT/36MT/48MT "Reached its limit" shown with no status uploaded. An event with no status (no Unit_Status row, no Event_History, no last-SV date) must NOT be projected anywhere (Event Log, dashboard, cash flows); it is listed as missing status. | backend |
| 3 | Engines & APU tab | Table: "Installed" column → just the date ("Installed"), "Removed" column renamed "Status" showing "Removed <date>" or "On wing". Add TSN and CSN at installation columns (new Unit_Movements columns TSN_At_Install, CSN_At_Install; editable; in the upload + sample). Above the table 3 cards: LH engine, RH engine, APU currently on wing — serial, type, "since <date>", TSN/CSN at installation (+ current TSN/CSN if known). Fleet-wide upload in My Database stays; each asset shows only its own movements. | backend + frontend |
| 4 | Rent | Rent must start from a date the user gives ("Rent charged from"), not from delivery (2008). Lease Manager rent input: start date → then periods/steps to redelivery. Nothing before that date. Same idea for each rate: nothing before its Rate_Start_Date. | backend + frontend |
| 5 | LLP registry | Sample file lacks Unit_Kind → add it (and every column the table shows). Check all sample files against their tables. | backend |
| 6 | Reserves vs Rates | One label rule for every rate everywhere (Rates, Reserves, Cash Flows, Invoice Controlling): event + position + serial; an all-units row shows the units it covers *now* ("LLP · RH V13105 (other units)"). Orphan balances (no matching rate) shown in a separate "Balances without a rate" block with Move to rate / Remove actions. | backend + frontend |
| 7 | Rates | Delete a rate does not work — find why, fix; delete removes its Rate_History and unused rate table too (confirm dialog lists what goes). | backend + frontend |
| 8 | Cash flows / PRSV | Annual adjustment (classic): each month the lessee pays the RATE CHARGED (251/FH, from Rate_History) × FH. At each adjustment date (yearly, contract anniversary / year end): ratio = Σ FH ÷ Σ FC of the year → interpolate the matrix (escalated to that year) → adjusted rate; true-up line = (adjusted − charged) × Σ FH of the year → debit or credit (own line type "Annual adjustment"). Next year's charged rate = the adjusted rate escalated by the contract % (the user can still enter a new rate charged). Monthly adjustment = interpolate each month (as today). Rates tab "rate now", list column, Cash Flows and Reserves must all show the same rate charged. | backend + frontend |
| 9 | Cash flows | Professional "classic lessor cash-flow" layout: per rate block rows Qty / Rate charged / MR paid / Adjustment / Claim / Balance; months as columns option or rows; annual adjustment rows highlighted; year subtotals; clear sections Rent · Reserves · Adjustments · Claims · Event costs · Net. | frontend |
| 10 | Cash flows | Missing status texts must be understandable and actionable ("Engine V13103 has no engine type — set Unit_Type V2500 in Components (or it is taken from the aircraft's thrust map)"). Infer unit type from Thrust_Map / aircraft family when Components has none. | backend + frontend |
| 11 | Cash flows | Cannot edit from the page: each rate header gets Edit rate / Rate charged / Balance actions (open the same dialogs as Lease Manager). | frontend |
| 12 | Alignment | Every screen reads the same rate, label, balance and dates from the same backend source. Add a consistency test that Rates "rate now" == Cash Flows rate charged for the current month == Reserves. | backend |
