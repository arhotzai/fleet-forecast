"""Add an asset (Lease Manager, PLAN_20261218_FULL.md §1): an aircraft with its engines / APU, or a spare
engine / APU, saved in ONE change — Fleet, Components, Unit_Movements (installations) and, when the user
enters it, the current status (Unit_Status). Pure functions over plain table rows; ``ValueError`` carries
the user-facing text of a refused request (400). All numbers in tests are fictional.

Body (POST /db/assets)
* aircraft: {tail, msn?, type?, family?, delivery?, manufacture_date?, owner?, operator?}
* units: [{position LH | RH | APU, serial, type?, thrust?, tsn?, csn?, installed? (default delivery),
  status?}] — each unit may carry the status block.
* spare: {serial, kind ENGINE | APU (default ENGINE), type?, thrust?, manufacture_date?, owner?,
  location?, status?} (or ``true`` with the unit in units[0] and location / status at the top level).
* location: {kind ground | installed | shop | leased_out, tail?, position?, since?, place?, shop?, sent?,
  back?, lessee?, until?}
* status: {tsn?, csn?, as_of?, last_sv?: {event?, date?, tsn?, csn?}, llp_limiting_remaining?, apu_hours?,
  apu_cycles?} → one Unit_Status row per event of the unit's type in the Events list (TSN / CSN as of the
  date; the last shop visit on its event's row). Entered by the user, so projections can start.

Where things go (no schema change): the spare's location, thrust, manufacture date and the status figures
that have no Unit_Status column (LLP limiting cycles remaining, APU hours / cycles) are extra Components
columns: Thrust, Location, Location_Place, Location_Since, Shop, Shop_Sent, Shop_Back, Lessee, Lease_Until,
LLP_Limiting_Remaining, APU_Hours, APU_Cycles, TSN, CSN, TSN_CSN_As_Of.
"""
from __future__ import annotations

import pandas as pd

from fleet_erp.financial import labels as L

POS_COL = {"LH": "LHENG_ESN", "RH": "RHENG_ESN", "APU": "APU_SN"}
LOCATIONS = ("ground", "installed", "shop", "leased_out")


def txt(v) -> str:
    return L._s(v)


