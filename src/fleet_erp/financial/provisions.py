"""
Special provisions of a lease (sheet ``Lease_Provisions``) — pure, never raises.

A provision row: Lease_ID, Provision_ID, Type, Start_Date, End_Date, Params (JSON), Notes.
Types:

* ``RENT_REDUCTION`` — the rent of a leased aircraft is reduced while one of the lessee's own
  spare engines / APU is installed on it (``Unit_Movements``: Unit_ID, Tail, Position,
  Installed_Date, Removed_Date). Params:
    positions   ["LH", "RH", "APU"]  which positions the reduction covers
    basis       "amount" (per month, per spare installed) | "percent" (of the month's rent)
    amount      reduction per month (basis amount)
    percent     % of the rent (basis percent)
    start_rule  "install" (from the installation date) | "days_after" (installation + days)
    days        days after installation before it applies (start_rule days_after)
    spares      [Unit_ID, …] the spares that count; empty = every engine / APU the database knows
                (Fleet spares, engines / APUs of other aircraft, Components) that is not one of
                this aircraft's own (Fleet LHENG_ESN / RHENG_ESN / APU_SN)
    settlement  "monthly" (off each month's rent invoice) | "end_of_lease" (built up, settled
                once at redelivery)
    periods     [{"from", "to", "amount" | "percent", "note"}] further periods (e.g. an amendment
                extending the reduction at another amount). The provision's own Start_Date /
                End_Date / amount is the first period; a period without an end runs until the next
                one starts. Each month uses the amount of the period it falls in.
    replacement {"on": true, "positions": ["LH", "RH"]} the lessor brings a replacement engine
                instead of a shop visit: from Start_Date to End_Date a projected shop visit of
                that engine gives no claim — MR keeps accruing and the reserve builds up.
  Each installation gives a segment from max(install (+ days), Start_Date, delivery) to
  min(removal, End_Date, redelivery) — both inclusive. Without a removal date the spare is
  still on wing: the segment runs to the end of the provision / lease. Months are prorated by
  days (days in the segment / days in the month).
* ``OTHER`` — a free-text clause kept with the lease (no calculation).
"""
from __future__ import annotations

import json
import math

import pandas as pd

PROVISION_TYPES = {"RENT_REDUCTION": "Rent reduction — spare engine / APU installed", "OTHER": "Other provision"}
POSITIONS = ("LH", "RH", "APU")


