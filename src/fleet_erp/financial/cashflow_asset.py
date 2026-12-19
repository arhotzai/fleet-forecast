"""
Cash flow by asset (docs/finance/specs/cashflow_by_asset.md §2–§7, §8 rent).

``cashflow_by_asset(ds, proj, asset, kind, mode, frm, to, rates)`` → the API shape of
``GET /finance/cashflows/asset``: every line of one aircraft (its own rates plus the engines / APU
installed on it, including their own leases) or of one engine / APU, in one of three modes:

* ``performed``  — months up to the status month S (Config As_Of_Date): Historic_Utilization only,
  Event_History visits only, no Gap;
* ``projection`` — months after S: projected utilisation and the technical projection's visits; the
  opening balance is the Performed balance at the end of S (or the entered one);
* ``combined``   — both, with the Gap line in S.

Everything is computed over the whole lease (``engine.run_full`` with per-asset options) and only
then filtered: ``from`` / ``to`` and hidden rates never change amounts or balances. Shop-visit
cost lines (EVENT_COST) are added here from the same visits the engine claims from; approved rent
invoices replace the rent estimate of their month. Never raises: no Leases and no Event_Costs →
an idle (empty) answer.
"""
from __future__ import annotations

import csv
import io
import re

import pandas as pd

from fleet_erp.financial import engine as fe
from fleet_erp.financial import event_costs as ec
from fleet_erp.financial import labels as L
from fleet_erp.financial.loader import load as load_model

MODES = ("performed", "projection", "combined")
KINDS = ("AIRCRAFT", "ENGINE", "APU")
LINE_KEYS = ["month", "asset", "lease_id", "period_no", "unit_id", "serial", "event_id", "rate_label", "line_type",
             "quantity", "quantity_unit", "rate", "amount", "currency", "balance_after", "source", "estimate_amount",
             "in_shop_days", "visit_id", "flags", "note"]
_RESERVE = {"MR_ACCRUAL", "GAP", "ADJ_DEBIT", "ADJ_CREDIT", "ANNUAL_ADJUSTMENT", "MR_CLAIM", "LESSOR_CONTRIBUTION", "MR_BALANCE",
            "MR_PAYMENT", "MR_REIMBURSEMENT", "MR_TRANSFER", "BALANCE_CLOSED", "BALANCE_KEPT", "EOL_OFFSET", "MR_RETAINED"}
_NO_QTY = {"EVENT_COST", "MR_CLAIM", "MR_BALANCE", "LESSOR_CONTRIBUTION", "MR_PAYMENT", "MR_REIMBURSEMENT",
           "ADJ_DEBIT", "ADJ_CREDIT", "ANNUAL_ADJUSTMENT", "MR_TRANSFER", "BALANCE_CLOSED", "BALANCE_KEPT", "EOL_OFFSET",
           "MR_RETAINED"}
_RATE_TYPES = {"MR_ACCRUAL", "GAP", "RENT", "RENT_REDUCTION", "EOL_COMP"}
_ORDER = fe._TYPE_ORDER


# ───────────────────────── small helpers ─────────────────────────

def _s(v) -> str:
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(x) else x


def _month(v):
    if v is None or v == "":
        return None
    t = pd.to_datetime(v if len(str(v)) > 7 else f"{v}-01", errors="coerce")
    return None if pd.isna(t) else pd.Timestamp(t).normalize().replace(day=1)


def _ymd(t) -> str | None:
    return None if t is None or pd.isna(t) else pd.Timestamp(t).strftime("%Y-%m-%d")


def _opts(mode: str) -> dict:
    # estimate_missing: a month up to the status month with no utilisation entered is estimated from the
    # projected utilisation (Actual & projected / Projected); Actual keeps 0 and "No util."
    return {"strict_history": True, "detail": True, "invoices": True, "require_status": True,
            "estimate_missing": mode != "performed",
            "gap": mode == "combined", "projected_visits": mode != "performed"}


def _active(ds) -> bool:
    if ds is None:
        return False
    for name in ("Leases", "Event_Costs"):
        df = ds.get(name)
        if df is not None and not df.empty:
            return True
    return False


def mode_result(ds, proj, mode: str, cache: dict | None = None):
    """FinanceResult of one mode (whole lease, detailed), cached in ``cache`` by mode.
    Always carries ``.ctx`` (a context is built even when no lease is defined)."""
    if cache is not None and mode in cache:
        return cache[mode]
    res = fe.run_full(ds, proj, opts=_opts(mode))
    if getattr(res, "ctx", None) is None:
        try:
            res.ctx = fe._Ctx(ds, proj, res.model if res.model is not None else load_model(ds), _opts(mode))
        except Exception as exc:                         # never raise on finance data
            res.ctx = None
            res.issues.append(("ERROR", f"Cash flow by asset: {exc}"))
    if cache is not None:
        cache[mode] = res
    return res


# ───────────────────────── fleet structure ─────────────────────────

class _Fleet:
    """Aircraft → installed units; unit kind / type / tail; MSN."""

    def __init__(self, ds, ctx, fm):
        self.ds, self.ctx, self.fm = ds, ctx, fm
        self.aircraft: dict[str, dict] = {}
        fl = ds.get("Fleet")
        if fl is not None and not fl.empty and "Tail" in fl.columns:
            for r in fl.to_dict("records"):
                t = _s(r.get("Tail"))
                ak = _s(r.get("Asset_Kind")).lower()
                if not t or ak not in ("", "aircraft", "nan", "none"):
                    continue
                units = []
                for col, pos in (("LHENG_ESN", "LH"), ("RHENG_ESN", "RH"), ("APU_SN", "APU")):
                    v = _s(r.get(col))
                    if v:
                        units.append((v, pos))
                self.aircraft[t] = {"family": _s(r.get("Aircraft_Family")), "msn": _s(r.get("MSN")), "units": units}
        comp = ds.get("Components")
        if comp is not None and not comp.empty and "Installed_On_Tail" in comp.columns:
            idc = "Component_ID" if "Component_ID" in comp.columns else "Unit_ID"
            for r in comp.to_dict("records"):
                u, t = _s(r.get(idc)), _s(r.get("Installed_On_Tail"))
                if u and t in self.aircraft and u not in [x for x, _p in self.aircraft[t]["units"]]:
                    self.aircraft[t]["units"].append((u, _s(r.get("Position")) or _s(r.get("Unit_Kind"))))
        if ctx is not None:
            for t, a in self.aircraft.items():
                for u in sorted(ctx.units_on(t)):
                    if u != t and u not in [x for x, _p in a["units"]]:
                        a["units"].append((u, ""))

    def kind(self, uid: str) -> str:
        if uid in self.aircraft:
            return "AIRFRAME"
        k = self.ctx.unit_info(uid)[0].upper() if self.ctx is not None else ""
        if not k:
            for l in self.fm.leases:
                if l["asset_id"] == uid:
                    k = {"AIRCRAFT": "AIRFRAME"}.get(l["asset_kind"], l["asset_kind"])
        return k

    def unit_type(self, uid: str) -> str:
        if uid in self.aircraft:
            return self.aircraft[uid]["family"]
        return self.ctx.unit_info(uid)[1] if self.ctx is not None else ""

    def tail_of(self, uid: str) -> str | None:
        for t, a in self.aircraft.items():
            if uid == t or uid in [x for x, _p in a["units"]]:
                return t
        return self.ctx.tail_of.get(uid) if self.ctx is not None else None

    def serial(self, uid: str | None, lease=None) -> str:
        uid = uid or (lease["asset_id"] if lease else "")
        if uid in self.aircraft:
            return self.aircraft[uid]["msn"] or uid
        return uid or ""

    def positions(self) -> dict:
        if not hasattr(self, "_pos"):
            fl, co, mv = self.ds.get("Fleet"), self.ds.get("Components"), self.ds.get("Unit_Movements")
            self._pos = L.positions(fl.to_dict("records") if fl is not None and not fl.empty else [],
                                    co.to_dict("records") if co is not None and not co.empty else [],
                                    mv.to_dict("records") if mv is not None and not mv.empty else [])
        return self._pos

    def label(self, uid: str | None, eid: str | None, lease: dict | None = None) -> str:
        """The rate label (financial/labels.py — the same rule as Rates, Reserves and Invoice Controlling)."""
        if not eid:
            return "Rent"
        k = self.kind(uid or "")
        if not uid or k in ("AIRFRAME", "AIRCRAFT"):
            return eid
        pos = self.positions()
        if lease is None or lease.get("asset_kind") in ("ENGINE", "APU"):
            return L.rate_label(eid, uid, pos)
        levs = [v for v in self.fm.lease_events if v["lease_id"] == lease["lease_id"] and v["event_id"] == eid]
        if any(v["unit_id"] == uid for v in levs):
            return L.rate_label(eid, uid, pos)
        blank = [v for v in levs if not v["unit_id"] and not fe.covers(v)]
        if blank:              # one reserve of an all-units row: named as that row, for this unit
            return L.rate_label(eid, None, pos, covered=[uid], others=any(v["unit_id"] for v in levs))
        return L.rate_label(eid, uid, pos)

    def resolve(self, asset: str, kind: str | None) -> tuple[str | None, list[str]]:
        """(kind, units in display order) of the selected asset, or (None, []) when unknown."""
        k = (kind or "").upper() or None
        if k is None:
            if asset in self.aircraft:
                k = "AIRCRAFT"
            else:
                uk = self.kind(asset)
                k = "APU" if uk == "APU" else ("ENGINE" if uk == "ENGINE" else
                                                ("AIRCRAFT" if uk == "AIRFRAME" else None))
        if k == "AIRCRAFT":
            if asset not in self.aircraft and not any(l["asset_id"] == asset for l in self.fm.leases):
                return None, []
            pos = {"LH": 0, "RH": 1, "APU": 2}
            us = sorted(self.aircraft.get(asset, {}).get("units", []), key=lambda x: (pos.get(x[1], 3), x[0]))
            return k, [asset] + [u for u, _p in us]
        if k in ("ENGINE", "APU"):
            known = self.kind(asset) or any(l["asset_id"] == asset for l in self.fm.leases)
            return (k, [asset]) if known else (None, [])
        return None, []


