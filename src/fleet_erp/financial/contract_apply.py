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
    p.update(_type_change(ev))
    return p


def _type_change(ev: dict) -> dict:
    """Params of an EOL ↔ MR change from a date (plan §3)."""
    d, to = _date(ev.get("Type_Change_Date")), _s(ev.get("Type_Change_To")).upper()
    if not d or to not in ("MR", "EOL"):
        return {}
    out = {"type_change_date": d, "type_change_to": to}
    if ev.get("EOL_To_Reserve") is not None:
        out["eol_to_reserve"] = bool(ev.get("EOL_To_Reserve"))
    return out


def thrust_key(v) -> str:
    """27K, "27k", 27000, "27,000 lbf" → "27K" (blank when no number)."""
    t = re.sub(r"[^0-9.]", "", _s(v).replace(",", ""))
    try:
        x = float(t)
    except ValueError:
        return _s(v).upper()
    x = x / 1000 if x >= 1000 else x
    return f"{x:g}K"


def _group_thrust(events: list[dict]) -> list[dict]:
    """Entries of one event / unit that differ only by Thrust → one entry carrying ``_thrust``:
    [(thrust, entry)] (first = the main table)."""
    out, seen = [], {}
    for ev in events:
        k = (_slug(ev.get("Event_ID")), _s(ev.get("Unit_ID")))
        if _s(ev.get("Thrust")) and k in seen:
            seen[k]["_thrust"].append((thrust_key(ev.get("Thrust")), ev))
            continue
        ev = dict(ev)
        if _s(ev.get("Thrust")):
            ev["_thrust"] = [(thrust_key(ev.get("Thrust")), ev)]
            seen[k] = ev
        out.append(ev)
    return out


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


def _engine_type_from_map(family: str, thrust_map: list[dict]) -> str | None:
    hits = list(dict.fromkeys(_s(r.get("Engine_Type")) for r in thrust_map or []
                              if _s(r.get("Aircraft_Type")).upper() == _s(family).upper() and _s(r.get("Engine_Type"))))
    return hits[0] if len(hits) == 1 else None


