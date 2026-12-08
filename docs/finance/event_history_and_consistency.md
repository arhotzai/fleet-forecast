# Data rule — Event_History, derived SLSV and consistency checks C01–C08, X01–X02

Schema v0.2 §4 and §5.3. All numbers fictional.

## Description
For every past shop visit we store only facts: the date and the unit's TSN/CSN on that day. "Hours,
cycles and months since the last visit" are then calculated from the unit's current TSN/CSN, so
they can never drift out of step. When a file also states those counters directly, or two sources
disagree, the app flags it — it never silently picks one without telling you.

## Inputs
| Field | Sheet.Column | Type | Unit | Req. | Default |
|---|---|---|---|---|---|
| Unit_ID, Event_ID, Event_Date | `Event_History` (key) | text, text, date | — | yes | — |
| TSN_At_Event / CSN_At_Event | `Event_History` | number ≥ 0 | FH / FC | per driver (C05) | — |
| Workscope, Shop, Cost, Currency, Notes | `Event_History` | text / number | — | no | — |
| TSN / CSN (current) | `Unit_Status` row (Unit_ID, Event_ID) | number | FH / FC | per driver | — |
| Driver | `Unit_Status.Driver`, else `Events.Driver` for the unit type | FH / FC / CALENDAR_MONTHS | — | yes | — |
| Stated SLSV_FH / _FC / _Months, Last_SV_Date, TSN_At_LSV, CSN_At_LSV | `Unit_Status` (legacy) | number / date | — | no | — |
| As_Of_Date | `Config.As_Of_Date` — raw date, NOT normalised to month end | date | — | yes | — |

## Formula
1. **Last visit** L for (Unit, Event) = Event_History row with the latest Event_Date ≤ As_Of_Date.
2. **Derived counters** (full precision, reported to 2 dp):
   `SLSV_FH = TSN − L.TSN_At_Event`, `SLSV_FC = CSN − L.CSN_At_Event`,
   `SLSV_Months = (As_Of_Date − L.Event_Date in days) / 30.4375` (= 365.25 / 12).
3. **Source ranking per (Unit, Event)**:
   a. Event_History row exists → derived values, `source = derived` (win over anything stated).
   b. No Event_History row → stated `Unit_Status.SLSV_*`, `source = stated` — exactly today's
      engine behaviour (incl. the FC rule "CSN − CSN_At_LSV when both present").
   c. Legacy TSN_At_LSV / CSN_At_LSV / Last_SV_Date in Unit_Status are compared (C01) but never
      override a or b. Zero values with a blank Last_SV_Date are treated as blank (filler).
4. The engine consumes the driver's value (FH → SLSV_FH, FC → SLSV_FC, CALENDAR_MONTHS →
   SLSV_Months). Event_History rows also feed: computed MR claims in history, EOL "used since last
   SV", and the reminder list.

## Worked examples
**Example 1 — schema example (acceptance).** Fixture unit EN20001 (V2500, PRSV, driver FH).
Event_History: (EN20001, PRSV, 2021-03-15, TSN_At_Event 30,019, CSN_At_Event 28,000).
Unit_Status: TSN 40,000, CSN 36,500, SLSV_* blank. As_Of_Date 2026-10-14.
- SLSV_FH = 40,000 − 30,019 = **9,981.00**
- SLSV_FC = 36,500 − 28,000 = **8,500.00**
- days 2021-03-15 → 2026-10-14 = 2,039; SLSV_Months = 2,039 / 30.4375 = 66.989733 → **66.99**
- engine start value (driver FH) = 9,981.00; source derived; no flag.

**Example 2 — two visits, latest wins; calendar driver.** EN10154 PRSV rows (2016-09-12,
18,410.00, 13,560.00) and (2026-05-25, 32,252.29, 23,988.57); Unit_Status TSN 33,335.42,
CSN 24,899.85.
- latest = 2026-05-25 → SLSV_FH = **1,083.13**, SLSV_FC = **911.28**, months = 142 / 30.4375 = **4.67**
- equals stated SLSV_FH 1,083.13 / SLSV_FC 911.28 → no C01 on SLSV. Legacy TSN_At_LSV 31,541.99 vs
  32,252.29 (Δ 710.30) and CSN_At_LSV 19,176.68 vs 23,988.57 → **C01 warning** on those fields.
- TS-CBP 6Y (CALENDAR_MONTHS): Event_History (TS-CBP, 6Y, 2025-06-27) → 474 / 30.4375 =
  **15.57** = stated 15.57 → no flag.

## Checks
Each issue = {code, severity, sheet, key, field, file_value, db_value/derived_value, message}.
Errors block "Save to my database"; warnings and info do not.

