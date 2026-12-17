#!/usr/bin/env python3
"""
Add the data-platform v0.2 sample rows (docs/finance/sample_rows.md, Part A) to
~/Desktop/TEST_DATABASE.xlsx — FAKE data only — and keep the workbook's styling conventions
(navy #1F3864 headers, no gridlines, frozen header, autofilter, Instructions tab first).

Re-runnable: every run rebuilds the new sheets from the definitions below and adds the
changes to existing sheets only if they are not there yet.

Safety:
* a backup copy is written to ~/fleet-erp/data/BACKUP_<timestamp>_TEST_DATABASE.xlsx first;
* an Excel lock file (~$TEST_DATABASE.xlsx) is reported (the file is still written);
* only TEST_DATABASE.xlsx is touched — never the real master files.

Usage:  python scripts/build_test_database.py [path/to/TEST_DATABASE.xlsx]
"""

from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = os.path.expanduser("~/Desktop/TEST_DATABASE.xlsx")
NAVY = "1F3864"
TEXT = "1A2231"
BAND = "EAF1FC"
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
HEADER_BORDER = Border(bottom=Side(style="thin", color="000000"))
BODY_FONT = Font(name="Calibri", size=11)

# ───────────────────────── new sheets (sample_rows.md Part A) ─────────────────────────

LEASE_PERIODS = (
    ["Lease_ID", "Period_No", "Period_Start", "Period_End", "Monthly_Rent", "Currency", "Rent_Escalation_Pct",
     "Rent_Escalation_Date", "Escalation_Frequency", "Reason", "Notes"],
    [["L-PIE-01", 1, "2024-10-01", "2027-03-14", 270000, "USD", 2.5, "2025-10-01", None, "Original", "SAMPLE"],
     ["L-PIE-01", 2, "2027-03-15", "2030-10-25", 255000, "USD", 2.0, "2028-03-15", None, "Amendment",
      "SAMPLE: boundary month 2027-03"],
     ["L-APU-01", 1, "2025-01-01", "2028-12-31", 18000, "USD", 3.0, "2026-01-01", None, "Original", "SAMPLE"],
     ["L-APU-01", 2, "2029-01-01", "2030-12-31", 16500, "USD", 2.0, "2030-01-01", None, "Extension",
      "SAMPLE: MR row (blank Period_No) continues"]])

RATE_HISTORY = (
    ["Lease_ID", "Event_ID", "Unit_ID", "Effective_From", "Period_No", "Rate", "Rate_Table_ID", "Basis",
     "Currency", "Escalation_Frequency", "Reason", "Source", "Notes"],
    [["L-APU-01", "FH", "APU2029", "2026-01-01", None, 39.20, None, "FH", "USD", None, "Escalation", "Invoice",
      "lessor rounded (contract 39.14)"],
     ["L-APU-01", "FH", "APU2029", "2026-07-01", None, 40.00, None, "FH", "USD", None, "Amendment", "Letter",
      "escalation continues after"],
     ["L-CBP-01", "FC", "EN10155", "2026-11-01", None, None, "RT-V25-CURVE-B", "FH", "USD", None, "Amendment",
      "Letter", "table switch"],
     ["L-CBP-01", "PRSV", "EN10154", "2025-11-01", None, 104.20, None, "FH", "USD", None, "True-up", "Invoice",
      "provisional, valid to 2026-10-31 (RH 3c)"]])

OPENING = (
    ["Lease_ID", "Event_ID", "Unit_ID", "As_Of_Date", "Balance", "Currency", "Notes"],
    [["L-CBP-01", "24MT", None, "2026-06-30", 61250.00, "USD", "OB Ex. 1"],
     ["L-CBP-01", "48MT", None, "2026-09-30", 140000.00, "USD", "OB Ex. 2 (test injects 48MT visit 2027-01-20)"],
     ["L-APU-01", "FH", "APU2029", "2026-10-14", 41870.00, "USD", "OB Ex. 3, mid-month"]])

