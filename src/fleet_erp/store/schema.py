"""
Store registry — which Excel sheets are database tables, and their keys (SCHEMA.md §5).

Every tenant table maps 1:1 to an Excel sheet. In Postgres each sheet is a table
``wb_<sheet>`` holding:  tenant_id + the key columns (text, ``k_<col>``) as the primary
key, ``row_no`` (the sheet's row order), ``data`` (jsonb: every column of the row,
exactly as in the Excel sheet) and ``updated_at``. Keeping the full row in ``data``
means a sheet may carry extra columns (old layouts, user notes) and still round-trip
unchanged: database → Excel → database gives the same workbook.

``_Row`` keyed sheets (Settings, _Lists) have no natural key: rows are matched by
their position in the sheet.
"""
from __future__ import annotations

from dataclasses import dataclass

ROW_KEY = "_Row"


@dataclass(frozen=True)
class SheetSpec:
    name: str                 # Excel sheet name (exactly as the loader reads it)
    keys: tuple[str, ...]     # key columns (tenant_id is implicit)
    group: str                # status | history | contracts | invoices | lists
    table_name: str = ""      # Postgres table (default wb_<sheet>)

    @property
    def table(self) -> str:
        return self.table_name or "wb_" + self.name.strip("_").lower()

    @property
    def key_columns(self) -> tuple[str, ...]:
        """Postgres column names of the key parts."""
        return tuple(db_key_column(k) for k in self.keys)

    @property
    def by_position(self) -> bool:
        return self.keys == (ROW_KEY,)


def db_key_column(k: str) -> str:
    return "k_row" if k == ROW_KEY else "k_" + k.lower()


SHEETS: tuple[SheetSpec, ...] = (
    # 5.2 current status (existing sheets, unchanged layouts)
    SheetSpec("Config", ("Setting",), "status"),
    SheetSpec("Accounting_Calendar", ("Month",), "status"),
    SheetSpec("Unit_Types", ("Unit_Kind", "Unit_Type"), "status"),
    SheetSpec("Events", ("Unit_Kind", "Unit_Type", "Event_ID"), "status"),
    SheetSpec("Event_Costs", ("Unit_Kind", "Unit_Type", "Event_ID", "Active_From_Year"), "status"),
    SheetSpec("Event_Links", ("Unit_Type", "Source_Event", "Target_Event"), "status"),
    SheetSpec("Fleet", ("Tail",), "status"),
    SheetSpec("Components", ("Component_ID",), "status"),
    SheetSpec("Utilization", ("Unit_ID",), "status"),
    SheetSpec("LLP_Registry", ("Unit_ID", "LLP_PN", "LLP_SN"), "status"),
    SheetSpec("LLP_Catalog", ("Engine_Type", "LLP_PN", "Thrust"), "status"),
    SheetSpec("Thrust_Map", ("Aircraft_Type", "Engine_Type"), "status"),
    SheetSpec("Unit_Status", ("Unit_ID", "Event_ID"), "status"),
    SheetSpec("Settings", (ROW_KEY,), "lists"),
    SheetSpec("_Lists", (ROW_KEY,), "lists"),
    # 5.3 history
    SheetSpec("Historic_Utilization", ("Tail", "Year", "Month"), "history"),
    SheetSpec("Event_History", ("Unit_ID", "Event_ID", "Event_Date"), "history"),
    SheetSpec("Derate", ("Unit_ID", "Year", "Month"), "history"),
    SheetSpec("Unit_Movements", ("Unit_ID", "Installed_Date"), "history"),
    # 5.4 contracts
    SheetSpec("Leases", ("Lease_ID",), "contracts"),
    SheetSpec("Lease_Periods", ("Lease_ID", "Period_No"), "contracts"),
    SheetSpec("Lease_Events", ("Lease_ID", "Event_ID", "Unit_ID", "Period_No"), "contracts"),
    SheetSpec("Rate_History", ("Lease_ID", "Event_ID", "Unit_ID", "Effective_From"), "contracts"),
    SheetSpec("Rate_Tables", ("Rate_Table_ID", "Ratio", "Derate"), "contracts"),
    SheetSpec("MR_Opening_Balances", ("Lease_ID", "Event_ID", "Unit_ID", "As_Of_Date"), "contracts"),
    SheetSpec("MR_Ledger", ("Lease_ID", "Event_ID", "Unit_ID", "Date", "Type", "Reference"), "contracts"),
    SheetSpec("Lease_Provisions", ("Lease_ID", "Provision_ID"), "contracts"),
    # 5.5 invoices (documents live in their own table; see DOCUMENTS_SHEET)
    SheetSpec("Invoice_Lines", ("Doc_ID", "Invoice_No", "Line_No"), "invoices", "invoice_lines"),
)