# ───────────────────────── inclusion (spec §4) ─────────────────────────

def _defined_events(ctx, fleet: _Fleet, uid: str) -> list[str]:
    """Events the technical projection can project on a unit: its series (LLP parts grouped as LLP),
    and the Events rows of its Unit_Type (kind matching or blank)."""
    out: list[str] = []
    for s_ in (getattr(ctx.proj, "unit_series", None) or []):
        if str(s_.get("unit_id")) == uid:
            e = "LLP" if str(s_.get("event_id")).upper().startswith("LLP_") else str(s_.get("event_id"))
            if e not in out:
                out.append(e)
    ev = ctx.ds.get("Events")
    typ, kind = fleet.unit_type(uid), fleet.kind(uid)
    if ev is not None and not ev.empty and {"Unit_Type", "Event_ID"} <= set(ev.columns):
        for r in ev.to_dict("records"):
            if _s(r.get("Unit_Type")) == typ and typ and (not kind or _s(r.get("Unit_Kind")).upper() in (kind, "")):
                e = _s(r.get("Event_ID"))
                if e and e not in out:
                    out.append(e)
    return out


def _unit_events(ctx, fleet: _Fleet, uid: str) -> list[str]:
    """Events tracked on a unit: the projection's series (LLP parts grouped as LLP), else Events."""
    out: list[str] = list(_defined_events(ctx, fleet, uid))
    for v in ctx.visits():                                  # events the projection / history put on it
        if v["unit_id"] == uid:
            for e in v["events"]:
                e = "LLP" if e.upper().startswith("LLP_") else e
                if e not in out:
                    out.append(e)
    us = ctx.ds.get("Unit_Status")
    if us is not None and not us.empty and {"Unit_ID", "Event_ID"} <= set(us.columns):
        for r in us.to_dict("records"):
            e = _s(r.get("Event_ID"))
            if _s(r.get("Unit_ID")) == uid and e and e not in out:
                out.append(e)
    if ctx.llp_parts().get(uid) and "LLP" not in out:
        out.append("LLP")
    return out


def _leases_for(fm, fleet: _Fleet, uid: str) -> list[dict]:
    tail = fleet.tail_of(uid)
    return [l for l in fm.leases if not l["owned"] and l["asset_id"] in {uid, tail}]


def _levs_for(fm, fleet: _Fleet, uid: str, eid: str) -> list[dict]:
    """Lease_Events rows (MR / EOL) that apply to this unit and event (unit row, all-units row, or a
    combined rate covering the event)."""
    out = []
    ids = {l["lease_id"]: l for l in _leases_for(fm, fleet, uid)}
    e = "LLP" if eid.upper().startswith("LLP") else eid
    for v in fm.lease_events:
        if v["lease_id"] not in ids:
            continue
        cov = [c.upper() for c in fe.covers(v)]
        if e.upper() in cov:
            out.append(v)
        elif v["event_id"] == e and (v["unit_id"] == uid or not v["unit_id"]):
            out.append(v)
    return out


def _has_cost(ctx, fm, fleet: _Fleet, uid: str, eid: str) -> bool:
    if eid.upper().startswith("LLP"):
        return any(p.get("prices") or p.get("price") for p in ctx.llp_parts().get(uid, []))
    if any(fe._num((v["params"] or {}).get("event_cost")) is not None for v in _levs_for(fm, fleet, uid, eid)):
        return True
    rows = ec.rows(ctx.ds)
    if not rows:
        return False
    lease = {"asset_id": fleet.tail_of(uid) or uid}
    for k, t in fe._unit_kinds_types(ctx, lease, uid, eid):
        for r in rows:
            if ec._kind(r.get("Unit_Kind")) == ec._kind(k) and ec._txt(r.get("Event_ID")) == ec._txt(eid) \
                    and ec._txt(r.get("Unit_Type")) in (ec._txt(t), "") and ec._num(r.get("Cost")) is not None:
                return True
    return False


def _reserves(rows: list[dict], fm) -> dict[str, list[str]]:
    """Unit → events with an MR reserve of their own in the run (a combined rate's reserve is on the
    aircraft and claims from the covered events' visits, so it is left out)."""
    combined = {v["event_id"] for v in fm.lease_events if fe.covers(v)}
    out: dict[str, list[str]] = {}
    for r in rows:
        if r["type"] != "MR_ACCRUAL":
            continue
        u, e = _s(r.get("unit_id")), _s(r.get("event_id"))
        if u and e and e not in combined and e not in out.setdefault(u, []):
            out[u].append(e)
    return out


