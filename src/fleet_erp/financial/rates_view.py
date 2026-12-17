"""Rates by asset: every rate of a lease, per event / unit, as a ratio (× derate) by year view.

Pure function over plain row dicts (Leases, Lease_Events, Rate_Tables, Rate_History), using the
engine's own escalation (interp.escalate + Params escalation_schedule), so what is shown is what
the cash-flow engine charges:
* year Y's matrix = the table in force on 1 Jan Y (the contract table from Rate_Start_Date, or the
  latest Rate_History table row with Effective_From ≤ 1 Jan Y), escalated to 1 Jan Y;
* applied rates = Rate_History rows with a Rate and no table (the rate billed during that contract
  year; reconciled by ANNUAL_TRUE_UP at the year's actual FH/FC and derate).
"""
from __future__ import annotations

import json
from datetime import date

import pandas as pd

from fleet_erp.financial.interp import escalate, escalation_schedule


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def _f(v):
    try:
        f = float(v)
        return None if pd.isna(f) else f
    except (TypeError, ValueError):
        return None


def _d(v):
    t = pd.to_datetime(v, errors="coerce") if _s(v) else None
    return None if t is None or pd.isna(t) else t.normalize()


def _params(v) -> dict:
    if isinstance(v, dict):
        return v
    try:
        p = json.loads(_s(v)) if _s(v) else {}
        return p if isinstance(p, dict) else {}
    except ValueError:
        return {}


