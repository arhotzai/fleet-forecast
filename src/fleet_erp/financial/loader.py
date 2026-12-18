"""
Finance loader — reads the contract sheets (Leases, Lease_Periods, Lease_Events,
Rate_History, Rate_Tables, Derate, MR_Opening_Balances, MR_Ledger, Invoice_Lines,
Documents) from the Dataset into a plain FinanceModel (docs/data-platform/SCHEMA.md §5).

Never raises: missing or empty sheets → an empty (inactive) model; bad rows are
skipped or kept with defaults and reported in ``issues`` as (level, message).
The old placeholder sheets (Financial_Scenarios, Financial_Rules, MR_Rates,
SV_Cost_Matrix, EOL_Terms, Financial_Params) are ignored.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

import pandas as pd

from fleet_erp.financial import base


# Contract sheets and their columns (docs/finance/FINANCIAL_PLAN.md) — used when the
# API creates a missing sheet.
SHEET_COLUMNS: dict[str, list[str]] = {
    "Leases": ["Lease_ID", "Asset_Kind", "Asset_ID", "Asset_Type", "Lessor", "Leased_Owned", "Delivery_Date",
               "Redelivery_Date", "Currency", "Monthly_Rent", "Rent_Escalation_Pct",
               "Rent_Escalation_Date", "Notes", "Escalation_Frequency",
               # nothing (rent, MR, balances, invoice checks) is recorded before this date (blank = delivery)
               "Record_From"],
    "Lease_Events": ["Lease_ID", "Event_ID", "Unit_ID", "Payment_Type", "Method", "Basis", "Rate",
                     "Rate_Table_ID", "Rate_Start_Date", "Escalation_Pct", "Escalation_Date",
                     "Reimbursable", "Reimbursement_Cap", "Delivery_Condition", "EOL_Direction",
                     "Adjustment_Method", "Adjustment_Date", "Params", "Period_No",
                     "Escalation_Frequency",
                     # charged only inside [Charge_From_Date, Rate_End_Date] (both inclusive; blank = the rate
                     # start / the lease end) — engine / APU replacement: the removed unit's rate ends on the
                     # removal date, the installed unit's rate is charged from the installation date
                     "Charge_From_Date", "Rate_End_Date"],
    "Rate_Tables": ["Rate_Table_ID", "Ratio", "Derate", "Derate_To", "Rate"],
    "Derate": ["Unit_ID", "Year", "Month", "Derate_Pct", "Assumed_Derate_Pct"],
    # ── data platform v0.2 (all optional) ──
    "Lease_Periods": ["Lease_ID", "Period_No", "Period_Start", "Period_End", "Monthly_Rent", "Currency",
                      "Rent_Escalation_Pct", "Rent_Escalation_Date", "Escalation_Frequency", "Reason",
                      "Notes"],
    "Rate_History": ["Lease_ID", "Event_ID", "Unit_ID", "Effective_From", "Period_No", "Rate",
                     "Rate_Table_ID", "Basis", "Currency", "Escalation_Frequency", "Reason", "Source",
                     "Notes"],
    "Lease_Provisions": ["Lease_ID", "Provision_ID", "Type", "Start_Date", "End_Date", "Params", "Notes"],
    "MR_Opening_Balances": ["Lease_ID", "Event_ID", "Unit_ID", "As_Of_Date", "Balance", "Currency", "Notes"],
    "MR_Ledger": ["Lease_ID", "Event_ID", "Unit_ID", "Date", "Type", "Reference", "Amount", "Currency",
                  "Notes"],
    "Invoice_Lines": ["Doc_ID", "Invoice_No", "Line_No", "Lease_ID", "Event_ID", "Unit_ID", "Year", "Month",
                      "Line_Type", "Quantity", "Quantity_Unit", "Rate", "Amount", "Currency", "Notes",
                      "Reported_FH", "Reported_FC", "Allocation_Confidence", "Approved"],
    "Documents": ["Doc_ID", "Kind", "File_Name", "File_Path", "Lease_ID", "Asset_ID", "Year", "Month",
                  "Uploaded_At", "Extraction_Status", "Status", "Invoice_No", "Invoice_Date", "Lessor",
                  "Currency", "Total_Amount", "Approved_By", "Approved_At", "Reject_Reason", "Notes"],
}
FINANCE_SHEETS = tuple(SHEET_COLUMNS)
DATE_COLUMNS = {"Manufacture_Date", "Delivery_Date", "Redelivery_Date", "Rent_Escalation_Date", "Rate_Start_Date",
                "Escalation_Date", "Adjustment_Date", "Period_Start", "Period_End", "Effective_From",
                "As_Of_Date", "Date", "Start_Date", "End_Date", "Installed_Date", "Removed_Date",
                "Record_From", "Charge_From_Date", "Rate_End_Date"}
LEDGER_TYPES = ("ACCRUAL", "PAYMENT", "CLAIM", "REIMBURSEMENT", "ADJUSTMENT", "TRANSFER", "CLOSE_PAID", "CLOSE_KEPT")
# MR_Ledger Type as typed → LEDGER_TYPES. Transfer = a balance moved between two reserves (a pair −X / +X,
# Reference CARRY-…; no cash). Close paid / Close kept = a balance closed: paid to the airline (cash) or
# kept by the lessor (no cash) — never a claim.
_LEDGER_ALIASES = {"BALANCE_CLOSED_PAID": "CLOSE_PAID", "CLOSED_PAID": "CLOSE_PAID", "BALANCE_CLOSED_KEPT": "CLOSE_KEPT",
                   "CLOSED_KEPT": "CLOSE_KEPT", "CARRY": "TRANSFER"}
NON_CASH_LEDGER = ("TRANSFER", "CLOSE_KEPT")


def ledger_type(v) -> str:
    """MR_Ledger Type → one of LEDGER_TYPES ("" when blank, else the normalised text)."""
    import re as _re
    t = _re.sub(r"[^A-Z]+", "_", str(v or "").upper()).strip("_")
    return _LEDGER_ALIASES.get(t, t)
INVOICE_LINE_TYPES = ("RENT", "MR", "EOL", "ADJUSTMENT", "OTHER")


@dataclass
class FinanceModel:
    leases: list[dict] = field(default_factory=list)
    lease_events: list[dict] = field(default_factory=list)
    rate_tables: dict[str, list[dict]] = field(default_factory=dict)
    derate_actual: dict[str, dict[tuple[int, int], float]] = field(default_factory=dict)
    derate_assumed: dict[str, float] = field(default_factory=dict)
    # lease_id → [period dicts] sorted by period_no. Always filled for every loaded lease:
    # without Lease_Periods rows there is one implicit Period 1 from the Leases header.
    periods: dict[str, list[dict]] = field(default_factory=dict)
    rate_history: list[dict] = field(default_factory=list)
    opening_balances: list[dict] = field(default_factory=list)
    ledger: list[dict] = field(default_factory=list)
    invoice_lines: list[dict] = field(default_factory=list)
    documents: list[dict] = field(default_factory=list)
    issues: list[tuple[str, str]] = field(default_factory=list)

    @property
    def active(self) -> bool:
        return bool(self.leases)


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or \
        (isinstance(v, str) and v.strip() in ("", "nan", "None", "NaT"))


def _s(v, default="") -> str:
    if _blank(v):
        return default
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _n(v, default=None):
    if _blank(v):
        return default
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(x) else x


def _d(v):
    if _blank(v):
        return None
    t = pd.to_datetime(v, errors="coerce")
    return None if pd.isna(t) else pd.Timestamp(t).normalize()


def _yes(v) -> bool:
    return _s(v).lower() in ("yes", "y", "true", "1")


def _records(ds, name) -> list[dict]:
    try:
        df = ds.get(name)
    except Exception:
        return []
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df.to_dict("records")


def _lease_params(raw, issues, lid) -> dict:
    if _blank(raw):
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        p = json.loads(str(raw))
    except (TypeError, ValueError):
        p = None
    if not isinstance(p, dict):
        issues.append(("WARNING", f"Lease {lid}: Params is not a valid JSON object — ignored."))
        return {}
    return p


def load(ds) -> FinanceModel:
    """Build the FinanceModel. Any unexpected failure → empty model + an ERROR issue."""
    fm = FinanceModel()
    try:
        _load(ds, fm)
    except Exception as exc:   # never break the app on finance data
        return FinanceModel(issues=[("ERROR", f"Finance sheets could not be read: {exc}")])
    return fm


FREQUENCIES = ("Annual", "Semi-annual", "Quarterly", "Monthly", "Once", "None")


def _freq(v, issues, where) -> str:
    """Escalation_Frequency, normalised to FREQUENCIES (blank → Annual)."""
    raw = _s(v)
    if not raw:
        return "Annual"
    k = raw.strip().lower().replace("_", "-").replace(" ", "-")
    for f in FREQUENCIES:
        if f.lower() == k or (f == "Semi-annual" and k in ("semiannual", "semi-annually", "half-yearly")):
            return f
    issues.append(("WARNING", f"{where}: unknown Escalation_Frequency '{raw}' — Annual used."))
    return "Annual"


def _int(v):
    x = _n(v)
    return None if x is None else int(round(x))


def _load(ds, fm: FinanceModel) -> None:
    issues = fm.issues

    # ── Lease_Periods (raw; attached to leases below) ──
    raw_periods: dict[str, list[dict]] = {}
    for i, r in enumerate(_records(ds, "Lease_Periods"), start=2):
        lid = _s(r.get("Lease_ID"))
        if not lid and all(_blank(v) for v in r.values()):
            continue
        pno = _int(r.get("Period_No"))
        ps, pe = _d(r.get("Period_Start")), _d(r.get("Period_End"))
        if not lid or pno is None or ps is None or pe is None:
            issues.append(("WARNING", f"Lease_Periods row {i}: needs Lease_ID, Period_No, Period_Start and "
                                      "Period_End — skipped."))
            continue
        if pe < ps:
            issues.append(("WARNING", f"Lease_Periods row {i} ({lid} P{pno}): Period_End before "
                                      "Period_Start — skipped."))
            continue
        if any(p["period_no"] == pno for p in raw_periods.get(lid, [])):
            issues.append(("WARNING", f"Lease_Periods row {i}: duplicate {lid} Period {pno} — skipped."))
            continue
        raw_periods.setdefault(lid, []).append({
            "period_no": pno, "start": ps, "end": pe,
            "rent": _n(r.get("Monthly_Rent")), "currency": _s(r.get("Currency")),
            "esc_pct": _n(r.get("Rent_Escalation_Pct")), "esc_date": _d(r.get("Rent_Escalation_Date")),
            "esc_freq": _freq(r.get("Escalation_Frequency"), issues, f"Lease_Periods row {i}"),
            "reason": _s(r.get("Reason"), "Original" if pno == 1 else "Extension"), "notes": _s(r.get("Notes")),
            "implicit": False,
        })

    # ── Leases ──
    seen = set()
    fleet_rent: dict[str, tuple[float, str]] = {}
    for fr in _records(ds, "Fleet"):
        for col, c in (("Monthly_Rent_USD", "USD"), ("Monthly_Rent_EUR", "EUR")):
            v = _n(fr.get(col))
            if v is not None and _s(fr.get("Tail")):
                fleet_rent[_s(fr.get("Tail"))] = (v, c)
                break
    for i, r in enumerate(_records(ds, "Leases"), start=2):
        lid = _s(r.get("Lease_ID"))
        if not lid and all(_blank(v) for v in r.values()):
            continue
        if not lid:
            issues.append(("WARNING", f"Leases row {i}: no Lease_ID — skipped."))
            continue
        if lid in seen:
            issues.append(("WARNING", f"Leases row {i}: duplicate Lease_ID {lid} — skipped."))
            continue
        kind = _s(r.get("Asset_Kind"), "AIRCRAFT").upper()
        if kind not in ("AIRCRAFT", "ENGINE", "APU"):
            issues.append(("WARNING", f"Lease {lid}: unknown Asset_Kind '{kind}', treated as AIRCRAFT."))
            kind = "AIRCRAFT"
        asset = _s(r.get("Asset_ID"))
        dlv, rdl = _d(r.get("Delivery_Date")), _d(r.get("Redelivery_Date"))
        pers = sorted(raw_periods.get(lid, []), key=lambda p: p["period_no"])
        if pers:   # SCHEMA §5.4: Redelivery = end of the last period
            p_end = max(p["end"] for p in pers)
            p_start = min(p["start"] for p in pers)
            if rdl is not None and rdl != p_end:
                issues.append(("WARNING", f"Lease {lid}: Redelivery_Date {rdl:%Y-%m-%d} differs from the end "
                                          f"of its last period {p_end:%Y-%m-%d} — the periods win."))
            if dlv is None:
                dlv = p_start
            rdl = p_end
        if not asset:
            issues.append(("WARNING", f"Lease {lid}: no Asset_ID — skipped."))
            continue
        if dlv is None or rdl is None:
            issues.append(("WARNING", f"Lease {lid}: Delivery_Date/Redelivery_Date missing or "
                                      "not a date — skipped."))
            continue
        if rdl < dlv:
            issues.append(("WARNING", f"Lease {lid}: Redelivery_Date before Delivery_Date — skipped."))
            continue
        seen.add(lid)
        rent_raw, ccy_raw = _n(r.get("Monthly_Rent")), _s(r.get("Currency"))
        if rent_raw is None:          # no rent on the lease: the asset's Fleet record (USD, else EUR)
            fr = fleet_rent.get(asset)
            if fr is not None:
                rent_raw, ccy_raw = fr[0], ccy_raw or fr[1]
                issues.append(("INFO", f"Lease {lid}: no Monthly_Rent — the Fleet record's {fr[0]:,.0f} {fr[1]} is used."))
        fm.leases.append({
            "lease_id": lid, "asset_kind": kind, "asset_id": asset,
            "asset_type": _s(r.get("Asset_Type")),      # optional column (iteration 2)
            "lessor": _s(r.get("Lessor")),
            "owned": _s(r.get("Leased_Owned"), "Leased").lower().startswith("own"),
            "delivery": dlv, "redelivery": rdl,
            "currency": ccy_raw or "USD",
            "monthly_rent": rent_raw if rent_raw is not None else 0.0,
            "rent_esc_pct": _n(r.get("Rent_Escalation_Pct"), 0.0),
            "rent_esc_date": _d(r.get("Rent_Escalation_Date")),
            "rent_esc_freq": _freq(r.get("Escalation_Frequency"), issues, f"Lease {lid}"),
            "notes": _s(r.get("Notes")),
            # optional Leases column Params (JSON): lease-wide settings such as claim_balance_at and the
            # invoice due-date rules (no migration: rows are JSON)
            "params": _lease_params(r.get("Params"), issues, lid),
        })
        lease = fm.leases[-1]
        rf = _d(r.get("Record_From"))
        if rf is not None and not (dlv <= rf <= rdl):
            issues.append(("WARNING", f"Lease {lid}: Record_From {rf:%Y-%m-%d} is outside the lease "
                                      f"({dlv:%Y-%m-%d} to {rdl:%Y-%m-%d}) — ignored."))
            rf = None
        lease["record_from"] = rf
        # first day anything is recorded: rent, MR, balances, claims, invoice checks (Record_From, else delivery)
        lease["record_start"] = rf if rf is not None and rf > dlv else dlv
        if pers:
            bad = []
            if [p["period_no"] for p in pers] != list(range(1, len(pers) + 1)):
                bad.append("Period_No must be 1…n without holes")
            for a, b in zip(pers, pers[1:]):
                if b["start"] <= a["end"]:
                    bad.append(f"Period {b['period_no']} overlaps Period {a['period_no']}")
            for p in pers:
                if p["currency"] and p["currency"] != lease["currency"]:
                    bad.append(f"Period {p['period_no']} currency {p['currency']} ≠ lease {lease['currency']}")
            if bad:
                lease["invalid_periods"] = "; ".join(bad)
                issues.append(("ERROR", f"Lease {lid}: " + "; ".join(bad) + " (C06)."))
            for p in pers:     # blank period fields fall back to the Leases header
                if p["rent"] is None:
                    p["rent"] = lease["monthly_rent"]
                if not p["currency"]:
                    p["currency"] = lease["currency"]
                if p["esc_pct"] is None:
                    p["esc_pct"] = lease["rent_esc_pct"]
            fm.periods[lid] = pers
        else:
            fm.periods[lid] = [{
                "period_no": 1, "start": dlv, "end": rdl, "rent": lease["monthly_rent"],
                "currency": lease["currency"], "esc_pct": lease["rent_esc_pct"],
                "esc_date": lease["rent_esc_date"], "esc_freq": lease["rent_esc_freq"],
                "reason": "Original", "notes": "",
                "implicit": True}]
    for lid in raw_periods:
        if lid not in seen:
            issues.append(("WARNING", f"Lease_Periods: Lease_ID {lid} not in Leases — ignored."))

    # ── Rate_Tables ──
    for i, r in enumerate(_records(ds, "Rate_Tables"), start=2):
        tid = _s(r.get("Rate_Table_ID"))
        rate = _n(r.get("Rate"))
        if not tid and rate is None:
            continue
        if not tid or rate is None:
            issues.append(("WARNING", f"Rate_Tables row {i}: needs Rate_Table_ID and Rate — skipped."))
            continue
        fm.rate_tables.setdefault(tid, []).append({
            "ratio": _n(r.get("Ratio")), "derate": _n(r.get("Derate")),
            "derate_to": _n(r.get("Derate_To")), "rate": rate,
        })

    # ── Derate ──
    for i, r in enumerate(_records(ds, "Derate"), start=2):
        uid = _s(r.get("Unit_ID"))
        if not uid:
            continue
        y, m = _n(r.get("Year")), _n(r.get("Month"))
        act, ass = _n(r.get("Derate_Pct")), _n(r.get("Assumed_Derate_Pct"))
        if ass is not None:
            fm.derate_assumed[uid] = ass
        if act is not None:
            if y is None or m is None or not 1 <= int(m) <= 12:
                issues.append(("WARNING", f"Derate row {i}: Derate_Pct needs Year and Month 1–12 — ignored."))
                continue
            fm.derate_actual.setdefault(uid, {})[(int(y), int(m))] = act

    # ── Lease_Events ──
    lease_ids = {l["lease_id"] for l in fm.leases}
    for i, r in enumerate(_records(ds, "Lease_Events"), start=2):
        lid = _s(r.get("Lease_ID"))
        eid = _s(r.get("Event_ID"))
        if not lid and not eid:
            continue
        where = f"Lease_Events row {i} ({lid}/{eid})"
        if lid not in lease_ids:
            issues.append(("WARNING", f"{where}: Lease_ID not in Leases — skipped."))
            continue
        if not eid:
            issues.append(("WARNING", f"{where}: no Event_ID — skipped."))
            continue
        ptype = _s(r.get("Payment_Type"), "MR").upper()
        if ptype not in ("MR", "EOL"):
            issues.append(("WARNING", f"{where}: Payment_Type must be MR or EOL — skipped."))
            continue
        mid = _s(r.get("Method"), "FLAT").upper()
        meth = base.get(mid)
        if meth is None or meth.category != "RATE":
            issues.append(("WARNING", f"{where}: unknown rate Method '{mid}' — skipped."))
            continue
        tid = _s(r.get("Rate_Table_ID"))
        if tid and mid == "FLAT":
            issues.append(("WARNING", f"{where}: FLAT ignores Rate_Table_ID '{tid}' — uses Rate."))
            tid = ""
        if tid and tid not in fm.rate_tables:
            issues.append(("WARNING", f"{where}: Rate_Table_ID '{tid}' not found in Rate_Tables — skipped."))
            continue
        if meth.uses_table and not tid:
            issues.append(("WARNING", f"{where}: method {mid} needs a Rate_Table_ID — skipped."))
            continue
        rate = _n(r.get("Rate"))
        if mid == "FLAT" and rate is None and '"catalog"' not in str(r.get("Params") or "").replace(" ", "").lower():
            issues.append(("WARNING", f"{where}: FLAT needs a Rate — skipped."))
            continue
        if mid == "FLAT" and rate is not None and rate < 0:
            issues.append(("WARNING", f"{where}: negative Rate — skipped."))
            continue
        if tid:
            bad = _table_problem(mid, fm.rate_tables[tid])
            if bad:
                issues.append(("WARNING", f"{where}: Rate table '{tid}' {bad} — skipped."))
                continue
        dc = _n(r.get("Delivery_Condition"))
        if ptype == "EOL" and dc is None:
            issues.append(("WARNING", f"{where}: EOL needs a Delivery_Condition — skipped."))
            continue
        params = {}
        raw = r.get("Params")
        if not _blank(raw):
            try:
                params = json.loads(str(raw))
                if not isinstance(params, dict):
                    raise ValueError("not an object")
            except Exception:
                issues.append(("WARNING", f"{where}: Params is not valid JSON object — ignored."))
                params = {}
        adj_id = _s(r.get("Adjustment_Method")).upper()
        adj = None
        if adj_id:
            adj = base.get(adj_id)
            if adj is None or adj.category != "ADJUSTMENT":
                issues.append(("WARNING", f"{where}: unknown Adjustment_Method '{adj_id}' — ignored."))
                adj_id = ""
            elif _d(r.get("Adjustment_Date")) is None:
                # alignment #8: no date = adjusted at each year end (posted on 1 January for the closed year)
                issues.append(("INFO", f"{where}: no Adjustment_Date — the annual adjustment is made at each "
                                       "year end (posted in January for the year before)."))
        basis = _s(r.get("Basis"), "FH").upper()
        if basis not in ("FH", "FC", "MONTH", "APU_HR"):
            issues.append(("WARNING", f"{where}: unknown Basis '{basis}', using FH."))
            basis = "FH"
        esc = _n(r.get("Escalation_Pct"), 0.0)
        if esc < 0:
            issues.append(("WARNING", f"{where}: negative Escalation_Pct {esc} (de-escalation)."))
        if 0 < abs(esc) < 1:
            issues.append(("WARNING", f"{where}: Escalation_Pct {esc} is read as {esc} % per year "
                                      "(enter 3 for 3 %)."))
        direction = _s(r.get("EOL_Direction"), "ONE_WAY").upper().replace("-", "_").replace(" ", "_")
        if direction not in ("MIRROR", "ONE_WAY"):
            issues.append(("WARNING", f"{where}: EOL_Direction must be MIRROR or ONE_WAY — using ONE_WAY."))
            direction = "ONE_WAY"
        fm.lease_events.append({
            "lease_id": lid, "event_id": eid, "unit_id": _s(r.get("Unit_ID")),
            "payment_type": ptype, "method": mid, "basis": basis, "rate": rate,
            "rate_table_id": tid, "rate_start": _d(r.get("Rate_Start_Date")),
            "esc_pct": esc, "esc_date": _d(r.get("Escalation_Date")),
            "reimbursable": _blank(r.get("Reimbursable")) or _yes(r.get("Reimbursable")),
            "cap": _n(r.get("Reimbursement_Cap")),
            "delivery_condition": dc,
            "eol_direction": direction,
            "adjustment_method": adj_id or None,
            "adjustment_date": (_d(r.get("Adjustment_Date")) or pd.Timestamp(year=(_d(r.get("Rate_Start_Date")) or pd.Timestamp("2000-01-01")).year + 1, month=1, day=1))
            if adj_id else None,
            "params": params,
            "period_no": _int(r.get("Period_No")),
            "esc_freq": _freq(r.get("Escalation_Frequency"), issues, where),
            "currency": _s(r.get("Currency")).upper(),        # the rate's own currency (else the lease's)
        })
        lev = fm.lease_events[-1]
        _rate_window(lev, r, params, issues, where)
        pno = lev["period_no"]
        per = {p["period_no"]: p for p in fm.periods.get(lid, [])}
        if pno is not None and pno not in per:
            issues.append(("WARNING", f"{where}: Period_No {pno} is not a period of lease {lid} — "
                                      "the row never applies."))
        elif pno is not None and lev["rate_start"] is None:
            lev["rate_start"] = per[pno]["start"]     # period row escalates from its own start

    _load_history(fm, ds, lease_ids)


PAYMENT_TYPES = ("MR", "EOL")


def _yes_param(v) -> bool:
    return v is True or str(v).strip().lower() in ("yes", "y", "true", "1", "on")


def _rate_window(lev: dict, r: dict, params: dict, issues, where: str) -> None:
    """When a rate is charged and how it is paid (engine / APU replacement, EOL ↔ MR by date):

    * ``charge_from`` (column Charge_From_Date) / ``rate_end`` (column Rate_End_Date): the rate is
      charged only on days inside [charge_from, rate_end]; blank = the rate start / the lease end. The
      escalation still runs from Rate_Start_Date (a copied rate continues at the same level).
    * ``paused`` (Params ``paused`` = [{"from", "to"}]): days not charged (the unit was off this lease
      and came back).
    * ``type_change`` (Params ``type_change_date`` + ``type_change_to`` MR | EOL): from that date the
      rate is paid the other way ("Changes from <date> to MR / EOL").
    * ``eol_to_reserve`` (Params ``eol_to_reserve`` yes / no, default no): an EOL payment of the rate
      is added to its MR reserve on the payment date (claimable) instead of a one-off cash item.
    * ``eol_paid`` (Params ``eol_paid_amount`` + ``eol_paid_date``): the EOL amount actually paid
      replaces the computed one."""
    lev["charge_from"] = _d(r.get("Charge_From_Date"))
    lev["rate_end"] = _d(r.get("Rate_End_Date"))
    if lev["charge_from"] is not None and lev["rate_end"] is not None and lev["rate_end"] < lev["charge_from"]:
        issues.append(("WARNING", f"{where}: Rate_End_Date before Charge_From_Date — the rate is never charged."))
    paused = []
    for x in (params.get("paused") or []) if isinstance(params.get("paused"), list) else []:
        a, b = (_d(x.get("from")), _d(x.get("to"))) if isinstance(x, dict) else (None, None)
        if a is not None and b is not None and b >= a:
            paused.append((a, b))
    lev["paused"] = sorted(paused)
    tc = None
    d, to = _d(params.get("type_change_date")), _s(params.get("type_change_to")).upper()
    if d is not None or to:
        if d is None or to not in PAYMENT_TYPES:
            issues.append(("WARNING", f"{where}: type_change_date / type_change_to (MR or EOL) incomplete — ignored."))
        elif to == lev["payment_type"]:
            issues.append(("WARNING", f"{where}: changes to {to} but is already {to} — ignored."))
        elif to == "EOL" and lev["delivery_condition"] is None:
            issues.append(("WARNING", f"{where}: changes to EOL from {d:%Y-%m-%d} but has no Delivery_Condition — "
                                      "the change is ignored."))
        else:
            tc = {"date": d, "to": to}
    lev["type_change"] = tc
    lev["eol_to_reserve"] = _yes_param(params.get("eol_to_reserve"))
    amt, pd_ = _n(params.get("eol_paid_amount")), _d(params.get("eol_paid_date"))
    lev["eol_paid"] = {"amount": amt, "date": pd_} if amt is not None and pd_ is not None else None
    # MR → EOL: what happens to the MR balance at redelivery (Params mr_balance_at_eol)
    mb = _s(params.get("mr_balance_at_eol")).lower()
    lev["mr_balance_at_eol"] = mb if mb in ("retained_by_lessor", "offset_against_eol") else "offset_against_eol"


def _load_history(fm: FinanceModel, ds, lease_ids: set) -> None:
    """Rate_History, MR_Opening_Balances, MR_Ledger, Invoice_Lines, Documents (all optional)."""
    issues = fm.issues

    # ── Rate_History ──
    for i, r in enumerate(_records(ds, "Rate_History"), start=2):
        lid, eid = _s(r.get("Lease_ID")), _s(r.get("Event_ID"))
        if not lid and not eid and all(_blank(v) for v in r.values()):
            continue
        where = f"Rate_History row {i} ({lid}/{eid})"
        eff = _d(r.get("Effective_From"))
        rate, tid = _n(r.get("Rate")), _s(r.get("Rate_Table_ID"))
        if lid not in lease_ids or not eid or eff is None:
            issues.append(("WARNING", f"{where}: needs a known Lease_ID, an Event_ID and Effective_From — skipped."))
            continue
        if rate is None and not tid:
            issues.append(("WARNING", f"{where}: needs a Rate or a Rate_Table_ID — skipped."))
            continue
        if tid and tid not in fm.rate_tables:
            if rate is None:
                issues.append(("WARNING", f"{where}: Rate_Table_ID '{tid}' not found in Rate_Tables — skipped."))
                continue
            # the rate entered still counts (e.g. the rate charged under an annual adjustment)
            issues.append(("WARNING", f"{where}: Rate_Table_ID '{tid}' not found in Rate_Tables — the Rate "
                                      f"{rate:,.2f} is used."))
            tid = ""
        base_row = {
            "lease_id": lid, "event_id": eid, "unit_id": _s(r.get("Unit_ID")), "effective_from": eff,
            "period_no": _int(r.get("Period_No")),
            "basis": _s(r.get("Basis")).upper(), "currency": _s(r.get("Currency")),
            "esc_freq": _freq(r.get("Escalation_Frequency"), issues, where) if _s(r.get("Escalation_Frequency")) else "",
            "reason": _s(r.get("Reason")), "source": _s(r.get("Source")), "notes": _s(r.get("Notes")),
            "row": i}
        if rate is not None and tid and "applied rate" in _s(r.get("Notes")).lower():
            # a new matrix and the applied rate starting on the same date share one row → two rows
            fm.rate_history.append({**base_row, "rate": None, "rate_table_id": tid})
            fm.rate_history.append({**base_row, "rate": rate, "rate_table_id": ""})
            continue
        fm.rate_history.append({
            "lease_id": lid, "event_id": eid, "unit_id": _s(r.get("Unit_ID")), "effective_from": eff,
            "period_no": _int(r.get("Period_No")), "rate": rate, "rate_table_id": tid,
            "basis": _s(r.get("Basis")).upper(), "currency": _s(r.get("Currency")),
            "esc_freq": _freq(r.get("Escalation_Frequency"), issues, where) if _s(r.get("Escalation_Frequency")) else "",
            "reason": _s(r.get("Reason")), "source": _s(r.get("Source")), "notes": _s(r.get("Notes")),
            "row": i})

    # ── MR_Opening_Balances ──
    for i, r in enumerate(_records(ds, "MR_Opening_Balances"), start=2):
        lid, eid = _s(r.get("Lease_ID")), _s(r.get("Event_ID"))
        if not lid and not eid and all(_blank(v) for v in r.values()):
            continue
        d, bal = _d(r.get("As_Of_Date")), _n(r.get("Balance"))
        if lid not in lease_ids or not eid or d is None or bal is None:
            issues.append(("WARNING", f"MR_Opening_Balances row {i} ({lid}/{eid}): needs a known Lease_ID, "
                                      "Event_ID, As_Of_Date and Balance — skipped."))
            continue
        fm.opening_balances.append({"lease_id": lid, "event_id": eid, "unit_id": _s(r.get("Unit_ID")),
                                    "as_of": d, "balance": bal, "currency": _s(r.get("Currency")),
                                    "notes": _s(r.get("Notes"))})

    # ── MR_Ledger ──
    for i, r in enumerate(_records(ds, "MR_Ledger"), start=2):
        lid, eid = _s(r.get("Lease_ID")), _s(r.get("Event_ID"))
        if not lid and not eid and all(_blank(v) for v in r.values()):
            continue
        d, amt = _d(r.get("Date")), _n(r.get("Amount"))
        typ = ledger_type(_s(r.get("Type")))
        if lid not in lease_ids or not eid or d is None or amt is None:
            issues.append(("WARNING", f"MR_Ledger row {i} ({lid}/{eid}): needs a known Lease_ID, Event_ID, "
                                      "Date and Amount — skipped."))
            continue
        if typ not in LEDGER_TYPES:
            issues.append(("WARNING", f"MR_Ledger row {i}: Type must be one of Accrual / Payment / Claim / "
                                      "Reimbursement / Adjustment / Transfer / Close paid / Close kept — skipped."))
            continue
        fm.ledger.append({"lease_id": lid, "event_id": eid, "unit_id": _s(r.get("Unit_ID")), "date": d,
                          "type": typ, "reference": _s(r.get("Reference")), "amount": amt,
                          "currency": _s(r.get("Currency")), "notes": _s(r.get("Notes"))})

    # ── Invoice_Lines ──
    for i, r in enumerate(_records(ds, "Invoice_Lines"), start=2):
        if all(_blank(v) for v in r.values()):
            continue
        y, m = _int(r.get("Year")), _int(r.get("Month"))
        lt = _s(r.get("Line_Type"), "Other").upper()
        if lt not in INVOICE_LINE_TYPES:
            issues.append(("WARNING", f"Invoice_Lines row {i}: unknown Line_Type '{lt}' — read as Other."))
            lt = "OTHER"
        if y is None or m is None or not 1 <= m <= 12:
            issues.append(("WARNING", f"Invoice_Lines row {i}: needs Year and Month 1–12 — skipped."))
            continue
        fm.invoice_lines.append({
            "doc_id": _s(r.get("Doc_ID")), "invoice_no": _s(r.get("Invoice_No")),
            "line_no": _s(r.get("Line_No")), "lease_id": _s(r.get("Lease_ID")),
            "event_id": _s(r.get("Event_ID")), "unit_id": _s(r.get("Unit_ID")), "year": y, "month": m,
            "line_type": lt if lt in ("MR", "EOL") else lt.capitalize(),
            "quantity": _n(r.get("Quantity")), "quantity_unit": _s(r.get("Quantity_Unit")),
            "rate": _n(r.get("Rate")), "amount": _n(r.get("Amount")), "currency": _s(r.get("Currency")),
            "notes": _s(r.get("Notes"))})

    # ── Documents (metadata only) ──
    for r in _records(ds, "Documents"):
        if _blank(r.get("Doc_ID")):
            continue
        fm.documents.append({k.lower(): _s(v) for k, v in r.items()})


def _table_problem(method_id: str, rows: list[dict]) -> str | None:
    """Validation per the rate specs: duplicates / overlapping bands → invalid."""
    pts = [r for r in rows if r["ratio"] is not None]
    if not pts:
        return "has no Ratio points"
    if method_id == "RATIO_CURVE":
        rs = [r["ratio"] for r in pts]
        if len(rs) != len(set(rs)):
            return "has duplicate Ratio points"
    elif method_id == "RATIO_DERATE_POINTS":
        if any(r["derate"] is None for r in pts):
            return "needs a Derate on every row"
        keys = [(r["ratio"], r["derate"]) for r in pts]
        if len(keys) != len(set(keys)):
            return "has duplicate (Ratio, Derate) points"
    elif method_id == "RATIO_DERATE_BANDS":
        if any(r["derate"] is None or r["derate_to"] is None for r in pts):
            return "needs Derate and Derate_To on every row"
        bands = sorted({(r["derate"], r["derate_to"]) for r in pts})
        if any(lo >= hi for lo, hi in bands):
            return "has a band with Derate_To ≤ Derate"
        if any(b[0] < a[1] for a, b in zip(bands, bands[1:])):
            return "has overlapping derate bands"
        for band in bands:
            rs = [r["ratio"] for r in pts if (r["derate"], r["derate_to"]) == band]
            if len(rs) != len(set(rs)):
                return "has duplicate Ratio points in a band"
    return None