def _inclusion(ctx, fm, fleet: _Fleet, units: list[str], mode: str, reserves: dict | None = None):
    """→ (included {(unit, event)}, missing_status [...], skipped [...]). Every event with a rate on
    the unit is checked (review P1-4): an event the projection cannot trigger is named, never left
    to be "retained by lessor" in silence."""
    included, missing, skipped = set(), [], []
    reserves = reserves or {}
    for u in units:
        evs = _unit_events(ctx, fleet, u)
        defined = set(_defined_events(ctx, fleet, u))
        for e in reserves.get(u, []):
            if e not in evs:
                evs.append(e)
        info = {e: (bool(_levs_for(fm, fleet, u, e)) or _has_cost(ctx, fm, fleet, u, e)) for e in evs}
        status = {e: ctx.has_status(u, e) for e in evs}
        if not any(status.values()) and not any(info.values()):
            if evs:
                skipped.append({"unit_id": u, "event_id": None, "reason": "no status, no rate, no cost"})
            continue
        miss, untracked, no_llp = [], [], False
        for e in evs:
            if not info[e]:
                skipped.append({"unit_id": u, "event_id": e, "reason": "no rate or cost"})
                continue
            included.add((u, e))
            if mode == "performed":
                continue
            if e.upper() == "LLP":
                no_llp = no_llp or not status[e]
            elif e not in defined:
                untracked.append(e)
            elif not status[e]:
                miss.append(e)
        if miss or untracked or no_llp:
            k = fleet.kind(u)
            who = {"ENGINE": f"ESN {u}", "APU": f"APU S/N {u}", "AIRFRAME": u}.get(k, f"S/N {u}")
            typ = fleet.unit_type(u)
            details = []
            if miss:
                details.append({"event_ids": miss, "reason": "no_status",
                                "text": f"{who}: no current status for {', '.join(miss)} — shop visits not projected."})
            if no_llp:
                details.append({"event_ids": ["LLP"], "reason": "no_llp_list",
                                "text": f"{who}: no LLP list — LLP replacements not projected."})
            if untracked and not typ and k in ("ENGINE", "APU"):
                details.append({"event_ids": untracked, "reason": "no_unit_type",
                                "text": _no_type_text(ctx, fleet, u, k)})
            elif untracked:
                where = f"the Events sheet for {typ}" if typ else "the Events sheet (no unit type known)"
                inf = (getattr(ctx, "inferred_types", None) or {}).get(u) or {}
                how = ""
                if typ and inf.get("type") == typ and inf.get("source"):
                    how = (f" (type {typ} taken from the " + ("Thrust_Map" if inf["source"] == "thrust_map" else "aircraft family")
                           + (f" for {inf['family']}" if inf.get("family") else "") + ")")
                details.append({"event_ids": untracked, "reason": "not_in_events",
                                "text": f"{who}: {', '.join(untracked)} not in {where}{how} — shop visits not projected."})
            ids = [e for d in details for e in d["event_ids"]]
            missing.append({"unit_id": u, "serial": fleet.serial(u), "unit_kind": k or None, "event_ids": ids,
                            "text": " ".join(d["text"] for d in details), "details": details})
    return included, missing, skipped


def _no_type_text(ctx, fleet: _Fleet, u: str, kind: str) -> str:
    """Engine / APU without a type (alignment #10): what to set and where, with the type expected from
    the aircraft's Thrust_Map / family when one is known."""
    word = "Engine" if kind == "ENGINE" else "APU"
    tail = fleet.tail_of(u)
    fam = fleet.aircraft.get(tail, {}).get("family", "") if tail else ""
    exp = []
    tm = ctx.ds.get("Thrust_Map")
    if kind == "ENGINE" and fam and tm is not None and not tm.empty and {"Aircraft_Type", "Engine_Type"} <= set(tm.columns):
        for r in tm.to_dict("records"):
            if _s(r.get("Aircraft_Type")).upper() == fam.upper() and _s(r.get("Engine_Type")) \
                    and _s(r.get("Engine_Type")) not in exp:
                exp.append(_s(r.get("Engine_Type")))
    hint = f" ({' or '.join(exp)} expected for {fam})" if exp else (f" (aircraft {fam})" if fam else "")
    return (f"{word} {u} has no {word.lower()} type — set Unit_Type in My Database → Fleet → Engines & APUs{hint}; "
            "shop visits not projected.")


# ───────────────────────── event costs (spec §1.3) ─────────────────────────

def _visit_lease(fm, fleet: _Fleet, uid: str, start) -> tuple[dict | None, bool]:
    """(lease covering the visit, outside) — outside = the unit is leased but no lease covers it."""
    cands = _leases_for(fm, fleet, uid)
    cands.sort(key=lambda l: 0 if l["asset_id"] == uid else 1)
    for l in cands:
        if l["delivery"] <= start <= l["redelivery"]:
            return l, False
    return None, bool(cands)


def _base_currency(ds) -> str:
    cfg = ds.get("Config")
    if cfg is not None and not cfg.empty and {"Setting", "Value"} <= set(cfg.columns):
        for r in cfg.to_dict("records"):
            if _s(r.get("Setting")) == "Base_Currency" and _s(r.get("Value")):
                return _s(r.get("Value")).upper()
    return "USD"


def _event_cost(ctx, fm, fleet: _Fleet, lease, uid: str, e: str, visit: dict, dflt_cur: str):
    """(amount, currency, note, shared) of one event of a visit, or None (no cost known). The same cost
    the claim is priced on. ``shared`` = (lease, combined event, claim month) when the cost is a
    combined rate's own ``event_cost`` — one cost for all the covered events claimed together."""
    cur0 = (lease["currency"] if lease else "") or dflt_cur
    if visit["source"] == "actual_visit" and visit["costs"].get(e) is not None:
        return fe.r2(visit["costs"][e]), visit["currencies"].get(e) or cur0, "actual cost", None
    if e.upper().startswith("LLP_"):
        sn = e[4:]
        levs = [v for v in _levs_for(fm, fleet, uid, "LLP") if v["event_id"] == "LLP"]
        esc = (levs[0]["esc_pct"] or 0.0) if levs else 0.0
        part = next((p for p in ctx.llp_parts().get(uid, []) if str(p.get("sn")) == sn), None)
        y = visit["start"].year
        if part and part.get("prices"):
            from fleet_erp.technical import engine as tech
            pr, _y = tech.price_in(part["prices"], y)
            if pr is not None:
                amt = pr * (1 + esc / 100) ** max(0, y - max(part["prices"]))
                return fe.r2(amt), (part.get("currency") or cur0), "LLP catalogue", None
        c = visit["costs"].get(e)
        if c is not None:
            if visit["source"] != "actual_visit" and levs and lease is not None:
                # no catalogue price list: the part price escalated like the LLP rate (as the claim)
                lev = next((v for v in levs if v["lease_id"] == lease["lease_id"]), levs[0])
                c = c * fe._factor(lev, lease, fe._ms(visit["start"]))
            return fe.r2(c), visit["currencies"].get(e) or cur0, "LLP catalogue", None
        return None
    pool = False
    if lease is not None:
        levs = [v for v in fm.lease_events if v["lease_id"] == lease["lease_id"] and v["event_id"] == e
                and (v["unit_id"] in (uid, ""))]
        levs.sort(key=lambda v: 0 if v["unit_id"] == uid else 1)
        comb = [v for v in fm.lease_events if v["lease_id"] == lease["lease_id"]
                and e.upper() in [c.upper() for c in fe.covers(v)]]
        pool = bool(comb)
        for v in levs + comb:
            amt = fe._lease_event_cost(v["params"] or {}, v, lease, visit["start"])
            if amt is not None:
                shared = None
                if v in comb:
                    cm = fe._ms(visit["return"])
                    rd = fe._ms(lease["redelivery"])
                    if fe._ms(visit["start"]) <= rd < cm:
                        cm = rd
                    shared = (lease["lease_id"], v["event_id"], cm)
                return fe.r2(amt), (v.get("currency") or cur0), "lease event cost", shared
    hit = fe._ec_lookup(ctx, lease or {"asset_id": fleet.tail_of(uid) or uid}, uid, e, visit["start"].year, pool)
    if hit is not None:
        af = hit.get("active_from_year")
        return hit["amount"], hit["currency"] or cur0, f"Event Costs {af if af is not None else ''}".strip(), None
    return None


# ───────────────────────── the cash flow ─────────────────────────

def _empty(asset, kind, mode, issues=None) -> dict:
    return {"asset": asset, "kind": kind, "mode": mode, "status_month": None, "last_utilisation_month": None,
            "lease_ids": [], "rates": [], "hidden_rates": [], "lines": [], "visits": [], "totals": [],
            "utilisation": [], "end_of_lease": [], "missing_status": [], "skipped": [],
            "issues": [list(i) for i in (issues or [])]}