LEDGER = (
    ["Lease_ID", "Event_ID", "Unit_ID", "Date", "Type", "Reference", "Amount", "Currency", "Notes"],
    [["L-CBP-01", "24MT", None, "2026-06-01", "Accrual", "INV-7006", 2227.89, "USD", "≤ OB date → ignored (info)"],
     ["L-CBP-01", "24MT", None, "2026-07-01", "Accrual", "INV-7007", 2227.89, "USD", None],
     ["L-CBP-01", "24MT", None, "2026-08-01", "Accrual", "INV-7008", 2228.00, "USD", "lessor rounding wins"],
     ["L-CBP-01", "24MT", None, "2026-08-20", "Claim", "CLM-24-001", 40000.00, "USD",
      "entered positive, used as −40,000.00"],
     ["L-CBP-01", "24MT", None, "2026-09-15", "Reimbursement", "CLM-24-001", 40000.00, "USD",
      "matches claim → cash only"],
     ["L-CBP-01", "24MT", None, "2026-09-20", "Payment", "PAY-7008", 2228.00, "USD", "cash only"],
     ["L-CBP-01", "24MT", None, "2026-10-01", "Accrual", "INV-7010", 2227.89, "USD",
      "Sep has no row → \"ledger gap\" warning"]])

EVENT_HISTORY = (
    ["Unit_ID", "Event_ID", "Event_Date", "TSN_At_Event", "CSN_At_Event", "Workscope", "Shop", "Cost", "Currency",
     "Notes"],
    [["EN10154", "PRSV", "2016-09-12", 18410.00, 13560.00, "Performance", "Sample Engine Shop", 4200000, "USD",
      "older visit"],
     ["EN10154", "PRSV", "2026-05-25", 32252.29, 23988.57, "Core", "Sample Engine Shop", 5100000, "USD",
      "→ SLSV 1,083.13 FH / 911.28 FC; legacy TSN_At_LSV/CSN_At_LSV differ → C01"],
     ["EN10155", "PRSV", "2026-05-25", 24412.15, 18938.74, "Core", "Sample Engine Shop", 4900000, "USD",
      "→ SLSV 0.23 FH / 0.00 FC; legacy counters differ → C01"],
     ["TS-CBP", "6Y", "2025-06-27", None, None, "6Y check", "Sample MRO", 850000, "USD", "→ 15.57 months"]])

DOCUMENTS = (
    ["Doc_ID", "Kind", "File_Name", "File_Path", "Lease_ID", "Asset_ID", "Year", "Month", "Uploaded_At",
     "Extraction_Status", "Status", "Invoice_No", "Invoice_Date", "Lessor", "Currency", "Total_Amount",
     "Approved_By", "Approved_At", "Reject_Reason", "Notes"],
    [["DOC-INV-2608", "Invoice", "INV-SCP-2608.pdf", None, "L-PIE-01", "TS-PIE", 2026, 8, "2026-09-05", "reviewed",
      "approved", "INV-SCP-2608", "2026-09-03", "Sample Capital Partners", "USD", 4841.19, "sample.user",
      "2026-09-10", None, "IR Ex. 2 — approved WITH differences: they stay flagged"],
     ["DOC-INV-2609", "Invoice", "INV-SCP-2609.pdf", None, "L-PIE-01", "TS-PIE", 2026, 9, "2026-10-04", "reviewed",
      "approved", "INV-SCP-2609", "2026-10-02", "Sample Capital Partners", "USD", 280096.05, "sample.user",
      "2026-10-08", None, "IR Ex. 1"],
     ["DOC-INV-2703", "Invoice", "INV-SCP-2703.pdf", None, "L-PIE-01", "TS-PIE", 2027, 3, "2026-10-12", "reviewed",
      "pending_approval", "INV-SCP-2703", "2026-10-12", "Sample Capital Partners", "USD", 267947.18, None, None,
      None, "IR Ex. 3 — rent in advance, two periods"]])