def build(proposal: dict, *, fleet: list[dict], leases: list[dict], lease_events: list[dict],
          lease_id: str | None = None, source: str = "Contract", thrust_map: list[dict] | None = None) -> dict:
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
                              "Unit_Type": _s(u.get("Unit_Type")) or (_s(asset.get("Engine_Type")) if p != "APU" else "")
                              or (_engine_type_from_map(asset.get("Aircraft_Family"), thrust_map) if p != "APU" else None)
                              or None,
                              "Installed_On_Tail": tail, "Position": p}})
    elif kind != "Aircraft" and not amendment:
        links.append({"sheet": "Components", "row": {"Component_ID": tail, "Unit_Kind": "APU" if kind == "APU" else "ENGINE",
                      "Unit_Type": _s(asset.get("Engine_Type")) or None}})

    # ── lease ──
    lease = None
    old_lease = next((r for r in leases if _s(r.get("Lease_ID")) == lid), None)
    lrow = {"Lease_ID": lid, "Asset_Kind": {"Aircraft": "AIRCRAFT", "Spare Engine": "ENGINE", "APU": "APU"}.get(kind, kind.upper()),
            "Asset_ID": tail, "Lessor": _s(asset.get("Lessor")) or None, "Leased_Owned": "Leased",
            "Delivery_Date": _date(asset.get("Delivery_Date")), "Redelivery_Date": _date(asset.get("Redelivery_Date")),
            "Currency": cur, "Monthly_Rent": _f(asset.get("Monthly_Rent")),
            "Rent_Escalation_Pct": _f(asset.get("Rent_Escalation_Pct")), "Rent_Escalation_Date": _date(asset.get("Rent_Escalation_Date")),
            "Escalation_Frequency": _s(asset.get("Rent_Escalation_Frequency")) or None,
            "Record_From": _date(asset.get("Record_From"))}
    if not old_lease:
        lease = {k: v for k, v in lrow.items() if v is not None}
        if amendment:
            warnings.append(f"Lease {lid} did not exist yet — created from the amendment.")
    elif amendment and lrow["Redelivery_Date"] and lrow["Redelivery_Date"] != _date(old_lease.get("Redelivery_Date")):
        links.append({"sheet": "Leases", "row": {**old_lease, "Redelivery_Date": lrow["Redelivery_Date"]}})

    # ── events ──
    existing = {_key(r): r for r in lease_events if _s(r.get("Lease_ID")) == lid}
    for ev in _group_thrust(proposal.get("events") or []):
        eid = _slug(ev.get("Event_ID"))
        if not eid:
            continue
        uid = _s(ev.get("Unit_ID")) or None
        start = _date(ev.get("Rate_Start_Date")) or (eff if amendment else _date(asset.get("Delivery_Date")))
        is_table = _s(ev.get("Rate_Kind")) == "table"
        thrusts = [(th, _table_rows(e)) for th, e in ev.get("_thrust") or []] if is_table else []
        rows = thrusts[0][1] if thrusts else (_table_rows(ev) if is_table else [])
        rate = _f(ev.get("Rate")) if not is_table else None
        old = existing.get((lid, eid, uid or ""))
        tc = _type_change(ev)
        no_rate = (is_table and not rows) or (not is_table and rate is None)
        if no_rate and not (amendment and old and tc):
            warnings.append(f"{eid}: the matrix has no readable rows — skipped." if is_table
                            else f"{eid}: no rate given — skipped.")
            continue
        for th, trs in thrusts:
            if not trs:
                warnings.append(f"{eid}: the {th} matrix has no readable rows — skipped.")
        thrusts = [(th, trs) for th, trs in thrusts if trs]
        yearly = is_table and _s(ev.get("Rate_Setting")) == "annual_reconciliation" and _s(ev.get("Payment_Type")) != "EOL"
        base_id = f"{lid}-{eid}" + (f"-{uid}" if uid else "")
        if amendment and old:
            tid = f"{base_id}-{(eff or '')[:7]}"
            changes: dict = {}
            try:
                p = json.loads(old.get("Params")) if _s(old.get("Params")) else {}
            except ValueError:
                p = {}
            p0 = dict(p)
            if not no_rate:
                if is_table:
                    if len(thrusts) > 1:
                        tmap = {}
                        for th, trs in thrusts:
                            tables.append({"table_id": f"{tid}-{th}", "rows": trs})
                            tmap[th] = f"{tid}-{th}"
                        tid = tmap[thrusts[0][0]]
                        p["thrust_tables_from"] = {**(p.get("thrust_tables_from") or {}), eff: tmap}
                    else:
                        tables.append({"table_id": tid, "rows": rows})
                links.append({"sheet": "Rate_History", "row": {"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid, "Effective_From": eff,
                              **({"Rate_Table_ID": tid} if is_table else {"Rate": rate}),
                              "Reason": "Amendment", "Source": source, "Notes": _s(ev.get("Source"))[:300] or None}})
            pct = _f(ev.get("Escalation_Pct"))
            if pct is not None and pct != _f(old.get("Escalation_Pct")):
                sch = {k: v for k, v in (p.get("escalation_schedule") or {}).items() if int(str(k)[:4]) < int(eff[:4])}
                sch[f"{eff[:4]}+"] = pct
                p["escalation_schedule"] = sch
            p.update(tc)
            if p != p0:
                changes["Params"] = json.dumps(p)
            if yearly and _s(old.get("Adjustment_Method")) != "ANNUAL_TRUE_UP":
                changes.update({"Adjustment_Method": "ANNUAL_TRUE_UP", "Adjustment_Date": _date(ev.get("Adjustment_Date")) or eff})
            if changes:
                links.append({"sheet": "Lease_Events", "row": {**old, **changes}})
            continue
        tid = f"{base_id}-{(start or '')[:4]}" if is_table else None
        p = _params(ev)
        if len(thrusts) > 1:
            tmap = {th: f"{tid}-{th}" for th, _ in thrusts}
            for th, trs in thrusts:
                tables.append({"table_id": tmap[th], "rows": trs})
            tid = tmap[thrusts[0][0]]
            p["thrust_tables"] = tmap
        elif is_table:
            tables.append({"table_id": tid, "rows": rows})
        adj = (_date(ev.get("Adjustment_Date")) or (start and f"{int(start[:4]) + 1}{start[4:]}")) if yearly else None
        row = {"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid, "Payment_Type": _s(ev.get("Payment_Type")) or "MR",
               "Method": method_of(ev), "Basis": _s(ev.get("Basis")) or "FH", "Rate": rate, "Rate_Table_ID": tid,
               "Rate_Start_Date": start, "Escalation_Pct": _f(ev.get("Escalation_Pct")) or 0.0,
               "Escalation_Date": _date(ev.get("Escalation_Date")),
               "Escalation_Frequency": _s(ev.get("Escalation_Frequency")) or "Annual",
               "Adjustment_Method": "ANNUAL_TRUE_UP" if yearly else None, "Adjustment_Date": adj,
               "Params": json.dumps(p) if p else None}
        if _s(ev.get("Payment_Type")) == "EOL" or tc:
            row.update({"Delivery_Condition": _f(ev.get("Delivery_Condition")), "EOL_Direction": _s(ev.get("EOL_Direction")) or "ONE_WAY"})
            if row["Delivery_Condition"] is None and _s(ev.get("Payment_Type")) == "EOL":
                warnings.append(f"{eid}: EOL without a delivery condition — the forecast will skip it until you enter one.")
        if _s(ev.get("Payment_Type")) != "EOL" or tc:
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
    return {"lease_id": lid, "lease": lease, "tables": tables, "links": links, "warnings": warnings,
            "lease_row": {k: v for k, v in lrow.items() if v is not None}, "tail": tail, "kind": kind,
            "positions": {"LH": lh, "RH": rh, "APU": apu}}


# ═════════════════════════ whole lease from a contract (plan §15) ═════════════════════════
# plan_contract → every row of the lease in ONE store.apply_rows change: Fleet, Components, Unit_Movements
# (installations), Unit_Status (stated TSN / CSN / last shop visit), Leases (+ Record_From), Lease_Periods,
# Lease_Events, Rate_Tables, Rate_History, MR_Opening_Balances. Existing rows are never overwritten
# silently: each differing value is an item {field, today, contract} the user picks (keep | contract);
# a serial other than the one fitted today is a replacement item (same flow as Replace engine / APU).

PLAN_SHEETS = ("Fleet", "Components", "Unit_Movements", "Unit_Status", "Leases", "Lease_Periods", "Lease_Events",
               "Rate_History", "Rate_Tables", "MR_Opening_Balances", "MR_Ledger", "Events", "Thrust_Map")