def rates_view(lease_id: str, leases: list[dict], lease_events: list[dict], rate_tables: list[dict],
               rate_history: list[dict], until_year: int | None = None) -> dict:
    lease = next((r for r in leases if _s(r.get("Lease_ID")) == lease_id), None)
    tables: dict[str, list[dict]] = {}
    for r in rate_tables:
        if _s(r.get("Rate_Table_ID")) and _f(r.get("Rate")) is not None:
            tables.setdefault(_s(r.get("Rate_Table_ID")), []).append(r)
    # every year from the rate's start to the end of the lease (at least next year)
    end = _d((lease or {}).get("Redelivery_Date"))
    until = until_year or max(date.today().year + 1, end.year if end is not None else 0)
    cards = []
    for ev in lease_events:
        if _s(ev.get("Lease_ID")) != lease_id:
            continue
        eid, uid = _s(ev.get("Event_ID")), _s(ev.get("Unit_ID"))
        params = _params(ev.get("Params"))
        sched = escalation_schedule(params)
        pct, freq = _f(ev.get("Escalation_Pct")) or 0.0, _s(ev.get("Escalation_Frequency")) or "Annual"
        start = _d(ev.get("Rate_Start_Date")) or _d((lease or {}).get("Delivery_Date"))
        esc = _d(ev.get("Escalation_Date")) or (start + pd.DateOffset(years=1) if start is not None else None)
        hist = sorted([h for h in rate_history if _s(h.get("Lease_ID")) == lease_id and _s(h.get("Event_ID")) == eid
                       and _s(h.get("Unit_ID")) in ("", uid)], key=lambda h: _d(h.get("Effective_From")) or pd.Timestamp.min)
        revisions = [h for h in hist if _s(h.get("Rate_Table_ID")) and _d(h.get("Effective_From")) is not None]
        applied = [{"effective_from": _d(h.get("Effective_From")).strftime("%Y-%m-%d"), "rate": _f(h.get("Rate")),
                    "notes": _s(h.get("Notes"))}
                   for h in hist if (not _s(h.get("Rate_Table_ID")) or "applied rate" in _s(h.get("Notes")).lower())
                   and _f(h.get("Rate")) is not None
                   and _d(h.get("Effective_From")) is not None]
        base_id = _s(ev.get("Rate_Table_ID"))
        first_year = start.year if start is not None else date.today().year
        raw = params.get("escalation_schedule") or {}
        sched_years = [int(str(k)[:4]) for k in (raw if isinstance(raw, dict) else {}) if str(k)[:4].isdigit()]
        last_year = max([until] + [_d(h.get("Effective_From")).year for h in revisions] + sched_years)
        years = list(range(first_year, min(last_year, first_year + 30) + 1))

        def at_of(y: int) -> pd.Timestamp:
            """The rate shown for a year = the rate from that year's escalation date (its anniversary),
            or 1 January when the year has no step (start year, no escalation)."""
            if esc is not None and y >= esc.year and (pct or sched):
                try:
                    return pd.Timestamp(year=y, month=esc.month, day=esc.day)
                except ValueError:                   # 29 Feb
                    return pd.Timestamp(year=y, month=esc.month, day=28)
            return pd.Timestamp(year=y, month=1, day=1)
        rate_from = {str(y): at_of(y).strftime("%Y-%m-%d") for y in years}
        # cells keyed by (ratio, derate, derate_to) over every table used
        cells: dict[tuple, dict] = {}
        for y in years:
            at = at_of(y)
            rev = [h for h in revisions if _d(h.get("Effective_From")) <= at]
            if rev:
                tid, base_date = _s(rev[-1].get("Rate_Table_ID")), _d(rev[-1].get("Effective_From"))
            else:
                tid, base_date = base_id, start
            for r in tables.get(tid, []):
                k = (_f(r.get("Ratio")), _f(r.get("Derate")), _f(r.get("Derate_To")))
                c = cells.setdefault(k, {"Ratio": k[0], "Derate": k[1], "Derate_To": k[2], "rates": {}, "tables": {}})
                val = escalate(_f(r.get("Rate")), base_date, esc, pct, at, freq, sched) if base_date is not None else _f(r.get("Rate"))
                c["rates"][str(y)] = round(val, 2) if val is not None else None
                c["tables"][str(y)] = tid
        flat = _f(ev.get("Rate"))
        if not cells and flat is not None:          # single rate, escalated per year
            c = {"Ratio": None, "Derate": None, "Derate_To": None, "rates": {}, "tables": {}}
            for y in years:
                at = at_of(y)
                rev = [h for h in hist if _d(h.get("Effective_From")) <= at and _f(h.get("Rate")) is not None
                       and not _s(h.get("Rate_Table_ID")) and _s(ev.get("Adjustment_Method")) != "ANNUAL_TRUE_UP"]
                b, bd = (_f(rev[-1].get("Rate")), _d(rev[-1].get("Effective_From"))) if rev else (flat, start)
                v = escalate(b, bd, esc, pct, at, freq, sched) if bd is not None else b
                c["rates"][str(y)] = round(v, 2) if v is not None else None
            cells[(None, None, None)] = c
        rows = sorted(cells.values(), key=lambda c: (c["Derate"] if c["Derate"] is not None else -1, c["Ratio"] or 0))
        cards.append({
            "lease_id": lease_id, "event_id": eid, "unit_id": uid or None,
            "payment_type": _s(ev.get("Payment_Type")), "method": _s(ev.get("Method")), "basis": _s(ev.get("Basis")),
            "currency": _s(ev.get("Currency")) or _s((lease or {}).get("Currency")) or "USD",
            "rate": _f(ev.get("Rate")), "rate_table_id": base_id or None,
            "ratio_lookup": params.get("ratio_lookup") or "interpolate",
            "has_derate": any(c["Derate"] is not None for c in rows),
            "escalation": {"pct": pct, "first": esc.strftime("%Y-%m-%d") if esc is not None else None,
                           "frequency": freq, "schedule": {str(k): v for k, v in sched.items()}},
            "rate_start": start.strftime("%Y-%m-%d") if start is not None else None,
            "rate_from": rate_from,
            "adjustment": {"method": _s(ev.get("Adjustment_Method")) or None,
                           "date": _d(ev.get("Adjustment_Date")).strftime("%Y-%m-%d") if _d(ev.get("Adjustment_Date")) is not None else None},
            "escalation_by_year": {str(y): (sched.get(y, pct) if esc is not None and y >= esc.year else None) for y in years},
            "raw_schedule": params.get("escalation_schedule") or {},
            "eol": ({"delivery_condition": _f(ev.get("Delivery_Condition")), "direction": _s(ev.get("EOL_Direction")) or "ONE_WAY"}
                    if _s(ev.get("Payment_Type")).upper() == "EOL" else None),
            "reimbursable": _s(ev.get("Reimbursable")) or None, "reimbursement_cap": _f(ev.get("Reimbursement_Cap")),
            "reimbursement": str(params.get("reimbursement") or "full"),
            "running_rate": _f(params.get("running_rate")), "running_rate_date": _s(params.get("running_rate_date"))[:10] or None,
            "covers": [str(x) for x in (params.get("covers") or [])] if isinstance(params.get("covers"), list) else [],
            "llp_source": params.get("llp_source"), "llp_escalation": params.get("llp_escalation"), "llp_reserve": params.get("llp_reserve"), "stub_pct": _f(params.get("stub_pct")),
            "base_rows": [{"Ratio": _f(r.get("Ratio")), "Derate": _f(r.get("Derate")), "Derate_To": _f(r.get("Derate_To")),
                           "Rate": _f(r.get("Rate"))} for r in tables.get(_s(ev.get("Rate_Table_ID")), [])],
            "esc_raw": {"pct": _f(ev.get("Escalation_Pct")), "date": _s(ev.get("Escalation_Date"))[:10] or None,
                        "frequency": _s(ev.get("Escalation_Frequency")) or "Annual", "start": _s(ev.get("Rate_Start_Date"))[:10] or None},
            "delivery_condition": _f(ev.get("Delivery_Condition")), "eol_direction": _s(ev.get("EOL_Direction")) or None,
            "event_cost": _f(params.get("event_cost")), "event_cost_escalation_pct": _f(params.get("event_cost_escalation_pct")),
            "lessor_contribution": _f(params.get("lessor_contribution")),
            "lessor_contribution_escalated": str(params.get("lessor_contribution_escalated", True)).lower() not in ("false", "0", "no", "fixed"),
            "revisions": [{"effective_from": _d(h.get("Effective_From")).strftime("%Y-%m-%d"), "table_id": _s(h.get("Rate_Table_ID"))} for h in revisions],
            "applied": applied, "years": [str(y) for y in years], "rows": rows,
        })
    return {"lease_id": lease_id, "lease": {k: (None if v is None else str(v)) for k, v in (lease or {}).items() if not str(k).startswith("_")},
            "cards": sorted(cards, key=lambda c: (c["event_id"], c["unit_id"] or ""))}
