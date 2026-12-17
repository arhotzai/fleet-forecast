#!/usr/bin/env python3
"""
Build the two downloadable workbooks offered on the app's Guide & Templates page, from
~/Desktop/TEST_DATABASE.xlsx (run scripts/build_test_database.py first if its sample rows changed):

1. TEST database (filled, FAKE data) — the Desktop file is updated in place:
   * retired placeholder sheets removed (Financial_Scenarios, Financial_Rules, MR_Rates,
     SV_Cost_Matrix, EOL_Terms, Financial_Params) and the retired Fleet.Financial_Scenario_ID column;
   * any real-operator text masked;
   * Instructions tab rewritten: how the app works, Excel-only vs My database (hybrid use),
     the order to fill the tabs in, and what every tab holds.
   Copied to assets/FLEET_FORECAST_TEST_DATABASE.xlsx.
2. Blank template — the same workbook with every data row removed (headers, dropdowns,
   _Lists and Settings mappings kept; Config keeps its setting names with defaults).
   Written to assets/FLEET_FORECAST_TEMPLATE.xlsx (+ a copy on the Desktop).

Never touches the real master files. A backup of the TEST file is written first.
Usage:  python scripts/build_release_files.py
"""
from __future__ import annotations

import os
import re
import shutil
from datetime import datetime

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST = os.path.expanduser("~/Desktop/TEST_DATABASE.xlsx")
ASSET_TEST = os.path.join(ROOT, "assets", "FLEET_FORECAST_TEST_DATABASE.xlsx")
ASSET_TEMPLATE = os.path.join(ROOT, "assets", "FLEET_FORECAST_TEMPLATE.xlsx")
DESKTOP_TEMPLATE = os.path.expanduser("~/Desktop/FLEET_FORECAST_TEMPLATE.xlsx")

NAVY, TEXT, MUTED, BLUE, BAND = "1F3864", "1A2231", "5B6676", "2D7FF9", "EAF1FC"
RETIRED = ["Financial_Scenarios", "Financial_Rules", "MR_Rates", "SV_Cost_Matrix", "EOL_Terms",
           "Financial_Params"]
RETIRED_COLUMNS = {"Fleet": ["Financial_Scenario_ID"]}
MASK_COLUMNS = {"Fleet": {"Operator": "DEMO AIR"}}       # every value in these columns is replaced
# Rent types: FIXED or power-by-the-hour/day/cycle. Owned/Leased lives in Leased_Owned, so an
# owned asset has no rent type; old values are mapped once.
RENT_TYPES = ["FIXED", "POWER BY FH", "POWER BY DAY", "POWER BY FC"]
RENT_TYPE_MAP = {"OWNED": None, "LEASED": "FIXED", "FIXED & PBH/PBC": "POWER BY FH"}
# Lease_Category: entity names / codes are not categories (OA is an entity; DEMO AIR was masking)
LEASE_CATEGORY_MAP = {"OA": None, "DEMO AIR": None, "Intragroup Leases (OBM,OBN,OBO)": "Intragroup Leases"}
TAIL_IN_BRACKETS = re.compile(r"\s*\([A-Z0-9]{1,2}-[A-Z0-9]{2,5}\)")   # "(XX-ABC)" notes
KEEP_ROWS = {"Instructions", "_Lists", "Settings"}      # template keeps these as they are