def day(v) -> str | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        t = pd.Timestamp(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(t) else t.strftime("%Y-%m-%d")


def nice(d) -> str:
    return pd.Timestamp(d).strftime("%d %b %Y").lstrip("0")


def _num(v, what: str):
    if v in (None, ""):
        return None
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        raise ValueError(f"{what} must be a number.")


def _date(v, what: str):
    if v in (None, ""):
        return None
    d = day(v)
    if d is None:
        raise ValueError(f"{what} must be a date (YYYY-MM-DD).")
    return d


def _norm_pos(v) -> str:
    from fleet_erp.financial.provisions import norm_position
    return norm_position(v)


# ───────────────────────── installations ─────────────────────────

def movement_error(row: dict, others: list[dict]) -> str | None:
    """None when an installation row is consistent, else the text: the unit fitted elsewhere on
    overlapping dates; TSN / CSN at removal below TSN / CSN at installation; removal before installation."""
    u = txt(row.get("Unit_ID"))
    a, b = day(row.get("Installed_Date")), day(row.get("Removed_Date"))
    if not u or not a:
        return None
    if b and b < a:
        return f"{u}: the removal date ({nice(b)}) is before the installation date ({nice(a)})."
    for col_i, col_r, w in (("Installed_TSN", "Removed_TSN", "TSN"), ("Installed_CSN", "Removed_CSN", "CSN")):
        try:
            lo, hi = float(row.get(col_i)), float(row.get(col_r))
        except (TypeError, ValueError):
            continue
        if lo == lo and hi == hi and hi < lo:
            return f"{u}: {w} at removal ({hi:,.0f}) is below {w} at installation ({lo:,.0f})."
    for m in others or []:
        if txt(m.get("Unit_ID")).upper() != u.upper():
            continue
        ma, mb = day(m.get("Installed_Date")), day(m.get("Removed_Date"))
        if not ma:
            continue
        if a <= (mb or "9999-12-31") and ma <= (b or "9999-12-31"):
            p = _norm_pos(m.get("Position"))
            where = f"{txt(m.get('Tail')) or 'another aircraft'}{f' ({p})' if p else ''}"
            until = f" to {nice(mb)}" if mb else ""
            return (f"{u} is fitted on {where} from {nice(ma)}{until} — those dates overlap. Enter its removal "
                    "there first, or pick other dates.")
    return None


# ───────────────────────── status ─────────────────────────

def _catalogue_events(t: dict, kind: str, utype: str) -> list[dict]:
    u = txt(utype).upper()
    out = []
    for e in t.get("Events") or []:
        if txt(e.get("Unit_Kind")).upper() != kind:
            continue
        et = txt(e.get("Unit_Type")).upper()
        if u and et and not (et == u or u.startswith(et) or et.startswith(u)):
            continue
        if not txt(e.get("Event_ID")) or any(txt(x.get("Event_ID")) == txt(e.get("Event_ID")) for x in out):
            continue
        out.append(e)
    return out


def status_rows(serial: str, kind: str, utype: str, st: dict | None, t: dict, need: list) -> tuple[list[dict], dict]:
    """(Unit_Status rows, extra Components columns) of a status block. Adds still-needed items."""
    if not isinstance(st, dict) or not any(v not in (None, "", {}) for v in st.values()):
        need.append({"code": "status", "unit": serial, "tab": "Engines & APU",
                     "text": f"Current status of {serial} (TSN / CSN / last shop visit)."})
        return [], {}
    tsn, csn = _num(st.get("tsn"), "status.tsn"), _num(st.get("csn"), "status.csn")
    ah, ac = _num(st.get("apu_hours"), "status.apu_hours"), _num(st.get("apu_cycles"), "status.apu_cycles")
    if kind == "APU":
        tsn = tsn if tsn is not None else ah
        csn = csn if csn is not None else ac
    as_of = _date(st.get("as_of"), "status.as_of")
    if (tsn is not None or csn is not None) and not as_of:
        raise ValueError(f"Status of {serial}: enter the date of the TSN / CSN (as_of).")
    lsv = st.get("last_sv") if isinstance(st.get("last_sv"), dict) else {}
    lsv_d = _date(lsv.get("date"), "status.last_sv.date")
    lsv_t, lsv_c = _num(lsv.get("tsn"), "status.last_sv.tsn"), _num(lsv.get("csn"), "status.last_sv.csn")
    lsv_e = txt(lsv.get("event")).upper()
    for w, at_sv, now in (("TSN", lsv_t, tsn), ("CSN", lsv_c, csn)):
        if at_sv is not None and now is not None and at_sv > now:
            raise ValueError(f"Status of {serial}: {w} at the last shop visit ({at_sv:,.0f}) is above {w} now ({now:,.0f}).")
    llp_rem = _num(st.get("llp_limiting_remaining"), "status.llp_limiting_remaining")
    extra = {k: v for k, v in (("TSN", tsn), ("CSN", csn), ("TSN_CSN_As_Of", as_of), ("LLP_Limiting_Remaining", llp_rem),
                                ("APU_Hours", ah), ("APU_Cycles", ac)) if v is not None}
    evs = _catalogue_events(t, kind, utype)
    if not evs:
        need.append({"code": "status", "unit": serial, "tab": "Engines & APU",
                     "text": f"Status of {serial} is kept on the unit: the Events list has no events for "
                             f"{utype or 'its type'} — add them to start its projection."})
        return [], extra
    if lsv_e and not any(txt(e.get("Event_ID")).upper() == lsv_e for e in evs):
        raise ValueError(f"Status of {serial}: {lsv_e} is not an event of {utype or kind} "
                         f"({', '.join(txt(e.get('Event_ID')) for e in evs)}).")
    if lsv_d and not lsv_e and len(evs) > 1:
        raise ValueError(f"Status of {serial}: say which event the last shop visit was "
                         f"({', '.join(txt(e.get('Event_ID')) for e in evs)}).")
    rows = []
    for e in evs:
        eid = txt(e.get("Event_ID"))
        r = {"Unit_ID": serial, "Event_ID": eid, "Driver": txt(e.get("Driver")) or None}
        if tsn is not None or csn is not None:
            r.update({"TSN": tsn, "CSN": csn, "TSN_CSN_As_Of": as_of})
        if lsv_d and (eid.upper() == lsv_e or len(evs) == 1):
            r.update({"Last_SV_Date": lsv_d, "TSN_At_LSV": lsv_t, "CSN_At_LSV": lsv_c})
        rows.append(r)
    return rows, extra


# ───────────────────────── the plan ─────────────────────────

def plan_assets(body: dict, t: dict) -> dict:
    """Rows of Add an asset → {"upserts": {sheet: [rows]}, "summary": {...}, "still_needed": [...]}."""
    if not isinstance(body, dict):
        raise ValueError("Send the asset form.")
    ups: dict[str, list[dict]] = {}
    add = lambda sheet, row: ups.setdefault(sheet, []).append(row)      # noqa: E731
    need: list[dict] = []
    moves: list[dict] = []
    spare = body.get("spare")
    units_in = [u for u in body.get("units") or [] if isinstance(u, dict)]
    fleet_tails = {txt(r.get("Tail")).upper() for r in t.get("Fleet") or []}
    comps = {txt(r.get("Component_ID")).upper(): r for r in t.get("Components") or []}
    summary: dict = {"kind": None, "tail": None, "units": [], "status_rows": 0, "texts": []}

    if spare:
        sp = dict(spare) if isinstance(spare, dict) else dict(units_in[0] if units_in else {})
        if not isinstance(spare, dict):
            for k in ("location", "status"):
                sp.setdefault(k, body.get(k))
        sn = txt(sp.get("serial"))
        if not sn:
            raise ValueError("Enter the serial of the spare.")
        kind = txt(sp.get("kind") or ("APU" if _norm_pos(sp.get("position")) == "APU" else "ENGINE")).upper()
        if kind not in ("ENGINE", "APU"):
            raise ValueError("kind must be ENGINE or APU.")
        if sn.upper() in fleet_tails:
            raise ValueError(f"{sn} is already in Fleet.")
        utype = txt(sp.get("type"))
        loc = sp.get("location") if isinstance(sp.get("location"), dict) else {"kind": "ground"}
        lk = txt(loc.get("kind") or "ground").lower()
        if lk not in LOCATIONS:
            raise ValueError("location.kind must be ground, installed, shop or leased_out.")
        add("Fleet", {"Tail": sn, "Asset_Kind": "APU" if kind == "APU" else "Spare Engine", "Status": "SPARE",
                      "Manufacture_Date": _date(sp.get("manufacture_date"), "manufacture_date"),
                      "Owner": txt(sp.get("owner")) or None, "Leased_Owned": txt(sp.get("leased_owned")) or None})
        comp = {"Component_ID": sn, "Unit_Kind": kind, "Unit_Type": utype or None, "Installed_On_Tail": None,
                "Position": None, "Location": lk}
        if txt(sp.get("thrust")):
            comp["Thrust"] = txt(sp.get("thrust"))
        if lk == "installed":
            tail, pos = txt(loc.get("tail")), _norm_pos(loc.get("position"))
            since = _date(loc.get("since"), "location.since")
            if not tail or pos not in POS_COL or not since:
                raise ValueError("Installed: enter the aircraft, the position (LH, RH or APU) and the date (since).")
            if (pos == "APU") != (kind == "APU"):
                raise ValueError(f"A{'n APU' if kind == 'APU' else 'n engine'} cannot be fitted at {pos}.")
            moves.append({"Unit_ID": sn, "Tail": tail, "Position": pos, "Installed_Date": since, "Removed_Date": None,
                          "Installed_TSN": _num((sp.get("status") or {}).get("tsn"), "status.tsn")
                          if day((sp.get("status") or {}).get("as_of")) == since else None,
                          "Installed_CSN": _num((sp.get("status") or {}).get("csn"), "status.csn")
                          if day((sp.get("status") or {}).get("as_of")) == since else None,
                          "Notes": "Added with the spare"})
            comp.update(Installed_On_Tail=tail, Position=pos, Location_Since=since)
            where = f"fitted on {tail} {pos} since {nice(since)}"
        elif lk == "shop":
            comp.update(Shop=txt(loc.get("shop")) or None, Shop_Sent=_date(loc.get("sent"), "location.sent"),
                        Shop_Back=_date(loc.get("back"), "location.back"))
            if comp["Shop_Sent"] and comp["Shop_Back"] and comp["Shop_Back"] < comp["Shop_Sent"]:
                raise ValueError("Shop: the return date is before the date sent.")
            where = f"in the shop{' at ' + comp['Shop'] if comp['Shop'] else ''}"
        elif lk == "leased_out":
            comp.update(Lessee=txt(loc.get("lessee")) or None, Lease_Until=_date(loc.get("until"), "location.until"),
                        Location_Since=_date(loc.get("since"), "location.since"))
            if not comp["Lessee"]:
                raise ValueError("Leased out: enter the lessee.")
            where = f"leased out to {comp['Lessee']}"
            need.append({"code": "lease", "unit": sn, "tab": "Lease Manager",
                         "text": f"Lease of {sn} to {comp['Lessee']} (dates, rent and rates)."})
        else:
            comp.update(Location_Place=txt(loc.get("place")) or None,
                        Location_Since=_date(loc.get("since"), "location.since"))
            where = f"on the ground{' at ' + comp['Location_Place'] if comp['Location_Place'] else ''}"
        st_rows, extra = status_rows(sn, kind, utype, sp.get("status"), t, need)
        comp.update(extra)
        add("Components", comp)
        for r in st_rows:
            add("Unit_Status", r)
        summary.update(kind="APU" if kind == "APU" else "Spare Engine", tail=sn,
                       units=[{"serial": sn, "kind": kind, "type": utype or None, "position": None}])
        summary["texts"].append(f"Spare {'APU' if kind == 'APU' else 'engine'} {sn}{' · ' + utype if utype else ''}, {where}.")
        if kind == "ENGINE":
            _llp_need(sn, t, need)
    else:
        ac = body.get("aircraft") if isinstance(body.get("aircraft"), dict) else None
        if ac is None:
            raise ValueError("Enter the aircraft (tail …), or send spare for a spare engine / APU.")
        tail = txt(ac.get("tail"))
        if not tail:
            raise ValueError("Enter the tail.")
        if tail.upper() in fleet_tails:
            raise ValueError(f"{tail} is already in Fleet.")
        dlv = _date(ac.get("delivery"), "aircraft.delivery")
        fam = txt(ac.get("family")) or txt(ac.get("type"))
        fl = {"Tail": tail, "Asset_Kind": "Aircraft", "Status": "ACTIVE", "MSN": ac.get("msn") if ac.get("msn") not in ("",) else None,
              "Aircraft_Family": fam or None, "Delivery_Date": dlv,
              "Manufacture_Date": _date(ac.get("manufacture_date"), "aircraft.manufacture_date"),
              "Owner": txt(ac.get("owner")) or None, "Operator": txt(ac.get("operator")) or None}
        if txt(ac.get("type")):
            fl["Aircraft_Type"] = txt(ac.get("type"))
        seen_pos, seen_sn = set(), set()
        for u in units_in:
            pos, sn = _norm_pos(u.get("position")), txt(u.get("serial"))
            if pos not in POS_COL:
                raise ValueError("Each unit needs a position LH, RH or APU.")
            if not sn:
                raise ValueError(f"Enter the {pos} serial.")
            if pos in seen_pos:
                raise ValueError(f"Two units at {pos}.")
            if sn.upper() in seen_sn:
                raise ValueError(f"{sn} is entered twice.")
            seen_pos.add(pos)
            seen_sn.add(sn.upper())
            kind = "APU" if pos == "APU" else "ENGINE"
            inst = _date(u.get("installed"), f"{pos} installed") or dlv
            if not inst:
                raise ValueError(f"{sn}: enter the installation date (or the aircraft delivery).")
            fl[POS_COL[pos]] = sn
            utype = txt(u.get("type"))
            old = comps.get(sn.upper())
            comp = {"Component_ID": sn, "Unit_Kind": kind, "Installed_On_Tail": tail, "Position": pos}
            if utype or old is None:
                comp["Unit_Type"] = utype or None
            if txt(u.get("thrust")):
                comp["Thrust"] = txt(u.get("thrust"))
            moves.append({"Unit_ID": sn, "Tail": tail, "Position": pos, "Installed_Date": inst, "Removed_Date": None,
                          "Installed_TSN": _num(u.get("tsn"), f"{sn} tsn"), "Installed_CSN": _num(u.get("csn"), f"{sn} csn"),
                          "Notes": "Added with the aircraft"})
            st_rows, extra = status_rows(sn, kind, utype or txt((old or {}).get("Unit_Type")), u.get("status"), t, need)
            comp.update(extra)
            add("Components", comp)
            for r in st_rows:
                add("Unit_Status", r)
            summary["units"].append({"serial": sn, "kind": kind, "type": utype or None, "position": pos, "installed": inst})
            if kind == "ENGINE":
                _llp_need(sn, t, need)
        add("Fleet", fl)
        summary.update(kind="Aircraft", tail=tail)
        parts = [f"{x['position']} {x['serial']}" for x in summary["units"]]
        summary["texts"].append(f"Aircraft {tail}{' · ' + fam if fam else ''}" + (f": {', '.join(parts)}." if parts else "."))
        if not units_in:
            need.append({"code": "units", "tab": "Engines & APU", "text": f"Engines and APU of {tail}."})
        need.append({"code": "lease", "tab": "Lease Manager", "text": f"Lease and rates of {tail}."})
        need.append({"code": "utilisation", "tab": "Utilisation", "text": f"Monthly utilisation of {tail}."})
    # installations: never a unit fitted elsewhere on overlapping dates
    existing = list(t.get("Unit_Movements") or [])
    for m in moves:
        err = movement_error(m, existing)
        if err:
            raise ValueError(err)
        existing.append(m)
        add("Unit_Movements", m)
    summary["status_rows"] = len(ups.get("Unit_Status", []))
    summary["texts"] += [f"{len(moves)} installation(s), {summary['status_rows']} status row(s)."]
    return {"upserts": ups, "summary": summary, "still_needed": need}


def _llp_need(sn: str, t: dict, need: list) -> None:
    if not any(txt(r.get("Unit_ID")).upper() == sn.upper() for r in t.get("LLP_Registry") or []):
        need.append({"code": "llps", "unit": sn, "tab": "Engines & APU", "text": f"LLPs of {sn} (part, limit, cycles)."})
