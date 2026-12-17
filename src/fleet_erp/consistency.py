"""
Single source of truth + consistency checks (docs/data-platform/SCHEMA.md §4, §5).

Pure functions on a workbook = ``{sheet name: DataFrame}`` (a ``Dataset`` is accepted too),
so the Excel path and the database store (track B) share one implementation:

* ``derive_unit_status(wb)``  → Unit_Status with SLSV_FH / SLSV_FC / SLSV_Months derived from
  current TSN / CSN + the latest Event_History row per unit+event (``SLSV_Source`` column:
  ``derived`` / ``stated``). No Event_History → the sheet is returned unchanged.
* ``apply_derived(ds)``       → Dataset whose Unit_Status is the derived one (feed this to the
  technical engine). Same object back when there is nothing to derive.
* ``check(wb)``               → C01–C08, C11, C12 report items (+ DUP / REF reference checks).
  C09 comes from ``financial.reconcile``, C10 from the cash-flow engine (``FinanceResult.flags``).
* ``compare_workbooks(file_wb, db_wb)`` → X01 (same key, different value) / X02 (row only in
  the database) items, keyed by each sheet's key columns (``KEYS``).
* ``change_counts(file_wb, db_wb)`` → per sheet new / changed / unchanged / db_only counts.

Every report item is a dict with the keys ``REPORT_FIELDS``. Severity: error / warning /
info / conflict. Nothing here raises on missing or empty sheets.

Rules / assumptions (CONFIRM points in the hand-over):
* Derived SLSV_FH = TSN − TSN_At_Event, SLSV_FC = CSN − CSN_At_Event, SLSV_Months =
  days(As_Of_Date − Event_Date) / 30.4375 (average month). TSN / CSN come from the
  Unit_Status row of the unit+event, else the unit's first row that has them.
* As_Of_Date = Config As_Of_Date as given (not month-end normalised); blank → today.
* "Latest" event = latest Event_Date ≤ As_Of_Date (C03 rows are not used for derivation).
  A derived value that would be negative (C02) is not used — the stated value stays.
* C01 compares a stated SLSV column only when it is filled; a stated 0 in a column that is
  not the row's driver column is treated as a placeholder and not compared. Legacy
  Last_SV_Date / TSN_At_LSV / CSN_At_LSV are compared too (0 = placeholder).
* C08 is reported per tail, only for rows after the As_Of month that carry FH or FC.
"""

from __future__ import annotations

import math
import numpy as np
import pandas as pd

REPORT_FIELDS = ("code", "severity", "sheet", "key", "field", "file_value", "derived_value",
                 "db_value", "message")

# Key columns per sheet (SCHEMA §5). Sheets without a natural key (Settings, _Lists) are not
# compared row-by-row.
KEYS: dict[str, list[str]] = {
    "Config": ["Setting"],
    "Unit_Types": ["Unit_Kind", "Unit_Type"],
    "Events": ["Unit_Kind", "Unit_Type", "Event_ID"],
    "Event_Links": ["Unit_Type", "Source_Event", "Target_Event"],
    "Fleet": ["Tail"],
    "Components": ["Component_ID"],
    "Utilization": ["Unit_ID"],
    "LLP_Registry": ["Unit_ID", "LLP_PN", "LLP_SN"],
    "Unit_Status": ["Unit_ID", "Event_ID"],
    "Historic_Utilization": ["Tail", "Year", "Month"],
    "Event_History": ["Unit_ID", "Event_ID", "Event_Date"],
    "Derate": ["Unit_ID", "Year", "Month"],
    "Leases": ["Lease_ID"],
    "Lease_Periods": ["Lease_ID", "Period_No"],
    "Lease_Events": ["Lease_ID", "Event_ID", "Unit_ID", "Period_No"],
    "Rate_History": ["Lease_ID", "Event_ID", "Unit_ID", "Effective_From"],
    "Rate_Tables": ["Rate_Table_ID", "Ratio", "Derate"],
    "MR_Opening_Balances": ["Lease_ID", "Event_ID", "Unit_ID", "As_Of_Date"],
    "MR_Ledger": ["Lease_ID", "Event_ID", "Unit_ID", "Date", "Type", "Reference"],
    "Documents": ["Doc_ID"],
    "Invoice_Lines": ["Doc_ID", "Invoice_No", "Line_No"],
}
DATE_COLS = {"Event_Date", "Effective_From", "As_Of_Date", "Date", "Period_Start", "Period_End",
             "Delivery_Date", "Redelivery_Date", "Extension_Date", "Last_SV_Date", "Rate_Start_Date",
             "Escalation_Date", "Adjustment_Date", "Rent_Escalation_Date", "Uploaded_At",
             "Expected_Date"}
EVENT_HISTORY_COLUMNS = ["Unit_ID", "Event_ID", "Event_Date", "TSN_At_Event", "CSN_At_Event", "Workscope",
                         "Shop", "Cost", "Currency", "Notes"]