KEYS = {"Fleet": ("Tail",), "Components": ("Component_ID",), "Unit_Movements": ("Unit_ID", "Installed_Date"),
        "Unit_Status": ("Unit_ID", "Event_ID"), "Leases": ("Lease_ID",), "Lease_Periods": ("Lease_ID", "Period_No"),
        "Lease_Events": ("Lease_ID", "Event_ID", "Unit_ID", "Period_No"),
        "Rate_History": ("Lease_ID", "Event_ID", "Unit_ID", "Effective_From"),
        "Rate_Tables": ("Rate_Table_ID", "Ratio", "Derate"),
        "MR_Opening_Balances": ("Lease_ID", "Event_ID", "Unit_ID", "As_Of_Date"),
        "MR_Ledger": ("Lease_ID", "Event_ID", "Unit_ID", "Date", "Type", "Reference")}
WRITE_ORDER = ("Fleet", "Components", "Unit_Movements", "Unit_Status", "Leases", "Lease_Periods", "Lease_Events",
               "Rate_Tables", "Rate_History", "MR_Opening_Balances", "MR_Ledger")
_POS_COL = {"LH": "LHENG_ESN", "RH": "RHENG_ESN", "APU": "APU_SN"}


def _cv(v) -> str:
    """Canonical text of a value for 'same?' comparisons and keys."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return f"{float(v):.6f}".rstrip("0").rstrip(".")
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    t = str(v).strip()
    if t.lower() in ("nan", "none", "nat"):
        return ""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([T ]00:00(:00)?(\.0+)?)?", t):
        return t[:10]
    if re.fullmatch(r"-?\d+(\.\d+)?", t):
        return _cv(float(t))
    if t[:1] in "{[":
        try:
            return json.dumps(json.loads(t), sort_keys=True)
        except ValueError:
            pass
    return t


def _k(sheet: str, row: dict) -> tuple:
    return tuple(_cv(row.get(c)) for c in KEYS[sheet])


def _keydict(sheet: str, row: dict) -> dict:
    return {c: row.get(c) for c in KEYS[sheet]}


def _clean_row(r: dict) -> dict:
    return {k: v for k, v in (r or {}).items() if not str(k).startswith("_")}


def _day_before(d: str) -> str:
    return (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


class _Rows:
    """Upserts / deletes of one change, merged by key; ``fixed`` keys are chosen changes (never diffed)."""

    def __init__(self, t: dict):
        self.t = t
        self.old = {sh: {_k(sh, r): r for r in t.get(sh) or []} for sh in KEYS}
        self.ups: dict[str, dict] = {}
        self.dels: dict[str, dict] = {}
        self.fixed: set = set()
        self.defaults: dict = {}           # (sheet, key, field) → default choice

    def add(self, sheet: str, row: dict, fixed: bool = False, default: str | None = None) -> None:
        row = _clean_row(row)
        k = _k(sheet, row)
        cur = self.ups.setdefault(sheet, {})
        cur[k] = {**cur.get(k, {}), **row}
        if fixed:
            self.fixed.add((sheet, k))
        if default:
            for f in row:
                self.defaults[(sheet, k, f)] = default

    def drop(self, sheet: str, row: dict) -> None:
        """Delete an existing row (and anything this change planned under its key)."""
        k = _k(sheet, row)
        self.ups.get(sheet, {}).pop(k, None)
        if k in self.old.get(sheet, {}):
            self.dels.setdefault(sheet, {})[k] = _keydict(sheet, _clean_row(row))

    def forget(self, sheet: str, key: tuple) -> None:
        self.ups.get(sheet, {}).pop(key, None)

    def exists(self, sheet: str, row: dict) -> bool:
        return _k(sheet, row) in self.old.get(sheet, {})

    def planned(self, sheet: str) -> list[dict]:
        by = dict(self.old.get(sheet, {}))
        for k in self.dels.get(sheet, {}):
            by.pop(k, None)
        for k, r in self.ups.get(sheet, {}).items():
            by[k] = {**by.get(k, {}), **r}
        return list(by.values())


def _need(out: list, code: str, text: str, tab: str, **ref) -> None:
    if not any(x["text"] == text for x in out):
        out.append({"code": code, "text": text, "tab": tab, **{k: v for k, v in ref.items() if v not in (None, "")}})


def _catalogue_events(t: dict, kind: str, utype: str) -> list[dict]:
    """Events of the user's catalogue for a unit kind / type (same text, or one starts with the other)."""
    u = _s(utype).upper()
    out = []
    for r in t.get("Events") or []:
        if _s(r.get("Unit_Kind")).upper() != kind:
            continue
        et = _s(r.get("Unit_Type")).upper()
        if u and et and (et == u or u.startswith(et) or et.startswith(u)):
            out.append(r)
    return out