INVOICE_LINES = (
    ["Doc_ID", "Invoice_No", "Line_No", "Lease_ID", "Event_ID", "Unit_ID", "Year", "Month", "Line_Type", "Quantity",
     "Quantity_Unit", "Rate", "Amount", "Currency", "Reported_FH", "Reported_FC", "Allocation_Confidence",
     "Approved", "Notes"],
    [["DOC-INV-2609", "INV-SCP-2609", 1, "L-PIE-01", None, None, 2026, 9, "Rent", 1, "Month", 276750.00, 276750.00,
      "USD", None, None, 1.0, "Yes", "expected OK"],
     ["DOC-INV-2609", "INV-SCP-2609", 2, "L-PIE-01", "MLG_RH", None, 2026, 9, "MR", 159, "FC", 18.45, 2933.55,
      "USD", None, 159, 0.95, "Yes", "lessor FC 159 vs ours 158.72 → flagged (every difference)"],
     ["DOC-INV-2609", "INV-SCP-2609", 3, "L-PIE-01", None, None, 2026, 9, "Other", None, None, None, 412.50, "USD",
      None, None, 0.9, "Yes", "late interest — not modelled"],
     ["DOC-INV-2608", "INV-SCP-2608", 1, "L-PIE-01", "MLG_RH", None, 2026, 8, "MR", 203.13, "FC", 18.91, 3841.19,
      "USD", None, 203.13, 0.95, "Yes", "rate escalated twice → C09"],
     ["DOC-INV-2608", "INV-SCP-2608", 2, "L-PIE-01", "6Y", None, 2026, 8, "MR", 1, "Month", 1000.00, 1000.00, "USD",
      None, None, 0.6, "Yes", "event not in Lease_Events → unmatched"],
     ["DOC-INV-2703", "INV-SCP-2703", 1, "L-PIE-01", None, None, 2027, 3, "Rent", 1, "Month", None, 267947.18, "USD",
      None, None, 1.0, "No", "two periods — pending approval"]])

EVENT_COSTS = (   # fictional shop-visit costs (CASHFLOW_INVOICE_PLAN.md §1)
    ["Unit_Kind", "Unit_Type", "Event_ID", "Cost", "Currency", "Cost_Year", "Escalation_Pct", "Active_From_Year",
     "Notes"],
    [["ENGINE", "V2500", "PRSV", 4500000, "USD", 2024, 3.0, 2024, "older estimate (history)"],
     ["ENGINE", "V2500", "PRSV", 5000000, "USD", 2026, 3.5, 2026, "current estimate"],
     ["ENGINE", "PW127", "HSI", 350000, "USD", 2026, 3.0, 2026, None],
     ["APU", None, "FH", 600000, "USD", 2026, 3.0, 2026, "blank type = every APU type"]])

NEW_SHEETS = {   # name → (definition, insert after)
    "Event_Costs": (EVENT_COSTS, "Events"),
    "Event_History": (EVENT_HISTORY, "Unit_Status"),
    "Lease_Periods": (LEASE_PERIODS, "Leases"),
    "Rate_History": (RATE_HISTORY, "Lease_Events"),
    "MR_Opening_Balances": (OPENING, "Derate"),
    "MR_Ledger": (LEDGER, "MR_Opening_Balances"),
    "Documents": (DOCUMENTS, "MR_Ledger"),
    "Invoice_Lines": (INVOICE_LINES, "Documents"),
}