def cashflow_by_asset(ds, proj, asset: str, kind: str | None = None, mode: str = "combined",
                      frm=None, to=None, rates=None, cache: dict | None = None) -> dict:
    """The per-asset cash flow (spec §2.1). ``rates``: list / comma text of rate labels to show
    (blank = all). Never raises on finance data."""
    mode = (mode or "combined").lower()
    if mode not in MODES:
        raise ValueError("mode must be performed, projection or combined")
    asset = _s(asset)
    if not _active(ds):
        return _empty(asset, kind, mode)
    res = mode_result(ds, proj, mode, cache)
    ctx, fm = res.ctx, res.model
    if ctx is None:
        return _empty(asset, kind, mode, res.issues)
    fleet = _Fleet(ds, ctx, fm)
    k, units = fleet.resolve(asset, kind)
    if k is None:
        return _empty(asset, kind, mode, [("WARNING", f"{asset or '(blank)'}: unknown {(kind or 'asset').lower()}.")])
    S = ctx.as_of_month
    uset = set(units)
    own_leases = [l for l in fm.leases if l["asset_id"] in uset]
    own_ids = {l["lease_id"] for l in own_leases}
    lease_by = {l["lease_id"]: l for l in fm.leases}
    dflt_cur = _base_currency(ds)

    # ── engine lines of the asset ──
    df = res.lines
    rows: list[dict] = []
    if df is not None and not df.empty:
        sel = df[df["lease_id"].isin(own_ids)
                 | (df["unit_id"].astype(str).isin(uset) & ~df["type"].isin(["RENT", "RENT_REDUCTION"]))]
        rows = sel.to_dict("records")
    all_rows = rows
    if mode == "performed":
        rows = [r for r in rows if r["month"] <= S]
    elif mode == "projection":
        rows = [r for r in rows if r["month"] > S]

    # ── approved rent invoices replace the rent estimate (spec §8) ──
    rows = _rent_from_invoices(ds, rows, own_leases, S, mode)

    # ── projection opening (spec §3) ──
    if mode == "projection":
        _opening_flags(rows, all_rows, fm, ctx)

    # ── visits and event costs (spec §5) ──
    included, missing, skipped = _inclusion(ctx, fm, fleet, units, mode, _reserves(all_rows, fm))
    visits_out, cost_rows = [], []
    shared_seen: set = set()
    for v in ctx.visits():
        u = v["unit_id"]
        if u not in uset:
            continue
        evs = [e for e in v["events"]
               if (u, "LLP" if e.upper().startswith("LLP_") else e) in included
               and (v["source"] == "actual_visit" or ctx.has_status(u, e))]
        if not evs:
            continue
        lease, outside = _visit_lease(fm, fleet, u, v["start"])
        if outside:
            continue                                            # leased unit, visit outside every lease
        vflags = []
        for e in evs:
            got = _event_cost(ctx, fm, fleet, lease, u, e, v, dflt_cur)
            if got is None:
                vflags.append("no_event_cost")
                continue
            amt, cur, note, shared = got
            if shared is not None:
                if shared in shared_seen:                       # one combined-rate cost per claim
                    continue
                shared_seen.add(shared)
            label = _cost_label(fm, fleet, lease, u, e)
            res_cur = next((r["currency"] for r in all_rows if r["type"] == "MR_ACCRUAL"
                            and fleet.label(_s(r["unit_id"]), _s(r["event_id"]), lease_by.get(r.get("lease_id"))) == label), None)
            fl = ["cost_currency_differs"] if res_cur and cur and cur != res_cur else []
            vflags += fl
            cost_rows.append({"month": fe._ms(v["start"]), "lease_id": lease["lease_id"] if lease else None,
                              "period_no": fe._period_at(fe._periods(lease, ctx), v["start"]) if lease else None,
                              "asset_id": lease["asset_id"] if lease else u, "unit_id": u, "event_id": e,
                              "type": "EVENT_COST", "amount": amt, "currency": cur, "units": None, "rate": None,
                              "balance_after": None, "cf_source": "actual_visit" if v["source"] == "actual_visit" else "projected",
                              "in_shop_days": v["tat_days"], "visit_id": v["visit_id"], "flags": fl,
                              "note": f"{note}; {v['names'].get(e, e)}", "_label": label})
        visits_out.append({"v": v, "events": evs, "flags": sorted(set(vflags)), "lease": lease})
    if mode == "performed":
        cost_rows = [r for r in cost_rows if r["month"] <= S]
    elif mode == "projection":
        cost_rows = [r for r in cost_rows if r["month"] > S]

    # ── output lines ──
    lines = [_out(r, asset, fleet, lease_by) for r in rows] + [_out(r, asset, fleet, lease_by) for r in cost_rows]
    lines.sort(key=lambda x: (x["month"], _ORDER.get(x["line_type"], 9), x["unit_id"] or "", x["rate_label"]))
    order = {u: i for i, u in enumerate(units)}
    rate_list = []
    for x in sorted(lines, key=lambda x: (0 if x["rate_label"] == "Rent" else 1, order.get(x["unit_id"], 99),
                                          x["rate_label"])):
        if x["rate_label"] not in [r["rate_label"] for r in rate_list]:
            rate_list.append({"rate_label": x["rate_label"], "unit_id": x["unit_id"], "serial": x["serial"],
                              "event_id": x["event_id"], "currency": x["currency"]})

    # ── visits ──
    claims: dict[str, dict] = {}
    for x in lines:
        if x["visit_id"] and x["line_type"] in ("MR_CLAIM", "LESSOR_CONTRIBUTION", "EVENT_COST"):
            c = claims.setdefault(x["visit_id"], {"claim": 0.0, "lc": 0.0, "cost": None, "claim_month": None,
                                                  "flags": set(), "currency": None})
            if x["line_type"] == "MR_CLAIM":
                c["claim"] += x["amount"]
                c["claim_month"] = c["claim_month"] or x["month"]
                c["flags"] |= {f for f in x["flags"] if f in ("claimed_at_redelivery", "cap_binding",
                                                               "above_cap_forfeited", "cost_currency_differs")}
            elif x["line_type"] == "LESSOR_CONTRIBUTION":
                c["lc"] += x["amount"]
            else:
                c["cost"] = (c["cost"] or 0.0) + x["amount"]
                c["currency"] = c["currency"] or x["currency"]
    a, b = _month(frm), _month(to)
    visits = []
    for item in visits_out:
        v = item["v"]
        c = claims.get(v["visit_id"], {"claim": 0.0, "lc": 0.0, "cost": None, "claim_month": None,
                                       "flags": set(), "currency": None})
        sm, rm = fe._ms(v["start"]), fe._ms(v["return"])
        cm = pd.Timestamp(c["claim_month"]) if c["claim_month"] else None
        if mode == "performed" and sm > S and (cm is None or cm > S):
            continue
        if mode == "projection" and v["source"] != "projected" and (cm is None or cm <= S):
            continue
        inside = [t for t in (sm, cm or rm) if (a is None or t >= a) and (b is None or t <= b)]
        if not inside:
            continue
        cost = fe.r2(c["cost"]) if c["cost"] is not None else None
        own = fe.r2(cost - abs(c["claim"]) - abs(c["lc"])) if cost is not None else None
        flags = sorted(set(item["flags"]) | c["flags"] | ({"own_share_negative"} if own is not None and own < 0 else set()))
        cdate = None
        if cm is not None:
            cdate = item["lease"]["redelivery"] if "claimed_at_redelivery" in c["flags"] and item["lease"] else v["return"]
        visits.append({"visit_id": v["visit_id"], "unit_id": v["unit_id"], "serial": fleet.serial(v["unit_id"]),
                       "event_ids": item["events"], "start": _ymd(v["start"]), "tat_days": v["tat_days"],
                       "return": _ymd(v["return"]), "visit_month": _ymd(sm), "return_month": _ymd(rm),
                       "claim_month": _ymd(cm), "claim_date": _ymd(cdate), "cost": cost, "claim": fe.r2(c["claim"]),
                       "lessor_contribution": fe.r2(c["lc"]), "own_share": own,
                       "currency": c["currency"], "source": v["source"], "flags": flags})

    # ── end-of-lease position per reserve (whole lease, before the window) ──
    eol = _end_of_lease(lines, lease_by, fleet, S, mode)

    # ── window and hidden rates (never change amounts) ──
    show = _rate_set(rates)
    if a is not None:
        lines = [x for x in lines if x["month"] >= _ymd(a)]
    if b is not None:
        lines = [x for x in lines if x["month"] <= _ymd(b)]
    # month totals and the flying cover every rate: hiding a rate never changes them (review P1-7)
    totals = _totals(lines)
    util = _utilisation(ctx, fm, fleet, k, units, lines)
    lids = sorted({x["lease_id"] for x in lines if x["lease_id"]} | own_ids)
    hidden = []
    if show:
        hidden = [r["rate_label"] for r in rate_list if r["rate_label"] not in show]
        lines = [x for x in lines if x["rate_label"] in show]

    # ── status and utilisation months ──
    tail = units[0] if k == "AIRCRAFT" else (fleet.tail_of(asset) or None)
    hist_keys = [asset] if k == "AIRCRAFT" else [asset, tail]
    B = None
    for key in hist_keys:
        ms = [m for m in ctx.hist.get(key or "", {}) if m <= S]
        if ms:
            B = max(ms)
            break
    words = set(units) | set(lids)
    issues = [[lv, _words(msg)] for lv, msg in res.issues if any(w and w in msg for w in words)]
    return {"asset": asset, "kind": k, "mode": mode, "status_month": _ymd(S), "last_utilisation_month": _ymd(B),
            "lease_ids": lids, "rates": rate_list, "hidden_rates": hidden, "lines": lines, "visits": visits,
            "totals": totals, "utilisation": util, "end_of_lease": eol, "missing_status": missing,
            "skipped": skipped, "issues": issues}


