"""Engine / APU replacement, balance carry and the "balances belong to a rate" check
(docs/finance/PLAN_20261218_FULL.md §1, docs/finance/unit_replacement_and_payment_type.md).

Pure functions over plain table rows (the store's ``table_get`` rows; ``_key`` is ignored). They build
the rows ONE change writes; ``ValueError`` carries the user-facing text of a refused request (400).

Rules
* The removed unit's rate(s) end on the removal date (Lease_Events ``Rate_End_Date``); the installed
  unit's rate(s) are charged from the installation date (``Charge_From_Date``): a copy of the removed
  unit's rate (same rate, same escalation — it continues at the same level) or a new rate.
* An all-units rate (blank Unit_ID) of the replaced unit's kind becomes one rate per unit (the units it
  covers now, the installed one): balances never move to another unit by themselves.
* A unit that comes back to the lease takes its own rate and balance again (the days it was away are
  ``paused``).
* Balances: by default the removed unit's balance stays with it (claimable). ``carry`` moves it to the
  installed unit on the date (two MR_Opening_Balances rows: 0 for the removed unit, the amount for the
  installed one); ``close`` pays it out (one MR_Ledger Claim, the cash line) and leaves 0;
  ``opening`` = an entered opening balance of the installed unit.
"""
from __future__ import annotations

import json

import pandas as pd

from fleet_erp.financial import labels as L

POS_COL = {"LH": "LHENG_ESN", "RH": "RHENG_ESN", "APU": "APU_SN"}
RATE_MODES = ("same", "new")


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
    """15 Mar 2027."""
    return pd.Timestamp(d).strftime("%d %b %Y").lstrip("0")


def money(x) -> str:
    return f"{float(x):,.2f}"


def norm_pos(v) -> str:
    from fleet_erp.financial.provisions import norm_position
    return norm_position(v)


def _clean(r: dict) -> dict:
    return {k: v for k, v in (r or {}).items() if not str(k).startswith("_")}


def _params(v) -> dict:
    if isinstance(v, dict):
        return dict(v)
    try:
        p = json.loads(v) if isinstance(v, str) and v.strip() else {}
    except ValueError:
        p = {}
    return p if isinstance(p, dict) else {}


def _covers(r) -> bool:
    return bool(_params(r.get("Params")).get("covers"))


def _same_lease(r, lid) -> bool:
    return txt(r.get("Lease_ID")) == txt(lid)


def lease_row(t: dict, lease_id: str) -> dict | None:
    return next((r for r in t.get("Leases") or [] if _same_lease(r, lease_id)), None)


def _kind_of_pos(pos: str) -> str:
    return "APU" if pos == "APU" else "ENGINE"


# ───────────────────────── which (event, unit) is a rate of the lease ─────────────────────────

def rate_keys(lease_id: str, t: dict) -> list[dict]:
    """Every (event, unit) a balance / claim of the lease may be entered on: each Lease_Events row (one per
    event / unit), and the units an all-units row covers (now, or installed on the asset at some time)."""
    lease = lease_row(t, lease_id)
    rows = [r for r in t.get("Lease_Events") or [] if _same_lease(r, lease_id)]
    pos = L.positions(t.get("Fleet") or [], t.get("Components") or [])
    out, seen = [], set()

    def add(e, u, lab):
        if (e, u) not in seen:
            seen.add((e, u))
            out.append({"event_id": e, "unit_id": u or None, "label": lab})
    for r in rows:
        e, u = txt(r.get("Event_ID")), txt(r.get("Unit_ID"))
        if u:
            add(e, u, L.rate_label(e, u, pos))
    for r in rows:
        e, u = txt(r.get("Event_ID")), txt(r.get("Unit_ID"))
        if u:
            continue
        add(e, "", L.label_for_row(r, lease, rows, t.get("Fleet") or [], t.get("Components") or [],
                                   t.get("Events") or [], pos))
        if lease is None or _covers(r):
            continue
        cov, others = L.covered_now(lease, e, rows, t.get("Fleet") or [], t.get("Components") or [], t.get("Events") or [])
        own = {txt(x.get("Unit_ID")) for x in rows if txt(x.get("Event_ID")) == e and txt(x.get("Unit_ID"))}
        asset = txt(lease.get("Asset_ID"))
        kind = L.event_kind(e, t.get("Events") or [])
        ever = [txt(m.get("Unit_ID")) for m in t.get("Unit_Movements") or []
                if txt(m.get("Tail")) == asset and txt(m.get("Unit_ID"))
                and (kind != "APU" or norm_pos(m.get("Position")) == "APU")
                and (kind != "ENGINE" or norm_pos(m.get("Position")) in ("LH", "RH"))]
        for u2 in list(cov) + [x for x in ever if kind in ("ENGINE", "APU")]:
            if u2 and u2 not in own:
                add(e, u2, L.rate_label(e, None, pos, covered=[u2], others=others))
    return out


