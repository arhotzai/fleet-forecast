"""
Contract proposal (from contract_extract, reviewed by the user) → the rows to save:
``{"lease": Leases row | None, "tables": [{table_id, rows}], "links": [{sheet, row}]}`` for
Store.put_rate_table — one change, one audit entry.

Original lease → Fleet row (merged into an existing one), Components (engines / APU installed),
Leases row (only if new), one Lease_Events row per event (single rate or matrix), applied rates as
provisional Rate_History rows.
Amendment → changes from its effective date with history kept: a new matrix / rate = a
Rate_History row from that date; a new escalation % = escalation_schedule "YYYY+" on the event;
a new redelivery date = Fleet / Leases updated; events the lease did not have = new Lease_Events.
"""
from __future__ import annotations

import json
import re

import pandas as pd


def _s(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _f(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _date(v) -> str | None:
    if not _s(v):
        return None
    try:
        return pd.Timestamp(v).strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def _slug(v: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", _s(v)).strip("_").upper()


def tail_code(tail: str) -> str:
    """SX-DVS → DVS: an aircraft lease is named after its tail (the letters after the country prefix)."""
    t = _s(tail).upper()
    return t.rsplit("-", 1)[-1] if "-" in t else t[-3:] if len(t) > 3 else t


def lease_id_of(asset: dict) -> str:
    kind = _s(asset.get("Asset_Kind")) or "Aircraft"
    if kind == "Aircraft":
        return tail_code(_s(asset.get("Registration"))) or _s(asset.get("MSN"))
    return _s(asset.get("Serial"))


def lease_id_for(asset: dict, leases: list[dict]) -> str:
    """The lease already held for this aircraft / engine / APU (whatever its ID), else a new
    ID: the tail code for an aircraft (SX-DVS → DVS), the serial for an engine / APU."""
    ids = {_s(asset.get(k)).upper() for k in ("Registration", "Serial", "MSN") if _s(asset.get(k))}
    for r in leases:
        if _s(r.get("Asset_ID")).upper() in ids and _s(r.get("Lease_ID")):
            return _s(r.get("Lease_ID"))
    return lease_id_of(asset)


def method_of(ev: dict) -> str:
    if _s(ev.get("Rate_Kind")) != "table":
        return "FLAT"
    if not ev.get("Has_Derate"):
        return "RATIO_CURVE"
    return "RATIO_DERATE_BANDS" if _s(ev.get("Derate_Lookup")) == "bands" else "RATIO_DERATE_POINTS"


def _params(ev: dict, extra: dict | None = None) -> dict:
    p: dict = dict(extra or {})
    if _s(ev.get("Rate_Kind")) == "table" and _s(ev.get("Ratio_Lookup")) == "bands":
        p["ratio_lookup"] = "bands"
    if _s(ev.get("Rate_Setting")) == "annual_reconciliation" and _f(ev.get("Initial_Ratio")) is not None:
        p["initial_ratio"] = _f(ev.get("Initial_Ratio"))
    return p


def _table_rows(ev: dict) -> list[dict]:
    rows = []
    for r in ev.get("Table") or []:
        rate = _f(r.get("Rate"))
        if rate is None or _f(r.get("Ratio")) is None:
            continue
        rows.append({"Ratio": _f(r.get("Ratio")), "Derate": _f(r.get("Derate")) if ev.get("Has_Derate") else None,
                     "Derate_To": _f(r.get("Derate_To")) if ev.get("Has_Derate") else None, "Rate": rate})
    return rows


def _key(r: dict) -> tuple:
    return (_s(r.get("Lease_ID")), _s(r.get("Event_ID")), _s(r.get("Unit_ID")))


def build(proposal: dict, *, fleet: list[dict], leases: list[dict], lease_events: list[dict],
          lease_id: str | None = None, source: str = "Contract") -> dict:
    asset = dict(proposal.get("asset") or {})
    lid = _s(lease_id) or lease_id_for(asset, leases)
    if not lid:
        raise ValueError("The contract names no MSN / serial — enter the Lease ID (MSN or ESN) before saving.")
    amendment = _s(proposal.get("document_type")) == "amendment"
    eff = _date(proposal.get("effective_date"))
    if amendment and not eff:
        raise ValueError("Enter the date the amendment applies from.")
    kind = _s(asset.get("Asset_Kind")) or "Aircraft"
    cur = (_s(asset.get("Currency")) or "USD").upper()
    links: list[dict] = []
    tables: list[dict] = []
    warnings: list[str] = []

    # ── asset (Fleet) ──
    tail = _s(asset.get("Registration")) or (f"MSN{lid}" if kind == "Aircraft" else lid)
    if kind != "Aircraft":
        tail = _s(asset.get("Serial")) or lid
    old_fleet = next((r for r in fleet if _s(r.get("Tail")) == tail
                      or (kind == "Aircraft" and _s(asset.get("MSN")) and _s(r.get("MSN")) == _s(asset.get("MSN")))), None)
    if old_fleet:
        tail = _s(old_fleet.get("Tail"))
    units = proposal.get("units") or []
    pos = lambda u: _s(u.get("Position")).upper()
    eng = [u for u in units if _s(u.get("Unit_Kind")) == "ENGINE"]
    lh = next((u for u in eng if pos(u).startswith(("LH", "L", "1", "#1"))), eng[0] if eng else None)
    rh = next((u for u in eng if u is not lh and pos(u).startswith(("RH", "R", "2", "#2"))),
              next((u for u in eng if u is not lh), None))
    apu = next((u for u in units if _s(u.get("Unit_Kind")) == "APU"), None)
    f = {"Tail": tail, "Asset_Kind": kind, "Leased_Owned": "Leased"}
    for col, v in (("MSN", asset.get("MSN")), ("Aircraft_Family", asset.get("Aircraft_Family") or asset.get("Engine_Type")),
                   ("Operator", asset.get("Lessee")), ("Owner", asset.get("Lessor")),
                   ("Delivery_Date", _date(asset.get("Delivery_Date"))), ("Redelivery_Date", _date(asset.get("Redelivery_Date"))),
                   (f"Monthly_Rent_{'EUR' if cur == 'EUR' else 'USD'}", _f(asset.get("Monthly_Rent")))):
        if _s(v):
            f[col] = v
    if kind == "Aircraft":
        for col, u in (("LHENG_ESN", lh), ("RHENG_ESN", rh), ("APU_SN", apu)):
            if u and _s(u.get("Unit_ID")):
                f[col] = _s(u.get("Unit_ID"))
    if kind == "Aircraft" and _s(f.get("MSN")):
        try:
            f["MSN"] = int(float(_s(f["MSN"])))
        except ValueError:
            pass
    if amendment:     # an amendment only changes what it states
        f = {k: v for k, v in f.items() if k in ("Tail", "Redelivery_Date") or k.startswith("Monthly_Rent")}
        if len(f) == 1:
            f = {}
    if f:
        links.append({"sheet": "Fleet", "row": {**(old_fleet or {}), **f}})
    if kind == "Aircraft" and not amendment:
        for u, p in ((lh, "LH"), (rh, "RH"), (apu, "APU")):
            if u and _s(u.get("Unit_ID")):
                links.append({"sheet": "Components", "row": {"Component_ID": _s(u.get("Unit_ID")),
                              "Unit_Kind": "ENGINE" if p != "APU" else "APU",
                              "Unit_Type": _s(u.get("Unit_Type")) or _s(asset.get("Engine_Type")) or None,
                              "Installed_On_Tail": tail, "Position": p}})

    # ── lease ──
    lease = None
    old_lease = next((r for r in leases if _s(r.get("Lease_ID")) == lid), None)
    lrow = {"Lease_ID": lid, "Asset_Kind": {"Aircraft": "AIRCRAFT", "Spare Engine": "ENGINE", "APU": "APU"}.get(kind, kind.upper()),
            "Asset_ID": tail, "Lessor": _s(asset.get("Lessor")) or None, "Leased_Owned": "Leased",
            "Delivery_Date": _date(asset.get("Delivery_Date")), "Redelivery_Date": _date(asset.get("Redelivery_Date")),
            "Currency": cur, "Monthly_Rent": _f(asset.get("Monthly_Rent")),
            "Rent_Escalation_Pct": _f(asset.get("Rent_Escalation_Pct")), "Rent_Escalation_Date": _date(asset.get("Rent_Escalation_Date")),
            "Escalation_Frequency": _s(asset.get("Rent_Escalation_Frequency")) or None}
    if not old_lease:
        lease = {k: v for k, v in lrow.items() if v is not None}
        if amendment:
            warnings.append(f"Lease {lid} did not exist yet — created from the amendment.")
    elif amendment and lrow["Redelivery_Date"] and lrow["Redelivery_Date"] != _date(old_lease.get("Redelivery_Date")):
        links.append({"sheet": "Leases", "row": {**old_lease, "Redelivery_Date": lrow["Redelivery_Date"]}})

    # ── events ──
    existing = {_key(r): r for r in lease_events if _s(r.get("Lease_ID")) == lid}
    for ev in proposal.get("events") or []:
        eid = _slug(ev.get("Event_ID"))
        if not eid:
            continue
        uid = _s(ev.get("Unit_ID")) or None
        start = _date(ev.get("Rate_Start_Date")) or (eff if amendment else _date(asset.get("Delivery_Date")))
        is_table = _s(ev.get("Rate_Kind")) == "table"
        rows = _table_rows(ev) if is_table else []
        rate = _f(ev.get("Rate")) if not is_table else None
        if is_table and not rows:
            warnings.append(f"{eid}: the matrix has no readable rows — skipped.")
            continue
        if not is_table and rate is None:
            warnings.append(f"{eid}: no rate given — skipped.")
            continue
        yearly = is_table and _s(ev.get("Rate_Setting")) == "annual_reconciliation" and _s(ev.get("Payment_Type")) != "EOL"
        old = existing.get((lid, eid, uid or ""))
        base_id = f"{lid}-{eid}" + (f"-{uid}" if uid else "")
        if amendment and old:
            tid = f"{base_id}-{(eff or '')[:7]}"
            if is_table:
                tables.append({"table_id": tid, "rows": rows})
            links.append({"sheet": "Rate_History", "row": {"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid, "Effective_From": eff,
                          **({"Rate_Table_ID": tid} if is_table else {"Rate": rate}),
                          "Reason": "Amendment", "Source": source, "Notes": _s(ev.get("Source"))[:300] or None}})
            pct = _f(ev.get("Escalation_Pct"))
            changes: dict = {}
            if pct is not None and pct != _f(old.get("Escalation_Pct")):
                try:
                    p = json.loads(old.get("Params")) if _s(old.get("Params")) else {}
                except ValueError:
                    p = {}
                sch = {k: v for k, v in (p.get("escalation_schedule") or {}).items() if int(str(k)[:4]) < int(eff[:4])}
                sch[f"{eff[:4]}+"] = pct
                changes["Params"] = json.dumps({**p, "escalation_schedule": sch})
            if yearly and _s(old.get("Adjustment_Method")) != "ANNUAL_TRUE_UP":
                changes.update({"Adjustment_Method": "ANNUAL_TRUE_UP", "Adjustment_Date": _date(ev.get("Adjustment_Date")) or eff})
            if changes:
                links.append({"sheet": "Lease_Events", "row": {**old, **changes}})
            continue
        tid = f"{base_id}-{(start or '')[:4]}" if is_table else None
        if is_table:
            tables.append({"table_id": tid, "rows": rows})
        adj = (_date(ev.get("Adjustment_Date")) or (start and f"{int(start[:4]) + 1}{start[4:]}")) if yearly else None
        p = _params(ev)
        row = {"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid, "Payment_Type": _s(ev.get("Payment_Type")) or "MR",
               "Method": method_of(ev), "Basis": _s(ev.get("Basis")) or "FH", "Rate": rate, "Rate_Table_ID": tid,
               "Rate_Start_Date": start, "Escalation_Pct": _f(ev.get("Escalation_Pct")) or 0.0,
               "Escalation_Date": _date(ev.get("Escalation_Date")),
               "Escalation_Frequency": _s(ev.get("Escalation_Frequency")) or "Annual",
               "Adjustment_Method": "ANNUAL_TRUE_UP" if yearly else None, "Adjustment_Date": adj,
               "Params": json.dumps(p) if p else None}
        if _s(ev.get("Payment_Type")) == "EOL":
            row.update({"Delivery_Condition": _f(ev.get("Delivery_Condition")), "EOL_Direction": _s(ev.get("EOL_Direction")) or "ONE_WAY"})
            if row["Delivery_Condition"] is None:
                warnings.append(f"{eid}: EOL without a delivery condition — the forecast will skip it until you enter one.")
        else:
            rb = ev.get("Reimbursable")
            row.update({"Reimbursable": None if rb is None else ("Yes" if rb else "No"),
                        "Reimbursement_Cap": _f(ev.get("Reimbursement_Cap"))})
        if _s(ev.get("Escalation_Method")) and _f(ev.get("Escalation_Pct")) is None:
            warnings.append(f"{eid}: escalation is '{_s(ev.get('Escalation_Method'))}' — enter the % per year on the rate card.")
        links.append({"sheet": "Lease_Events", "row": row})
        if yearly and _f(ev.get("Applied_Rate")) is not None and adj:
            links.append({"sheet": "Rate_History", "row": {"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid,
                          "Effective_From": f"{int(adj[:4]) - 1}{adj[4:]}", "Rate": _f(ev.get("Applied_Rate")),
                          "Reason": "Contract", "Source": source, "Notes": "Applied rate"}})
    return {"lease_id": lid, "lease": lease, "tables": tables, "links": links, "warnings": warnings}