def _utilisation(ctx, fm, fleet: _Fleet, kind: str, units: list[str], lines: list[dict]) -> list[dict]:
    """The asset's flying per month of the returned window (review P1-8): an aircraft = its tail's
    FH / FC (reported up to the status month, projected after it, nil while the aircraft is in an
    airframe check) and its APU's running hours; an engine / APU = the unit's own flying (inherited
    from its aircraft when it has no figures, off while in the shop). ``in_shop_days_by_unit`` = the
    days each unit of the asset is in the shop that month (units with 0 days left out)."""
    if not lines:
        return []
    host = units[0]
    apu = next((u for u in units if fleet.kind(u) == "APU"), None) if kind == "AIRCRAFT" else \
        (host if kind == "APU" else None)
    k_param = None
    if apu:
        for l in _leases_for(fm, fleet, apu):
            for v in fm.lease_events:
                if v["lease_id"] == l["lease_id"] and v["basis"] == "APU_HR" and v["unit_id"] in (apu, ""):
                    k_param = k_param or fe._f((v["params"] or {}).get("apu_hr_per_fh"))
    months = sorted({x["month"] for x in lines})
    m, last = pd.Timestamp(months[0]), pd.Timestamp(months[-1])
    out = []
    while m <= last:
        u = ctx.util(host, m)
        h = ctx.apu_hours(apu, m, k_param) if apu else None
        shop = {}
        for x in units:
            d = ctx.in_shop_days(x, m)
            if d:
                shop[x] = d
        out.append({"month": _ymd(m), "fh": round(u[0], 2) if u else None, "fc": round(u[1], 2) if u else None,
                    "apu_hours": round(h, 2) if h is not None else None, "in_shop_days_by_unit": shop})
        m = m + pd.offsets.MonthBegin(1)
    return out


def _end_of_lease(lines: list[dict], lease_by: dict, fleet: _Fleet, S, mode: str) -> list[dict]:
    """Per reserve (and end-of-lease compensation) of a lease whose redelivery month lies in the mode
    (review P2-1): MR paid and claims paid over the lease months shown by the mode, the balance at
    redelivery, the amount retained by the lessor (a positive balance left at redelivery) and the
    end-of-lease compensation."""
    acc: dict[tuple, dict] = {}
    for x in lines:
        t = x["line_type"]
        if t not in _RESERVE and t != "EOL_COMP" or not x["lease_id"]:
            continue
        lease = lease_by.get(x["lease_id"])
        if lease is None:
            continue
        rm = _ymd(fe._ms(lease["redelivery"]))
        if (mode == "performed" and rm > _ymd(S)) or (mode == "projection" and rm <= _ymd(S)):
            continue
        key = (x["lease_id"], x["rate_label"])
        a = acc.setdefault(key, {"lease_id": x["lease_id"], "rate_label": x["rate_label"], "unit_id": x["unit_id"],
                                 "serial": x["serial"], "event_id": x["event_id"], "currency": x["currency"],
                                 "redelivery": _ymd(lease["redelivery"]), "mr_paid": 0.0, "claims_paid": 0.0,
                                 "balance_at_redelivery": None, "retained_by_lessor": None, "eol": None,
                                 "_bal_month": None})
        if t in ("MR_ACCRUAL", "GAP", "ADJ_DEBIT", "ADJ_CREDIT", "ANNUAL_ADJUSTMENT"):
            a["mr_paid"] += x["amount"]
        elif t in ("MR_CLAIM", "LESSOR_CONTRIBUTION"):
            a["claims_paid"] += -x["amount"]
        elif t in ("EOL_COMP", "EOL_OFFSET"):
            a["eol"] = (a["eol"] or 0.0) + x["amount"]
        if x["balance_after"] is not None and x["month"] <= rm and (a["_bal_month"] is None or x["month"] >= a["_bal_month"]):
            a["balance_at_redelivery"], a["_bal_month"] = x["balance_after"], x["month"]
    out = []
    for a in acc.values():
        if a.pop("_bal_month") is None and a["eol"] is None:
            continue
        a["mr_paid"], a["claims_paid"] = fe.r2(a["mr_paid"]), fe.r2(a["claims_paid"])
        if a["eol"] is not None:
            a["eol"] = fe.r2(a["eol"])
        if a["balance_at_redelivery"] is not None:
            a["retained_by_lessor"] = fe.r2(max(a["balance_at_redelivery"], 0.0))
        out.append(a)
    out.sort(key=lambda a: (a["redelivery"], a["lease_id"], a["rate_label"]))
    return out


def _rate_set(rates) -> set:
    if not rates:
        return set()
    if isinstance(rates, str):
        rates = rates.split(",")
    return {str(r).strip() for r in rates if str(r).strip()}


def _cost_label(fm, fleet: _Fleet, lease, uid: str, e: str) -> str:
    if e.upper().startswith("LLP_"):
        return fleet.label(uid, "LLP", lease)
    for v in _levs_for(fm, fleet, uid, e):
        if e.upper() in [c.upper() for c in fe.covers(v)]:
            return v["event_id"]
    return fleet.label(uid, e, lease)


def _rent_from_invoices(ds, rows: list[dict], leases: list[dict], S, mode: str) -> list[dict]:
    """Approved Rent invoice lines replace RENT + RENT_REDUCTION of their lease month (net)."""
    inv = ds.get("Invoice_Lines")
    if inv is None or inv.empty or not leases:
        return rows
    from fleet_erp.financial.reconcile import _lower, _yes
    ids = {l["lease_id"]: l for l in leases}
    got: dict[tuple, list] = {}
    for r in _lower(inv):
        if "approved" not in r or not _yes(r.get("approved")) or _s(r.get("line_type")).upper() != "RENT":
            continue
        lid, y, m, amt = _s(r.get("lease_id")), _num(r.get("year")), _num(r.get("month")), _num(r.get("amount"))
        if lid not in ids or y is None or m is None or amt is None:
            continue
        cur = _s(r.get("currency")).upper()
        if _s(r.get("category")).lower() == "other" or (cur and cur != _s(ids[lid]["currency"]).upper()):
            continue              # interest / fees, or another currency: never the lease's rent (review P1-2, P1-10)
        mm = pd.Timestamp(int(y), int(m), 1)
        if (mode == "performed" and mm > S) or (mode == "projection" and mm <= S):
            continue
        got.setdefault((lid, mm), []).append((amt, _s(r.get("currency")).upper(),
                                              f"{_s(r.get('invoice_no')) or _s(r.get('doc_id'))}/{_s(r.get('line_no'))}"))
    if not got:
        return rows
    out = [r for r in rows if not (r["type"] in ("RENT", "RENT_REDUCTION") and (r["lease_id"], r["month"]) in got)]
    for (lid, mm), items in got.items():
        old = [r for r in rows if r["type"] in ("RENT", "RENT_REDUCTION") and r["lease_id"] == lid and r["month"] == mm]
        est = fe.r2(sum(float(r["amount"]) for r in old))
        tot = fe.r2(sum(a for a, _c, _r in items))
        rent = [r for r in old if r["type"] == "RENT"]
        lease = ids[lid]
        fl = []
        if abs(tot - est) >= 0.005 and fe.flag_difference(tot, est):
            fl.append("invoice_difference")
        out.append({"month": mm, "lease_id": lid, "asset_id": lease["asset_id"], "unit_id": None, "event_id": None,
                    "type": "RENT", "amount": tot, "currency": items[0][1] or lease["currency"],
                    "period_no": (rent[-1].get("period_no") if rent else (old[-1].get("period_no") if old else None)),
                    "units": sum(float(r["units"] or 0) for r in rent) if rent else None,
                    "rate": rent[-1]["rate"] if rent else None, "balance_after": None, "cf_source": "invoiced",
                    "estimate_amount": est if abs(tot - est) >= 0.005 else None, "quantity_unit": "MONTH",
                    "flags": fl, "note": "approved invoice " + ", ".join(r for _a, _c, r in items)})
    return out