def check_rate_key(lease_id: str, event_id, unit_id, t: dict, what: str = "balance") -> str | None:
    """None when (event, unit) is one of the lease's rates, else the text to show (400)."""
    e, u = txt(event_id), txt(unit_id)
    keys = rate_keys(lease_id, t)
    if not e:
        return "Pick the rate (event) of the " + what + "."
    if any(k["event_id"] == e and txt(k["unit_id"]) == u for k in keys):
        return None
    name = f"{e}{' ' + u if u else ''}"
    if not keys:
        return f"Lease {lease_id} has no rate yet — add the rate first, then its {what}."
    labels = ", ".join(dict.fromkeys(k["label"] for k in keys))
    return f"{name} is not a rate of lease {lease_id}. Pick one of its rates: {labels}."


# ───────────────────────── engine / APU replacement ─────────────────────────

def current_unit(tail: str, pos: str, t: dict):
    """(unit, open Unit_Movements row or None) fitted at a position now."""
    open_ = [m for m in t.get("Unit_Movements") or []
             if txt(m.get("Tail")) == tail and norm_pos(m.get("Position")) == pos and txt(m.get("Unit_ID"))
             and not day(m.get("Removed_Date"))]
    open_.sort(key=lambda m: day(m.get("Installed_Date")) or "")
    if open_:
        return txt(open_[-1].get("Unit_ID")), open_[-1]
    f = next((r for r in t.get("Fleet") or [] if txt(r.get("Tail")) == tail), None)
    u = txt((f or {}).get(POS_COL[pos]))
    return (u or None), None


def _rate_text(r: dict) -> str:
    basis = txt(r.get("Basis")) or "FH"
    if txt(r.get("Rate_Table_ID")):
        return f"{txt(r.get('Method')) or 'table'} {txt(r.get('Rate_Table_ID'))} per {basis}"
    rate = r.get("Rate")
    try:
        return f"{float(rate):,.2f} per {basis}"
    except (TypeError, ValueError):
        return f"per {basis}"


def unit_rates(lease_id: str, unit: str, pos: str, t: dict) -> list[dict]:
    """Rates charged on a unit of the lease: [{event_id, rows (all periods), all_units: bool}]. Its own rows,
    else the all-units rows of its kind (not combined rates)."""
    rows = [r for r in t.get("Lease_Events") or [] if _same_lease(r, lease_id)]
    kind = _kind_of_pos(pos)
    out: dict[str, dict] = {}
    for r in rows:
        if txt(r.get("Unit_ID")) == unit:
            out.setdefault(txt(r.get("Event_ID")), {"event_id": txt(r.get("Event_ID")), "rows": [], "all_units": False})["rows"].append(r)
    for r in rows:
        e = txt(r.get("Event_ID"))
        if txt(r.get("Unit_ID")) or _covers(r) or (e in out and not out[e]["all_units"]):
            continue
        if L.event_kind(e, t.get("Events") or []) != kind:
            continue
        out.setdefault(e, {"event_id": e, "rows": [], "all_units": True})["rows"].append(r)
    return sorted(out.values(), key=lambda x: x["event_id"])


def _new_rate_entries(body: dict) -> list[dict]:
    nr = body.get("new_rate")
    if nr is None:
        nr = body.get("new_rates")
    if nr is None:
        return []
    if isinstance(nr, dict) and ("tables" in nr or "links" in nr or "row" in nr):
        return [nr]
    if isinstance(nr, dict):                     # {event_id: rate}
        return [{**v, "event_id": k} for k, v in nr.items() if isinstance(v, dict)]
    if isinstance(nr, list):
        return [x for x in nr if isinstance(x, dict)]
    raise ValueError("new_rate must be the rate form (tables + links), or a list of them.")