BY_NAME: dict[str, SheetSpec] = {s.name: s for s in SHEETS}
_BY_LOWER: dict[str, SheetSpec] = {s.name.lower(): s for s in SHEETS}

# Excel-only listing of the documents table (metadata, never imported back).
DOCUMENTS_SHEET = "Documents"
DOCUMENT_COLUMNS = ["Doc_ID", "Kind", "File_Name", "Lease_ID", "Asset_ID", "Year", "Month",
                    "Uploaded_At", "Extraction_Status", "Notes", "Status", "Invoice_No", "Invoice_Date",
                    "Lessor", "Currency", "Total_Amount", "Approved_By", "Approved_At", "Reject_Reason"]
DOCUMENT_KINDS = ("Contract", "Invoice", "Statement", "Other")

# Sheets we recognise but never store (help text, retired placeholders — SCHEMA §5).
IGNORED_SHEETS = {"Instructions", "Financial_Scenarios", "Financial_Rules", "MR_Rates",
                  "SV_Cost_Matrix", "EOL_Terms", "Financial_Params", DOCUMENTS_SHEET}

INVOICE_LINE_COLUMNS = ["Doc_ID", "Invoice_No", "Line_No", "Lease_ID", "Event_ID", "Unit_ID",
                        "Year", "Month", "Line_Type", "Quantity", "Quantity_Unit", "Rate",
                        "Amount", "Currency", "Notes", "Asset_Ref", "Reported_FH", "Reported_FC",
                        "Allocation_Confidence", "Allocation", "Approved",
                        # Invoice Controlling: printed wording + the lease rate the line is matched to
                        "Description", "Rate_Label",
                        # several documents for one item and period (plan §8): the document's type, the
                        # invoice it refers to, the line's category, approved as an additional charge
                        "Doc_Type", "Refers_To", "Category", "Additional",
                        # checks before approval: ids the user confirmed; why it was approved over a limit /
                        # reopened; the line a split part came from (all JSON row data: no migration)
                        "Confirmed", "Decision_Note", "Split_From"]
DOCUMENT_STATUSES = ("uploaded", "read", "pending_approval", "approved", "approved_with_difference",
                     "rejected")
APPROVED_STATUSES = ("approved", "approved_with_difference")
NOTIFICATION_KINDS = ("off_lease_gap", "escalation_due", "adjustment_due", "redelivery_due",
                      "period_ending", "invoice_pending_approval", "invoice_difference",
                      "consistency_error", "invoice_not_received", "month_close_due")
INVOICE_LINE_TYPES = ("Rent", "MR", "EOL", "Adjustment", "Other")


# tables added after the first migrations → the migration that creates them; until it has run
# they read as empty (supabase_store) and saving to them says which file to run
LATER_TABLES = {"Unit_Movements": "supabase/migrations/20261213000100_provisions.sql",
                "Lease_Provisions": "supabase/migrations/20261213000100_provisions.sql",
                "LLP_Catalog": "supabase/migrations/20261215000100_llp_catalog.sql",
                "Thrust_Map": "supabase/migrations/20261215000100_llp_catalog.sql",
                "Event_Costs": "supabase/migrations/20261217000100_event_costs.sql",
                "Accounting_Calendar": "supabase/migrations/20261217000200_accounting_calendar.sql"}


def spec(sheet: str) -> SheetSpec | None:
    """Look a sheet up by name (case-insensitive)."""
    return BY_NAME.get(sheet) or _BY_LOWER.get(str(sheet).lower())