def _opening_flags(rows: list[dict], all_rows: list[dict], fm, ctx) -> None:
    """Projection: the first line of each reserve says where its opening balance comes from."""
    S = ctx.as_of_month
    seen = set()
    for r in sorted(rows, key=lambda r: (r["month"], _ORDER.get(r["type"], 9))):
        if r["type"] not in _RESERVE:
            continue
        key = (r["lease_id"], r["event_id"], r["unit_id"])
        if key in seen:
            continue
        seen.add(key)
        entered = any(o["lease_id"] == key[0] and o["event_id"] == key[1] and o["unit_id"] in (key[2], "")
                      and o["as_of"] <= ctx.status_end for o in fm.opening_balances)
        if entered:
            continue
        past = any(x["lease_id"] == key[0] and x["event_id"] == key[1] and x["unit_id"] == key[2]
                   and x["month"] <= S and x["type"] in ("MR_ACCRUAL", "GAP", "ADJ_DEBIT", "ADJ_CREDIT", "ANNUAL_ADJUSTMENT", "MR_CLAIM")
                   and abs(float(x["amount"] or 0)) >= 0.005 for x in all_rows)
        f = list(r.get("flags") or []) if isinstance(r.get("flags"), list) else []
        r["flags"] = f + ["opening_from_history" if past else "no_opening_balance"]


def _out(r: dict, asset: str, fleet: _Fleet, lease_by: dict) -> dict:
    t = r["type"]
    lease = lease_by.get(r.get("lease_id"))
    rent = t in ("RENT", "RENT_REDUCTION")
    uid = _s(r.get("unit_id")) or None
    if rent or uid is None:
        uid_out = (lease["asset_id"] if lease else uid) if rent else uid
    else:
        uid_out = uid
    label = r.get("_label") or ("Rent" if rent else fleet.label(uid, _s(r.get("event_id")) or None, lease))
    flags = r.get("flags")
    flags = list(flags) if isinstance(flags, (list, tuple)) else []
    est = _num(r.get("estimate_amount"))
    shop = _num(r.get("in_shop_days"))
    src = _s(r.get("cf_source"))
    if not src:
        m = r["month"]
        src = "estimate" if m <= fleet.ctx.as_of_month else "projected"
        if _s(r.get("tag")) == "actual" and t != "MR_BALANCE":
            src = "invoiced"
    qty = None if t in _NO_QTY else _num(r.get("units"))
    qty = None if qty is None else round(qty, 6)
    qunit = (_s(r.get("quantity_unit")) or None) if qty is not None else None
    if qunit == "MONTH" and t != "RENT":
        flags = [f for f in flags if f != "in_shop"]          # a per-month rate does not change in the shop
    pno = _num(r.get("period_no"))
    return {"month": _ymd(r["month"]), "asset": asset, "lease_id": _s(r.get("lease_id")) or None,
            "period_no": int(pno) if pno is not None else None,
            "unit_id": uid_out, "serial": fleet.serial(uid_out, lease),
            "event_id": _s(r.get("event_id")) or None, "rate_label": label, "line_type": t,
            "quantity": qty, "quantity_unit": qunit,
            "rate": _num(r.get("rate")) if t in _RATE_TYPES else None, "amount": fe.r2(r["amount"] or 0.0),
            "currency": _s(r.get("currency")) or None,
            "balance_after": (fe.r2(r["balance_after"]) if _num(r.get("balance_after")) is not None else None)
            if t in _RESERVE else None,
            "source": src, "estimate_amount": est, "in_shop_days": int(shop) if shop is not None else None,
            "visit_id": _s(r.get("visit_id")) or None, "flags": flags, "note": _words(_s(r.get("note")))}


# ───────────────────────── user words (notes, issues, exports) ─────────────────────────

_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_METHOD = {"FLAT": "Flat rate", "RATIO_CURVE": "Rate by FH:FC ratio", "RATIO_DERATE_BANDS": "Rate by ratio, derate bands",
           "RATIO_DERATE_POINTS": "Rate by ratio and derate"}
_BASIS = {"FH": "FH", "FC": "FC", "APU_HR": "APU hour", "MONTH": "month"}
_LEDGER = {"Accrual": "MR paid", "Claim": "claim", "Adjustment": "adjustment", "Payment": "payment",
           "Reimbursement": "reimbursement", "Transfer": "transfer",
           "Close paid": "balance closed (paid to airline)", "Close kept": "balance closed (kept by lessor)"}


def _thousands(m) -> str:
    return f"{float(m.group(0)):,.2f}"


def _words(text: str) -> str:
    """Engine notes and messages in the words of the screen (review P3-9): approved invoice lines by
    number and line, "our figure" for the calculated value, MR paid, numbers with thousands
    separators, dates as "30 Jun 2026"."""
    if not text:
        return text or ""
    t = text
    # approved invoices: "MR_Ledger Accrual; INV/2; from approved invoice" → "Approved invoice INV line 2"
    t = re.sub(r"MR_Ledger (\w+); ([^;]+?)/([^;/]+); from approved invoice",
               lambda m: f"Approved invoice {m.group(2)} line {m.group(3)}"
               + ("" if m.group(1) == "Accrual" else f" ({_LEDGER.get(m.group(1), m.group(1).lower())})"), t)
    t = re.sub(r"approved invoice ((?:[^,;/]+/[^,;/]+)(?:, [^,;/]+/[^,;/]+)*)",
               lambda m: "Approved invoice " + ", ".join(
                   f"{a} line {b}" for a, b in (x.rsplit("/", 1) for x in m.group(1).split(", "))), t)
    t = re.sub(r"MR_Ledger (\w+)", lambda m: f"MR ledger: {_LEDGER.get(m.group(1), m.group(1).lower())}", t)
    t = re.sub(r"\b(FLAT|RATIO_CURVE|RATIO_DERATE_BANDS|RATIO_DERATE_POINTS) per (FH|FC|APU_HR|MONTH)\b",
               lambda m: f"{_METHOD[m.group(1)]} per {_BASIS[m.group(2)]}", t)
    t = t.replace("; computed ", "; our figure ").replace("EOL not computed", "no end-of-lease figure")
    t = t.replace("computed adjustment", "our adjustment").replace("negative Accrual", "negative MR amount")
    t = re.sub(r"\bcomputed\b", "calculated", t)
    t = re.sub(r"\bperformed\b", "actual", t)
    t = re.sub(r"\b[Aa]ccrued\b", "billed", t)
    t = re.sub(r"\b[Aa]ccruals?\b", "MR paid", t)
    t = t.replace("Event_Costs", "Event Costs").replace("Event_History", "Event History") \
        .replace("Rate_History", "Rate history").replace("MR_Opening_Balances", "Entered balances")
    t = re.sub(r"(?<![\d,.])-?\d{4,}\.\d{2}(?!\d)", _thousands, t)
    t = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b",
               lambda m: f"{int(m.group(3))} {_MON[int(m.group(2)) - 1]} {m.group(1)}"
               if 1 <= int(m.group(2)) <= 12 else m.group(0), t)
    return t