# ── CONFIRM points (docs/finance/event_history_and_consistency.md) — spec defaults, one
#    constant each so they are easy to change ──
DAYS_PER_MONTH = 365.25 / 12             # SLSV_Months = days / 30.4375
TOL = {"SLSV_FH": 1.0, "SLSV_FC": 1.0, "SLSV_Months": 0.5, "TSN_At_LSV": 1.0, "CSN_At_LSV": 1.0}
LEGACY_C02_SEVERITY = "warning"          # legacy Unit_Status counters above current TSN/CSN
LEGACY_C01_CHECK = True                  # no Event_History: TSN−TSN_At_LSV vs stated SLSV (stated wins)
C06_GAP_SEVERITY = "warning"             # gap between lease periods = off-lease
C12_ENABLED = True                       # TSN/CSN differ across Unit_Status rows of one unit (info)
C11_SEVERITY = "error"                   # opening balance / ledger currency ≠ lease currency


# ─────────────────────────── small helpers ───────────────────────────

def _sheets(wb) -> dict[str, pd.DataFrame]:
    if wb is None:
        return {}
    if hasattr(wb, "sheets"):
        wb = wb.sheets
    return {str(k): v for k, v in dict(wb).items() if isinstance(v, pd.DataFrame)}


def _df(wb, name) -> pd.DataFrame:
    df = _sheets(wb).get(name)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if isinstance(v, str) and v.strip() in ("", "nan", "None", "NaT"):
        return True
    try:
        return bool(pd.isna(v)) if not isinstance(v, (list, dict, tuple)) else False
    except (TypeError, ValueError):
        return False


def _n(v):
    if _blank(v):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def _d(v):
    if _blank(v):
        return None
    t = pd.to_datetime(v, errors="coerce")
    return None if pd.isna(t) else pd.Timestamp(t).normalize()