# ───────────────────────── column + enum registry (Data editor forms) ─────────────────────────
# Status sheets: the existing workbook layouts. Contract / history sheets: taken from the
# finance loader (track A) at call time so the two never drift apart.
_STATUS_COLUMNS: dict[str, list[str]] = {
    "Config": ["Setting", "Value", "Notes"],
    # month close dates that differ from working day Close_Working_Day (Config) of the next month
    "Accounting_Calendar": ["Month", "Close_Date", "Notes"],
    "Unit_Types": ["Unit_Kind", "Unit_Type", "LLP_Driver", "LLP_Link_To_Event", "LLP_Soft_Threshold_Years",
                   "Notes"],
    "Events": ["Unit_Kind", "Unit_Type", "Event_ID", "Event_Name", "Driver", "Hard_Limit",
               "Soft_Threshold_Years", "Workscope_Class", "TAT_Days"],
    # cost of a shop visit per unit kind / type / event; blank Unit_Type = every type of that kind
    "Event_Costs": ["Unit_Kind", "Unit_Type", "Event_ID", "Cost", "Currency", "Cost_Year", "Escalation_Pct",
                    "Active_From_Year", "Notes"],
    "Event_Links": ["Unit_Type", "Source_Event", "Target_Event", "Link_Type"],
    "Fleet": ["Tail", "Aircraft_Family", "MSN", "Manufacture_Date", "Operator", "Owner", "Leased_Owned", "Status",
              "Delivery_Date", "Redelivery_Date", "Extension_Date", "LHENG_ESN", "RHENG_ESN", "APU_SN",
              "Rent_Type", "Monthly_Rent_USD", "Monthly_Rent_EUR", "Lease_Category", "Asset_Kind"],
    "Components": ["Component_ID", "Unit_Kind", "Unit_Type", "Installed_On_Tail", "Position"],
    "Utilization": ["Unit_ID", "Unit_Kind", "Annual_FH", "Annual_FC", "FH_FC_Ratio", "Annual_Evolution_Pct",
                    "Min_Annual_FH", "Max_Annual_FH", "AOG_Lead_In_Months", "Annual_APU_Hours", "APU_Hours_Per_FH", "Jan", "Feb", "Mar", "Apr",
                    "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "LLP_Registry": ["Unit_ID", "Unit_Kind", "LLP_PN", "LLP_SN", "Description", "Counter", "Limit_Cycles",
                     "ToGo", "SLSV", "Expected_Date"],
    "Thrust_Map": ["Aircraft_Type", "Engine_Type", "Thrust", "Notes"],
    "LLP_Catalog": ["Engine_Type", "LLP_PN", "Thrust", "Description", "Life_Limit_Cycles", "Catalog_Price",
                    "Currency", "Price_Year", "Price_History", "Manufacturer", "Notes"],
    "Unit_Status": ["Unit_ID", "Event_ID", "Driver", "SLSV_FH", "SLSV_FC", "SLSV_Months", "SLSV_APUH", "TSN", "CSN",
                    "TSN_CSN_As_Of", "Last_SV_Date", "TSN_At_LSV", "CSN_At_LSV", "WS_Type", "Redelivery_Min_Remaining",
                    "Redelivery_Min_Life_Years"],
    "Historic_Utilization": ["Tail", "Month", "Year", "FHs", "FCs", "Unit_Kind", "Period_From", "Period_To",
                             "TSN", "CSN"],
    "Unit_Movements": ["Unit_ID", "Tail", "Position", "Installed_Date", "Removed_Date", "Notes", "Part_No",
                       "Installed_TSN", "Installed_CSN", "Removed_TSN", "Removed_CSN"],
    "Event_History": ["Unit_ID", "Event_ID", "Event_Date", "TSN_At_Event", "CSN_At_Event", "Workscope",
                      "Shop", "Cost", "Currency", "Notes"],
    "Settings": [],
    "_Lists": [],
}

# columns stored as numbers when typed in the Data editor (a new, empty table has no cells to
# take the type from)
NUMERIC_COLUMNS: dict[str, set[str]] = {
    "Event_Costs": {"Cost", "Cost_Year", "Escalation_Pct", "Active_From_Year"},
}


def numeric_columns(sheet: str) -> list[str]:
    sp = spec(sheet)
    return sorted(NUMERIC_COLUMNS.get(sp.name if sp else sheet, ()))