# (group, tab, what it holds) — the order a new user fills them in
TABS = [
    ("1 · Set-up", "Config", "Snapshot (as-of) date the projection starts from, projection end mode, base "
     "currency. Fill this first."),
    ("1 · Set-up", "Unit_Types", "Per engine / APU type: how its life-limited parts behave (driver, the shop "
     "visit they bundle with, soft threshold)."),
    ("1 · Set-up", "Events", "The maintenance programme — the RULES. One row per unit type × event: stable "
     "Event_ID, name, driver (FH / FC / calendar), hard limit, soft threshold, workscope class."),
    ("1 · Set-up", "Event_Costs", "Cost of a shop visit per unit kind / type / event, with a yearly escalation %. "
     "The row with the latest Active_From_Year on or before the visit year applies; blank Unit_Type = every "
     "type of that kind. A lease's own event cost still wins for that lease."),
    ("1 · Set-up", "Event_Links", "Which events reset others. HARD = always reset together; SOFT = reset if the "
     "target is within its soft threshold. Unlimited rows."),
    ("2 · Fleet", "Fleet", "One row per aircraft (plus spare engines / APUs with Asset_Kind ENGINE / APU): "
     "tail, family, MSN, operator, owner, lease or owned, delivery / redelivery / extension dates, "
     "installed engine and APU serials, rent."),
    ("2 · Fleet", "Components", "Every serialised unit (engines, APUs, propellers, landing gear): ID, kind, "
     "type, the tail it is installed on and its position, or SPARE."),
    ("3 · Status", "Unit_Status", "The STATE: per unit × event — driver, time since the last shop visit (FH / FC / "
     "months), TSN / CSN, last shop visit date, minimum life required at redelivery."),
    ("3 · Status", "LLP_Registry", "Life-limited parts per engine / APU: part number, serial, cycle limit, cycles "
     "used and remaining. Paste the latest LLP report here."),
    ("3 · Status", "Event_History", "Every past shop visit with the date and TSN / CSN at the visit. When present, "
     "time since the last visit is derived from it and stated values are checked."),
    ("4 · Utilisation", "Utilization", "Forward assumptions per unit: annual FH and FC, FH:FC ratio, annual growth %, "
     "min / max, AOG lead-in, monthly seasonality (Jan–Dec)."),
    ("4 · Utilisation", "Historic_Utilization", "Actual monthly flying per aircraft: Tail, Month, Year, FHs, FCs "
     "(0 = not in the fleet that month). Feeds the Utilisation page and cash-flow actuals."),
    ("5 · Contracts", "Leases", "One row per leased aircraft / engine / APU: lessor, delivery and redelivery dates, "
     "currency, rent and rent escalation."),
    ("5 · Contracts", "Lease_Periods", "Lease periods 1, 2, 3 … (extensions, amendments) each with its own rent and "
     "escalation. Leave empty for a single-period lease."),
    ("5 · Contracts", "Lease_Events", "Per lease × event that pays maintenance reserves (MR) or end-of-lease (EOL) "
     "compensation: method, basis, rate or rate table, escalation, reimbursement cap, adjustment."),
    ("5 · Contracts", "Rate_History", "The MR rates that actually applied from each date (escalations, true-ups, "
     "amendments, lessor rounding)."),
    ("5 · Contracts", "Rate_Tables", "Rate tables, one row per cell: FH:FC ratio point, derate point or band, rate. "
     "Interpolated inside the table, clamped at the edges."),
    ("5 · Contracts", "Derate", "Monthly engine derate % (actuals); one row with Year / Month blank holds the assumed "
     "derate for future months."),
    ("6 · Reserves", "MR_Opening_Balances", "Starting reserve per lease × event × unit at a date (e.g. from the "
     "lessor's latest reserve statement)."),
    ("6 · Reserves", "MR_Ledger", "Optional. Actual reserve movements: accruals, claims, reimbursements, payments. "
     "Approved invoices post here."),
    ("6 · Reserves", "Documents", "Read-only list of stored contracts and invoices (files live in your private "
     "storage, not in Excel)."),
    ("6 · Reserves", "Invoice_Lines", "Lines read from lessor invoices (or typed in), matched against the app's "
     "calculation; every difference is flagged."),
    ("Reference", "Settings", "Lessor-market mappings for Market Intelligence (manager → lessor group, model → "
     "family, status, funding). Optional."),
    ("Reference", "_Lists", "Dropdown value lists used by the data-validation menus. Do not rename."),
]

HOW = [
    "• Events = the RULES (what is due, when). Unit_Status = the STATE (how much life is used). "
    "The engine projects every unit forward month by month and lists each shop visit with its reason.",
    "• Contracts (Leases → Lease_Events → rates) turn the same monthly projection into rent, maintenance-reserve "
    "and end-of-lease cash flows, historical and projected.",
    "• Nothing is hard-coded: change the data and the forecast follows. Keep IDs identical across tabs "
    "(Tail, Component_ID / Unit_ID, Event_ID, Lease_ID) — define once, reference by ID.",
]
HYBRID = [
    "• Excel only (session): upload this workbook → the app runs on it until you close or sign out. Nothing is "
    "stored. Download it back from Export at any time.",
    "• My database (opt-in): after an upload choose 'Save to my database'. The app then opens on your data "
    "every time. Private to you (row-level security).",
    "• Update from the app: Data editor (add / edit / delete a row — checks and projection rerun at once), "
    "re-upload an Excel (change preview before saving), Documents (invoices read, matched and approved).",
    "• Round trip: 'Download everything' gives this same workbook, so Excel and the database never drift. "
    "'Erase everything' (type ERASE) removes all saved data.",
]


