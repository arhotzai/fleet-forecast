# Fleet Forecast — Financial modules plan (shared contract)

Coordinator-owned. Analyst specs, backend and frontend all build against THIS file.
Everything is monthly. Local only — not pushed.

## Principles
1. **Puzzle pieces.** Every calculation method is one self-registering file in
   `src/fleet_erp/financial/methods/`. It declares `id`, `label`, `description`, `category` and a
   parameter schema. `GET /finance/methods` exposes the registry; the app builds its dropdowns and
   forms from it. Adding a method never requires editing other files.
2. **Idle by default.** Missing or empty finance sheets → no financial output, no errors, the rest
   of the app unchanged.
3. **No persistence.** Contract data lives in the uploaded workbook / in-memory session only.
4. **Interpolate only inside tables.** Outside a table's range use the nearest edge value (clamp).
   Never extrapolate.
5. **Historical + projected.** Months before the snapshot (Config `As_Of_Date`) use actual
   utilisation where it exists; from the snapshot on (or for any asset without history) use the
   engine's projected utilisation.

## Workbook sheets (new; replace the old Financial_* placeholders)

### `Leases` — one row per leased asset (aircraft, engine or APU)
| Column | Type | Notes |
|---|---|---|
| Lease_ID | text | key |
| Asset_Kind | AIRCRAFT / ENGINE / APU | |
| Asset_ID | text | Tail, ESN or APU serial |
| Lessor | text | |
| Leased_Owned | Leased / Owned | Owned → no MR/EOL/rent |
| Delivery_Date | date | lease start |
| Redelivery_Date | date | lease end |
| Currency | text | default USD |
| Monthly_Rent | number | |
| Rent_Escalation_Pct | number | % per year, 0 = none |
| Rent_Escalation_Date | date | first escalation date; repeats yearly |
| Notes | text | |

