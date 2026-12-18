"""One label rule for every rate (alignment 2026-12-18 #6, #12).

Rates (rates_view), Reserves (db_reserves), Cash Flows (cashflow_asset rate_label) and Invoice
Controlling all name a rate the same way: event + position + serial.

* a rate row for one unit:            ``PRSV · LH V13103``
* an all-units row (blank Unit_ID):   the units it covers NOW — the units of the event's kind on the
  asset that have no rate row of their own — ``LLP · RH V13105 (other units)`` when other units have
  their own row, ``PRSV · LH V13103, RH V13105`` when none has (each unit its own reserve);
  per unit (one reserve each, as in Cash Flows): ``LLP · RH V13105 (other units)``;
* no unit (airframe event, combined rate, an all-units row covering nothing): the event alone.

Pure functions over plain rows; never raise.
"""
from __future__ import annotations

POSITION = {"LHENG": "LH", "LH": "LH", "RHENG": "RH", "RH": "RH", "APU": "APU", "LHENG_ESN": "LH",
            "RHENG_ESN": "RH", "APU_SN": "APU"}
SEP = " · "
OTHER, EACH = "(other units)", "(each unit)"


def _s(v) -> str:
    if v is None:
        return ""
    try:
        import pandas as pd
        if not isinstance(v, str) and pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    t = str(v).strip()
    return "" if t.lower() in ("nan", "none") else t


def unit_part(uid: str, positions: dict | None = None) -> str:
    pos = (positions or {}).get(uid) or ""
    return f"{pos} {uid}" if pos and pos != uid else uid


def rate_label(event_id, unit_id=None, positions: dict | None = None, covered=None, others: bool = False) -> str:
    """The label of a rate. ``unit_id`` = the rate row's unit (or the unit of one reserve of an all-units
    row when ``covered`` is given); ``covered`` = units an all-units row covers now; ``others`` = other
    units of that event have their own row."""
    eid, uid = _s(event_id), _s(unit_id)
    if not eid:
        return "Rent"
    if covered is not None:
        units = [u for u in (_s(x) for x in covered) if u]
        if not units:
            return eid
        return f"{eid}{SEP}{', '.join(unit_part(u, positions) for u in units)}" + (f" {OTHER}" if others else "")
    if not uid:
        return eid
    return f"{eid}{SEP}{unit_part(uid, positions)}"


def positions(fleet_rows=(), component_rows=(), movement_rows=()) -> dict:
    """Serial → position (LH / RH / APU) from Fleet LHENG_ESN / RHENG_ESN / APU_SN, then Components, then the
    unit's latest installation (Unit_Movements) — a removed engine keeps the position it was charged on, so
    its rate reads "PRSV · LH E1" everywhere (Rates, Reserves, Cash Flows, invoice checks)."""
    out: dict = {}
    for r in fleet_rows or ():
        for col in ("LHENG_ESN", "RHENG_ESN", "APU_SN"):
            u = _s(r.get(col))
            if u:
                out.setdefault(u, POSITION[col])
    for r in component_rows or ():
        u = _s(r.get("Component_ID")) or _s(r.get("Unit_ID"))
        p = POSITION.get(_s(r.get("Position")).upper())
        if u and p:
            out.setdefault(u, p)
    for r in sorted(movement_rows or (), key=lambda r: _s(r.get("Installed_Date")), reverse=True):
        u = _s(r.get("Unit_ID"))
        p = POSITION.get(_s(r.get("Position")).upper())
        if u and p:
            out.setdefault(u, p)
    return out


def units_on(asset_id: str, fleet_rows=(), component_rows=()) -> list[tuple[str, str]]:
    """[(serial, kind ENGINE | APU)] installed on an aircraft now, LH, RH, APU first."""
    out: list[tuple[str, str]] = []
    for r in fleet_rows or ():
        if _s(r.get("Tail")) != _s(asset_id):
            continue
        for col, k in (("LHENG_ESN", "ENGINE"), ("RHENG_ESN", "ENGINE"), ("APU_SN", "APU")):
            u = _s(r.get(col))
            if u and u not in [x for x, _k in out]:
                out.append((u, k))
    for r in component_rows or ():
        u = _s(r.get("Component_ID")) or _s(r.get("Unit_ID"))
        k = _s(r.get("Unit_Kind")).upper()
        if u and _s(r.get("Installed_On_Tail")) == _s(asset_id) and k in ("ENGINE", "APU") \
                and u not in [x for x, _k in out]:
            out.append((u, k))
    return out