def _clear(ws):
    for rng in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(rng))
    for row in ws.iter_rows():
        for c in row:
            c.value = None
            c.font = Font(name="Calibri", size=10)
            c.fill = PatternFill(fill_type=None)
            c.alignment = Alignment()


def _write_instructions(ws, subtitle: str, sample_notes: list[str]):
    _clear(ws)
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 24
    ws.column_dimensions["D"].width = 110
    t = ws.cell(row=2, column=2, value="Fleet Forecast")
    t.font = Font(name="Calibri", size=22, bold=True, color="0B1220")
    s = ws.cell(row=2, column=4, value=subtitle)
    s.font = Font(name="Calibri", size=12, color=MUTED)
    s.alignment = Alignment(vertical="bottom")
    i = ws.cell(row=4, column=2, value="One relational workbook feeds the whole app: maintenance projection, "
                "lease cash flows and reserve reconciliation. Each tab is a table.")
    i.font = Font(name="Calibri", size=10, color=TEXT)
    r = 6
    for head, lines in (("HOW IT WORKS", HOW), ("EXCEL AND YOUR DATABASE — HYBRID USE", HYBRID)):
        ws.cell(row=r, column=2, value=head).font = Font(name="Calibri", size=11, bold=True, color=BLUE)
        r += 1
        for line in lines:
            ws.cell(row=r, column=2, value=line).font = Font(name="Calibri", size=10, color=TEXT)
            r += 1
        r += 1
    ws.cell(row=r, column=2, value="FILL IN THIS ORDER").font = Font(name="Calibri", size=11, bold=True, color=BLUE)
    r += 1
    for j, h in enumerate(("STEP", "TAB", "WHAT IT HOLDS"), start=2):
        c = ws.cell(row=r, column=j, value=h)
        c.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=NAVY)
    for k, (grp, tab, text) in enumerate(TABS):
        r += 1
        fill = PatternFill("solid", fgColor=BAND) if k % 2 == 0 else PatternFill(fill_type=None)
        for j, (v, bold) in enumerate(((grp, False), (tab, True), (text, False)), start=2):
            c = ws.cell(row=r, column=j, value=v)
            c.font = Font(name="Calibri", size=10, bold=bold, color=TEXT if j > 2 else MUTED)
            c.fill = fill
            c.alignment = Alignment(wrap_text=(j == 4), vertical="top")
    if sample_notes:
        r += 2
        ws.cell(row=r, column=2, value="WHAT THE SAMPLE ROWS SHOW").font = Font(
            name="Calibri", size=11, bold=True, color=BLUE)
        for line in sample_notes:
            r += 1
            ws.cell(row=r, column=2, value=line).font = Font(name="Calibri", size=10, color=TEXT)


SAMPLE_NOTES = [
    "• All names, serials, owners and figures are FAKE. Use the file to see how every tab is filled.",
    "• L-PIE-01: Period 2 (amendment) with a different rent and MR rate; the boundary month is split by days.",
    "• L-APU-01: extension at a lower rent; rate history with a rounded escalation and an amendment.",
    "• L-CBP-01: opening balances + reserve ledger (accruals, claim, reimbursement, payment), reimbursement cap, "
    "true-up, rate-table switch; Event_History drives time since the last shop visit.",
    "• L-NEW-01: no Lease_Periods → one implicit period; rent escalates semi-annually.",
    "• Invoices: Sep 2026 (MR quantity differs), Aug 2026 (rate differs, unknown event), Mar 2027 (pending).",
]


def _drop_column(ws, name):
    hdr = [c.value for c in ws[1]]
    if name in hdr:
        ws.delete_cols(hdr.index(name) + 1)