INSTRUCTIONS = [   # (tab, what it does) — rows after the core tabs
    ("Event_Costs", "NEW. Cost of a shop visit per Unit_Kind / Unit_Type / Event_ID: Cost in Cost_Year, escalated "
                    "by Escalation_Pct a year. The row with the latest Active_From_Year on or before the visit year "
                    "applies (older rows are the history); blank Unit_Type = every type of that kind. Used for MR "
                    "claims when there is no actual cost (Event_History) and no lease event cost."),
    ("Leases", "One row per leased aircraft / engine / APU: lessor, delivery & redelivery dates, currency. Rent "
               "columns are used only when the lease has no Lease_Periods rows (= one implicit Period 1). "
               "Escalation_Frequency: Annual (blank) / Semi-annual / Quarterly / Monthly / Once / None."),
    ("Lease_Periods", "NEW. One row per lease period (1, 2, 3 … without gaps or overlaps): Period_Start / "
                      "Period_End (inclusive), Monthly_Rent, currency, rent escalation % + first date + "
                      "Escalation_Frequency, Reason (Original / Extension / Amendment). Boundary months are "
                      "prorated by days; each period escalates from its own start; the MR balance carries over. "
                      "The last Period_End is the redelivery date. A gap is off-lease (warning + notification)."),
    ("Lease_Events", "One row per lease × event that pays maintenance (6Y, 12Y, PR, LLP…): MR or EOL, method, rate "
                     "or rate table, rate start, escalation % + Escalation_Date + Escalation_Frequency, claims, "
                     "delivery condition, yearly adjustment. Period_No blank = all periods; add a row with "
                     "Period_No when a period has different terms."),
    ("Rate_History", "NEW. The MR rates that actually applied, each from Effective_From (key with Lease_ID, "
                     "Event_ID, Unit_ID). For a month the latest row on/before it wins; afterwards the contract "
                     "escalation continues from that rate. Rate (FLAT) or Rate_Table_ID (table methods). Reason: "
                     "Contract / Escalation / True-up / Amendment; Source: Invoice / Letter / Calculated."),
    ("Rate_Tables", "Rate tables, one row per cell: FH:FC ratio point, derate point (or band from–to) and the rate. "
                    "Interpolated inside the table only."),
    ("Derate", "Monthly derate % per engine (actuals). Future months use Assumed_Derate_Pct (row with Year/Month "
               "blank), else the last 12-month average."),
    ("MR_Opening_Balances", "NEW. Starting reserve per lease × event × unit at a date (end of day), e.g. from the "
                            "lessor's latest reserve statement. The calculation starts the day after."),
    ("MR_Ledger", "NEW (optional). Actual reserve movements: Accrual (dated the first day of the month it bills), "
                  "Claim, Reimbursement, Payment (cash only), Adjustment. In history months ledger Accruals replace "
                  "the computed accrual; the reserve builds on invoiced amounts."),
    ("Event_History", "NEW. Every past shop visit: Unit_ID, Event_ID, Event_Date, TSN/CSN at the visit. Time since "
                      "the last visit is DERIVED from the current TSN/CSN in Unit_Status (single source of truth); "
                      "stated SLSV values that disagree are flagged (C01) and the derived value is used."),
    ("Documents", "NEW. Metadata of stored contracts / invoices / statements (the files themselves live in the "
                  "app's private storage): kind, lease, asset, month, extraction and approval status."),
    ("Invoice_Lines", "NEW. Lines read from lessor invoices (or typed in): lease, event, unit, the month the line "
                      "covers, Line_Type (Rent / MR / EOL / Adjustment / Other), quantity, rate, amount. Compared "
                      "with the calculation; every difference is flagged. Reported_FH / Reported_FC are for "
                      "comparison only — approving an invoice never changes utilisation."),
    ("Settings", "Lessor-market mappings for Market Intelligence (copied as-is from the Lessors Update workbook). "
                 "A:B manager → lessor group · D:E aircraft model → family · G:H IBA status → Active / On Order / "
                 "Other · J:K lessor group → funding / main shareholders."),
]


# ───────────────────────── helpers ─────────────────────────

def _headers(ws) -> list[str]:
    return [str(c.value).strip() if c.value is not None else "" for c in ws[1]]


def _style_sheet(ws, widths: dict | None = None) -> None:
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A2"
    ncol = ws.max_column
    for j in range(1, ncol + 1):
        c = ws.cell(row=1, column=j)
        c.fill, c.font, c.border = HEADER_FILL, HEADER_FONT, HEADER_BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        letter = get_column_letter(j)
        longest = max((len(str(ws.cell(row=i, column=j).value or "")) for i in range(1, min(ws.max_row, 200) + 1)),
                      default=10)
        ws.column_dimensions[letter].width = (widths or {}).get(letter, min(max(12, longest + 2), 48))
    ws.row_dimensions[1].height = 22
    ws.auto_filter.ref = f"A1:{get_column_letter(ncol)}{max(ws.max_row, 2)}"


def _write_sheet(wb, name, definition, after):
    cols, rows = definition
    if name in wb.sheetnames:
        del wb[name]
    idx = wb.sheetnames.index(after) + 1 if after in wb.sheetnames else len(wb.sheetnames)
    ws = wb.create_sheet(name, idx)
    ws.append(cols)
    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = BODY_FONT
    _style_sheet(ws)
    return ws