def _totals(lines: list[dict]) -> list[dict]:
    """Per month and currency: rent, mr, eol, event_costs, claims, closed (balance closed, paid to the airline),
    own_share, total (never mixed). Transfers between reserves, balances kept by the lessor and the reserve
    balance are no cash."""
    acc: dict[tuple, dict] = {}
    groups = {"rent": ("RENT", "RENT_REDUCTION"), "mr": ("MR_ACCRUAL", "GAP", "ADJ_DEBIT", "ADJ_CREDIT", "ANNUAL_ADJUSTMENT"),
              "eol": ("EOL_COMP", "EOL_OFFSET"), "event_costs": ("EVENT_COST",), "claims": ("MR_CLAIM", "LESSOR_CONTRIBUTION"),
              "closed": ("BALANCE_CLOSED",)}
    for x in lines:
        g = next((k for k, ts in groups.items() if x["line_type"] in ts), None)
        if g is None:
            continue
        t = acc.setdefault((x["month"], x["currency"]), {"month": x["month"], "currency": x["currency"], "rent": 0.0,
                                                         "mr": 0.0, "eol": 0.0, "event_costs": 0.0, "claims": 0.0,
                                                         "closed": 0.0})
        t[g] += x["amount"]
    out = []
    for key in sorted(acc, key=lambda k: (k[0], k[1] or "")):
        t = acc[key]
        for g in groups:
            t[g] = fe.r2(t[g])
        t["own_share"] = fe.r2(t["event_costs"] + t["claims"])
        t["total"] = fe.r2(t["rent"] + t["mr"] + t["eol"] + t["event_costs"] + t["claims"] + t["closed"])
        out.append(t)
    return out


# ───────────────────────── asset picker ─────────────────────────

def list_assets(ds, proj, cache: dict | None = None) -> list[dict]:
    """Assets for the picker: {kind, id, label, lease_ids, first_month, last_month, has_status}."""
    if not _active(ds):
        return []
    res = mode_result(ds, proj, "combined", cache)
    ctx, fm = res.ctx, res.model
    if ctx is None:
        return []
    fleet = _Fleet(ds, ctx, fm)
    cand: dict[tuple, None] = {}
    for t, a in fleet.aircraft.items():
        cand[("AIRCRAFT", t)] = None
        for u, _p in a["units"]:
            k = fleet.kind(u)
            if k in ("ENGINE", "APU"):
                cand[(k, u)] = None
    comp = ds.get("Components")
    if comp is not None and not comp.empty:
        idc = "Component_ID" if "Component_ID" in comp.columns else "Unit_ID"
        for r in comp.to_dict("records"):
            k = _s(r.get("Unit_Kind")).upper()
            if k in ("ENGINE", "APU") and _s(r.get(idc)):
                cand[(k, _s(r.get(idc)))] = None
    for l in fm.leases:
        if l["asset_kind"] in KINDS:
            cand[(l["asset_kind"], l["asset_id"])] = None
    df = res.lines
    ctx.has_status("", "")                                    # builds ctx._status (unit, event) / LLP units
    have_status = {u for (u, _e) in ctx._status[0]} | set(ctx._status[1])
    out = []
    for (k, i) in cand:
        _k, units = fleet.resolve(i, k)
        if not units:
            continue
        uset = set(units)
        lids = sorted({l["lease_id"] for l in fm.leases if l["asset_id"] in uset}
                      | ({str(x) for x in df.loc[df["unit_id"].astype(str).isin(uset), "lease_id"].dropna()}
                         if df is not None and not df.empty else set()))
        months = []
        if df is not None and not df.empty:
            sel = df[df["lease_id"].isin(lids) & (df["asset_id"].isin(uset) | df["unit_id"].astype(str).isin(uset))] \
                if k != "AIRCRAFT" else df[df["lease_id"].isin(lids)]
            if k != "AIRCRAFT":
                sel = sel[sel["unit_id"].astype(str).isin(uset) | sel["asset_id"].isin(uset)]
            months = list(sel["month"])
        months += [fe._ms(v["start"]) for v in ctx.visits() if v["unit_id"] in uset]
        typ = fleet.unit_type(i)
        label = (f"{i} ({typ})" if typ else i) if k == "AIRCRAFT" else \
            (f"{'ESN' if k == 'ENGINE' else 'APU'} {i}" + (f" ({typ})" if typ else ""))
        out.append({"kind": k, "id": i, "label": label, "lease_ids": lids,
                    "first_month": _ymd(min(months)) if months else None,
                    "last_month": _ymd(max(months)) if months else None,
                    "has_status": bool(uset & have_status)})
    order = {k: n for n, k in enumerate(KINDS)}
    out.sort(key=lambda x: (order[x["kind"]], x["id"]))
    return out


# ───────────────────────── export ─────────────────────────