def plan_contract(proposal: dict, t: dict, *, lease_id: str | None = None, source: str = "Contract",
                  doc_id: str | None = None, choices: dict | None = None, today=None) -> dict:
    """The whole change a reviewed contract proposal makes (plan §15), as rows for ONE store.apply_rows
    call plus what to show before saving.

    ``t`` = {sheet: current rows} (PLAN_SHEETS). ``choices`` = {item id: "keep" | "contract"} for the
    diff and replacement items of an earlier dry run.
    → {lease_id, upserts {sheet: [rows]}, deletes {sheet: [keys]}, summary {text, counts, items},
       diffs [...], replacements [...], still_needed [...], warnings [...]}.
    Raises ValueError (text for the user) when the proposal names no asset / an amendment has no date."""
    from fleet_erp.financial import replacement as R
    t = {k: [_clean_row(r) for r in (t.get(k) or [])] for k in PLAN_SHEETS}
    choices = {str(k): _s(v).lower() for k, v in (choices or {}).items()}
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    base = build(proposal, fleet=t["Fleet"], leases=t["Leases"], lease_events=t["Lease_Events"],
                 lease_id=lease_id, source=source, thrust_map=t["Thrust_Map"])
    lid, kind, tail = base["lease_id"], base["kind"], base["tail"]
    asset = dict(proposal.get("asset") or {})
    amendment = _s(proposal.get("document_type")) == "amendment"
    eff = _date(proposal.get("effective_date"))
    default_pick = "contract" if amendment else "keep"
    P = _Rows(t)
    need: list[dict] = []
    lease_old = next((r for r in t["Leases"] if _s(r.get("Lease_ID")) == lid), None)
    lrow = base["lease_row"]
    record_from = _date(asset.get("Record_From"))
    delivery = _date(asset.get("Delivery_Date")) or _date((lease_old or {}).get("Delivery_Date"))
    redelivery = _date(asset.get("Redelivery_Date")) or _date((lease_old or {}).get("Redelivery_Date"))
    cur = lrow.get("Currency") or "USD"

    # ── core rows (Fleet, Components, Leases, Lease_Events, Rate_History, Rate_Tables) ──
    if base["lease"]:
        P.add("Leases", base["lease"])
    elif lease_old is not None and not amendment:        # the lease again: header values side by side
        P.add("Leases", {k: v for k, v in lrow.items() if k not in ("Leased_Owned",)})
    elif lease_old is not None and record_from:
        P.add("Leases", {"Lease_ID": lid, "Record_From": record_from})
    for ln in base["links"]:
        P.add(ln["sheet"], ln["row"])
    for tb in base["tables"]:
        tid = tb["table_id"]
        new_keys = set()
        for r in tb["rows"]:
            row = {**r, "Rate_Table_ID": tid}
            P.add("Rate_Tables", row)
            new_keys.add(_k("Rate_Tables", row))
        for r in t["Rate_Tables"]:
            if _s(r.get("Rate_Table_ID")) == tid and _k("Rate_Tables", r) not in new_keys:
                P.drop("Rate_Tables", r)

    # ── rent periods ──
    _rent_periods(P, proposal, lid, lease_old, amendment, redelivery, cur, need, tail, kind)

    # ── engines / APU: installations, replacements ──
    replacements: list[dict] = []
    fleet_old = next((r for r in t["Fleet"] if _s(r.get("Tail")) == tail), None)
    fleet_up = P.ups.get("Fleet", {}).get(_k("Fleet", {"Tail": tail}))
    t_rep = {k: t[k] for k in t}
    for pos, u in (base["positions"].items() if kind == "Aircraft" else []):
        if not u or not _s(u.get("Unit_ID")):
            continue
        sn = _s(u.get("Unit_ID"))
        inst = _date(u.get("Installed_Date")) or record_from or delivery or eff
        fitted, mv = R.current_unit(tail, pos, t) if (fleet_old or any(_s(m.get("Tail")) == tail for m in t["Unit_Movements"])) \
            else (None, None)
        open_elsewhere = next((m for m in t["Unit_Movements"] if _s(m.get("Unit_ID")).upper() == sn.upper()
                               and not _date(m.get("Removed_Date")) and _s(m.get("Tail")) != tail), None)
        if fitted and fitted.upper() != sn.upper():
            iid = f"replace|{tail}|{pos}"
            pick = choices.get(iid, "keep")
            item = {"id": iid, "tail": tail, "position": pos, "today": fitted, "contract": sn, "date": inst,
                    "default": "keep", "choice": pick, "texts": []}
            if fleet_up is not None and _POS_COL[pos] in fleet_up:          # never changed by itself
                fleet_up[_POS_COL[pos]] = fleet_old.get(_POS_COL[pos]) if fleet_old else fitted
            P.forget("Components", _k("Components", {"Component_ID": sn}))
            if not inst:
                item["texts"].append(f"Enter the date {sn} was fitted to offer the replacement.")
                _need(need, "installation", f"Installation date of {sn} ({pos}).", "Engines & APU", unit=sn)
            elif lease_old is not None and any(_s(r.get("Lease_ID")) == lid for r in t["Lease_Events"]):
                try:
                    rp = R.plan_replacement(lid, {"position": pos, "new_unit": sn, "date": inst, "rate_mode": "same",
                                                  "installed_tsn": _f(u.get("TSN")) if _date(u.get("As_Of")) == inst else None,
                                                  "installed_csn": _f(u.get("CSN")) if _date(u.get("As_Of")) == inst else None},
                                            t_rep, today=today)
                    item["texts"] = R.texts(rp["summary"])
                    if pick == "contract":
                        for sh, ks in rp["deletes"].items():
                            for kd in ks:
                                P.drop(sh, kd)
                        for sh, rs in rp["upserts"].items():
                            for r in rs:
                                P.add(sh, r, fixed=True)
                        _need(need, "rates", f"Rates after replacing {fitted} by {sn}: check them in Rates.", "Rates", unit=sn)
                except (ValueError, LookupError) as e:
                    item["texts"] = [str(e)]
                    item["blocked"] = True
                    if pick == "contract":
                        _need(need, "replacement", f"Replace {fitted} by {sn} ({pos}): {e}", "Engines & APU", unit=sn)
            else:
                rem = _day_before(inst)
                item["texts"] = [f"{fitted} off {tail} {pos} on {R.nice(rem)}; {sn} on from {R.nice(inst)}."]
                if pick == "contract":
                    if mv is not None:
                        P.add("Unit_Movements", {**mv, "Removed_Date": rem}, fixed=True)
                    P.add("Unit_Movements", _installation(u, sn, tail, pos, inst), fixed=True)
                    if inst <= today.strftime("%Y-%m-%d"):
                        P.add("Fleet", {"Tail": tail, _POS_COL[pos]: sn}, fixed=True)
                    P.add("Components", {"Component_ID": sn, "Unit_Kind": "APU" if pos == "APU" else "ENGINE",
                                         "Unit_Type": _s(u.get("Unit_Type")) or None, "Installed_On_Tail": tail,
                                         "Position": pos})
            replacements.append(item)
            continue
        if open_elsewhere is not None:
            _need(need, "unit_elsewhere", f"{sn} is fitted on {_s(open_elsewhere.get('Tail'))} today — move it in Engines & APU.",
                  "Engines & APU", unit=sn)
            P.forget("Components", _k("Components", {"Component_ID": sn}))
            if fleet_up is not None and _POS_COL[pos] in fleet_up and not _s((fleet_old or {}).get(_POS_COL[pos])):
                fleet_up.pop(_POS_COL[pos])
            continue
        on_tail = [m for m in t["Unit_Movements"] if _s(m.get("Unit_ID")).upper() == sn.upper() and _s(m.get("Tail")) == tail]
        if on_tail:
            continue
        if inst:
            P.add("Unit_Movements", _installation(u, sn, tail, pos, inst))
        else:
            _need(need, "installation", f"Installation date of {sn} ({pos}).", "Engines & APU", unit=sn)

    # ── status stated in the contract (Unit_Status) ──
    units = [u for u in proposal.get("units") or [] if _s(u.get("Unit_ID"))]
    skip = {r["contract"].upper() for r in replacements if r["choice"] != "contract"}
    for u in units:
        if _s(u.get("Unit_ID")).upper() in skip:
            continue
        _status(P, u, t, need, asset, kind)

    # ── opening balances stated in the contract ──
    _opening(P, proposal, lid, record_from or delivery, cur, need)

    # ── still needed from the proposal itself ──
    _proposal_needs(P, proposal, t, need, lid, tail, kind, asset)

    # ── today vs contract ──
    diffs = _diffs(P, choices, default_pick)

    # ── link every row to the document ──
    if doc_id:
        for sh, rows in P.ups.items():
            if sh != "Rate_Tables":
                for r in rows.values():
                    r["Source_Doc"] = doc_id
    ups = {sh: list(P.ups[sh].values()) for sh in WRITE_ORDER if P.ups.get(sh)}
    dels = {sh: list(P.dels[sh].values()) for sh in WRITE_ORDER if P.dels.get(sh)}
    summary = _summary(P, ups, dels, lid, tail, kind, lease_old is None, replacements)
    return {"lease_id": lid, "upserts": ups, "deletes": dels, "summary": summary, "diffs": diffs,
            "replacements": replacements, "still_needed": need, "warnings": base["warnings"]}