| code | precise rule | severity | failing example (fixture) |
|---|---|---|---|
| **C01** | Event_History exists and a stated value is non-blank and differs: SLSV_FH or SLSV_FC by > 1.00, SLSV_Months by > 0.50, TSN_At_LSV / CSN_At_LSV vs L by > 1.00, Last_SV_Date ≠ L.Event_Date. The driver's SLSV column is always compared; non-driver SLSV columns only when ≠ 0. Derived wins. Without Event_History: legacy TSN−TSN_At_LSV vs stated SLSV_FH (same tolerances), stated wins. | warning | EN20001 as Ex. 1 but stated SLSV_FH 9,950 → Δ 31.00 > 1 → C01, 9,981.00 used |
| **C02** | Any Event_History row with TSN_At_Event > TSN or CSN_At_Event > CSN (current Unit_Status values for that unit+event; equal is allowed). Legacy TSN_At_LSV > TSN with no Event_History row → same code, **warning** (existing databases must still load). | error (warning for legacy) | EN20002 PRSV 2024-02-10 TSN_At_Event 40,250 vs TSN 40,000 → error |
| **C03** | Event_Date > Config As_Of_Date (raw). | error | EN20001 PRSV 2026-11-02 with As_Of 2026-10-14 → error |
| **C04** | Same Unit+Event sorted by Event_Date: a later row has TSN_At_Event or CSN_At_Event strictly lower than an earlier row. | error | EN20003 PRSV (2018-04-01, 21,000, 15,000) and (2022-06-01, 20,500, 16,200) → TSN decreases → error |
| **C05** | The engine needs a start value and none can be formed: FH driver and neither (L.TSN_At_Event and TSN) nor stated SLSV_FH; FC likewise with CSN; CALENDAR_MONTHS and neither an Event_History row nor SLSV_Months. | error | EN20004 PRSV (driver FH) with Event_History TSN_At_Event blank and SLSV_FH blank → error |
| **C06** | Per lease: Period_No not 1…n (error); Period_Start > Period_End (error); overlap Start(n+1) ≤ End(n) (error); gap Start(n+1) > End(n)+1 day (warning); Leases Delivery/Redelivery ≠ Start(1)/End(last) (warning, periods win). | error / warning | L-GAP-99: P1 2025-01-01→2025-06-30, P2 2025-08-01→2026-12-31 → gap 2025-07 (warning); L-OVL-99: P2 starts 2025-06-15 → overlap (error) |
| **C07** | Rate_History Effective_From outside its Period_No's [Period_Start, Period_End], or outside [Delivery_Date, Redelivery_Date] when Period_No blank; or Period_No not on the lease. | warning | L-APU-01 / FH / APU2029 row Effective_From 2031-03-01 (redelivery 2030-12-31) → warning |
| **C08** | Historic_Utilization row with FHs or FCs non-blank whose month start (Year, Month, 1) > As_Of_Date. Ignored by the calculation. Rows with both blank are placeholders (no flag). | info | TS-CBP 2026-11 FHs 230.00 with As_Of 2026-10-14 → info |
| **X01** | Upload vs database: same sheet + key, any non-key field differs after normalisation (strings trimmed, case-sensitive; dates compared as ISO dates; numbers equal if abs Δ ≤ 1e-6; blank = blank). One conflict per row listing all differing fields. User picks per row: keep database / take file; or "take all from file". | conflict | Rate_History (L-APU-01, FH, APU2029, 2026-07-01): DB Rate 40.00, file 40.50 → X01 on field Rate |
| **X02** | Upload vs database: key exists in the database but not in a sheet that IS present in the file → row kept. Sheet absent from the file → one info per sheet ("not in file, kept"), no per-row issues. | info | Event_History DB has (EN10154, PRSV, 2016-09-12), file has only the 2026 row → X02, row kept |

## Edge cases
- Event_History row for a unit not in Fleet/Components → warning "unknown unit", row ignored
  (contract-only assets such as EN99001 have no technical projection).
- Event_ID not defined for the unit's type in `Events` → warning, row ignored.
- Multiple rows same Unit+Event+Event_Date → duplicate key error.
- Visits after As_Of_Date are not history (C03); future visits come from the projection.
- Current TSN/CSN differ between Unit_Status rows of the same unit → each row uses its own value
  (today's behaviour); proposed info check C12.

## CONFIRM
- CONFIRM: SLSV_Months = days / 30.4375 (vs whole calendar months + day fraction).
- CONFIRM: derivation uses the raw Config As_Of_Date (counters are as of that day), while
  utilisation history uses the month-end normalised date.
- CONFIRM: C02 on legacy Unit_Status counters is a warning, not an error. In the current
  TEST_DATABASE 34 Unit_Status rows have TSN_At_LSV/CSN_At_LSV above current TSN/CSN and all 262 rows
  with legacy counters disagree with stated SLSV (masked data) — as errors they would block saving.
- CONFIRM: without Event_History, stated SLSV keeps winning over legacy counters (no behaviour
  change); only Event_History rows make "derived wins" effective.
- CONFIRM: add C12 (TSN/CSN inconsistent across Unit_Status rows of one unit, info).