def build():
    real = os.path.basename(TEST)
    if real.startswith("FLEET_MAINTENANCE"):
        raise SystemExit("Refusing to touch a real master file.")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = os.path.join(ROOT, "data", f"BACKUP_{stamp}_TEST_DATABASE.xlsx")
    shutil.copy2(TEST, backup)

    # ── 1. TEST database ──
    wb = load_workbook(TEST)
    for n in RETIRED:
        if n in wb.sheetnames:
            del wb[n]
    for sheet, cols in RETIRED_COLUMNS.items():
        for col in cols:
            _drop_column(wb[sheet], col)
    for sheet, cols in MASK_COLUMNS.items():
        ws = wb[sheet]
        hdr = [c.value for c in ws[1]]
        for col, fake in cols.items():
            if col in hdr:
                for row in ws.iter_rows(min_row=2, min_col=hdr.index(col) + 1, max_col=hdr.index(col) + 1):
                    if row[0].value not in (None, ""):
                        row[0].value = fake
    fl = wb["Fleet"]
    fh = [c.value for c in fl[1]]
    if "Rent_Type" in fh:
        rt, lo = fh.index("Rent_Type"), fh.index("Leased_Owned") if "Leased_Owned" in fh else None
        for row in fl.iter_rows(min_row=2):
            v = str(row[rt].value or "").strip().upper()
            if lo is not None and str(row[lo].value or "").strip().lower() == "owned":
                row[rt].value = None
            elif v in RENT_TYPE_MAP:
                row[rt].value = RENT_TYPE_MAP[v]
            owned = lo is not None and str(row[lo].value or "").strip().lower() == "owned"
            if "Lease_Category" in fh:
                c = row[fh.index("Lease_Category")]
                if owned:
                    c.value = None
                elif str(c.value or "").strip() in LEASE_CATEGORY_MAP:
                    c.value = LEASE_CATEGORY_MAP[str(c.value).strip()]
            # Status (ACTIVE / SPARE) only applies to spare engines and APUs, not aircraft
            if "Status" in fh and "Asset_Kind" in fh and \
                    str(row[fh.index("Asset_Kind")].value or "Aircraft").strip().lower() == "aircraft":
                row[fh.index("Status")].value = None
        # _Lists.RentType + an Excel dropdown on Fleet.Rent_Type
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.datavalidation import DataValidation
        ls = wb["_Lists"]
        lh = [c.value for c in ls[1]]
        lc = lh.index("RentType") + 1 if "RentType" in lh else len([h for h in lh if h]) + 1
        ls.cell(1, lc, "RentType")
        for i in range(2, ls.max_row + 2):
            ls.cell(i, lc, RENT_TYPES[i - 2] if i - 2 < len(RENT_TYPES) else None)
        L = get_column_letter(lc)
        fl.data_validations.dataValidation = [d for d in fl.data_validations.dataValidation
                                              if get_column_letter(rt + 1) not in str(d.sqref)]
        dv = DataValidation(type="list", formula1=f"=_Lists!${L}$2:${L}${len(RENT_TYPES) + 1}", allow_blank=True)
        dv.add(f"{get_column_letter(rt + 1)}2:{get_column_letter(rt + 1)}1000")
        fl.add_data_validation(dv)
    for ws in wb.worksheets:
        if ws.title in ("Instructions", "Settings"):
            continue
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, str) and TAIL_IN_BRACKETS.search(c.value):
                    c.value = TAIL_IN_BRACKETS.sub("", c.value)
    _write_instructions(wb["Instructions"], "— TEST database (FAKE sample data, ready to explore)", SAMPLE_NOTES)
    wb.active = 0
    wb.save(TEST)
    shutil.copy2(TEST, ASSET_TEST)

    # ── 2. Blank template ──
    wb = load_workbook(TEST)
    for ws in wb.worksheets:
        if ws.title in KEEP_ROWS:
            continue
        if ws.title == "Config":
            for row in ws.iter_rows(min_row=2):
                if row[0].value == "As_Of_Date":
                    row[1].value = None
            continue
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
        if ws.auto_filter.ref:
            ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=ws.max_column).column_letter}1"
    _write_instructions(wb["Instructions"], "— blank template (fill in the order below, then upload)", [])
    wb.active = 0
    wb.save(ASSET_TEMPLATE)
    shutil.copy2(ASSET_TEMPLATE, DESKTOP_TEMPLATE)
    return backup


if __name__ == "__main__":
    b = build()
    print("backup  :", b)
    for p in (TEST, ASSET_TEST, ASSET_TEMPLATE, DESKTOP_TEMPLATE):
        print("written :", p, os.path.getsize(p))