def _as_list(v) -> list[dict]:
    if v in (None, False, "", []):
        return []
    if isinstance(v, dict):
        return [v]
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)]
    raise ValueError("opening_balance / close_balance must be {amount, date} (or a list of them).")


def plan_replacement(lease_id: str, body: dict, t: dict, today=None) -> dict:
    """Rows of one engine / APU replacement and its plain summary.

    → {"upserts": {sheet: [rows]}, "deletes": {sheet: [keys]}, "summary": {...}, "carry_needed":
    [{event_id, unit_id}] (balances the caller reads from the forecast at the removal date),
    "context": {...}}. Raises ValueError (text for the user)."""
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    lease = lease_row(t, lease_id)
    if lease is None:
        raise LookupError(f"Lease {lease_id} not found.")
    if txt(lease.get("Asset_Kind") or "AIRCRAFT").upper() not in ("AIRCRAFT", ""):
        raise ValueError("Replace engine / APU works on an aircraft lease.")
    tail = txt(lease.get("Asset_ID"))
    pos = norm_pos(body.get("position"))
    if pos not in POS_COL:
        raise ValueError("position must be LH, RH or APU.")
    inst = day(body.get("date"))
    if inst is None:
        raise ValueError("date must be the installation date (YYYY-MM-DD).")
    rem = day(body.get("removal_date")) or (pd.Timestamp(inst) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    if rem >= inst:
        raise ValueError("The removal date must be before the installation date.")
    dlv, rdl = day(lease.get("Delivery_Date")), day(lease.get("Redelivery_Date"))
    if dlv and inst < dlv or rdl and inst > rdl:
        raise ValueError(f"{nice(inst)} is outside lease {lease_id} ({nice(dlv) if dlv else '?'} to {nice(rdl) if rdl else '?'}).")
    old, mv = current_unit(tail, pos, t)
    want_old = txt(body.get("old_unit"))
    if old is None:
        raise ValueError(f"No unit fitted at {pos} on {tail}. Add the installation in Engines & APU first.")
    if want_old and want_old != old:
        raise ValueError(f"{want_old} is not fitted at {pos} on {tail} ({old} is).")
    new = txt(body.get("new_unit"))
    if not new:
        raise ValueError("Pick or type the new serial.")
    if new.upper() == old.upper():
        raise ValueError(f"{old} is already fitted there.")
    if mv is not None and day(mv.get("Installed_Date")) and inst <= day(mv.get("Installed_Date")):
        raise ValueError(f"Date must be after {old} was installed ({nice(day(mv.get('Installed_Date')))}).")
    for m in t.get("Unit_Movements") or []:
        if txt(m.get("Unit_ID")).upper() == new.upper() and (not day(m.get("Removed_Date")) or day(m.get("Removed_Date")) >= inst):
            p = norm_pos(m.get("Position"))
            raise ValueError(f"{new} is on {txt(m.get('Tail')) or 'another aircraft'}{f' ({p})' if p else ''} on that date.")
    mode = txt(body.get("rate_mode") or "same").lower()
    if mode not in RATE_MODES:
        raise ValueError('rate_mode must be "same" or "new".')
    entries = _new_rate_entries(body) if mode == "new" else []
    if mode == "new" and not entries:
        raise ValueError("New rate: fill in the rate form (rate or table, start date, escalation).")

    ups: dict[str, list[dict]] = {}
    dels: dict[str, list[dict]] = {}
    add = lambda sheet, row: ups.setdefault(sheet, []).append(row)        # noqa: E731
    drop = lambda sheet, key: dels.setdefault(sheet, []).append(key)      # noqa: E731

    # installations + Fleet
    tsn = lambda k: body.get(k) if body.get(k) not in ("", None) else None   # noqa: E731
    if mv is not None:
        add("Unit_Movements", {**_clean(mv), "Removed_Date": rem, "Removed_TSN": tsn("removed_tsn"),
                               "Removed_CSN": tsn("removed_csn")})
    add("Unit_Movements", {"Unit_ID": new, "Tail": tail, "Position": txt((mv or {}).get("Position")) or pos,
                           "Installed_Date": inst, "Removed_Date": None, "Installed_TSN": tsn("installed_tsn"),
                           "Installed_CSN": tsn("installed_csn"), "Notes": txt(body.get("notes")) or None})
    fleet_now = inst <= today.strftime("%Y-%m-%d")
    if fleet_now:
        add("Fleet", {"Tail": tail, POS_COL[pos]: new})

    # rates
    all_le = [r for r in t.get("Lease_Events") or [] if _same_lease(r, lease_id)]
    all_rh = [r for r in t.get("Rate_History") or [] if _same_lease(r, lease_id)]
    pos_map = L.positions(t.get("Fleet") or [], t.get("Components") or [])
    pos_map.setdefault(new, pos)
    pos_map.setdefault(old, pos)
    olds = unit_rates(lease_id, old, pos, t)
    by_event = {x["event_id"]: x for x in olds}
    new_by_event: dict[str, dict] = {}
    for x in entries:
        links = [ln for ln in (x.get("links") or ([{"sheet": "Lease_Events", "row": x["row"]}] if isinstance(x.get("row"), dict) else []))
                 if isinstance(ln, dict)]
        le = [dict(ln.get("row") or {}) for ln in links if txt(ln.get("sheet")) == "Lease_Events"]
        e = txt(x.get("event_id")) or next((txt(r.get("Event_ID")) for r in le if txt(r.get("Event_ID"))), "") \
            or (olds[0]["event_id"] if len(olds) == 1 else "")
        if not e:
            raise ValueError("New rate: say which event it is for (event_id).")
        if not le:
            raise ValueError(f"New rate {e}: the rate row (Lease_Events) is missing.")
        new_by_event[e] = {**x, "_le": le, "_links": links}
    rates_out = []
    new_unit_rows = []                                    # Lease_Events rows the installed unit will have
    for e in sorted(set(by_event) | set(new_by_event)):
        x = by_event.get(e)
        lab_old = L.rate_label(e, old, pos_map)
        lab_new = L.rate_label(e, new, pos_map)
        info = {"event_id": e, "old_label": lab_old if x else None, "new_label": lab_new, "old_end": rem if x else None,
                "new_from": inst, "mode": "new" if e in new_by_event else "same"}
        if x is not None:
            info["old_rate"] = _rate_text(x["rows"][0])
            if x["all_units"]:
                # the all-units rate becomes one rate per unit: the units it covers now keep it unchanged,
                # the removed one until the removal date
                cov, _o = L.covered_now(lease, e, all_le, t.get("Fleet") or [], t.get("Components") or [],
                                        t.get("Events") or [])
                others = [u for u in cov if u not in (old, new)]
                for r in x["rows"]:
                    drop("Lease_Events", _clean(r))
                    add("Lease_Events", {**_clean(r), "Unit_ID": old, "Rate_End_Date": rem})
                    for u in others:
                        add("Lease_Events", {**_clean(r), "Unit_ID": u})
                blank_rh = [h for h in all_rh if txt(h.get("Event_ID")) == e and not txt(h.get("Unit_ID"))]
                for h in blank_rh:
                    drop("Rate_History", _clean(h))
                    for u in [old] + others:
                        add("Rate_History", {**_clean(h), "Unit_ID": u})
                if cov == [old]:
                    # balances / ledger entered without a unit belonged to the removed unit (the only one covered)
                    for sheet in ("MR_Opening_Balances", "MR_Ledger"):
                        for b in t.get(sheet) or []:
                            if _same_lease(b, lease_id) and txt(b.get("Event_ID")) == e and not txt(b.get("Unit_ID")):
                                drop(sheet, _clean(b))
                                add(sheet, {**_clean(b), "Unit_ID": old})
                info["split"] = [old] + others
            else:
                for r in x["rows"]:
                    end = day(r.get("Rate_End_Date"))
                    add("Lease_Events", {**_clean(r), "Rate_End_Date": min(end, rem) if end else rem})
            src_rh = [h for h in all_rh if txt(h.get("Event_ID")) == e
                      and txt(h.get("Unit_ID")) == ("" if x["all_units"] else old)]
        else:
            src_rh = []
        back = [r for r in all_le if txt(r.get("Event_ID")) == e and txt(r.get("Unit_ID")) == new]
        if back:
            # the unit comes back: its own rate and balance continue; the days it was away are not charged
            if e in new_by_event:
                raise ValueError(f"{new} already has a {e} rate on this lease — it continues from {nice(inst)}. "
                                 "Change it in Rates.")
            for r in back:
                p = _params(r.get("Params"))
                end = day(r.get("Rate_End_Date"))
                if end and end < inst:
                    gap0 = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                    gap1 = (pd.Timestamp(inst) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                    if gap0 <= gap1:
                        p["paused"] = list(p.get("paused") or []) + [{"from": gap0, "to": gap1}]
                add("Lease_Events", {**_clean(r), "Rate_End_Date": None, "Params": json.dumps(p) if p else None})
                new_unit_rows.append(r)
            info["mode"] = "back"
            info["new_rate"] = _rate_text(back[0])
        elif e in new_by_event:
            nr = new_by_event[e]
            for r in nr["_le"]:
                row = {**r, "Lease_ID": lease_id, "Event_ID": e, "Unit_ID": new, "Charge_From_Date": inst,
                       "Rate_End_Date": None}
                if not day(row.get("Rate_Start_Date")):
                    row["Rate_Start_Date"] = inst
                if not txt(row.get("Payment_Type")):
                    row["Payment_Type"] = "MR"
                add("Lease_Events", row)
                new_unit_rows.append(row)
            for ln in nr["_links"]:
                if txt(ln.get("sheet")) == "Rate_History":
                    add("Rate_History", {**dict(ln.get("row") or {}), "Lease_ID": lease_id, "Event_ID": e, "Unit_ID": new})
            for tb in nr.get("tables") or []:
                tid = txt((tb or {}).get("table_id"))
                trows = (tb or {}).get("rows")
                if not tid or not isinstance(trows, list) or not trows:
                    raise ValueError(f"New rate {e}: rate table {tid or '?'} has no rows.")
                for old_t in t.get("Rate_Tables") or []:
                    if txt(old_t.get("Rate_Table_ID")) == tid:
                        drop("Rate_Tables", _clean(old_t))
                for tr in trows:
                    add("Rate_Tables", {**dict(tr), "Rate_Table_ID": tid})
            info["new_rate"] = _rate_text(new_unit_rows[-1])
        else:
            for r in x["rows"]:
                p = _params(r.get("Params"))
                for k in ("paused", "eol_paid_amount", "eol_paid_date"):
                    p.pop(k, None)
                row = {**_clean(r), "Unit_ID": new, "Charge_From_Date": inst, "Rate_End_Date": None,
                       "Params": json.dumps(p) if p else None}
                add("Lease_Events", row)
                new_unit_rows.append(row)
            for h in src_rh:
                add("Rate_History", {**_clean(h), "Unit_ID": new})
            info["new_rate"] = info.get("old_rate")
        rates_out.append(info)

    new_events = sorted({txt(r.get("Event_ID")) for r in new_unit_rows})
    old_events = sorted(by_event)
    currency = lambda e: next((txt(r.get("Currency")) for r in all_le if txt(r.get("Event_ID")) == e and txt(r.get("Currency"))),  # noqa: E731
                              txt(lease.get("Currency")) or None)

    def pick(item, events, what):
        e = txt(item.get("event_id"))
        if not e:
            if len(events) != 1:
                raise ValueError(f"{what}: say which rate (event_id) — {', '.join(events) or 'no rate'}.")
            e = events[0]
        if e not in events:
            raise ValueError(f"{what}: {e} is not a rate of {new if what == 'Opening balance' else old} on this lease.")
        return e

    def amount(item, what):
        try:
            return float(str(item.get("amount")).replace(",", ""))
        except (TypeError, ValueError):
            raise ValueError(f"{what}: amount must be a number.")

    opening = []
    for item in _as_list(body.get("opening_balance")):
        e = pick(item, new_events, "Opening balance")
        d = day(item.get("date")) or rem
        a = amount(item, "Opening balance")
        add("MR_Opening_Balances", {"Lease_ID": lease_id, "Event_ID": e, "Unit_ID": new, "As_Of_Date": d,
                                    "Balance": a, "Currency": currency(e), "Notes": f"Opening balance of {new} at installation"})
        opening.append({"event_id": e, "amount": a, "date": d})
    cb = body.get("carry_balance", False)
    if isinstance(cb, list):
        carry_events = [pick({"event_id": x}, old_events, "Carry") for x in cb]
    elif cb in (True, "true", "yes", "Yes", 1):
        carry_events = [e for e in old_events if e in new_events]
        if not carry_events:
            raise ValueError(f"Carry: {new} has none of {old}'s rates.")
    else:
        carry_events = []
    for e in carry_events:
        if e not in new_events:
            raise ValueError(f"Carry: {new} has no {e} rate to take the balance.")
        if any(o["event_id"] == e for o in opening):
            raise ValueError(f"Either carry {old}'s {e} balance or enter an opening balance, not both.")
    close = []
    for item in _as_list(body.get("close_balance")):
        e = pick(item, old_events, "Close balance")
        if e in carry_events:
            raise ValueError(f"Carry {old}'s {e} balance or close it, not both.")
        d = day(item.get("date")) or rem
        a = amount(item, "Close balance")
        if a < 0:
            raise ValueError("Close balance: the amount paid out cannot be negative.")
        add("MR_Ledger", {"Lease_ID": lease_id, "Event_ID": e, "Unit_ID": old, "Date": d, "Type": "Claim",
                          "Reference": f"CLOSE-{old}-{d}", "Amount": a, "Currency": currency(e),
                          "Notes": f"Balance of {old} closed at the replacement"})
        add("MR_Opening_Balances", {"Lease_ID": lease_id, "Event_ID": e, "Unit_ID": old, "As_Of_Date": d, "Balance": 0,
                                    "Currency": currency(e), "Notes": f"Balance of {old} closed ({money(a)} paid on {nice(d)})"})
        close.append({"event_id": e, "amount": a, "date": d})

    summary = {"lease_id": lease_id, "tail": tail, "position": pos, "old_unit": old, "new_unit": new,
               "removal_date": rem, "date": inst,
               "removed_tsn": tsn("removed_tsn"), "removed_csn": tsn("removed_csn"),
               "installed_tsn": tsn("installed_tsn"), "installed_csn": tsn("installed_csn"),
               "rate_mode": mode, "rates": rates_out, "opening_balance": opening, "carry_balance": bool(carry_events),
               "carry": [], "close_balance": close, "balances_stay": [], "fleet_updated": fleet_now}
    return {"upserts": ups, "deletes": dels, "summary": summary, "carry_events": carry_events,
            "context": {"currency": {e: currency(e) for e in set(old_events) | set(new_events)}}}


def add_carry(plan: dict, balances: dict[str, float]) -> None:
    """Rows of the carry, once the removed unit's balances at the removal date are known
    ({event_id: amount}): 0 for the removed unit, the amount for the installed one (both at the close of the
    removal date)."""
    s = plan["summary"]
    for e in plan["carry_events"]:
        a = balances.get(e)
        if a is None:
            raise ValueError(f"The {e} balance of {s['old_unit']} on {nice(s['removal_date'])} is not known — "
                             "open the database (or type the amount).")
        cur = plan["context"]["currency"].get(e)
        plan["upserts"].setdefault("MR_Opening_Balances", []).extend([
            {"Lease_ID": s["lease_id"], "Event_ID": e, "Unit_ID": s["old_unit"], "As_Of_Date": s["removal_date"],
             "Balance": 0, "Currency": cur, "Notes": f"Carried to {s['new_unit']} on {nice(s['date'])}"},
            {"Lease_ID": s["lease_id"], "Event_ID": e, "Unit_ID": s["new_unit"], "As_Of_Date": s["removal_date"],
             "Balance": round(float(a), 2), "Currency": cur, "Notes": f"Carried from {s['old_unit']} on {nice(s['date'])}"}])
        s["carry"].append({"event_id": e, "amount": round(float(a), 2), "from_unit": s["old_unit"], "to_unit": s["new_unit"],
                           "date": s["date"],
                           "text": f"{money(a)} from {s['old_unit']} → {s['new_unit']} on {nice(s['date'])}"})


def texts(s: dict) -> list[str]:
    """The plain summary lines shown before saving."""
    out = [f"{s['old_unit']} off {s['tail']} {s['position']} on {nice(s['removal_date'])}; "
           f"{s['new_unit']} on from {nice(s['date'])}."]
    for r in s["rates"]:
        if r.get("old_label"):
            out.append(f"{r['old_label']}: rate ends {nice(r['old_end'])}.")
        if r.get("split") and len(r["split"]) > 1:
            out.append(f"The all-units {r['event_id']} rate is now one rate per unit ({', '.join(r['split'])}).")
        if r["mode"] == "back":
            out.append(f"{r['new_label']}: its own rate and balance continue from {nice(r['new_from'])}.")
        elif r["mode"] == "new":
            out.append(f"{r['new_label']}: new rate {r.get('new_rate') or ''} from {nice(r['new_from'])}.".replace("  ", " "))
        else:
            out.append(f"{r['new_label']}: same rate as {s['old_unit']} from {nice(r['new_from'])}.")
    for c in s["carry"]:
        out.append(f"Balance carried: {c['text']}.")
    for c in s["close_balance"]:
        out.append(f"{s['old_unit']} {c['event_id']} balance closed: {money(c['amount'])} paid on {nice(c['date'])}; 0 after.")
    for b in s["balances_stay"]:
        out.append(f"{b['label']}: {money(b['amount'])} stays with {s['old_unit']} (claimable)." if b.get("amount") is not None
                   else f"{b['label']}: the balance stays with {s['old_unit']} (claimable).")
    for o in s["opening_balance"]:
        out.append(f"{s['new_unit']} {o['event_id']} starts at {money(o['amount'])} on {nice(o['date'])}.")
    if not s["opening_balance"] and not s["carry"]:
        out.append(f"{s['new_unit']} starts at 0.")
    if not s["fleet_updated"]:
        out.append(f"Fleet shows the new unit from {nice(s['date'])}.")
    return out


# ───────────────────────── balances from the forecast ─────────────────────────

def balance_at(lines, lease_id: str, event_id: str, unit_id: str, date) -> float | None:
    """Reserve balance of (lease, event, unit) at the close of ``date`` from the forecast lines: the month's
    end balance when the date is a month end, else the previous month's end + the month's MR (and Gap)
    share up to the date. None when the forecast has no line of that reserve."""
    if lines is None or getattr(lines, "empty", True):
        return None
    d = pd.Timestamp(date).normalize()
    m = d.replace(day=1)
    g = lines[(lines["lease_id"].astype(str) == str(lease_id)) & (lines["event_id"].astype(str) == str(event_id))
              & (lines["unit_id"].astype(str) == str(unit_id))]
    if g.empty:
        return None
    mo = pd.to_datetime(g["month"])
    bal = g[g["type"] == "MR_BALANCE"].assign(_m=mo).sort_values("_m")
    dim = (m + pd.offsets.MonthBegin(1) - m).days
    if d.day == dim:
        hit = bal[bal["_m"] <= m]
        return round(float(hit.iloc[-1]["amount"]), 2) if not hit.empty else 0.0
    prev = bal[bal["_m"] < m]
    b = float(prev.iloc[-1]["amount"]) if not prev.empty else 0.0
    acc = g[(g["type"].isin(["MR_ACCRUAL", "GAP"])) & (mo == m)]["amount"].astype(float).sum()
    return round(b + float(acc) * d.day / dim, 2)


def carry_rows(lease_id: str, event_id: str, from_unit: str, to_unit: str, date, amount: float,
               to_balance: float, currency) -> list[dict]:
    """A later carry (Reserves & claims → Carry balance to…): from_unit 0 and to_unit its own balance + the
    amount, both at the close of the date."""
    d = day(date)
    return [{"Lease_ID": lease_id, "Event_ID": event_id, "Unit_ID": from_unit or None, "As_Of_Date": d, "Balance": 0,
             "Currency": currency, "Notes": f"Carried to {to_unit} on {nice(d)}"},
            {"Lease_ID": lease_id, "Event_ID": event_id, "Unit_ID": to_unit or None, "As_Of_Date": d,
             "Balance": round(float(to_balance) + float(amount), 2), "Currency": currency,
             "Notes": f"{money(amount)} carried from {from_unit} on {nice(d)}"}]


def balance_month_end(lines, lease_id: str, event_id: str, unit_id: str, date) -> float | None:
    """End balance of the month containing ``date`` (else the latest month before) — the balance at the
    removal date when the removed unit's rate ends on it (nothing is charged after it in that month)."""
    if lines is None or getattr(lines, "empty", True):
        return None
    m = pd.Timestamp(date).normalize().replace(day=1)
    g = lines[(lines["lease_id"].astype(str) == str(lease_id)) & (lines["event_id"].astype(str) == str(event_id))
              & (lines["unit_id"].astype(str) == str(unit_id)) & (lines["type"] == "MR_BALANCE")]
    if g.empty:
        return None
    g = g.assign(_m=pd.to_datetime(g["month"])).sort_values("_m")
    hit = g[g["_m"] <= m]
    return round(float(hit.iloc[-1]["amount"]), 2) if not hit.empty else 0.0