def _installation(u: dict, sn: str, tail: str, pos: str, inst: str) -> dict:
    same_day = _date(u.get("As_Of")) == inst
    return {"Unit_ID": sn, "Tail": tail, "Position": pos, "Installed_Date": inst, "Removed_Date": None,
            "Installed_TSN": _f(u.get("TSN")) if same_day else None, "Installed_CSN": _f(u.get("CSN")) if same_day else None,
            "Notes": "From the contract"}


def _rent_periods(P: _Rows, proposal, lid, lease_old, amendment, redelivery, cur, need, tail, kind) -> None:
    per_in = sorted([p for p in proposal.get("rent_periods") or [] if _date(p.get("Period_Start"))],
                    key=lambda p: _date(p.get("Period_Start")))
    if not per_in:
        return
    existing = sorted([r for r in P.t["Lease_Periods"] if _s(r.get("Lease_ID")) == lid],
                      key=lambda r: _f(r.get("Period_No")) or 0)

    def row(p, no, reason, end=None):
        return {"Lease_ID": lid, "Period_No": no, "Period_Start": _date(p.get("Period_Start")),
                "Period_End": end or _date(p.get("Period_End")), "Monthly_Rent": _f(p.get("Monthly_Rent")),
                "Currency": (_s(p.get("Currency")) or cur).upper(), "Rent_Escalation_Pct": _f(p.get("Rent_Escalation_Pct")),
                "Rent_Escalation_Date": _date(p.get("Rent_Escalation_Date")),
                "Escalation_Frequency": _s(p.get("Escalation_Frequency")) or None,
                "Reason": _s(p.get("Reason")) or reason, "Notes": _s(p.get("Source"))[:300] or None}
    last_end = None
    if not amendment:
        for i, p in enumerate(per_in, start=1):
            end = _date(p.get("Period_End")) or (redelivery if i == len(per_in) else
                                                 _day_before(_date(per_in[i].get("Period_Start"))))
            if not end:
                _need(need, "rent_period", f"End date of rent period {i}.", "Rent periods")
                continue
            P.add("Lease_Periods", row(p, i, "Original" if i == 1 else "Extension", end))
            last_end = max(last_end or end, end)
    else:
        cur_p = [dict(r) for r in existing]
        implicit = False
        if not cur_p and lease_old is not None and _date(lease_old.get("Delivery_Date")) and _date(lease_old.get("Redelivery_Date")):
            cur_p = [{"Lease_ID": lid, "Period_No": 1, "Period_Start": _date(lease_old.get("Delivery_Date")),
                      "Period_End": _date(lease_old.get("Redelivery_Date")), "Monthly_Rent": _f(lease_old.get("Monthly_Rent")),
                      "Currency": _s(lease_old.get("Currency")) or cur, "Rent_Escalation_Pct": _f(lease_old.get("Rent_Escalation_Pct")),
                      "Rent_Escalation_Date": _date(lease_old.get("Rent_Escalation_Date")),
                      "Escalation_Frequency": _s(lease_old.get("Escalation_Frequency")) or None, "Reason": "Original"}]
            implicit = True
        for p in per_in:
            st = _date(p.get("Period_Start"))
            last = cur_p[-1] if cur_p else None
            no = len(cur_p) + 1
            if last is None or st > (_date(last.get("Period_End")) or ""):
                end = _date(p.get("Period_End")) or redelivery
                if not end:
                    _need(need, "rent_period", f"End date of the rent period from {st}.", "Rent periods")
                    continue
                new = row(p, no, "Extension" if last is not None else "Original", end)
                P.add("Lease_Periods", new, fixed=True)
                cur_p.append(new)
            elif st == _date(last.get("Period_Start")):
                new = {**last, **{k: v for k, v in row(p, int(_f(last.get("Period_No")) or no - 1), "Amendment").items()
                                  if v is not None}}
                P.add("Lease_Periods", new, fixed=True)
                cur_p[-1] = new
            elif st > _date(last.get("Period_Start")):
                end_prev = _day_before(st)
                end = _date(p.get("Period_End")) or _date(last.get("Period_End"))
                P.add("Lease_Periods", {**last, "Period_End": end_prev}, fixed=True)
                cur_p[-1] = {**last, "Period_End": end_prev}
                new = row(p, no, "Amendment", end)
                P.add("Lease_Periods", new, fixed=True)
                cur_p.append(new)
            else:
                _need(need, "rent_period", f"Rent from {st} falls inside an earlier rent period — enter it in Rent periods.",
                      "Rent periods")
                continue
            if implicit:
                P.add("Lease_Periods", cur_p[0], fixed=True)
        last_end = max((_date(r.get("Period_End")) or "" for r in cur_p), default=None)
    old_end = _date((lease_old or {}).get("Redelivery_Date")) or _date(P.ups.get("Leases", {}).get(_k("Leases", {"Lease_ID": lid}), {}).get("Redelivery_Date"))
    if last_end and (not old_end or last_end > old_end):
        P.add("Leases", {"Lease_ID": lid, "Redelivery_Date": last_end}, fixed=amendment)
        if kind == "Aircraft" or tail:
            fl = P.ups.get("Fleet", {}).get(_k("Fleet", {"Tail": tail}))
            if fl is not None or any(_s(r.get("Tail")) == tail for r in P.t["Fleet"]):
                P.add("Fleet", {"Tail": tail, "Redelivery_Date": last_end}, fixed=amendment)