def _s(v) -> str:
    if _blank(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _jsonable(v):
    if _blank(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    if hasattr(v, "isoformat") and not isinstance(v, str):
        try:
            return pd.Timestamp(v).strftime("%Y-%m-%d")
        except Exception:
            return str(v)
    return v


def _item(code, severity, sheet, key, field, file_value=None, derived_value=None, message="",
          db_value=None) -> dict:
    return {"code": code, "severity": severity, "sheet": sheet, "key": key, "field": field,
            "file_value": _jsonable(file_value), "derived_value": _jsonable(derived_value),
            "db_value": _jsonable(db_value), "message": message}


def as_of_date(wb) -> pd.Timestamp:
    cfg = _df(wb, "Config")
    if not cfg.empty and {"Setting", "Value"} <= set(cfg.columns):
        m = dict(zip(cfg["Setting"].astype(str).str.strip(), cfg["Value"]))
        d = _d(m.get("As_Of_Date"))
        if d is not None:
            return d
    return pd.Timestamp.today().normalize()


def months_between(start, end) -> float:
    """Average-length months from ``start`` to ``end`` (days / 30.4375)."""
    return (pd.Timestamp(end) - pd.Timestamp(start)).days / DAYS_PER_MONTH


def _driver_col(driver: str) -> str | None:
    d = (driver or "").strip().upper()
    if d == "FH":
        return "SLSV_FH"
    if d.replace(" ", "_") in ("APUH", "APU_HR", "APU_HOURS", "APU_HRS"):
        return "SLSV_APUH"
    if d == "FC":
        return "SLSV_FC"
    if d.startswith("CAL") or d == "CLND":
        return "SLSV_Months"
    return None


# ─────────────────────────── Event_History ───────────────────────────

def event_history(wb) -> list[dict]:
    """Clean Event_History rows: unit, event, date, tsn, csn (+ row number)."""
    out = []
    df = _df(wb, "Event_History")
    if df.empty:
        return out
    for i, r in enumerate(df.to_dict("records"), start=2):
        uid, eid = _s(r.get("Unit_ID")), _s(r.get("Event_ID"))
        if not uid and not eid:
            continue
        out.append({"row": i, "unit_id": uid, "event_id": eid, "date": _d(r.get("Event_Date")),
                    "raw_date": r.get("Event_Date"),
                    "tsn": _n(r.get("TSN_At_Event")), "csn": _n(r.get("CSN_At_Event")),
                    "cost": _n(r.get("Cost")), "currency": _s(r.get("Currency")).upper()})
    return out


def _unit_types(wb) -> dict[str, str]:
    """unit / tail → Unit_Type (Components, Fleet)."""
    out: dict[str, str] = {}
    comp = _df(wb, "Components")
    if not comp.empty:
        idc = "Component_ID" if "Component_ID" in comp.columns else ("Unit_ID" if "Unit_ID" in comp.columns else None)
        if idc:
            for r in comp.to_dict("records"):
                if _s(r.get(idc)):
                    out[_s(r.get(idc))] = _s(r.get("Unit_Type"))
    fl = _df(wb, "Fleet")
    if not fl.empty and "Tail" in fl.columns:
        for r in fl.to_dict("records"):
            if _s(r.get("Tail")):
                out.setdefault(_s(r.get("Tail")), _s(r.get("Aircraft_Family")))
    return out


def _event_defs(wb) -> dict[str, dict[str, str]]:
    """Unit_Type → {Event_ID: Driver} from Events (also keyed without a trailing ' LG')."""
    out: dict[str, dict[str, str]] = {}
    ev = _df(wb, "Events")
    if ev.empty or not {"Unit_Type", "Event_ID"} <= set(ev.columns):
        return out
    for r in ev.to_dict("records"):
        ut, eid = _s(r.get("Unit_Type")), _s(r.get("Event_ID"))
        if ut and eid:
            out.setdefault(ut, {})[eid] = _s(r.get("Driver"))
    return out


def _known_event(wb_types, defs, uid, eid):
    """(known_unit, known_event) — True when it cannot be checked (sheets absent)."""
    if not wb_types:
        return True, True
    if uid not in wb_types:
        return False, True
    if eid.startswith("LLP"):
        return True, True
    ut = wb_types[uid]
    cands = [ut, f"{ut} LG", ut[:-3].rstrip() if ut.endswith(" LG") else None]
    known = [defs[c] for c in cands if c and c in defs]
    if not known:
        return True, True
    return True, any(eid in k for k in known)


def driver_of(wb, uid, eid, row=None, types=None, defs=None) -> str:
    """Unit_Status.Driver, else Events.Driver for the unit's type."""
    d = _s((row or {}).get("Driver")) if row else ""
    if d:
        return d.upper()
    types = _unit_types(wb) if types is None else types
    defs = _event_defs(wb) if defs is None else defs
    ut = types.get(uid, "")
    for c in (ut, f"{ut} LG", ut[:-3].rstrip() if ut.endswith(" LG") else None):
        if c and c in defs and eid in defs[c]:
            return defs[c][eid].upper()
    return ""


def latest_events(wb, as_of=None) -> dict[tuple[str, str], dict]:
    """{(unit, event): latest Event_History row with Event_Date ≤ As_Of_Date}. Rows for an
    unknown unit or an event not defined for the unit's type are ignored (warned by check)."""
    as_of = as_of_date(wb) if as_of is None else pd.Timestamp(as_of).normalize()
    best: dict[tuple[str, str], dict] = {}
    types, defs = _unit_types(wb), _event_defs(wb)
    for e in event_history(wb):
        if not e["unit_id"] or not e["event_id"] or e["date"] is None or e["date"] > as_of:
            continue
        ku, ke = _known_event(types, defs, e["unit_id"], e["event_id"])
        if not (ku and ke):
            continue
        k = (e["unit_id"], e["event_id"])
        if k not in best or e["date"] >= best[k]["date"]:
            best[k] = e
    return best


def _unit_counters(us: pd.DataFrame) -> dict[str, tuple]:
    out: dict[str, list] = {}
    if us.empty or "Unit_ID" not in us.columns:
        return {}
    for r in us.to_dict("records"):
        u = _s(r.get("Unit_ID"))
        cur = out.setdefault(u, [None, None])
        if cur[0] is None:
            cur[0] = _n(r.get("TSN"))
        if cur[1] is None:
            cur[1] = _n(r.get("CSN"))
    return {k: tuple(v) for k, v in out.items()}


def _derivations(wb, as_of=None) -> list[dict]:
    """Per latest event: Unit_Status index (or None), counters now and derived values."""
    as_of = as_of_date(wb) if as_of is None else pd.Timestamp(as_of).normalize()
    latest = latest_events(wb, as_of)
    if not latest:
        return []
    us = _df(wb, "Unit_Status")
    idx: dict[tuple[str, str], int] = {}
    if not us.empty and {"Unit_ID", "Event_ID"} <= set(us.columns):
        for i, r in enumerate(us.to_dict("records")):
            idx.setdefault((_s(r.get("Unit_ID")), _s(r.get("Event_ID"))), i)
    counters = _unit_counters(us)
    out = []
    for k, e in latest.items():
        i = idx.get(k)
        row = us.iloc[i].to_dict() if i is not None else {}
        tsn = _n(row.get("TSN"))
        csn = _n(row.get("CSN"))
        if tsn is None:
            tsn = counters.get(k[0], (None, None))[0]
        if csn is None:
            csn = counters.get(k[0], (None, None))[1]
        fh = tsn - e["tsn"] if tsn is not None and e["tsn"] is not None else None
        fc = csn - e["csn"] if csn is not None and e["csn"] is not None else None
        out.append({"key": k, "index": i, "row": row, "event": e, "tsn": tsn, "csn": csn,
                    "negative": (fh is not None and fh < 0) or (fc is not None and fc < 0),
                    "SLSV_FH": fh if fh is None or fh >= 0 else None,
                    "SLSV_FC": fc if fc is None or fc >= 0 else None,
                    "SLSV_Months": months_between(e["date"], as_of)})
    return out


def derive_unit_status(wb, as_of=None) -> pd.DataFrame:
    """Unit_Status with SLSV_* (and the legacy LSV columns) derived from Event_History.

    Rows without an event keep their stated values (``SLSV_Source = stated``). A unit+event
    with history but no Unit_Status row is appended when the unit's TSN/CSN are known."""
    us = _df(wb, "Unit_Status")
    der = _derivations(wb, as_of)
    if not der:
        return us
    us = us.copy()
    for c in ("SLSV_FH", "SLSV_FC", "SLSV_Months", "Last_SV_Date", "TSN_At_LSV", "CSN_At_LSV",
              "SLSV_Source", "Unit_ID", "Event_ID"):
        if c not in us.columns:
            us[c] = None
    for c in ("SLSV_FH", "SLSV_FC", "SLSV_Months", "TSN_At_LSV", "CSN_At_LSV"):
        us[c] = pd.to_numeric(us[c], errors="coerce")
    us["Last_SV_Date"] = us["Last_SV_Date"].astype(object)
    us["SLSV_Source"] = us["SLSV_Source"].astype(object)
    us.loc[us["SLSV_Source"].isna(), "SLSV_Source"] = "stated"
    extra = []
    for d in der:
        e = d["event"]
        vals = {"SLSV_Months": round(d["SLSV_Months"], 2),
                "Last_SV_Date": e["date"].strftime("%Y-%m-%d")}
        if d["SLSV_FH"] is not None:
            vals["SLSV_FH"] = round(d["SLSV_FH"], 2)
            vals["TSN_At_LSV"] = e["tsn"]
        if d["SLSV_FC"] is not None:
            vals["SLSV_FC"] = round(d["SLSV_FC"], 2)
            vals["CSN_At_LSV"] = e["csn"]
        vals["SLSV_Source"] = "derived"
        if d["index"] is not None:
            for c, v in vals.items():
                us.at[us.index[d["index"]], c] = v
        elif d["tsn"] is not None or d["csn"] is not None:
            extra.append({"Unit_ID": d["key"][0], "Event_ID": d["key"][1], "TSN": d["tsn"],
                          "CSN": d["csn"], **vals})
    if extra:
        us = pd.concat([us, pd.DataFrame(extra)], ignore_index=True)
    return us


def apply_derived(ds, as_of=None):
    """Dataset with the derived Unit_Status (feed this to the technical engine).

    Returns ``ds`` itself when there is no usable Event_History (behaviour unchanged)."""
    try:
        if not _derivations(ds, as_of):
            return ds
        sheets = dict(_sheets(ds))
        sheets["Unit_Status"] = derive_unit_status(ds, as_of)
        from fleet_erp.ingestion.loader import Dataset
        return Dataset(sheets=sheets, issues=list(getattr(ds, "issues", []) or []))
    except Exception:          # never break the projection on history data
        return ds


# ─────────────────────────── checks C01–C08 ───────────────────────────

def check(wb, as_of=None) -> list[dict]:
    """Consistency report (C01–C08) for one workbook. Never raises."""
    try:
        return _check(wb, as_of)
    except Exception as exc:
        return [_item("C00", "error", "", "", "", message=f"Consistency check failed: {exc}")]


def _check(wb, as_of=None) -> list[dict]:
    as_of = as_of_date(wb) if as_of is None else pd.Timestamp(as_of).normalize()
    out: list[dict] = []
    out += _check_events(wb, as_of)
    out += _check_periods(wb)
    out += _check_rate_history(wb)
    out += _check_hist_util(wb, as_of)
    out += _check_currency(wb)
    return out


def _check_currency(wb) -> list[dict]:
    """C11: MR_Opening_Balances / MR_Ledger currency ≠ lease currency (row excluded)."""
    out = []
    cur = {}
    df = _df(wb, "Leases")
    if not df.empty and "Lease_ID" in df.columns:
        for r in df.to_dict("records"):
            cur[_s(r.get("Lease_ID"))] = _s(r.get("Currency")) or "USD"
    for sheet, dcol in (("MR_Opening_Balances", "As_Of_Date"), ("MR_Ledger", "Date")):
        d = _df(wb, sheet)
        if d.empty:
            continue
        for r in d.to_dict("records"):
            lid, c = _s(r.get("Lease_ID")), _s(r.get("Currency"))
            if lid in cur and c and c != cur[lid]:
                key = "|".join([lid, _s(r.get("Event_ID")), _s(r.get("Unit_ID")),
                                _jsonable(_d(r.get(dcol))) or ""] + ([_s(r.get("Reference"))] if sheet == "MR_Ledger" else []))
                out.append(_item("C11", C11_SEVERITY, sheet, key, "Currency", c, cur[lid],
                                 message=f"{sheet} {key}: currency {c} ≠ lease currency {cur[lid]} — row "
                                         "excluded."))
    return out


def _check_events(wb, as_of) -> list[dict]:
    out = []
    hist = event_history(wb)
    us = _df(wb, "Unit_Status")
    counters = _unit_counters(us)
    types, defs = _unit_types(wb), _event_defs(wb)
    rowmap: dict[tuple[str, str], dict] = {}
    if not us.empty and {"Unit_ID", "Event_ID"} <= set(us.columns):
        for r in us.to_dict("records"):
            rowmap.setdefault((_s(r.get("Unit_ID")), _s(r.get("Event_ID"))), r)

    seen: set = set()
    for e in hist:
        key = f"{e['unit_id']}|{e['event_id']}|{_jsonable(e['date']) or _s(e['raw_date'])}"
        if e["date"] is None:
            out.append(_item("C05", "error", "Event_History", key, "Event_Date", e["raw_date"],
                             message=f"Event_History row {e['row']}: Event_Date missing or not a date."))
            continue
        if key in seen:
            out.append(_item("DUP", "error", "Event_History", key, "Event_Date", e["date"],
                             message=f"Event_History row {e['row']}: duplicate key {key}."))
            continue
        seen.add(key)
        ku, ke = _known_event(types, defs, e["unit_id"], e["event_id"])
        if not ku:
            out.append(_item("REF", "warning", "Event_History", key, "Unit_ID", e["unit_id"],
                             message=f"Event_History row {e['row']}: unknown unit {e['unit_id']} (not in "
                                     "Fleet/Components) — row ignored."))
            continue
        if not ke:
            out.append(_item("REF", "warning", "Event_History", key, "Event_ID", e["event_id"],
                             message=f"Event_History row {e['row']}: event {e['event_id']} is not defined for "
                                     f"{e['unit_id']}'s type in Events — row ignored."))
            continue
        if e["date"] > as_of:
            out.append(_item("C03", "error", "Event_History", key, "Event_Date", e["date"], as_of,
                             message=f"{e['unit_id']} {e['event_id']}: Event_Date {e['date']:%Y-%m-%d} is "
                                     f"after As_Of_Date {as_of:%Y-%m-%d}."))
        r = rowmap.get((e["unit_id"], e["event_id"]), {})
        tsn = _n(r.get("TSN")) if r else None
        csn = _n(r.get("CSN")) if r else None
        tsn = tsn if tsn is not None else counters.get(e["unit_id"], (None, None))[0]
        csn = csn if csn is not None else counters.get(e["unit_id"], (None, None))[1]
        for fld, at, now, lbl in (("TSN_At_Event", e["tsn"], tsn, "TSN"), ("CSN_At_Event", e["csn"], csn, "CSN")):
            if at is not None and now is not None and at > now + 1e-9:
                out.append(_item("C02", "error", "Event_History", key, fld, at, now,
                                 message=f"{e['unit_id']} {e['event_id']}: {fld} {at:,.2f} is above the "
                                         f"current {lbl} {now:,.2f} (Unit_Status)."))

    # C04: same unit+event — a later event cannot have lower counters
    groups: dict[tuple[str, str], list[dict]] = {}
    for e in hist:
        if e["date"] is not None:
            groups.setdefault((e["unit_id"], e["event_id"]), []).append(e)
    for (u, ev), rows in groups.items():
        rows.sort(key=lambda x: x["date"])
        for i, b in enumerate(rows):
            for a in rows[:i]:
                if b["date"] == a["date"]:
                    continue
                bad = [(lbl, b[f], a[f]) for f, lbl in (("tsn", "TSN_At_Event"), ("csn", "CSN_At_Event"))
                       if a[f] is not None and b[f] is not None and b[f] < a[f]]
                for lbl, bv, av in bad:
                    out.append(_item("C04", "error", "Event_History", f"{u}|{ev}|{b['date']:%Y-%m-%d}", lbl,
                                     bv, av,
                                     message=f"{u} {ev}: event on {b['date']:%Y-%m-%d} has {lbl} {bv:,.2f}, "
                                             f"lower than the earlier event on {a['date']:%Y-%m-%d} ({av:,.2f})."))
                if bad:
                    break

    # C01 stated vs derived (Event_History present)
    der = {d["key"]: d for d in _derivations(wb, as_of)}
    for k, d in der.items():
        r = d["row"]
        key = f"{k[0]}|{k[1]}"
        if not r:
            if d["tsn"] is None and d["csn"] is None:
                out.append(_item("C05", "warning", "Event_History", key, "TSN/CSN",
                                 message=f"{k[0]} {k[1]}: event history but no Unit_Status row with the "
                                         "current TSN/CSN — nothing can be derived."))
            continue
        drv_col = _driver_col(driver_of(wb, k[0], k[1], r, types, defs))
        for col in ("SLSV_FH", "SLSV_FC", "SLSV_Months"):
            stated, derived = _n(r.get(col)), d[col]
            if stated is None or derived is None:
                continue
            if stated == 0 and col != drv_col:
                continue     # placeholder zero in a non-driver column
            if abs(stated - derived) > TOL[col] + 1e-9:
                out.append(_item("C01", "warning", "Unit_Status", key, col, stated, round(derived, 2),
                                 message=f"{k[0]} {k[1]}: stated {col} {stated:,.2f} ≠ derived "
                                         f"{derived:,.2f} from Event_History "
                                         f"({d['event']['date']:%Y-%m-%d}) — derived value used."))
        e = d["event"]
        filler = _d(r.get("Last_SV_Date")) is None
        for col, ev_val in (("TSN_At_LSV", e["tsn"]), ("CSN_At_LSV", e["csn"])):
            stated = _n(r.get(col))
            if stated is None or ev_val is None or (stated == 0 and filler):
                continue
            if abs(stated - ev_val) > TOL[col] + 1e-9:
                out.append(_item("C01", "warning", "Unit_Status", key, col, stated, ev_val,
                                 message=f"{k[0]} {k[1]}: stated {col} {stated:,.2f} ≠ Event_History "
                                         f"{ev_val:,.2f} — Event_History used."))
        lsv = _d(r.get("Last_SV_Date"))
        if lsv is not None and lsv != e["date"]:
            out.append(_item("C01", "warning", "Unit_Status", key, "Last_SV_Date", lsv, e["date"],
                             message=f"{k[0]} {k[1]}: stated Last_SV_Date {lsv:%Y-%m-%d} ≠ latest "
                                     f"Event_History date {e['date']:%Y-%m-%d} — Event_History used."))

    # legacy Unit_Status counters (no Event_History row): C01 (stated wins) and C02 (warning)
    if not us.empty and {"Unit_ID", "Event_ID"} <= set(us.columns):
        for r in us.to_dict("records"):
            k = (_s(r.get("Unit_ID")), _s(r.get("Event_ID")))
            if not k[0] or k in der:
                continue
            filler = _d(r.get("Last_SV_Date")) is None
            for now_c, at_c, slsv_c, lbl in (("TSN", "TSN_At_LSV", "SLSV_FH", "TSN"),
                                             ("CSN", "CSN_At_LSV", "SLSV_FC", "CSN")):
                now, at = _n(r.get(now_c)), _n(r.get(at_c))
                if now is None or at is None or (at == 0 and filler):
                    continue
                if at > now + 1e-9:
                    out.append(_item("C02", LEGACY_C02_SEVERITY, "Unit_Status", f"{k[0]}|{k[1]}", at_c, at, now,
                                     message=f"{k[0]} {k[1]}: legacy {at_c} {at:,.2f} is above the current "
                                             f"{lbl} {now:,.2f}."))
                    continue
                stated = _n(r.get(slsv_c))
                if LEGACY_C01_CHECK and stated is not None and abs((now - at) - stated) > TOL[slsv_c] + 1e-9:
                    out.append(_item("C01", "warning", "Unit_Status", f"{k[0]}|{k[1]}", slsv_c, stated,
                                     round(now - at, 2),
                                     message=f"{k[0]} {k[1]}: stated {slsv_c} {stated:,.2f} ≠ {now_c} − {at_c} "
                                             f"= {now - at:,.2f} (no Event_History) — stated value used."))

    # C05 driver needs a value that is missing
    if not us.empty and {"Unit_ID", "Event_ID"} <= set(us.columns):
        for r in us.to_dict("records"):
            k = (_s(r.get("Unit_ID")), _s(r.get("Event_ID")))
            if not k[0]:
                continue
            drv = driver_of(wb, k[0], k[1], r, types, defs)
            col = _driver_col(drv)
            if col is None:
                continue
            d = der.get(k)
            if d is not None and (d[col] is not None or d["negative"]):
                continue          # derived, or already reported as C02
            if _n(r.get(col)) is not None:
                continue
            if col == "SLSV_FC" and _n(r.get("CSN")) is not None and _n(r.get("CSN_At_LSV")) is not None:
                continue
            need = {"SLSV_FH": "TSN_At_Event (Event_History) and TSN, or SLSV_FH",
                    "SLSV_FC": "CSN_At_Event (Event_History) and CSN, or SLSV_FC",
                    "SLSV_Months": "an Event_History row or SLSV_Months"}[col]
            out.append(_item("C05", "error", "Unit_Status", f"{k[0]}|{k[1]}", col,
                             message=f"{k[0]} {k[1]}: driver {drv} needs {need} — none given."))

    # C12: one unit, different current TSN/CSN across its Unit_Status rows
    if C12_ENABLED and not us.empty and "Unit_ID" in us.columns:
        vals: dict[str, dict[str, set]] = {}
        for r in us.to_dict("records"):
            u = _s(r.get("Unit_ID"))
            for c in ("TSN", "CSN"):
                x = _n(r.get(c))
                if u and x is not None:
                    vals.setdefault(u, {}).setdefault(c, set()).add(round(x, 2))
        for u, cs in vals.items():
            diff = [c for c, v in cs.items() if len(v) > 1]
            if diff:
                out.append(_item("C12", "info", "Unit_Status", u, "/".join(diff),
                                 {c: sorted(cs[c]) for c in diff},
                                 message=f"{u}: current {'/'.join(diff)} differ across its Unit_Status rows "
                                         "— each row uses its own value."))
    return out


def _lease_bounds(wb) -> dict[str, tuple]:
    out = {}
    df = _df(wb, "Leases")
    if df.empty or "Lease_ID" not in df.columns:
        return out
    for r in df.to_dict("records"):
        lid = _s(r.get("Lease_ID"))
        if lid:
            out[lid] = (_d(r.get("Delivery_Date")), _d(r.get("Redelivery_Date")))
    return out


def _periods(wb) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    df = _df(wb, "Lease_Periods")
    if df.empty or "Lease_ID" not in df.columns:
        return out
    for r in df.to_dict("records"):
        lid = _s(r.get("Lease_ID"))
        p, s, e = _n(r.get("Period_No")), _d(r.get("Period_Start")), _d(r.get("Period_End"))
        if lid and p is not None and s is not None and e is not None:
            out.setdefault(lid, []).append({"no": int(p), "start": s, "end": e,
                                            "currency": _s(r.get("Currency"))})
    return out


def _check_periods(wb) -> list[dict]:
    out = []
    bounds = _lease_bounds(wb)
    for lid, ps in _periods(wb).items():
        nos = sorted(p["no"] for p in ps)
        if nos != list(range(1, len(nos) + 1)):
            out.append(_item("C06", "error", "Lease_Periods", lid, "Period_No", nos,
                             message=f"Lease {lid}: Period_No must be 1…n without holes or duplicates "
                                     f"(found {nos})."))
        for p in ps:
            if p["start"] > p["end"]:
                out.append(_item("C06", "error", "Lease_Periods", f"{lid}|{p['no']}", "Period_End", p["end"],
                                 p["start"], message=f"Lease {lid} Period {p['no']}: Period_Start after "
                                                     "Period_End."))
        ps = sorted(ps, key=lambda p: (p["start"], p["no"]))
        for a, b in zip(ps, ps[1:]):
            key = f"{lid}|{b['no']}"
            if b["start"] <= a["end"]:
                out.append(_item("C06", "error", "Lease_Periods", key, "Period_Start", b["start"], a["end"],
                                 message=f"Lease {lid}: Period {b['no']} starts {b['start']:%Y-%m-%d}, on/before "
                                         f"the end of Period {a['no']} ({a['end']:%Y-%m-%d}) — overlap."))
            elif b["start"] > a["end"] + pd.Timedelta(days=1):
                out.append(_item("C06", C06_GAP_SEVERITY, "Lease_Periods", key, "Period_Start", b["start"],
                                 a["end"] + pd.Timedelta(days=1),
                                 message=f"Lease {lid}: gap between Period {a['no']} (ends "
                                         f"{a['end']:%Y-%m-%d}) and Period {b['no']} (starts "
                                         f"{b['start']:%Y-%m-%d}) — no rent in the gap."))
        dlv, rdl = bounds.get(lid, (None, None))
        if dlv is not None and ps[0]["start"] != dlv:
            out.append(_item("C06", "warning", "Leases", lid, "Delivery_Date", dlv, ps[0]["start"],
                             message=f"Lease {lid}: Delivery_Date {dlv:%Y-%m-%d} ≠ start of the first "
                                     f"period {ps[0]['start']:%Y-%m-%d}."))
        last = max(p["end"] for p in ps)
        if rdl is not None and last != rdl:
            out.append(_item("C06", "warning", "Leases", lid, "Redelivery_Date", rdl, last,
                             message=f"Lease {lid}: Redelivery_Date {rdl:%Y-%m-%d} ≠ end of the last period "
                                     f"{last:%Y-%m-%d} — the periods win."))
    return out


def _check_rate_history(wb) -> list[dict]:
    out = []
    df = _df(wb, "Rate_History")
    if df.empty:
        return out
    bounds = _lease_bounds(wb)
    periods = _periods(wb)
    for r in df.to_dict("records"):
        lid, eff = _s(r.get("Lease_ID")), _d(r.get("Effective_From"))
        if not lid or eff is None:
            continue
        key = f"{lid}|{_s(r.get('Event_ID'))}|{_s(r.get('Unit_ID'))}|{eff:%Y-%m-%d}"
        pno = _n(r.get("Period_No"))
        ps = periods.get(lid, [])
        if pno is not None and ps:
            p = next((x for x in ps if x["no"] == int(pno)), None)
            if p is None:
                out.append(_item("C07", "warning", "Rate_History", key, "Period_No", int(pno),
                                 message=f"Rate_History {key}: Period_No {int(pno)} is not a period of "
                                         f"lease {lid}."))
                continue
            lo, hi, what = p["start"], p["end"], f"Period {p['no']}"
        else:
            if ps:
                lo, hi = min(x["start"] for x in ps), max(x["end"] for x in ps)
            else:
                lo, hi = bounds.get(lid, (None, None))
            what = "the lease"
        if lo is not None and hi is not None and not (lo <= eff <= hi):
            out.append(_item("C07", "warning", "Rate_History", key, "Effective_From", eff,
                             f"{lo:%Y-%m-%d}..{hi:%Y-%m-%d}",
                             message=f"Rate_History {key}: Effective_From {eff:%Y-%m-%d} is outside {what} "
                                     f"({lo:%Y-%m-%d} → {hi:%Y-%m-%d})."))
    return out


def _check_hist_util(wb, as_of) -> list[dict]:
    df = _df(wb, "Historic_Utilization")
    if df.empty or not {"Year", "Month"} <= set(df.columns):
        return []
    cut = pd.Timestamp(as_of.year, as_of.month, 1)
    per: dict[str, int] = {}
    for r in df.to_dict("records"):
        y, m = _n(r.get("Year")), _n(r.get("Month"))
        if y is None or m is None or not 1 <= int(m) <= 12:
            continue
        if pd.Timestamp(int(y), int(m), 1) <= cut:
            continue
        if _n(r.get("FHs", r.get("FH"))) is None and _n(r.get("FCs", r.get("FC"))) is None:
            continue
        t = _s(r.get("Tail")) or _s(r.get("Unit_ID"))
        per[t] = per.get(t, 0) + 1
    return [_item("C08", "info", "Historic_Utilization", t, "Year/Month", n,
                  message=f"{t}: {n} month(s) after As_Of_Date {as_of:%Y-%m-%d} — ignored.")
            for t, n in sorted(per.items())]


# ─────────────────────────── Excel vs database (X01 / X02) ───────────────────────────

def _norm(col: str, v):
    if _blank(v):
        return None
    if col in DATE_COLS:
        d = _d(v)
        if d is not None:
            return d.strftime("%Y-%m-%d")
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    x = _n(v)
    if x is not None and not isinstance(v, str):
        return round(x, 9)
    if isinstance(v, str):
        s = v.strip()
        try:
            return round(float(s), 9)
        except ValueError:
            return s
    return v


def _keyed(df: pd.DataFrame, keys: list[str]) -> dict[tuple, dict]:
    out: dict[tuple, dict] = {}
    if df.empty:
        return out
    cols = [str(c).strip() for c in df.columns]
    for rec in df.to_dict("records"):
        rec = {str(k).strip(): v for k, v in rec.items()}
        k = tuple(_norm(c, rec.get(c)) for c in keys)
        if all(x is None for x in k):
            continue
        out[k] = {c: rec.get(c) for c in cols}
    return out


def _key_str(k: tuple) -> str:
    return "|".join("" if x is None else (str(int(x)) if isinstance(x, float) and x.is_integer() else str(x))
                    for x in k)


def _same(fv, dv) -> bool:
    if fv == dv:
        return True
    return isinstance(fv, float) and isinstance(dv, float) and abs(fv - dv) <= 1e-6


def _diff_sheet(name, fdf, ddf):
    """One X01 per changed row (all differing fields), one X02 per database-only row."""
    keys = KEYS[name]
    f, d = _keyed(fdf, keys), _keyed(ddf, keys)
    items, counts = [], {"new": 0, "changed": 0, "unchanged": 0, "db_only": 0}
    file_cols = [str(c).strip() for c in fdf.columns] if not fdf.empty else []
    for k, frow in f.items():
        drow = d.get(k)
        if drow is None:
            counts["new"] += 1
            continue
        diff = [c for c in file_cols if c not in keys
                and not _same(_norm(c, frow.get(c)), _norm(c, drow.get(c)))]
        if not diff:
            counts["unchanged"] += 1
            continue
        counts["changed"] += 1
        one = len(diff) == 1
        fv = frow.get(diff[0]) if one else {c: _jsonable(frow.get(c)) for c in diff}
        dv = drow.get(diff[0]) if one else {c: _jsonable(drow.get(c)) for c in diff}
        items.append(_item("X01", "conflict", name, _key_str(k), ", ".join(diff), fv, db_value=dv,
                           message=f"{name} {_key_str(k)}: " + "; ".join(
                               f"{c} file {_jsonable(frow.get(c))!r} vs database {_jsonable(drow.get(c))!r}"
                               for c in diff) + " — choose keep database / take file."))
    for k in d:
        if k not in f:
            counts["db_only"] += 1
            items.append(_item("X02", "info", name, _key_str(k), "",
                               message=f"{name} {_key_str(k)}: in the database, not in the file — kept."))
    return items, counts


def compare_workbooks(file_wb, db_wb) -> list[dict]:
    """X01 / X02 items between an uploaded workbook and the database workbook. A sheet that is
    in the database but absent from the file gives one X02 for the whole sheet (kept)."""
    out = []
    fs, ds = _sheets(file_wb), _sheets(db_wb)
    for name in KEYS:
        if name not in fs:
            if name in ds and ds[name] is not None and not ds[name].empty:
                out.append(_item("X02", "info", name, "", "",
                                 message=f"{name}: not in the file — {len(ds[name])} database row(s) kept."))
            continue
        items, _ = _diff_sheet(name, fs[name], ds.get(name, pd.DataFrame()))
        out += items
    return out


def change_counts(file_wb, db_wb) -> dict[str, dict]:
    """{sheet: {new, changed, unchanged, db_only}} for the sheets present in the file."""
    out = {}
    fs, ds = _sheets(file_wb), _sheets(db_wb)
    for name in KEYS:
        if name in fs:
            _, c = _diff_sheet(name, fs[name], ds.get(name, pd.DataFrame()))
            out[name] = c
    return out


def summary(items: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for it in items:
        out[it["severity"]] = out.get(it["severity"], 0) + 1
    return out


__all__ = ["KEYS", "REPORT_FIELDS", "EVENT_HISTORY_COLUMNS", "apply_derived", "as_of_date", "change_counts",
           "check", "compare_workbooks", "derive_unit_status", "event_history", "latest_events",
           "months_between", "summary"]