def _s(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return str(v).strip()


def _d(v):
    if _s(v) == "":
        return None
    t = pd.to_datetime(v, errors="coerce", dayfirst=isinstance(v, str) and "/" in v)
    return None if pd.isna(t) else pd.Timestamp(t).normalize()


def _f(v):
    try:
        x = float(str(v).replace(",", ".")) if _s(v) != "" else None
    except ValueError:
        return None
    return None if x is None or math.isnan(x) else x


def params(v) -> dict:
    if isinstance(v, dict):
        return dict(v)
    try:
        p = json.loads(v) if _s(v) else {}
    except ValueError:
        p = {}
    return p if isinstance(p, dict) else {}


def norm_position(v, kind: str = "") -> str:
    """'1', '#1', 'Left', 'LH ENG', 'Pos 1' → LH; '2' / right → RH; APU → APU."""
    s = _s(v).upper().replace("#", "").replace("POS", "").replace("ENGINE", "").replace("ENG", "").strip()
    if "APU" in s or kind.upper() == "APU":
        return "APU"
    if s in ("1", "L", "LH", "LEFT", "NO 1", "NO.1", "1L") or s.startswith("LEFT") or s.startswith("LH"):
        return "LH"
    if s in ("2", "R", "RH", "RIGHT", "NO 2", "NO.2", "2R") or s.startswith("RIGHT") or s.startswith("RH"):
        return "RH"
    return s


def _records(ds, name) -> list[dict]:
    try:
        df = ds.get(name) if hasattr(ds, "get") else (ds or {}).get(name)
    except Exception:
        df = None
    if df is None:
        return []
    if isinstance(df, list):
        return df
    if not isinstance(df, pd.DataFrame) or df.empty:
        return []
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df.to_dict("records")


def terms(p: dict) -> list[dict]:
    """The periods of a rent reduction, in date order: [{start, end, basis, amount, percent, label}].
    A period without an end stops the day before the next one starts."""
    pr = p["params"]
    basis = pr.get("basis") or "amount"
    out = [{"start": p.get("start_own", p["start"]), "end": p.get("end_own", p["end"]), "basis": basis,
            "amount": _f(pr.get("amount")), "percent": _f(pr.get("percent")), "label": "Original"}]
    for i, x in enumerate(pr.get("periods") or [], start=1):
        if not isinstance(x, dict) or _d(x.get("from")) is None:
            continue
        out.append({"start": _d(x.get("from")), "end": _d(x.get("to")), "basis": x.get("basis") or basis,
                    "amount": _f(x.get("amount")), "percent": _f(x.get("percent")),
                    "label": _s(x.get("note")) or f"Amendment {i}"})
    out.sort(key=lambda t: (t["start"] is not None, t["start"] or pd.Timestamp.min))
    for a, b in zip(out, out[1:]):
        if b["start"] is not None and (a["end"] is None or a["end"] >= b["start"]):
            a["end"] = b["start"] - pd.Timedelta(days=1)
    return out


def load(ds) -> dict:
    """{provisions, movements, spares: {unit_id: kind}} from a Dataset / {sheet: DataFrame | rows}."""
    provs = []
    for r in _records(ds, "Lease_Provisions"):
        lid, pid = _s(r.get("Lease_ID")), _s(r.get("Provision_ID"))
        if not lid or not pid:
            continue
        p = {"lease_id": lid, "provision_id": pid, "type": _s(r.get("Type")).upper() or "OTHER",
             "start": _d(r.get("Start_Date")), "end": _d(r.get("End_Date")),
             "params": params(r.get("Params")), "notes": _s(r.get("Notes"))}
        if p["params"].get("periods"):
            # the provision spans all its periods (an amendment extends it)
            p["start_own"], p["end_own"] = p["start"], p["end"]
            ts = terms(p)
            p["start"] = min((t["start"] for t in ts if t["start"] is not None), default=p["start"])
            p["end"] = None if any(t["end"] is None for t in ts[-1:]) else max(t["end"] for t in ts if t["end"] is not None)
        provs.append(p)
    spares: dict[str, str] = {}
    engines: dict[str, dict[str, str]] = {}        # tail → {LH: ESN, RH: ESN, APU: S/N}
    for r in _records(ds, "Fleet"):
        if _s(r.get("Tail")):
            engines[_s(r.get("Tail"))] = {k: _s(r.get(c)) for k, c in (("LH", "LHENG_ESN"), ("RH", "RHENG_ESN"), ("APU", "APU_SN")) if _s(r.get(c))}
        k = _s(r.get("Asset_Kind")).lower()
        if k and k != "aircraft" and _s(r.get("Tail")):
            spares[_s(r.get("Tail"))] = "APU" if "apu" in k else "ENGINE"
    kinds = {_s(r.get("Component_ID")): _s(r.get("Unit_Kind")).upper() for r in _records(ds, "Components")}
    known = set(spares) | {k for k, v in kinds.items() if k and v in ("ENGINE", "APU")}
    for e in engines.values():
        known |= set(e.values())
    moves = []
    for r in _records(ds, "Unit_Movements"):
        uid, tail, on = _s(r.get("Unit_ID")), _s(r.get("Tail")), _d(r.get("Installed_Date"))
        if not uid or not tail or on is None:
            continue
        kind = spares.get(uid) or kinds.get(uid) or ""
        notes = _s(r.get("Notes"))
        moves.append({"unit_id": uid, "tail": tail, "position": norm_position(r.get("Position"), kind),
                      # "installed before …": on wing before the first record of the file — the date
                      # is not known, so the reduction runs from the provision's start
                      "installed": None if notes.lower().startswith("installed before") else on,
                      "installed_shown": on,
                      "removed": _d(r.get("Removed_Date")), "notes": notes})
    return {"provisions": provs, "movements": moves, "spares": spares, "engines": engines, "known": known}


def tail_code(t) -> str:
    t = _s(t).upper()
    return t.rsplit("-", 1)[-1] if "-" in t else t


def replaced(data: dict, lease: dict) -> list[dict]:
    """Engines the lessor replaces instead of a shop visit: [{unit_id, position, start, end}]."""
    out = []
    eng = (data.get("engines") or {}).get(lease.get("asset_id"), {})
    for p in data["provisions"]:
        if p["lease_id"] != lease.get("lease_id"):
            continue
        rp = p["params"].get("replacement") or {}
        if not rp.get("on"):
            continue
        for pos in rp.get("positions") or ["LH", "RH"]:
            uid = eng.get(norm_position(pos))
            if uid:
                out.append({"unit_id": uid, "position": norm_position(pos), "start": p["start"], "end": p["end"],
                            "provision_id": p["provision_id"]})
    return out


def is_replaced(data: dict | None, lease: dict, uid: str, month) -> dict | None:
    if not data:
        return None
    for r in replaced(data, lease):
        if r["unit_id"] == uid and (r["start"] is None or month >= r["start"].replace(day=1)) \
                and (r["end"] is None or month <= r["end"]):
            return r
    return None


def segments(data: dict, lease: dict) -> list[dict]:
    """Rent-reduction segments of one lease: {provision_id, unit_id, position, installed,
    removed, start, end (None = open), basis, amount, percent, open}."""
    out = []
    tail = lease.get("asset_id")
    lo, hi = lease.get("delivery"), lease.get("redelivery")
    for p in data["provisions"]:
        if p["lease_id"] != lease.get("lease_id") or p["type"] != "RENT_REDUCTION":
            continue
        pr = p["params"]
        pos = {norm_position(x) for x in (pr.get("positions") or POSITIONS)}
        chosen = {_s(x) for x in (pr.get("spares") or []) if _s(x)}
        days = int(_f(pr.get("days")) or 0) if pr.get("start_rule") == "days_after" else 0
        ts = terms(p)
        own = set((data.get("engines") or {}).get(tail, {}).values())
        known = data.get("known") or set(data["spares"])
        for t in ts:
            for m in data["movements"]:
                if m["tail"] != tail and tail_code(m["tail"]) != tail_code(tail):
                    continue
                if chosen and m["unit_id"] not in chosen:
                    continue
                if not chosen and (m["unit_id"] not in known or m["unit_id"] in own):
                    continue
                if m["position"] and m["position"] not in pos:
                    continue
                start = (m["installed"] + pd.Timedelta(days=days)) if m["installed"] is not None else None
                for b in (t["start"], lo):
                    if b is not None and (start is None or b > start):
                        start = b
                if start is None:
                    continue
                ends = [x for x in (m["removed"], t["end"], hi) if x is not None]
                end = min(ends) if ends else None
                if end is not None and start > end:
                    continue
                out.append({"provision_id": p["provision_id"], "unit_id": m["unit_id"], "position": m["position"],
                            "installed": m["installed"] or m["installed_shown"], "removed": m["removed"], "start": start, "end": end,
                            "open": m["removed"] is None and t["end"] is None, "basis": t["basis"],
                            "amount": t["amount"], "percent": t["percent"],
                            "period": t["label"] if len(ts) > 1 else "",
                            "settlement": "end_of_lease" if pr.get("settlement") == "end_of_lease" else "monthly"})
    return sorted(out, key=lambda s: (s["start"], s["unit_id"]))


def monthly(seg: dict, until=None):
    """(month start, fraction of the month) for every month the segment covers."""
    end = seg["end"] if seg["end"] is not None else until
    if end is None:
        return []
    m = seg["start"].replace(day=1)
    out = []
    while m <= end:
        dim = m.days_in_month
        a = max(m, seg["start"])
        b = min(m + pd.offsets.MonthEnd(0), end)
        if b >= a:
            out.append((m, ((b - a).days + 1) / dim))
        m = m + pd.DateOffset(months=1)
    return out


def reduction_lines(seg: dict, rent_by_month: dict, until, currency: str) -> list[dict]:
    """[{month, amount (negative), units (fraction), rate, note}] for one segment."""
    out = []
    for m, frac in monthly(seg, until):
        if seg["basis"] == "percent":
            rent = rent_by_month.get(m)
            if rent is None or seg["percent"] is None:
                continue
            per_month = rent * seg["percent"] / 100.0
        else:
            if seg["amount"] is None:
                continue
            per_month = seg["amount"]
        out.append({"month": m, "amount": -round(per_month * frac, 2), "units": frac, "rate": per_month,
                    "note": f"rent reduction: spare {seg['unit_id']} on {seg['position'] or 'wing'} since "
                            f"{seg['installed']:%Y-%m-%d}" + ("" if frac == 1 else " (prorated)")})
    return out