def export_csv(result: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(LINE_KEYS)
    for x in result.get("lines", []):
        w.writerow([";".join(x[k]) if k == "flags" else ("" if x.get(k) is None else x.get(k)) for k in LINE_KEYS])
    return buf.getvalue()


MODE_LABEL = {"performed": "Actual", "projection": "Projected", "combined": "Actual & projected"}
SOURCE_LABEL = {"invoiced": "Approved", "estimate": "Estimate", "projected": "Projected", "actual_visit": "Recorded visit",
                "entered": "Entered"}
TYPE_LABEL = {"RENT": "Rent", "RENT_REDUCTION": "Rent reduction", "MR_ACCRUAL": "MR paid", "GAP": "Gap",
              "MR_BALANCE": "MR balance", "MR_CLAIM": "Claim", "LESSOR_CONTRIBUTION": "Lessor contribution",
              "EVENT_COST": "Event cost", "ADJ_DEBIT": "Adjustment", "ADJ_CREDIT": "Adjustment",
              "ANNUAL_ADJUSTMENT": "Annual adjustment", "EOL_COMP": "End of lease", "MR_PAYMENT": "MR payment", "MR_REIMBURSEMENT": "Reimbursement",
              "MR_TRANSFER": "Transfer", "BALANCE_CLOSED": "Balance closed (paid to airline)",
              "BALANCE_KEPT": "Balance closed (kept by lessor)", "EOL_OFFSET": "MR balance set against end of lease",
              "MR_RETAINED": "MR balance kept by lessor"}
FLAG_LABEL = {"no_utilisation": "No utilisation reported", "estimated": "Estimate · no utilisation entered", "ratio_undefined": "No cycles: previous FH/FC ratio used",
              "in_shop": "In the shop part of the month", "part_month": "Part month",
              "invoice_difference": "Invoice differs from our estimate", "gap_unknown": "Gap unknown (no TSN/CSN reading)",
              "gap_negative": "Status below the reported flying (not credited)",
              "status_date_differs": "Status date not in the status month", "balance_entered": "Entered balance",
              "claimed_at_redelivery": "Back after redelivery: claimed at redelivery",
              "cap_binding": "Claim limited by the cap", "above_cap_forfeited": "Balance above the cap forfeited",
              "cost_currency_differs": "Event cost in another currency", "no_event_cost": "No event cost found",
              "opening_from_history": "Opening balance from the actual history",
              "no_opening_balance": "No opening balance: starts at 0", "own_share_negative": "Claim above the cost"}
LINE_HEADERS = {"month": "Month", "asset": "Asset", "lease_id": "Lease", "period_no": "Period", "unit_id": "Unit",
                "serial": "Serial", "event_id": "Event", "rate_label": "Rate", "line_type": "Line",
                "quantity": "Quantity", "quantity_unit": "Per", "rate": "Rate per unit", "amount": "Amount",
                "currency": "Currency", "balance_after": "Balance after", "source": "Source",
                "estimate_amount": "Our estimate", "in_shop_days": "In-shop days", "visit_id": "Shop visit",
                "flags": "Flags", "note": "Note"}
_UNIT_WORD = {"FH": "FH", "FC": "FC", "APUH": "APU h", "MONTH": "months"}
_MONEY = "#,##0.00"
_MR = ("MR_ACCRUAL", "GAP", "ADJ_DEBIT", "ADJ_CREDIT", "ANNUAL_ADJUSTMENT")
_CLAIM = ("MR_CLAIM", "LESSOR_CONTRIBUTION")


def _flag_words(flags) -> str:
    return "; ".join(FLAG_LABEL.get(f, f.replace("_", " ")) for f in (flags or []))


def _source_word(x: dict) -> str:
    if x["line_type"] == "GAP":
        return "Gap"
    return SOURCE_LABEL.get(x.get("source") or "", x.get("source") or "")


def _xdate(v):
    return None if not v else pd.Timestamp(v).to_pydatetime()


def export_xlsx(result: dict) -> bytes:
    """Sheet "Cash flow": one row per month, a column group per rate as on screen (MR paid only in the
    MR column; event cost and claim in their own columns) and the month totals per currency (every
    rate, also hidden ones); sheets "Visits", "End of lease" and "Lines" (every line). Screen words
    and #,##0.00 number formats (review P1-6, P1-7, P3-8)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    bold, ital = Font(bold=True), Font(italic=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Cash flow"
    lines = result.get("lines", [])
    labels = [r["rate_label"] for r in result.get("rates", []) if any(x["rate_label"] == r["rate_label"] for x in lines)]
    curs = sorted({t["currency"] or "" for t in result.get("totals", [])})
    tot_fields = [("Rent", "rent"), ("MR paid", "mr"), ("End of lease", "eol"), ("Event costs", "event_costs"),
                  ("Claims", "claims"), ("Balance closed", "closed"), ("Shop net (cost − claims)", "own_share"),
                  ("Total", "total")]
    ws.cell(1, 1, f"{result.get('asset')} — {MODE_LABEL.get(result.get('mode'), result.get('mode'))}").font = bold
    hidden = result.get("hidden_rates") or []
    if hidden:
        ws.cell(1, 4, f"Hidden rates: {', '.join(hidden)}. Month totals still include every rate.").font = ital
    ws.cell(3, 1, "Month").font = bold

    def fields_of(lab: str) -> list[tuple[str, str]]:
        if lab == "Rent":
            return [("Rate", "rate"), ("Rent", "rent"), ("Source", "source")]
        mine = [x for x in lines if x["rate_label"] == lab]
        unit = next((x["quantity_unit"] for x in mine if x["line_type"] == "MR_ACCRUAL" and x["quantity_unit"]), None)
        out = [(f"Quantity ({_UNIT_WORD.get(unit, unit)})" if unit else "Quantity", "quantity"), ("Rate", "rate"),
               ("MR paid", "mr")]
        if any(x["line_type"] == "EOL_COMP" for x in mine):
            out.append(("End of lease", "eol"))
        return out + [("Event cost", "cost"), ("Claim", "claim"), ("Balance", "balance"), ("Source", "source")]

    groups = []
    col = 2
    for lab in labels:
        f = fields_of(lab)
        ws.cell(2, col, lab).font = bold
        ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + len(f) - 1)
        ws.cell(2, col).alignment = Alignment(horizontal="center")
        for j, (h, _k) in enumerate(f):
            ws.cell(3, col + j, h).font = bold
        groups.append((lab, col, f))
        col += len(f)
    tot_col = col
    for c in curs:
        ws.cell(2, col, f"Month total {c}".strip()).font = bold
        ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + len(tot_fields) - 1)
        ws.cell(2, col).alignment = Alignment(horizontal="center")
        for j, (h, _k) in enumerate(tot_fields):
            ws.cell(3, col + j, h).font = bold
        col += len(tot_fields)
    months = sorted({x["month"] for x in lines} | {t["month"] for t in result.get("totals", [])})
    for i, m in enumerate(months):
        r = 4 + i
        ws.cell(r, 1, _xdate(m)).number_format = "mmm yyyy"
        for lab, c0, f in groups:
            sel = [x for x in lines if x["month"] == m and x["rate_label"] == lab]
            if not sel:
                continue
            main = next((x for x in sel if x["line_type"] in ("MR_ACCRUAL", "RENT")), sel[0])
            bal = [x["balance_after"] for x in sel if x["balance_after"] is not None]
            qty = [x["quantity"] for x in sel if x["line_type"] in ("MR_ACCRUAL", "GAP") and x["quantity"] is not None]

            def total(types):
                got = [x["amount"] for x in sel if x["line_type"] in types]
                return fe.r2(sum(got)) if got else None
            src = _source_word(main)
            if src == "Estimate":
                src = "Estimate · not checked yet"
            vals = {"rate": main.get("rate"), "rent": total(("RENT", "RENT_REDUCTION")),
                    "quantity": round(sum(qty), 6) if qty else None, "mr": total(_MR), "eol": total(("EOL_COMP",)),
                    "cost": total(("EVENT_COST",)), "claim": total(_CLAIM), "balance": bal[-1] if bal else None,
                    "source": src}
            for j, (_h, key) in enumerate(f):
                cell = ws.cell(r, c0 + j, vals[key])
                if key != "source":
                    cell.number_format = _MONEY
        c0 = tot_col
        for c in curs:
            t = next((t for t in result.get("totals", []) if t["month"] == m and (t["currency"] or "") == c), None)
            for j, (_h, key) in enumerate(tot_fields):
                ws.cell(r, c0 + j, t[key] if t else None).number_format = _MONEY
            c0 += len(tot_fields)
    ws.freeze_panes = "B4"
    ws.column_dimensions["A"].width = 11

    # ── Visits ──
    wv = wb.create_sheet("Visits")
    vh = ["Shop visit", "Serial", "Events", "Start", "TAT days", "Return", "Claim month", "Claim date", "Event cost",
          "Claim", "Lessor contribution", "Own share", "Currency", "Source", "Flags"]
    wv.append(vh)
    for c in range(1, len(vh) + 1):
        wv.cell(1, c).font = bold
    for v in result.get("visits", []):
        wv.append([v["visit_id"], v["serial"], ", ".join(v["event_ids"]), _xdate(v["start"]), v["tat_days"],
                   _xdate(v["return"]), _xdate(v["claim_month"]), _xdate(v.get("claim_date")), v["cost"],
                   v["claim"], v["lessor_contribution"], v["own_share"], v["currency"],
                   SOURCE_LABEL.get(v["source"], v["source"]), _flag_words(v["flags"])])
        r = wv.max_row
        for c, fmt in ((4, "d mmm yyyy"), (6, "d mmm yyyy"), (7, "mmm yyyy"), (8, "d mmm yyyy"), (9, _MONEY),
                       (10, _MONEY), (11, _MONEY), (12, _MONEY)):
            wv.cell(r, c).number_format = fmt

    # ── End of lease ──
    we = wb.create_sheet("End of lease")
    eh = ["Lease", "Rate", "Serial", "Redelivery", "MR paid", "Claims paid", "Balance at redelivery",
          "Retained by lessor", "End of lease", "Currency"]
    we.append(eh)
    for c in range(1, len(eh) + 1):
        we.cell(1, c).font = bold
    for a in result.get("end_of_lease", []):
        we.append([a["lease_id"], a["rate_label"], a["serial"], _xdate(a["redelivery"]), a["mr_paid"], a["claims_paid"],
                   a["balance_at_redelivery"], a["retained_by_lessor"], a["eol"], a["currency"]])
        r = we.max_row
        we.cell(r, 4).number_format = "d mmm yyyy"
        for c in range(5, 10):
            we.cell(r, c).number_format = _MONEY

    # ── Lines ──
    wl = wb.create_sheet("Lines")
    wl.append([LINE_HEADERS[k] for k in LINE_KEYS])
    for c in range(1, len(LINE_KEYS) + 1):
        wl.cell(1, c).font = bold
    money_cols = {LINE_KEYS.index(k) + 1 for k in ("quantity", "rate", "amount", "balance_after", "estimate_amount")}
    for x in lines:
        row = []
        for k in LINE_KEYS:
            v = x.get(k)
            if k == "month":
                v = _xdate(v)
            elif k == "flags":
                v = _flag_words(v)
            elif k == "line_type":
                v = TYPE_LABEL.get(v, v)
            elif k == "source":
                v = _source_word(x)
            elif k == "quantity_unit":
                v = _UNIT_WORD.get(v, v) if v else None
            row.append(v)
        wl.append(row)
        r = wl.max_row
        wl.cell(r, 1).number_format = "mmm yyyy"
        for c in money_cols:
            wl.cell(r, c).number_format = _MONEY
    wl.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