def event_kind(event_id: str, event_rows=()) -> str:
    """Unit kind of an event: Events sheet (Unit_Kind of the Event_ID); LLP → ENGINE; APU* → APU."""
    e = _s(event_id).upper()
    kinds = {_s(r.get("Unit_Kind")).upper() for r in (event_rows or ()) if _s(r.get("Event_ID")).upper() == e}
    kinds.discard("")
    if len(kinds) == 1:
        return kinds.pop()
    if e == "LLP" or e.startswith("LLP_"):
        return "ENGINE"
    if e.startswith("APU"):
        return "APU"
    return "ENGINE" if "ENGINE" in kinds else ""


def covered_now(lease: dict, event_id: str, lease_event_rows, fleet_rows=(), component_rows=(), event_rows=()) -> tuple[list[str], bool]:
    """(units an all-units row of ``event_id`` covers now, other units have their own row). Only an
    aircraft lease's all-units row covers units; an engine / APU lease covers its asset."""
    lid, eid = _s(lease.get("Lease_ID") or lease.get("lease_id")), _s(event_id)
    asset = _s(lease.get("Asset_ID") or lease.get("asset_id"))
    kind = (_s(lease.get("Asset_Kind") or lease.get("asset_kind")) or "AIRCRAFT").upper()
    own = {_s(r.get("Unit_ID")) for r in lease_event_rows or ()
           if _s(r.get("Lease_ID")) == lid and _s(r.get("Event_ID")) == eid and _s(r.get("Unit_ID"))}
    if kind in ("ENGINE", "APU"):
        return ([asset] if asset and asset not in own else []), bool(own)
    ek = event_kind(eid, event_rows)
    if ek not in ("ENGINE", "APU"):
        return [], bool(own)
    units = [u for u, k in units_on(asset, fleet_rows, component_rows) if k == ek and u not in own]
    return units, bool(own)


def label_for_row(row: dict, lease: dict | None, lease_event_rows, fleet_rows=(), component_rows=(),
                  event_rows=(), pos: dict | None = None) -> str:
    """Label of one Lease_Events row (a rate card / a reserve item)."""
    pos = pos if pos is not None else positions(fleet_rows, component_rows)
    eid, uid = _s(row.get("Event_ID")), _s(row.get("Unit_ID"))
    if uid:
        return rate_label(eid, uid, pos)
    if lease is None:
        return eid
    import json
    p = row.get("Params")
    try:
        p = json.loads(p) if isinstance(p, str) and p.strip() else (p if isinstance(p, dict) else {})
    except ValueError:
        p = {}
    if isinstance(p, dict) and p.get("covers"):
        return eid                                    # combined rate: one reserve on the aircraft
    cov, others = covered_now(lease, eid, lease_event_rows, fleet_rows, component_rows, event_rows)
    return rate_label(eid, None, pos, covered=cov, others=others)


LEGACY_WORDS = (" ESN ", " S/N ")


def legacy_key(label: str) -> tuple[str, str] | None:
    """(event, serial) of a label in the old wording ("PRSV ESN 900111", "APU_SV S/N 7001") or the
    new one ("PRSV · LH 900111") — used to match stored invoice Rate_Label values."""
    t = _s(label)
    for w in LEGACY_WORDS:
        if w in t:
            e, u = t.split(w, 1)
            return e.replace("·", "").strip(), u.strip().split()[0] if u.strip() else ""
    if SEP in t:
        e, rest = t.split(SEP, 1)
        rest = rest.replace(OTHER, "").replace(EACH, "").strip()
        parts = [x for x in rest.split(",")[0].split() if x]
        return e.strip(), parts[-1] if parts else ""
    return None