### `Lease_Events` — one row per lease × event that pays something
| Column | Type | Notes |
|---|---|---|
| Lease_ID | text | → Leases |
| Event_ID | text | engine Event_ID (6Y, 12Y, PRSV/PR1, LLP…) — must match `Events` |
| Unit_ID | text | optional: specific engine/APU serial when the lease covers a component |
| Payment_Type | MR / EOL | |
| Method | text | registry id of the RATE method (FLAT, RATIO_CURVE, RATIO_DERATE_BANDS, RATIO_DERATE_POINTS) |
| Basis | FH / FC / MONTH / APU_HR | what the rate is charged per |
| Rate | number | used by FLAT; ignored when Rate_Table_ID is set |
| Rate_Table_ID | text | → Rate_Tables (ratio / derate methods) |
| Rate_Start_Date | date | date the quoted rate applies from (escalation base) |
| Escalation_Pct | number | % per year |
| Escalation_Date | date | first escalation date; repeats yearly (anniversary or 1 Jan — user's choice per row) |
| Reimbursable | Yes / No | MR only: claimable at the shop visit |
| Reimbursement_Cap | number | optional cap per claim |
| Delivery_Condition | number | EOL only: life used since last SV at delivery, in the event's driver unit |
| EOL_Direction | MIRROR / ONE_WAY | EOL only |
| Adjustment_Method | text | optional registry id of an ADJUSTMENT method (e.g. ANNUAL_TRUE_UP) |
| Adjustment_Date | date | first reconciliation date; repeats yearly |
| Params | text | optional JSON for method-specific extra parameters |

### `Rate_Tables` — long format, one row per table cell
| Column | Type | Notes |
|---|---|---|
| Rate_Table_ID | text | |
| Ratio | number | FH:FC ratio point |
| Derate | number | derate % point (POINTS) or band lower bound (BANDS); blank for RATIO_CURVE |
| Derate_To | number | band upper bound (BANDS only) |
| Rate | number | rate at that point, in Rate_Start_Date money |

### `Derate` — monthly derate per engine
| Column | Type | Notes |
|---|---|---|
| Unit_ID | text | ESN |
| Year | int | |
| Month | int | 1–12 |
| Derate_Pct | number | actual for past months |
| Assumed_Derate_Pct | number | optional: one row per ESN with Year/Month blank = value for all future months |
Future months without a value: the ESN's `Assumed_Derate_Pct`, else the average of its last 12
actual months, else the method's `default_derate` parameter.

## Method interface (`financial/base.py`)
```python
class Method(ABC):
    id: str; label: str; description: str
    category: Literal["RATE", "ADJUSTMENT", "EOL", "RENT"]
    params: list[Param]          # name, label, type(number|text|date|choice|table|bool), unit, options, default, required, help
    @abstractmethod
    def compute(self, ctx) -> ...   # RATE: rate for one month; others: list[CashFlowLine]
```
Registry: `register(cls)` decorator; `methods()` returns the schema list for the API.

## Cash-flow line (the one output format)
`month (first day), lease_id, asset_id, unit_id, event_id, type, amount, currency, units, rate,
ratio, derate, source (HISTORICAL|PROJECTED), note`
Types: `RENT`, `MR_ACCRUAL`, `MR_CLAIM`, `MR_BALANCE` (end-of-month balance, informational),
`EOL_COMP` (+ lessee pays, − lessor pays), `ADJ_DEBIT`, `ADJ_CREDIT`.

## Mechanisms in scope (phase 1)
- RATE methods: FLAT · RATIO_CURVE (1-D, ratio) · RATIO_DERATE_BANDS (pick band, interpolate ratio) ·
  RATIO_DERATE_POINTS (bilinear: ratio per derate column, then derate). Clamp at edges.
- Escalation: rate × (1+e)^k, k = number of escalation dates passed since Rate_Start_Date.
- MR: monthly accrual = rate × units; per (lease, event) reserve balance; at each engine-projected
  shop visit of that event within the lease, MR_CLAIM = min(balance, cap, cost if known) — phase 1
  claims the full balance up to cap; balance resets.
- EOL: at Redelivery_Date, used_at_return (from projection/actual) − Delivery_Condition, × rate
  escalated to the EOL year; MIRROR allows negative (lessor pays), ONE_WAY floors at 0.
- ADJUSTMENT ANNUAL_TRUE_UP: provisional rate for a contract year = rate at the previous year's
  ratio/derate; at the adjustment date recompute with the year's actual ratio/derate →
  (actual − provisional) × units = ADJ_DEBIT (>0) / ADJ_CREDIT (<0).
- Reminders: upcoming escalation / adjustment / redelivery dates (API list; UI later).

## Existing sheet used for HISTORICAL months: `Historic_Utilization` (already in the user's database)
| Column | Notes |
|---|---|
| Tail | aircraft registration (or a component serial — see Unit_ID) |
| Month | 1–12 |
| Year | int |
| FHs | flight hours that month (0 = not in fleet) |
| FCs | flight cycles that month |
| Unit_Kind / Unit_ID | optional: rows for an engine/APU serial (see `_historic_util` in api/main.py) |
Engines/APUs without their own rows inherit the FH/FC of the tail they are installed on (Components.Installed_On_Tail).
The analyst's proposed columns (Unit_ID/Year/Month/FH/FC/APU_HR) are superseded by these.

## Leases tab API (phase 1 UI) — backend + frontend build against this
- `GET /finance/leases` → `{ active, leases: [ {…Leases row fields…, events: [ {…Lease_Events row fields…} ]} ], rateTables: { <Rate_Table_ID>: [ {Ratio, Derate, Derate_To, Rate} ] }, assets: { AIRCRAFT: [tail…], ENGINE: [ESN…], APU: [serial…] }, eventsByAsset: { <Asset_ID>: [Event_ID…] }, issues }`
  - `assets` from Fleet (tails) and Components (engines/APUs incl. spares); `eventsByAsset` = Event_IDs that apply to that asset (from Events by its Unit_Type/Unit_Kind, plus LLP events for engines/APUs).
  - Works with NO finance sheets (empty leases) as long as a database is loaded; 404-free empty payload when no database.
- `PUT /finance/leases/{lease_id}` body `{ lease: {…Leases columns…}, events: [ {…Lease_Events columns…} ], rateTables: { <id>: [rows] } }` → upsert into the user's in-memory workbook (create the four sheets if missing; replace this lease's Lease_Events rows; replace the given rate tables), re-run the finance engine, return `{ ok, issues }`. Validate: Lease_ID, Asset_ID, dates parse, Method exists in the registry. Never touch the technical projection inputs.
- `DELETE /finance/leases/{lease_id}` → remove lease + its events (rate tables kept).
- Download of the updated workbook: existing `GET /export/workbook` must include the finance sheets.
- Field types/options for the form come from `GET /finance/methods` (RATE methods for the Method dropdown, ADJUSTMENT methods for Adjustment_Method) plus fixed lists: Asset_Kind AIRCRAFT/ENGINE/APU, Leased_Owned Leased/Owned, Payment_Type MR/EOL, Basis FH/FC/MONTH/APU_HR, EOL_Direction MIRROR/ONE_WAY, Reimbursable Yes/No.

## Iteration 2 (2026-11-29 22:27) — "New Contract" tab
- `Leases` gains **Asset_Type** (column after Asset_ID): the asset's type/family — aircraft family (A320ceo, A320neo, ATR72…), engine type (V2500, PW1100, PW127…), APU type. Required when the asset is NOT in the fleet database (a new asset); auto-filled from Fleet/Components when it is.
- `GET /finance/leases` adds:
  - `types: { AIRCRAFT: [..], ENGINE: [..], APU: [..] }` — from Unit_Types / Events (Unit_Kind → Unit_Type), plus Fleet Aircraft_Family values.
  - `eventsByType: { <Unit_Type>: [Event_ID…] }` — from Events (+ "LLP" for engine/APU types with LLP rules or LLP_Registry rows).
  - `assetTypes: { <Asset_ID>: <type> }` for existing assets.
- PUT accepts an Asset_ID not in the database when Asset_Type is given (new asset); still validated otherwise. New assets are contract-only: they do NOT enter the technical projection ("idle").
- UI: the page is "New Contract" (route stays `/leases` or moves to `/contracts/new` — frontend's call; sidebar label "New Contract" under Finance). The add form is visible immediately on the page (not hidden behind a button); saved contracts are listed below with edit/delete.