def _ensure_column(ws, name) -> int:
    hdr = _headers(ws)
    if name in hdr:
        return hdr.index(name) + 1
    j = ws.max_column + 1
    ws.cell(row=1, column=j, value=name)
    return j


def _find_row(ws, match: dict) -> int | None:
    hdr = _headers(ws)
    for i in range(2, ws.max_row + 1):
        if all(str(ws.cell(row=i, column=hdr.index(k) + 1).value or "") == str(v) for k, v in match.items()):
            return i
    return None


def _append(ws, values: dict) -> None:
    hdr = _headers(ws)
    i = ws.max_row + 1
    for k, v in values.items():
        ws.cell(row=i, column=hdr.index(k) + 1, value=v).font = BODY_FONT


# ───────────────────────── main ─────────────────────────

def build(path: str = DEFAULT) -> dict:
    path = os.path.abspath(os.path.expanduser(path))
    real = {"FLEET_MAINTENANCE_STATUS_DATABASE.xlsx"}
    if os.path.basename(path) in real or os.path.basename(path).startswith("FLEET_"):
        raise SystemExit("Refusing to touch a real master file.")
    if not os.path.exists(path):
        raise SystemExit(f"Not found: {path}")
    lock = os.path.join(os.path.dirname(path), "~$" + os.path.basename(path))
    locked = os.path.exists(lock)

    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = os.path.join(ROOT, "data", f"BACKUP_{stamp}_{os.path.basename(path)}")
    shutil.copy2(path, backup)

    wb = load_workbook(path)

    # Leases: L-APU-01 ends with its Period 2; L-NEW-01 rent escalates semi-annually (sample)
    ws = wb["Leases"]
    hdr = _headers(ws)
    jf = _ensure_column(ws, "Escalation_Frequency")
    hdr = _headers(ws)
    r = _find_row(ws, {"Lease_ID": "L-APU-01"})
    if r:
        ws.cell(row=r, column=hdr.index("Redelivery_Date") + 1, value="2030-12-31")
    r = _find_row(ws, {"Lease_ID": "L-NEW-01"})
    if r:
        ws.cell(row=r, column=jf, value="Semi-annual")
        ws.cell(row=r, column=hdr.index("Notes") + 1,
                value="SAMPLE: NEW engine not in the database — contract only; rent +3 % every 6 months "
                      "from 2027-01-01 (Semi-annual)")
    _style_sheet(ws)

    # Lease_Events: Period_No + Escalation_Frequency columns; Period 2 MLG_RH row (LP Ex. 2)
    ws = wb["Lease_Events"]
    _ensure_column(ws, "Period_No")
    _ensure_column(ws, "Escalation_Frequency")
    if not _find_row(ws, {"Lease_ID": "L-PIE-01", "Event_ID": "MLG_RH", "Period_No": 2}):
        _append(ws, {"Lease_ID": "L-PIE-01", "Event_ID": "MLG_RH", "Payment_Type": "MR", "Method": "FLAT",
                     "Basis": "FC", "Rate": 20.00, "Rate_Start_Date": "2027-03-15", "Escalation_Pct": 2.0,
                     "Escalation_Date": "2028-03-15", "Reimbursable": "Yes", "Period_No": 2})
    _style_sheet(ws)

    # Rate_Tables: amended table RT-V25-CURVE-B (RH Ex. 2)
    ws = wb["Rate_Tables"]
    if not _find_row(ws, {"Rate_Table_ID": "RT-V25-CURVE-B"}):
        for ratio, rate in ((1.2, 120), (1.5, 106), (2.0, 95), (2.5, 89)):
            _append(ws, {"Rate_Table_ID": "RT-V25-CURVE-B", "Ratio": ratio, "Rate": rate})
    _style_sheet(ws)
    _style_sheet(wb["Derate"])

    for name, (definition, after) in NEW_SHEETS.items():
        _write_sheet(wb, name, definition, after)

    _instructions(wb)
    wb.move_sheet("Instructions", offset=-wb.sheetnames.index("Instructions"))
    wb.active = 0
    wb.save(path)
    return {"path": path, "backup": backup, "lock_file": lock if locked else None,
            "sheets": wb.sheetnames}


