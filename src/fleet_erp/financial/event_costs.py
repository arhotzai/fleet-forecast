"""
Event costs — the cost of a shop visit per unit kind / type / event (sheet ``Event_Costs``,
docs/finance/CASHFLOW_INVOICE_PLAN.md §1).

Columns: Unit_Kind, Unit_Type, Event_ID, Cost, Currency, Cost_Year, Escalation_Pct,
Active_From_Year, Notes. Key: (Unit_Kind, Unit_Type, Event_ID, Active_From_Year).

Cost of a visit in year Y:
* the row with the largest Active_From_Year ≤ Y applies (older rows are the history; a blank
  Active_From_Year applies from the start);
* a row for the exact Unit_Type wins over a row with a blank Unit_Type (= every type of that kind);
* amount = Cost × (1 + Escalation_Pct/100)^(Y − Cost_Year), Cost_Year blank → Active_From_Year,
  both blank → no escalation; rounded to the cent;
* no active row → None.

Never raises: a missing / empty sheet or bad rows simply give no cost.
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

SHEET = "Event_Costs"
COLUMNS = ["Unit_Kind", "Unit_Type", "Event_ID", "Cost", "Currency", "Cost_Year", "Escalation_Pct",
           "Active_From_Year", "Notes"]
_KIND_ALIAS = {"AIRCRAFT": "AIRFRAME"}


def _blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return v.strip() == "" or v.strip().lower() in ("nan", "none")
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _txt(v) -> str:
    return "" if _blank(v) else str(v).strip().upper()


def _kind(v) -> str:
    k = _txt(v).replace(" ", "_")
    return _KIND_ALIAS.get(k, k)


def _num(v) -> float | None:
    if _blank(v):
        return None
    try:
        f = float(str(v).replace(",", "").strip()) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _escalated(cost: float, pct: float, years: int) -> float:
    """Cost × (1 + pct/100)^years, computed exactly (Decimal) and rounded half-up to the cent:
    5,000,000 at 3.5 % for 3 years = 5,543,589.375 → 5,543,589.38 (float arithmetic gives …374999)."""
    f = Decimal(1) + Decimal(repr(float(pct))) / Decimal(100)
    amt = Decimal(repr(float(cost))) * (f ** int(years))
    return float(amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _year(v) -> int | None:
    f = _num(v)
    return None if f is None else int(f)


def rows(ds_or_rows) -> list[dict]:
    """Event_Costs rows as dicts from a Dataset (``.get``), a {sheet: DataFrame} workbook, a
    DataFrame or a list of row dicts. Anything else (or no sheet) → []."""
    src = ds_or_rows
    if src is None:
        return []
    if isinstance(src, (list, tuple)):
        return [r for r in src if isinstance(r, dict)]
    if isinstance(src, dict):
        src = src.get(SHEET)
    elif not isinstance(src, pd.DataFrame) and hasattr(src, "get"):
        try:
            src = src.get(SHEET)
        except Exception:
            return []
    if not isinstance(src, pd.DataFrame) or src.empty:
        return []
    df = src.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df.to_dict("records")


def lookup(ds_or_rows, unit_kind, unit_type, event_id, year) -> dict | None:
    """The Event_Costs row that applies + the escalated amount:
    {amount, currency, cost, cost_year, escalation_pct, active_from_year, unit_type} or None."""
    try:
        y = int(year.year) if hasattr(year, "year") else int(float(year))
    except (TypeError, ValueError):
        return None
    k, t, e = _kind(unit_kind), _txt(unit_type), _txt(event_id)
    if not k or not e:
        return None
    exact, generic = [], []
    for i, r in enumerate(rows(ds_or_rows)):
        if _kind(r.get("Unit_Kind")) != k or _txt(r.get("Event_ID")) != e:
            continue
        cost = _num(r.get("Cost"))
        if cost is None:
            continue
        af = _year(r.get("Active_From_Year"))
        if af is not None and af > y:
            continue
        rt = _txt(r.get("Unit_Type"))
        if t and rt == t:
            exact.append((af, i, r, cost))
        elif rt == "":
            generic.append((af, i, r, cost))
    for cands in (exact, generic):
        if not cands:
            continue
        # latest Active_From_Year (blank = from the start); same year → the later row
        af, _i, r, cost = max(cands, key=lambda c: (-math.inf if c[0] is None else c[0], c[1]))
        cy = _year(r.get("Cost_Year"))
        if cy is None:
            cy = af
        pct = _num(r.get("Escalation_Pct")) or 0.0
        try:
            amount = _escalated(cost, pct, 0 if cy is None else y - cy)
        except ArithmeticError:                      # e.g. −100 % de-escalated → no cost
            return None
        cur = "" if _blank(r.get("Currency")) else str(r.get("Currency")).strip().upper()
        return {"amount": amount, "currency": cur, "cost": cost, "cost_year": cy,
                "escalation_pct": pct, "active_from_year": af, "unit_type": "" if _blank(r.get("Unit_Type"))
                else str(r.get("Unit_Type")).strip()}
    return None


def event_cost(ds_or_rows, unit_kind, unit_type, event_id, year) -> tuple[float, str] | None:
    """(amount, currency) of a visit of ``event_id`` on a ``unit_kind`` / ``unit_type`` unit in
    ``year`` from Event_Costs, or None when no row is active. Currency '' when the row has none."""
    hit = lookup(ds_or_rows, unit_kind, unit_type, event_id, year)
    return None if hit is None else (hit["amount"], hit["currency"])