def _status(P: _Rows, u: dict, t: dict, need: list, asset: dict, kind: str) -> None:
    sn = _s(u.get("Unit_ID"))
    ukind = _s(u.get("Unit_Kind")) or "ENGINE"
    tsn, csn, as_of = _f(u.get("TSN")), _f(u.get("CSN")), _date(u.get("As_Of"))
    lsv, lsv_ev = _date(u.get("Last_SV_Date")), _slug(u.get("Last_SV_Event"))
    rows = [r for r in t["Unit_Status"] if _s(r.get("Unit_ID")).upper() == sn.upper()]
    has_counts = tsn is not None or csn is not None
    if has_counts and not as_of:
        _need(need, "status_date", f"Date of the TSN / CSN stated for {sn}.", "Engines & APU", unit=sn)
        has_counts = False
    if not has_counts and not lsv:
        if not rows:
            _need(need, "status", f"Current status of {sn} (TSN / CSN / last shop visit).", "Engines & APU", unit=sn)
        return
    if rows:
        lsv_rows = [r for r in rows if lsv_ev and _slug(r.get("Event_ID")) == lsv_ev] or (rows if len(rows) == 1 else [])
        if lsv and not lsv_rows:
            _need(need, "status", f"Which event the last shop visit of {sn} on {lsv} was (PRSV, LLP …).", "Engines & APU", unit=sn)
        for r in rows:
            rec = {"Unit_ID": r.get("Unit_ID"), "Event_ID": r.get("Event_ID")}
            k = _k("Unit_Status", rec)
            if has_counts:
                old_as = _date(r.get("TSN_CSN_As_Of"))
                blank = _s(r.get("TSN")) == "" and _s(r.get("CSN")) == ""
                newer = blank or (old_as is not None and as_of > old_as)
                vals = {"TSN": tsn, "CSN": csn, "TSN_CSN_As_Of": as_of}
                vals = {c: v for c, v in vals.items() if v is not None}
                rec.update(vals)
                for c in vals:
                    P.defaults[("Unit_Status", k, c)] = "contract" if newer else "keep"
            if lsv and r in lsv_rows:
                old_l = _date(r.get("Last_SV_Date"))
                rec["Last_SV_Date"] = lsv
                P.defaults[("Unit_Status", k, "Last_SV_Date")] = "contract" if (not old_l or lsv > old_l) else "keep"
            if len(rec) > 2:
                P.add("Unit_Status", rec)
        return
    utype = _s(u.get("Unit_Type"))
    if not utype:
        comp = P.ups.get("Components", {}).get(_k("Components", {"Component_ID": sn})) or \
            next((r for r in t["Components"] if _s(r.get("Component_ID")) == sn), {})
        utype = _s(comp.get("Unit_Type"))
    evs = _catalogue_events(t, ukind.upper(), utype)
    if not evs:
        _need(need, "status", f"Current status of {sn}: the Events list has no events for "
                              f"{utype or 'its type'} — add them, then the status.", "Engines & APU", unit=sn)
        return
    for e in evs:
        eid = _s(e.get("Event_ID"))
        rec = {"Unit_ID": sn, "Event_ID": eid, "Driver": _s(e.get("Driver")) or None}
        if has_counts:
            rec.update({"TSN": tsn, "CSN": csn, "TSN_CSN_As_Of": as_of})
        if lsv and (_slug(eid) == lsv_ev or len(evs) == 1):
            rec["Last_SV_Date"] = lsv
        P.add("Unit_Status", rec)
    if lsv and not lsv_ev and len(evs) > 1:
        _need(need, "status", f"Which event the last shop visit of {sn} on {lsv} was (PRSV, LLP …).", "Engines & APU", unit=sn)