FREQUENCIES = ["Annual", "Semi-annual", "Quarterly", "Monthly", "Once", "None"]
_ENUMS_ANY: dict[str, list[str]] = {          # column → allowed values, on every sheet
    "Asset_Kind": ["AIRCRAFT", "ENGINE", "APU"],
    "Driver": ["FH", "FC", "CALENDAR_MONTHS"],     # _Lists.Driver replaces this
    "LLP_Driver": ["FC", "FH", "NONE"],
    "Leased_Owned": ["Leased", "Owned"],
    "Payment_Type": ["MR", "EOL"],
    "Basis": ["FH", "FC", "MONTH", "APU_HR"],
    "Escalation_Frequency": FREQUENCIES,
    "Line_Type": list(INVOICE_LINE_TYPES),
    "Quantity_Unit": ["FH", "FC", "Month"],
    "Reimbursable": ["Yes", "No"],
    "Approved": ["TRUE", "FALSE"],
}
_ENUMS_SHEET: dict[str, dict[str, list[str]]] = {
    "Lease_Periods": {"Reason": ["Original", "Extension", "Amendment"]},
    "Rate_History": {"Reason": ["Contract", "Escalation", "True-up", "Amendment"],
                     "Source": ["Invoice", "Letter", "Calculated"]},
    "MR_Ledger": {"Type": ["Accrual", "Payment", "Claim", "Reimbursement", "Adjustment", "Transfer", "Close paid", "Close kept"]},
    # Fleet holds aircraft AND leased spare engine / APU rows (values as in the TEST database)
    "Fleet": {"Asset_Kind": ["Aircraft", "Spare Engine", "APU"],
              "Status": ["ACTIVE", "SPARE"],
              "Rent_Type": ["FIXED", "POWER BY FH", "POWER BY DAY", "POWER BY FC"]},
}
# _Lists sheet column → data column it lists values for
_LISTS_MAP = {"UnitKind": "Unit_Kind", "Driver": "Driver", "LinkType": "Link_Type",
              "WorkscopeClass": "Workscope_Class", "AircraftStatus": "Status",
              "LeasedOwned": "Leased_Owned", "Position": "Position", "RentType": "Rent_Type"}


def columns(sheet: str) -> list[str]:
    """Registry column list of a sheet (the form fields of the Data editor)."""
    sp = spec(sheet)
    if sp is None:
        return []
    if sp.name in _STATUS_COLUMNS:
        return list(_STATUS_COLUMNS[sp.name])
    try:
        from fleet_erp.financial.loader import SHEET_COLUMNS
        if sp.name in SHEET_COLUMNS:
            return list(SHEET_COLUMNS[sp.name]) + (
                [c for c in INVOICE_LINE_COLUMNS if c not in SHEET_COLUMNS[sp.name]]
                if sp.name == "Invoice_Lines" else [])
    except Exception:
        pass
    if sp.name == "Invoice_Lines":
        return list(INVOICE_LINE_COLUMNS)
    return [k for k in sp.keys if k != ROW_KEY]


def enums(sheet: str, lists_frame=None, events_frame=None) -> dict[str, list[str]]:
    """{column: allowed values} for a sheet's columns (static + the tenant's _Lists +
    the finance method registry; Event_Costs.Event_ID from the tenant's Events sheet)."""
    cols = set(columns(sheet))
    out = {c: list(v) for c, v in _ENUMS_ANY.items() if c in cols}
    for c, v in _ENUMS_SHEET.get(spec(sheet).name if spec(sheet) else sheet, {}).items():
        out[c] = list(v)
    if "Method" in cols or "Adjustment_Method" in cols:
        try:
            # base.methods, not fleet_erp.financial.methods: once the ``methods`` subpackage is
            # imported, the package attribute is the module, not the function
            from fleet_erp.financial.base import methods as _methods
            ms = _methods()
            ids = lambda cat: [m["id"] for m in ms if m.get("category") == cat]  # noqa: E731
            if "Method" in cols:
                out["Method"] = ids("RATE")
            if "Adjustment_Method" in cols:
                out["Adjustment_Method"] = ids("ADJUSTMENT")
        except Exception:
            pass
    if lists_frame is not None:
        for lc, col in _LISTS_MAP.items():
            if col in cols and lc in lists_frame.columns:
                vals = [str(v).strip() for v in lists_frame[lc].dropna() if str(v).strip()]
                if vals:
                    out[col] = list(dict.fromkeys(vals))
    if (spec(sheet).name if spec(sheet) else sheet) == "Event_Costs" and events_frame is not None \
            and "Event_ID" in getattr(events_frame, "columns", ()):
        vals = [str(v).strip() for v in events_frame["Event_ID"].dropna() if str(v).strip()]
        if vals:
            out["Event_ID"] = list(dict.fromkeys(vals))
    return out
