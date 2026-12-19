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
               rate_history: list[dict], until_year: int | None = None, fleet: list[dict] | None = None,
               components: list[dict] | None = None, events: list[dict] | None = None,
               movements: list[dict] | None = None) -> dict:
    from fleet_erp.financial import labels as L
    lease = next((r for r in leases if _s(r.get("Lease_ID")) == lease_id), None)
    pos = L.positions(fleet or [], components or [], movements or [])
    today = pd.Timestamp(date.today())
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
        annual = _s(ev.get("Adjustment_Method")).upper() == "ANNUAL_TRUE_UP"
        # the RATE CHARGED (alignment #8): with the annual adjustment, the applied rate (Rate_History rate row)
        # in force; the forecast (db route, charged_from_lines) replaces it with what Cash Flows charges
        cur = [a for a in applied if pd.Timestamp(a["effective_from"]) <= today]
        charged_now = cur[-1]["rate"] if annual and cur else None
        charged_by_year = {}
        if annual:
            for y in years:
                c_ = [a for a in applied if pd.Timestamp(a["effective_from"]) <= at_of(y)
                      and pd.Timestamp(a["effective_from"]).year == y]
                if c_:
                    charged_by_year[str(y)] = c_[-1]["rate"]
        cards.append({
            "lease_id": lease_id, "event_id": eid, "unit_id": uid or None,
            # one label rule for every screen (financial/labels.py)
            "label": L.label_for_row(ev, lease, [r for r in lease_events if _s(r.get("Lease_ID")) == lease_id],
                                     fleet or [], components or [], events or [], pos),
            "rate_charged_now": charged_now, "charged_by_year": charged_by_year, "charged_source": "applied" if charged_now is not None else None,
            # set from the forecast lines (charged_from_lines): the rate from the next annual adjustment date
            "next_rate": None,
            "payment_type": _s(ev.get("Payment_Type")), "method": _s(ev.get("Method")), "basis": _s(ev.get("Basis")),
            "currency": _s(ev.get("Currency")) or _s((lease or {}).get("Currency")) or "USD",
            "rate": _f(ev.get("Rate")), "rate_table_id": base_id or None,
            "ratio_lookup": params.get("ratio_lookup") or "interpolate",
            "has_derate": any(c["Derate"] is not None for c in rows),
            "escalation": {"pct": pct, "first": esc.strftime("%Y-%m-%d") if esc is not None else None,
                           "frequency": freq, "schedule": {str(k): v for k, v in sched.items()}},
            "rate_start": start.strftime("%Y-%m-%d") if start is not None else None,
            "rate_from": rate_from,
            "adjustment": {"method": _s(ev.get("Adjustment_Method")) or None, "mode": "annual" if annual else "monthly",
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
            # when the rate is charged and how it is paid (engine / APU replacement, EOL ↔ MR by date)
            **rate_window_fields(ev, params),
        })
    return {"lease_id": lease_id, "lease": {k: (None if v is None else str(v)) for k, v in (lease or {}).items() if not str(k).startswith("_")},
            "cards": sorted(cards, key=lambda c: (c["event_id"], c["unit_id"] or ""))}


def _ymd(v) -> str | None:
    d = _d(v)
    return d.strftime("%Y-%m-%d") if d is not None else None


def rate_window_fields(ev: dict, params: dict | None = None) -> dict:
    """Charge_From_Date / Rate_End_Date and the Params of a payment-type change, for the screens:
    {charge_from, rate_end, paused [{from, to}], type_change {date, to} | None, type_change_text,
    eol_to_reserve, eol_paid {amount, date} | None}."""
    p = params if params is not None else _params(ev.get("Params"))
    tc_d, tc_to = _ymd(p.get("type_change_date")), _s(p.get("type_change_to")).upper()
    tc = {"date": tc_d, "to": tc_to} if tc_d and tc_to in ("MR", "EOL") else None
    paused = [{"from": _ymd(x.get("from")), "to": _ymd(x.get("to"))} for x in (p.get("paused") or [])
              if isinstance(x, dict) and _ymd(x.get("from")) and _ymd(x.get("to"))] if isinstance(p.get("paused"), list) else []
    paid = {"amount": _f(p.get("eol_paid_amount")), "date": _ymd(p.get("eol_paid_date"))} \
        if _f(p.get("eol_paid_amount")) is not None and _ymd(p.get("eol_paid_date")) else None
    return {"charge_from": _ymd(ev.get("Charge_From_Date")), "rate_end": _ymd(ev.get("Rate_End_Date")),
            "paused": paused, "type_change": tc,
            "type_change_text": f"Changes from {pd.Timestamp(tc_d).strftime('%d %b %Y').lstrip('0')} to {tc_to}" if tc else None,
            "eol_to_reserve": str(p.get("eol_to_reserve")).strip().lower() in ("yes", "y", "true", "1", "on"),
            "eol_paid": paid,
            # MR → EOL: the MR balance at redelivery is set against the EOL payment (default) or kept by the lessor
            "mr_balance_at_eol": (_s(p.get("mr_balance_at_eol")).lower()
                                  if _s(p.get("mr_balance_at_eol")).lower() in ("offset_against_eol", "retained_by_lessor")
                                  else "offset_against_eol") if tc and tc_to == "EOL" else None}


def charged_from_lines(card: dict, lines, today=None, own_units=None) -> None:
    """Overlay what the forecast charges (engine MR_ACCRUAL lines) on a rate card, so Rates, Cash Flows,
    Reserves and Invoice Controlling show ONE rate charged (alignment #8 / #12):
    ``running`` = per unit, the rate of the latest month ≤ today; ``history`` = per unit and past year;
    ``rate_charged_now`` = that rate when every unit has the same; ``charged_by_year`` = per year, the rate
    in force at the year's ``rate_from`` date (current year = the rate charged now; later years = the
    projected rates charged). ``own_units`` = units with their own rate row (left out of an all-units card)."""
    card.setdefault("running", [])
    card.setdefault("history", [])
    card.setdefault("next_rate", None)
    if lines is None or getattr(lines, "empty", True):
        return
    today = (pd.Timestamp(today) if today is not None else pd.Timestamp.today()).normalize().replace(day=1)
    acc = lines[(lines["lease_id"].astype(str) == str(card["lease_id"])) & (lines["type"] == "MR_ACCRUAL")
                & (lines["event_id"].astype(str) == card["event_id"])]
    if card.get("unit_id"):
        acc = acc[acc["unit_id"].astype(str) == card["unit_id"]]
    elif own_units:
        acc = acc[~acc["unit_id"].astype(str).isin(set(own_units))]
    if acc.empty:
        return
    acc = acc.assign(_m=pd.to_datetime(acc["month"]))
    f = lambda v: None if v is None or pd.isna(v) else float(v)            # noqa: E731
    running, hist, by_unit_year = [], [], {}
    for uid, g in acc.groupby(acc["unit_id"].astype(str)):
        g = g.sort_values("_m")
        past = g[g["_m"] <= today]
        if not past.empty:
            r = past.iloc[-1]
            running.append({"unit_id": uid, "month": r["_m"].strftime("%Y-%m"), "rate": f(r["rate"]), "ratio": f(r["ratio"]),
                            "derate": f(r["derate"]), "source": None if pd.isna(r["source"]) else str(r["source"]),
                            "note": None if pd.isna(r["note"]) else str(r["note"])})
        for y, gy in past.groupby(past["_m"].dt.year):
            rs = gy["rate"].dropna().astype(float)
            if not rs.empty:
                hist.append({"unit_id": uid, "year": int(y), "rate": round(float(rs.iloc[-1]), 2),
                             "min": round(float(rs.min()), 2), "max": round(float(rs.max()), 2)})
        yrs = {}
        for y in card.get("years") or []:
            at = pd.Timestamp((card.get("rate_from") or {}).get(y) or f"{y}-01-01").replace(day=1)
            hit = g[g["_m"] <= at]
            hit = hit[hit["_m"].dt.year == int(y)] if not hit.empty else hit
            if hit.empty:
                hit = g[g["_m"].dt.year == int(y)].head(1)
            if not hit.empty and f(hit.iloc[-1]["rate"]) is not None:
                yrs[y] = round(f(hit.iloc[-1]["rate"]), 2)
        by_unit_year[uid] = yrs
    card["running"], card["history"] = running, hist
    now = {round(x["rate"], 2) for x in running if x["rate"] is not None}
    if len(now) == 1:
        card["rate_charged_now"], card["charged_source"] = now.pop(), "forecast"
    years = sorted({y for d in by_unit_year.values() for y in d})
    same_year = {}
    for y in years:
        vals = {d[y] for d in by_unit_year.values() if y in d}
        if len(vals) == 1:
            same_year[y] = vals.pop()
    card["charged_by_year"] = same_year
    card["charged_by_unit_year"] = by_unit_year
    card["next_rate"] = next_rate(card, acc, today)


def next_rate(card: dict, acc, today) -> dict | None:
    """The rate charged from the next annual adjustment date (ANNUAL_TRUE_UP): {from, rate, by_unit, year,
    escalation_pct, basis_text} — the rate the forecast charges in that month (this year's adjusted rate ×
    next year's escalation, unless a newer Rate_History row exists). None without an annual adjustment or
    when the forecast does not reach that month."""
    adj = card.get("adjustment") or {}
    if (adj.get("method") or "").upper() != "ANNUAL_TRUE_UP" or not adj.get("date") or acc is None or acc.empty:
        return None
    a0 = pd.Timestamp(adj["date"])
    n, rn = 0, None
    while n < 200:
        d = a0 + pd.DateOffset(years=n)
        if d.replace(day=1) > today:
            rn = d
            break
        n += 1
    if rn is None:
        return None
    m = rn.replace(day=1)
    hit = acc[acc["_m"] == m]
    by_unit = {}
    for uid, g in hit.groupby(hit["unit_id"].astype(str)):
        r = g["rate"].dropna()
        if not r.empty:
            by_unit[uid] = round(float(r.iloc[-1]), 2)
    if not by_unit:
        return None
    vals = set(by_unit.values())
    rate = vals.pop() if len(vals) == 1 else None
    year = (m - pd.DateOffset(months=1)).year
    pct = (card.get("escalation_by_year") or {}).get(str(m.year))
    entered = [a for a in card.get("applied") or [] if pd.Timestamp(a["effective_from"]).replace(day=1) == m]
    when = f"{rn.day} {rn:%b %Y}"
    if entered:
        basis = f"rate entered from {when}"
    elif pct:
        basis = f"adjusted rate {year} escalated {pct:g}%"
    else:
        basis = f"adjusted rate {year}"
    shown = f"{rate:,.2f}" if rate is not None else ", ".join(f"{u} {v:,.2f}" for u, v in by_unit.items())
    return {"from": rn.strftime("%Y-%m-%d"), "rate": rate, "by_unit": by_unit, "year": year,
            "escalation_pct": pct, "basis": "rate_history" if entered else "adjusted",
            "basis_text": f"Next rate from {when}: {shown} ({basis})"}