def _opening(P: _Rows, proposal, lid, default_date, cur, need) -> None:
    rates = [(_s(r.get("Event_ID")), _s(r.get("Unit_ID"))) for r in P.planned("Lease_Events") if _s(r.get("Lease_ID")) == lid]
    for b in proposal.get("opening_balances") or []:
        eid, uid = _slug(b.get("Event_ID")), _s(b.get("Unit_ID"))
        d, amt = _date(b.get("As_Of_Date")) or default_date, _f(b.get("Balance"))
        label = f"{eid}{' ' + uid if uid else ''}"
        if amt is None or not d:
            _need(need, "opening_balance", f"Opening balance {label}: amount and date.", "Reserves & claims")
            continue
        ok = any(e == eid and (u == uid or u == "") for e, u in rates)
        if not ok:
            _need(need, "opening_balance", f"Opening balance {label} ({amt:,.2f}): the lease has no such rate — "
                                           "add the rate, then the balance.", "Reserves & claims")
            continue
        P.add("MR_Opening_Balances", {"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid or None, "As_Of_Date": d,
                                      "Balance": amt, "Currency": (_s(b.get("Currency")) or cur).upper(),
                                      "Notes": _s(b.get("Source"))[:300] or "From the contract"})


def _proposal_needs(P: _Rows, proposal, t, need, lid, tail, kind, asset) -> None:
    thrusts = {thrust_key(r.get("Thrust")) for r in t["Thrust_Map"] if _s(r.get("Thrust"))}
    for ev in proposal.get("events") or []:
        eid = _slug(ev.get("Event_ID")) or "?"
        is_table = _s(ev.get("Rate_Kind")) == "table"
        if is_table and not _table_rows(ev):
            _need(need, "matrix", f"{eid}: the rate table could not be read — enter it in Rates.", "Rates", event=eid)
        if not is_table and _f(ev.get("Rate")) is None and not _date(ev.get("Type_Change_Date")):
            _need(need, "rate", f"{eid}: no rate in the contract — enter it in Rates.", "Rates", event=eid)
        if _s(ev.get("Escalation_Method")) and _f(ev.get("Escalation_Pct")) is None:
            _need(need, "escalation", f"{eid}: escalation by {_s(ev.get('Escalation_Method'))} without a % — "
                                      "enter the % per year in Rates.", "Rates", event=eid)
        if _s(ev.get("Payment_Type")) == "EOL" and _f(ev.get("Delivery_Condition")) is None:
            _need(need, "delivery_condition", f"{eid}: delivery condition for the EOL compensation.", "Rates", event=eid)
        th = _s(ev.get("Thrust"))
        if th and thrusts and thrust_key(th) not in thrusts:
            _need(need, "thrust", f"{eid}: thrust {thrust_key(th)} is not in the Thrust map — add it there.", "Rates", event=eid)
        elif th and not thrusts:
            _need(need, "thrust", f"{eid}: tables per thrust — fill the Thrust map first.", "Rates", event=eid)
        if _s(ev.get("Confidence")) == "low":
            _need(need, "check", f"Check {eid} ({_s(ev.get('Source')) or 'source not given'}).", "Rates", event=eid)
    for p in proposal.get("rent_periods") or []:
        if _s(p.get("Confidence")) == "low":
            _need(need, "check", f"Check the rent period from {_date(p.get('Period_Start')) or '?'} "
                                 f"({_s(p.get('Source')) or 'source not given'}).", "Rent periods")
    if _s(asset.get("Confidence")) == "low":
        _need(need, "check", f"Check the lease header ({_s(asset.get('Source')) or 'source not given'}).", "Overview")
    lease = P.ups.get("Leases", {}).get(_k("Leases", {"Lease_ID": lid}), {})
    old = next((r for r in t["Leases"] if _s(r.get("Lease_ID")) == lid), {})
    for c, label in (("Delivery_Date", "Delivery date"), ("Redelivery_Date", "Redelivery date")):
        if not _date(lease.get(c)) and not _date(old.get(c)):
            _need(need, "dates", f"{label} of lease {lid}.", "Overview")
    for c in P.ups.get("Components", {}).values():
        if not _s(c.get("Unit_Type")) and not _s(next((r.get("Unit_Type") for r in t["Components"]
                                                       if _s(r.get("Component_ID")) == _s(c.get("Component_ID"))), "")):
            _need(need, "unit_type", f"Type of {_s(c.get('Component_ID'))} (or the aircraft family in the Thrust map).",
                  "Engines & APU", unit=_s(c.get("Component_ID")))
    for w in proposal.get("warnings") or []:
        if _s(w):
            _need(need, "claude", _s(w), "Overview")