def _instructions(wb) -> None:
    ws = wb["Instructions"]
    # find where the finance part starts (first row whose tab is 'Leases' in A or B), clear below
    start = None
    for i in range(13, ws.max_row + 1):
        if ws.cell(row=i, column=1).value == "Leases" or ws.cell(row=i, column=2).value == "Leases":
            start = i
            break
    if start is None:
        start = ws.max_row + 1
    for i in range(start, max(ws.max_row, start + len(INSTRUCTIONS) + 4) + 1):
        for j in range(1, 4):
            c = ws.cell(row=i, column=j)
            c.value = None
            c.font = Font(name="Calibri", size=10)
            c.fill = PatternFill(fill_type=None)
    retired = {"Financial_Scenarios", "Financial_Rules", "MR_Rates", "SV_Cost_Matrix", "EOL_Terms",
               "Financial_Params"}
    for i in range(13, start):
        tab, cell = ws.cell(row=i, column=2).value, ws.cell(row=i, column=3)
        if tab in retired and not str(cell.value or "").startswith("RETIRED"):
            cell.value = "RETIRED placeholder — ignored by the app (replaced by Leases / Lease_Periods / " \
                         "Lease_Events / Rate_History). " + str(cell.value or "")
        if tab == "Unit_Status" and "Event_History" not in str(cell.value or ""):
            cell.value = str(cell.value or "") + " With Event_History rows, time since the last shop visit is " \
                         "derived from TSN/CSN (stated SLSV values are checked against it)."
    band = ws.cell(row=13, column=2).fill.fgColor.rgb not in (None, "00000000")   # row 13 is banded
    for k, (tab, text) in enumerate(INSTRUCTIONS):
        i = start + k
        shaded = ((i - 13) % 2 == 0) == band
        fill = PatternFill("solid", fgColor=BAND) if shaded else PatternFill(fill_type=None)
        b = ws.cell(row=i, column=2, value=tab)
        c = ws.cell(row=i, column=3, value=text)
        b.font = Font(name="Calibri", size=10, bold=True, color=TEXT)
        c.font = Font(name="Calibri", size=10, color=TEXT)
        b.fill = c.fill = fill
        b.alignment = Alignment(vertical="top")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    i = start + len(INSTRUCTIONS) + 1
    h = ws.cell(row=i, column=2, value="FINANCIAL RULES SHOWN BY THE SAMPLE ROWS")
    h.font = Font(name="Calibri", size=11, bold=True, color="2D7FF9")
    notes = [
        "• L-PIE-01: Period 2 (Amendment, 2027-03-15) with a different rent and a different MLG_RH MR rate; "
        "March 2027 is split between the two periods.",
        "• L-APU-01: Period 2 (Extension) at a lower rent; Rate_History with a rounded escalation and an amendment, "
        "then contract escalation continues; mid-month opening balance.",
        "• L-CBP-01: 24MT opening balance + ledger (accruals, claim, reimbursement, payment, one ledger gap); "
        "48MT opening balance with the reimbursement cap; EN10154 PRSV true-up provisional rate; EN10155 table "
        "switch; Event_History drives the time since last shop visit (EN10154 / EN10155 legacy counters → C01).",
        "• L-NEW-01: no Lease_Periods → one implicit period from Leases; rent escalates Semi-annual.",
        "• Invoices: Sep 2026 (rent OK, MR quantity differs, late interest unmatched), Aug 2026 (rate differs, "
        "unknown event, rent not invoiced), Mar 2027 (two-period rent, pending approval).",
    ]
    for k, t in enumerate(notes, start=1):
        c = ws.cell(row=i + k, column=2, value=t)
        c.font = Font(name="Calibri", size=10, color=TEXT)
    ws.sheet_view.showGridLines = False


if __name__ == "__main__":
    res = build(sys.argv[1] if len(sys.argv) > 1 else DEFAULT)
    print(f"written : {res['path']}")
    print(f"backup  : {res['backup']}")
    if res["lock_file"]:
        print(f"WARNING : Excel lock file present ({res['lock_file']}) — the workbook may be open in Excel; "
              "it was written anyway. Close Excel without saving to keep these changes.")
    print("sheets  : " + ", ".join(res["sheets"]))