def _label(sheet: str, r: dict) -> str:
    g = lambda c: _s(r.get(c))     # noqa: E731
    if sheet == "Lease_Events" or sheet == "Rate_History" or sheet == "MR_Opening_Balances":
        tail_ = {"Rate_History": g("Effective_From")[:10], "MR_Opening_Balances": g("As_Of_Date")[:10]}.get(sheet, "")
        return " ".join(x for x in (g("Event_ID"), g("Unit_ID"), tail_) if x)
    if sheet == "Lease_Periods":
        return f"Period {g('Period_No')} {g('Period_Start')[:10]} – {g('Period_End')[:10]}"
    if sheet == "Unit_Movements":
        return f"{g('Unit_ID')} on {g('Tail')} {g('Position')} from {g('Installed_Date')[:10]}"
    if sheet == "Unit_Status":
        return f"{g('Unit_ID')} {g('Event_ID')}"
    return " ".join(g(c) for c in KEYS[sheet] if g(c))


def _diffs(P: _Rows, choices: dict, default_pick: str) -> list[dict]:
    out = []
    for sh, rows in P.ups.items():
        for k in list(rows):
            row = rows[k]
            old = P.old.get(sh, {}).get(k)
            if old is None:
                continue
            fixed = (sh, k) in P.fixed
            for f in list(row):
                if f in KEYS[sh]:
                    continue
                v, ov = row[f], old.get(f)
                if _cv(v) == "":                       # the contract does not say: today's value stays
                    row.pop(f)
                    continue
                if _cv(ov) == "" or _cv(ov) == _cv(v) or fixed:
                    continue
                iid = f"{sh}|{'|'.join(k)}|{f}"
                default = P.defaults.get((sh, k, f), default_pick)
                pick = choices.get(iid, default)
                pick = pick if pick in ("keep", "contract") else default
                out.append({"id": iid, "sheet": sh, "key": _keydict(sh, old), "label": _label(sh, old), "field": f,
                            "today": ov, "contract": v, "default": default, "choice": pick})
                if pick == "keep":
                    row.pop(f)
            for f in [f for f in row if f not in KEYS[sh] and _cv(row[f]) == _cv(old.get(f))]:
                row.pop(f)                              # only what changes is sent (the rest stays)
            if all(f in KEYS[sh] for f in row):
                rows.pop(k)                             # nothing left to change
    return out


def _summary(P: _Rows, ups, dels, lid, tail, kind, new_lease, replacements) -> dict:
    def new(sh):
        return [r for r in ups.get(sh, []) if not P.exists(sh, r)]

    def upd(sh):
        return [r for r in ups.get(sh, []) if P.exists(sh, r)]
    comps = new("Components")
    eng = sum(1 for c in comps if _s(c.get("Unit_Kind")).upper() == "ENGINE")
    apu = sum(1 for c in comps if _s(c.get("Unit_Kind")).upper() == "APU")
    tables = list(dict.fromkeys(_s(r.get("Rate_Table_ID")) for r in ups.get("Rate_Tables", [])))
    counts = {"lease": "create" if new_lease else ("update" if any(ups.values()) else "none"),
              "asset": "create" if new("Fleet") else ("update" if upd("Fleet") else "none"),
              "engines": eng, "apu": apu, "rates": len(new("Lease_Events")), "rates_updated": len(upd("Lease_Events")),
              "rate_tables": len(tables), "rent_periods": len(new("Lease_Periods")),
              "rent_periods_updated": len(upd("Lease_Periods")), "rate_changes": len(ups.get("Rate_History", [])),
              "opening_balances": len(ups.get("MR_Opening_Balances", [])), "installations": len(new("Unit_Movements")),
              "status_rows": len(ups.get("Unit_Status", [])),
              "replacements": sum(1 for r in replacements if r["choice"] == "contract" and not r.get("blocked"))}
    what = {"Aircraft": "aircraft", "Spare Engine": "spare engine", "APU": "APU"}.get(kind, "asset")
    units = []
    if eng:
        units.append(_plural(eng, "engine"))
    if apu:
        units.append("APU")
    parts = []
    if counts["asset"] == "create":
        parts.append(f"{what} {tail}")
    if units:
        parts.append(" + ".join(units))
    for n, one, many in ((counts["rates"], "rate", None), (counts["rates_updated"], "rate updated", "rates updated"),
                         (counts["rate_tables"], "rate table", None), (counts["rent_periods"], "rent period", None),
                         (counts["rent_periods_updated"], "rent period updated", "rent periods updated"),
                         (counts["rate_changes"], "rate from a date", "rates from a date"),
                         (counts["opening_balances"], "opening balance", None),
                         (counts["installations"], "installation", None), (counts["status_rows"], "status row", None),
                         (counts["replacements"], "replacement", None)):
        if n:
            parts.append(_plural(n, one, many))
    if counts["asset"] == "update":
        parts.append(f"{what} {tail} updated")
    if new_lease:
        text = f"will create lease {lid}" + (", " + ", ".join(parts) if parts else "")
    elif parts:
        text = f"will update lease {lid}: " + ", ".join(parts)
    else:
        text = f"nothing to change on lease {lid}"
    items = {}
    for sh, rows in ups.items():
        if sh == "Rate_Tables":
            items[sh] = [{"action": "create" if not any(_s(r.get("Rate_Table_ID")) == tid for r in P.t["Rate_Tables"]) else "update",
                          "label": tid, "rows": sum(1 for r in rows if _s(r.get("Rate_Table_ID")) == tid)} for tid in tables]
            continue
        items[sh] = [{"action": "update" if P.exists(sh, r) else "create", "label": _label(sh, r), "key": _keydict(sh, r),
                      "row": r} for r in rows]
    for sh, ks in dels.items():
        items.setdefault(sh, []).extend({"action": "delete", "label": _label(sh, kd), "key": kd} for kd in ks)
    return {"text": text, "counts": counts, "items": items}
