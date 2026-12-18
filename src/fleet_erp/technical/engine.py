"""
Technical Projection Engine (Stage 1)
=====================================
Projects every serialized unit (airframe / engine / APU) month-by-month from the
As-Of date, accumulating each monitored event's "since last shop visit" (SLSV)
against its driver (FH / FC / calendar), triggering a reset when it reaches its
hard limit, and cascading HARD-linked child resets. LLPs are projected from the
LLP report's SLSV (= life_limit − togo).

Output: a tidy Event Log DataFrame + the final per-unit status. No wide-column
string parsing — everything is driven by the relational tables.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta

from fleet_erp.ingestion.loader import Dataset

DEFAULT_HORIZON_MONTHS = 144


@dataclass
class Projection:
    events: pd.DataFrame          # one row per shop-visit / replacement event
    unit_status: pd.DataFrame     # final SLSV per unit × event
    dates: list[pd.Timestamp]
    horizon_end: pd.Timestamp
    sv_plan_v1: pd.DataFrame = None     # month × aircraft calendar of SV labels
    sv_plan_v2: pd.DataFrame = None     # event × aircraft matrix of dates
    aircraft_frames: dict = None        # {tail: monthly counter DataFrame}
    # per unit × event monthly SLSV series (read-only output, used by the financial
    # layer for redelivery condition). Additive only — does not affect the projection.
    unit_series: list = None
    # unit × event with no status (no Unit_Status counter / Last_SV_Date, no Event_History):
    # not projected (alignment 2026-12-18 #2). [{unit_id, tail, kind, unit_type, event_id, event_name, text}]
    missing_status: list = None


def _sv_label(position: str, event: str, is_llp: bool, unit_id: str | None = None) -> str:
    """Readable shop-visit label for the plans.

    Engine/APU events are prefixed with the actual serial (ESN / APU serial),
    not the position (LHENG/RHENG/APU), so each cell names the real component.
    """
    base = "LLP" if is_llp else event
    if position in ("AIRFRAME", "SPARE"):
        return f"{base}-SV"
    prefix = str(unit_id) if unit_id else position
    return f"{prefix} {base}-SV"


# ─────────────────────────────────────────────────────────────
# Configuration helpers
# ─────────────────────────────────────────────────────────────

def _config(ds: Dataset) -> dict:
    cfg = ds.get("Config")
    out = {}
    if not cfg.empty and {"Setting", "Value"} <= set(cfg.columns):
        out = dict(zip(cfg["Setting"].astype(str), cfg["Value"]))
    return out


PRORATE_SETTING = "LLP_Prorate_By_Aircraft"
# Config Project_Without_Status = Yes → an event with no status is projected from zero (the old rule);
# default: an event with no status is not projected and is listed in Projection.missing_status.
NO_STATUS_SETTING = "Project_Without_Status"


def project_without_status(ds) -> bool:
    try:
        v = _config(ds).get(NO_STATUS_SETTING)
    except Exception:
        return False
    return str(v).strip().upper() in ("YES", "Y", "TRUE", "1", "ON")


def prorate_on(ds) -> bool:
    """Config LLP_Prorate_By_Aircraft = Yes: LLP life used is prorated across the aircraft types an
    engine flew on. Off (default): the limit of the aircraft it is on now applies to all its cycles."""
    try:
        v = _config(ds).get(PRORATE_SETTING)
    except Exception:
        return False
    return str(v).strip().upper() in ("YES", "Y", "TRUE", "1", "ON")


def _as_of(ds: Dataset) -> pd.Timestamp:
    cfg = _config(ds)
    d = pd.to_datetime(cfg.get("As_Of_Date"), errors="coerce")
    if pd.isna(d):
        d = pd.Timestamp.today()
    return (d + pd.offsets.MonthEnd(0)).normalize()


def _num(v, default=np.nan) -> float:
    try:
        f = float(v)
        return f if not pd.isna(f) else default
    except (TypeError, ValueError):
        return default


# ─────────────────────────────────────────────────────────────
# Utilisation
# ─────────────────────────────────────────────────────────────

class Utilisation:
    """Monthly FH / FC for one unit across the date index."""

    def __init__(self, dates, fh: np.ndarray, fc: np.ndarray, apuh: np.ndarray | None = None):
        self.dates = dates
        self.fh = fh
        self.fc = fc
        # APU running hours: own figure (Annual_APU_Hours) or FH × APU_Hours_Per_FH
        self.apuh = fh.copy() if apuh is None else apuh


def is_apuh(driver: str | None) -> bool:
    """APU hours driver (the APU's own running hours, not the aircraft's flight hours)."""
    return str(driver or "").strip().upper().replace(" ", "_") in ("APUH", "APU_HR", "APU_HOURS", "APU_HRS")


_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _build_utilisation(ds: Dataset, dates, as_of) -> dict[str, Utilisation]:
    """
    Utilisation = ANNUAL FH/FC distributed across the year by monthly percentages.
    Monthly FH = (Annual_FH grown by evolution, clamped to Min/Max) × month-percentage.
    """
    util = ds.get("Utilization")
    result: dict[str, Utilisation] = {}
    if util.empty or "Unit_ID" not in util.columns:
        return result

    n = len(dates)
    month_idx = np.array([d.month - 1 for d in dates])          # 0..11
    years = np.array([(d.year - as_of.year) + (d.month - as_of.month) / 12.0 for d in dates])
    has_months = all(m in util.columns for m in _MONTHS)

    for _, r in util.iterrows():
        uid = str(r.get("Unit_ID"))
        annual_fh = _num(r.get("Annual_FH"), 0.0)
        annual_fc = _num(r.get("Annual_FC"), 0.0)
        evo = _num(r.get("Annual_Evolution_Pct"), 0.0)
        min_a = _num(r.get("Min_Annual_FH"))
        max_a = _num(r.get("Max_Annual_FH"))
        aog = int(_num(r.get("AOG_Lead_In_Months"), 0))

        # monthly percentages (fall back to even 1/12 if absent)
        if has_months:
            pct = np.array([_num(r.get(m), 0.0) for m in _MONTHS])
            if np.nansum(pct) <= 0:
                pct = np.full(12, 1.0 / 12.0)
        else:
            pct = np.full(12, 1.0 / 12.0)

        growth = np.power(1.0 + evo, years)
        annual_fh_t = annual_fh * growth
        annual_fc_t = annual_fc * growth
        if not np.isnan(min_a):
            annual_fh_t = np.maximum(annual_fh_t, min_a)
        if not np.isnan(max_a):
            annual_fh_t = np.minimum(annual_fh_t, max_a)

        fh = annual_fh_t * pct[month_idx]
        fc = annual_fc_t * pct[month_idx]
        own = _num(r.get("Annual_APU_Hours"))
        if not np.isnan(own) and own > 0:
            apuh = own * growth * pct[month_idx]
        else:
            k = _num(r.get("APU_Hours_Per_FH"))
            apuh = fh * (k if not np.isnan(k) and k > 0 else 1.0)
        if aog > 0:
            fh[:min(aog, n)] = 0.0
            fc[:min(aog, n)] = 0.0
            apuh[:min(aog, n)] = 0.0
        result[uid] = Utilisation(dates, fh, fc, apuh)
    return result


def unit_utilisation(util_map: dict, uid: str, tail: str | None):
    """Utilisation of an installed unit: its own Utilization row, else the host aircraft's (an engine,
    APU or propeller flies with the aircraft). The finance engine applies the same rule
    (``financial.engine._Ctx.util``), so MR and shop visits run on the same flying."""
    u = util_map.get(uid)
    if u is None and tail:
        u = util_map.get(tail)
    return u


# ─────────────────────────────────────────────────────────────
# Event definitions
# ─────────────────────────────────────────────────────────────

def _events_by_type(ds: Dataset) -> dict[str, list[dict]]:
    """Return {(Unit_Type, Unit_Kind): [event dicts]} from the single Events sheet."""
    out: dict[str, list[dict]] = {}
    df = ds.get("Events")
    if df.empty:
        return out
    for _, r in df.iterrows():
        key = (str(r.get("Unit_Type")), str(r.get("Unit_Kind")))
        out.setdefault(key, []).append({
            "event_id": str(r.get("Event_ID")),
            "event_name": str(r.get("Event_Name") or r.get("Event_ID")),
            "driver": str(r.get("Driver") or "").upper(),
            "hard_limit": _num(r.get("Hard_Limit")),
            # soft-bundle threshold expressed in YEARS of remaining life
            "soft_years": _num(r.get("Soft_Threshold_Years")),
            # Contractual remaining life required at lease redelivery, expressed in the
            # event's OWN driver unit (FH, FC or calendar months) — NOT years. If at the
            # redelivery date the remaining life is below this, a redelivery-condition SV
            # is triggered. Blank = no redelivery requirement for this event.
            "redeliv_min": _num(r.get("Redelivery_Min_Remaining",
                                      r.get("Redelivery_Min_Life_Years"))),
            # turnaround time in days (shop visit start → back in service); blank = none
            "tat": _num(r.get("TAT_Days")),
        })
    return out


def _tat(e) -> int:
    """Turnaround time of an event in whole days (blank / negative = 0)."""
    t = e.get("tat")
    try:
        t = float(t)
    except (TypeError, ValueError):
        return 0
    return 0 if np.isnan(t) or t < 0 else int(round(t))


def off_union(ms, me, intervals) -> float:
    """Share of [ms, me) covered by the union of [start, end) intervals (overlaps counted once)."""
    iv = sorted((max(ms, a), min(me, b)) for a, b in intervals if min(me, b) > max(ms, a))
    tot, cur_a, cur_b = 0, None, None
    for a, b in iv:
        if cur_b is None or a > cur_b:
            if cur_b is not None:
                tot += (cur_b - cur_a).days
            cur_a, cur_b = a, b
        else:
            cur_b = max(cur_b, b)
    if cur_b is not None:
        tot += (cur_b - cur_a).days
    return min(1.0, tot / max((me - ms).days, 1))


def downtime_union(dates, intervals) -> np.ndarray:
    """Share of each projection month in the shop, for several (start, end) intervals."""
    out = np.zeros(len(dates))
    for j, d in enumerate(dates):
        ms = pd.Timestamp(d).normalize().replace(day=1)
        out[j] = off_union(ms, ms + pd.DateOffset(months=1), intervals)
    return out


def downtime_fraction(dates, start, days) -> np.ndarray:
    """Share of each projection month (dates = month ends) inside [start, start + days)."""
    n = len(dates)
    out = np.zeros(n)
    if not days or days <= 0 or not n:
        return out
    s0 = pd.Timestamp(start).normalize()
    s1 = s0 + pd.Timedelta(days=int(days))
    for j, d in enumerate(dates):
        ms = pd.Timestamp(d).normalize().replace(day=1)                   # the calendar month of d
        me = ms + pd.DateOffset(months=1)
        ov = (min(me, s1) - max(ms, s0)).days
        if ov > 0:
            out[j] = min(1.0, ov / (me - ms).days)
    return out


def _links_by_type(ds: Dataset) -> dict[str, list[tuple[str, str, str]]]:
    """{Unit_Type: [(source_event, target_event, link_type)]} from Event_Links."""
    out: dict[str, list[tuple[str, str, str]]] = {}
    df = ds.get("Event_Links")
    if df.empty:
        return out
    for _, r in df.iterrows():
        ut = str(r.get("Unit_Type"))
        src = str(r.get("Source_Event") or "").strip()
        tgt = str(r.get("Target_Event") or "").strip()
        lt = str(r.get("Link_Type") or "HARD").upper()
        if src and tgt:
            out.setdefault(ut, []).append((src, tgt, lt))
    return out


def _llp_rules(ds: Dataset) -> dict[str, tuple[str, float]]:
    """{Unit_Type: (llp_link_to_event, llp_soft_threshold_years)} from Unit_Types."""
    out: dict[str, tuple[str, float]] = {}
    df = ds.get("Unit_Types")
    if df.empty:
        return out
    for _, r in df.iterrows():
        ut = str(r.get("Unit_Type"))
        link = r.get("LLP_Link_To_Event")
        yrs = r.get("LLP_Soft_Threshold_Years")
        if yrs is None or (isinstance(yrs, float) and pd.isna(yrs)):
            yrs = r.get("LLP_Soft_Threshold")   # tolerate old column name
        if pd.notna(link) and str(link).strip():
            out[ut] = (str(link).strip(), _num(yrs))
    return out


def _initial_status(ds: Dataset) -> dict[tuple[str, str], dict]:
    """{(Unit_ID, Event_ID): {fh, fc, months}} from Unit_Status."""
    out: dict[tuple[str, str], dict] = {}
    us = ds.get("Unit_Status")
    if us.empty:
        return out
    for _, r in us.iterrows():
        key = (str(r.get("Unit_ID")), str(r.get("Event_ID")))
        # FC-since-SV counter, DERIVED from the counters (CSN now − CSN at last SV).
        csn, csn_lsv = _num(r.get("CSN")), _num(r.get("CSN_At_LSV"))
        fc_counter = (max(0.0, csn - csn_lsv)
                      if not np.isnan(csn) and not np.isnan(csn_lsv) else np.nan)
        drv = str(r.get("Driver") or "").strip().upper() or None
        lsv = pd.to_datetime(r.get("Last_SV_Date"), errors="coerce") if "Last_SV_Date" in us.columns else None
        out[key] = {
            # a status = Last_SV_Date or any counter (same rule as the finance side's has_status)
            "last_sv": (lsv is not None and not pd.isna(lsv))
                       or any(not np.isnan(_num(r.get(c))) for c in ("TSN", "CSN", "CSN_At_LSV", "TSN_At_LSV")
                              if c in us.columns),
            # per-component driver (authoritative; the database is the master).
            "driver": drv,
            # raw SLSV per unit — NaN preserved so the engine can tell blank from zero.
            "fh": _num(r.get("SLSV_FH")),
            "fc": _num(r.get("SLSV_FC")),
            "months": _num(r.get("SLSV_Months")),
            "apuh": _num(r.get("SLSV_APUH")),
            "fc_counter": fc_counter,
            # per-unit redelivery min-remaining, in the event's driver unit (FH/FC/months).
            "redeliv_min": _num(r.get("Redelivery_Min_Remaining",
                                      r.get("Redelivery_Min_Life_Years"))),
        }
    return out


# ─────────────────────────────────────────────────────────────
# Per-unit projection
# ─────────────────────────────────────────────────────────────

def llp_catalog(ds) -> dict:
    """LLP_Catalog → {(ENGINE_TYPE, PN): entry} and {PN: [entries]} (manufacturer limits, prices)."""
    out: dict = {"by_type": {}, "by_pn": {}}
    df = ds.get("LLP_Catalog") if hasattr(ds, "get") else None
    if df is None or df.empty or "LLP_PN" not in df.columns:
        return out
    for _, r in df.iterrows():
        pn = str(r.get("LLP_PN") or "").strip().upper()
        if not pn or pn == "NAN":
            continue
        et = str(r.get("Engine_Type") or "").strip().upper()
        e = {"type": et, "pn": pn, "limit": _num(r.get("Life_Limit_Cycles")), "price": None,
             "currency": str(r.get("Currency") or "").strip() or "USD", "desc": None}
        p = _num(r.get("Catalog_Price"))
        e["price"] = None if np.isnan(p) else float(p)
        d = r.get("Description")
        e["desc"] = d.strip() if isinstance(d, str) and d.strip() else None
        a = r.get("Thrust") if "Thrust" in df.columns else r.get("Application")
        e["app"] = norm_thrust(a)
        e["prices"] = price_history(r.get("Price_History"))
        y = _num(r.get("Price_Year"))
        if e["price"] is not None and not np.isnan(y):
            e["prices"].setdefault(int(y), e["price"])
        out["by_type"].setdefault((et, pn), []).append(e)
        out["by_pn"].setdefault(pn, []).append(e)
    return out


def price_history(v) -> dict:
    """Price_History cell ({"2025": 500000, "2026": 520000}, JSON text) → {year: price}."""
    import json
    if isinstance(v, str) and v.strip():
        try:
            v = json.loads(v)
        except ValueError:
            return {}
    out = {}
    if isinstance(v, dict):
        for k, x in v.items():
            try:
                out[int(str(k)[:4])] = float(x)
            except (TypeError, ValueError):
                continue
    return out


def price_in(prices: dict, year, fallback=None):
    """Catalogue price for a year: that year's, else the latest year before it, else the earliest."""
    if not prices:
        return fallback, None
    if year is None:
        y = max(prices)
    else:
        before = [k for k in prices if k <= int(year)]
        y = max(before) if before else min(prices)
    return prices[y], y


def catalog_entry(cat: dict, unit_type, pn, application="") -> dict | None:
    """The catalogue row of a part. Rows: same engine type first, else every row with that P/N
    (only if they are all one engine type). Among them: the row for the engine's application
    (aircraft type / thrust, e.g. A321neo), else the row with no application, else the only row,
    else (thrust unknown) the row with the lowest limit."""
    p = str(pn or "").strip().upper()
    if not p:
        return None
    rows = cat["by_type"].get((str(unit_type or "").strip().upper(), p))
    if not rows:
        rows = cat["by_pn"].get(p) or []
        if len({r["type"] for r in rows}) > 1:
            return None
    if not rows:
        return None
    app = str(application or "").strip().upper()
    hit = [r for r in rows if app and r.get("app") == app]
    hit = hit or [r for r in rows if not r.get("app")]
    hit = hit or (rows if len(rows) == 1 else [])
    if not hit and app:      # A321neo vs A321NEO-LR, PW1133G vs PW1133G-JM: loose match
        hit = [r for r in rows if r.get("app") and (r["app"] in app or app in r["app"])]
    if not hit:              # thrust not known (no thrust map): one limit — the lowest, to be safe
        hit = sorted((r for r in rows if r["limit"] == r["limit"]), key=lambda r: r["limit"])
    return hit[0] if hit else None


def norm_thrust(v) -> str:
    """27K / 27k / 27,000 / 27000 lbf → 27K; anything else (e.g. A321neo, PW1133G) upper-cased."""
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return ""
    t = str(v).strip().upper().replace(",", "").replace(" ", "").replace("LBF", "").replace("LBS", "").replace("LB", "")
    if not t or t == "NAN":
        return ""
    try:
        n = float(t[:-1]) * 1000 if t.endswith("K") else float(t)
        if n >= 1000:
            return f"{n / 1000:g}K"
    except ValueError:
        pass
    return t


def thrust_map(ds) -> dict:
    """Thrust_Map → {(AIRCRAFT TYPE, ENGINE TYPE or ""): THRUST}."""
    out: dict = {}
    df = ds.get("Thrust_Map") if hasattr(ds, "get") else None
    if df is None or df.empty or "Aircraft_Type" not in df.columns:
        return out
    for _, r in df.iterrows():
        a = str(r.get("Aircraft_Type") or "").strip().upper()
        t = norm_thrust(r.get("Thrust"))
        if a and a != "NAN" and t:
            et = r.get("Engine_Type")
            et = str(et).strip().upper() if isinstance(et, str) else ""
            out[(a, et)] = t
    return out


def _app_of(tm: dict, family: str, engine_type: str) -> str:
    """The catalogue key of an engine on an aircraft type: its thrust from the map, else the type."""
    f = str(family or "").strip().upper()
    return tm.get((f, str(engine_type or "").strip().upper())) or tm.get((f, "")) or f


def _unit_types(ds) -> dict:
    c = ds.get("Components") if hasattr(ds, "get") else None
    out: dict = {}
    if c is not None and not c.empty and "Unit_Type" in c.columns:
        idc = "Component_ID" if "Component_ID" in c.columns else "Unit_ID"
        for _, r in c.iterrows():
            out[str(r.get(idc))] = str(r.get("Unit_Type") or "")
    return out


def _txt(v) -> str:
    return v.strip() if isinstance(v, str) else ("" if v is None or pd.isna(v) else str(v).strip())


def infer_unit_types(ds) -> dict:
    """Installed engine / APU with no Unit_Type in Components → {serial: {type, kind, source, family}}
    (alignment 2026-12-18 #10). The type is taken, in this order, from
      1. Thrust_Map: the aircraft type's Engine_Type (engines only), matched to an Events Unit_Type of
         kind ENGINE (same text, or one starts with the other: V2500-A5 ↔ V2500);
      2. the aircraft family: the type the other units of that kind carry on aircraft of the same family.
    A unit with a Components Unit_Type is never changed. Never raises."""
    out: dict = {}
    try:
        fleet = ds.get("Fleet") if hasattr(ds, "get") else None
        if fleet is None or fleet.empty or "Tail" not in fleet.columns:
            return out
        known = {k: v for k, v in _unit_types(ds).items() if v and v.lower() not in ("nan", "none")}
        ev = ds.get("Events")
        ev_types: dict = {}
        if ev is not None and not ev.empty and {"Unit_Type", "Unit_Kind"} <= set(ev.columns):
            for _, r in ev.iterrows():
                t, k = _txt(r.get("Unit_Type")), _txt(r.get("Unit_Kind")).upper()
                if t:
                    ev_types.setdefault(k, [])
                    if t not in ev_types[k]:
                        ev_types[k].append(t)

        def match(et: str, kind: str) -> str:
            e = et.upper()
            cands = ev_types.get(kind, [])
            for t in cands:
                if t.upper() == e:
                    return t
            hits = [t for t in cands if e.startswith(t.upper()) or t.upper().startswith(e)]
            if hits:
                return max(hits, key=len)
            # same engine family by name (V2527-A5 ↔ V2500, PW1127G-JM ↔ PW1100G): the one Events type
            # sharing the longest leading text (at least 3 characters)
            def common(a, b):
                n = 0
                while n < min(len(a), len(b)) and a[n] == b[n]:
                    n += 1
                return n
            best = sorted(((common(e, t.upper()), t) for t in cands), reverse=True)
            if best and best[0][0] >= 3 and (len(best) == 1 or best[1][0] < best[0][0]):
                return best[0][1]
            return ""

        tm_eng: dict = {}
        tm = ds.get("Thrust_Map")
        if tm is not None and not tm.empty and {"Aircraft_Type", "Engine_Type"} <= set(tm.columns):
            for _, r in tm.iterrows():
                a, e = _txt(r.get("Aircraft_Type")).upper(), _txt(r.get("Engine_Type"))
                if a and e:
                    tm_eng.setdefault(a, [])
                    if e not in tm_eng[a]:
                        tm_eng[a].append(e)
        by_family: dict = {}
        cols = (("LHENG_ESN", "ENGINE"), ("RHENG_ESN", "ENGINE"), ("APU_SN", "APU"))
        rows = list(fleet.iterrows())
        for _, r in rows:
            fam = _txt(r.get("Aircraft_Family")).upper()
            for col, kind in cols:
                u = _txt(r.get(col)) if col in fleet.columns else ""
                if u and known.get(u):
                    c = by_family.setdefault((fam, kind), {})
                    c[known[u]] = c.get(known[u], 0) + 1
        for _, r in rows:
            fam0 = _txt(r.get("Aircraft_Family"))
            fam = fam0.upper()
            for col, kind in cols:
                u = _txt(r.get(col)) if col in fleet.columns else ""
                if not u or known.get(u) or u in out:
                    continue
                typ, src = "", ""
                if kind == "ENGINE" and fam:
                    engs = tm_eng.get(fam) or next((v for a, v in tm_eng.items() if a and (a in fam or fam in a)), [])
                    got = {match(e, "ENGINE") or "" for e in engs} - {""}
                    if len(got) == 1:
                        typ, src = got.pop(), "thrust_map"
                if not typ and fam:
                    c = by_family.get((fam, kind)) or {}
                    if len(c) == 1:
                        typ, src = next(iter(c)), "aircraft_family"
                out[u] = {"type": typ, "kind": kind, "source": src, "family": fam0}
    except Exception:
        return {}
    return out


def _code(t) -> str:
    t = str(t or "").strip().upper()
    return t.rsplit("-", 1)[-1] if "-" in t else t


def cycles_by_application(ds) -> dict:
    """Engine serial → {aircraft type: cycles flown on it}, from the installations / removals
    (Unit_Movements: CSN at installation and at removal). The current on-wing period runs to the
    latest CSN (Unit_Status). Periods with no CSN at either end are left out."""
    mv = ds.get("Unit_Movements") if hasattr(ds, "get") else None
    if mv is None or mv.empty or "Installed_CSN" not in mv.columns:
        return {}
    fam: dict = {}
    fleet = ds.get("Fleet")
    if fleet is not None and not fleet.empty and "Aircraft_Family" in fleet.columns:
        for _, r in fleet.iterrows():
            f = r.get("Aircraft_Family")
            if isinstance(f, str) and f.strip():
                fam[str(r.get("Tail")).strip().upper()] = f.strip()
                fam.setdefault(_code(r.get("Tail")), f.strip())
    cur: dict = {}
    st = ds.get("Unit_Status")
    if st is not None and not st.empty and "CSN" in st.columns:
        for _, r in st.iterrows():
            v = _num(r.get("CSN"))
            if not np.isnan(v):
                cur[str(r.get("Unit_ID"))] = max(cur.get(str(r.get("Unit_ID")), 0), v)
    out: dict = {}
    tm, ut = thrust_map(ds), _unit_types(ds)
    for _, r in mv.iterrows():
        uid = str(r.get("Unit_ID") or "").strip()
        t = str(r.get("Tail") or "").strip().upper()
        a = fam.get(t) or fam.get(_code(t))
        a = _app_of(tm, a, ut.get(uid, "")) if a else a
        c0 = _num(r.get("Installed_CSN"))
        rem = r.get("Removed_Date")
        open_ = rem is None or (not isinstance(rem, str) and pd.isna(rem)) or str(rem).strip() == ""
        c1 = _num(cur.get(uid)) if open_ else _num(r.get("Removed_CSN"))
        if not uid or not a or np.isnan(c0) or np.isnan(c1) or c1 < c0:
            continue
        d = out.setdefault(uid, {})
        d[a.upper()] = d.get(a.upper(), 0.0) + (c1 - c0)
    return out


def prorated_used(cat: dict, entry: dict, used: float, flown: dict | None) -> tuple[float, float | None]:
    """Cycles used by an LLP whose limit depends on the aircraft (e.g. PW1100G-JM on A320neo vs
    A321neo), as cycles at the limit of `entry` (the aircraft it is on now):
        life used = Σ cycles on each aircraft / that aircraft's limit
    Cycles with no known aircraft count at the lowest limit. Returns (equivalent cycles, % used)."""
    rows = cat["by_type"].get((entry["type"], entry["pn"])) or []
    lims = {r["app"]: r["limit"] for r in rows if r.get("app") and r["limit"] == r["limit"] and r["limit"] > 0}
    if len(set(lims.values())) < 2 or not entry.get("limit") or np.isnan(used):
        return used, None
    frac, known = 0.0, 0.0
    for a, c in (flown or {}).items():
        lim = lims.get(a) or next((v for k, v in lims.items() if k in a or a in k), None)
        if lim:
            take = min(c, max(used - known, 0.0))
            frac += take / lim
            known += take
    frac += max(used - known, 0.0) / min(lims.values())
    return frac * entry["limit"], round(frac * 100, 1)


def unit_application(ds) -> dict:
    """Engine / APU serial → its catalogue key now: the thrust (Thrust_Map) of the aircraft type it is
    on (Fleet: LHENG_ESN / RHENG_ESN / APU_SN), else the aircraft type itself."""
    out: dict = {}
    fleet = ds.get("Fleet") if hasattr(ds, "get") else None
    if fleet is None or fleet.empty:
        return out
    tm, ut = thrust_map(ds), _unit_types(ds)
    for _, r in fleet.iterrows():
        fam = r.get("Aircraft_Family")
        fam = str(fam).strip() if isinstance(fam, str) else ""
        for col in ("LHENG_ESN", "RHENG_ESN", "APU_SN"):
            u = r.get(col) if col in fleet.columns else None
            if isinstance(u, str) and u.strip():
                out[u.strip()] = _app_of(tm, fam, ut.get(u.strip(), "")) if fam else fam
    return out


def _within_soft(e, annual_fh_i: float, annual_fc_i: float, annual_apuh_i: float = 0.0) -> bool:
    """
    Bundle if remaining life is less than (threshold_years × annual utilisation).
    threshold_years = 1 → within one year of being due; 0.5 → within half a year.
    """
    yrs, lim, slsv, d = e["soft_years"], e["hard_limit"], e["slsv"], e["driver"]
    if np.isnan(yrs) or np.isnan(lim) or lim <= 0:
        return False
    if d == "FH":
        annual = annual_fh_i
    elif is_apuh(d):
        annual = annual_apuh_i or annual_fh_i
    elif d == "FC":
        annual = annual_fc_i
    elif d.startswith("CALENDAR"):
        annual = 12.0
    else:
        return False
    if annual <= 0:
        return False
    return (lim - slsv) <= yrs * annual


def has_status(st: dict | None, hist_key: bool = False) -> bool:
    """A unit × event has a status: a Unit_Status counter (SLSV / CSN counter) or Last_SV_Date, or
    an Event_History row (``hist_key``)."""
    if hist_key:
        return True
    if not st:
        return False
    if st.get("last_sv"):
        return True
    for k in ("fh", "fc", "months", "apuh", "fc_counter"):
        v = st.get(k)
        if v is not None and not np.isnan(v):
            return True
    return False


def _project_unit(unit_id, unit_type, kind, tail, position, events, util,
                  init_status, llp_rows, links, llp_rule, dates,
                  out_events, out_status, series_out, redeliv_date=None,
                  hist_keys=None, missing_out=None):
    n = len(dates)
    # month 0 is the as-of baseline (snapshot already reflects it): no increment.
    fh = (util.fh.copy() if util else np.zeros(n))
    fc = (util.fc.copy() if util else np.zeros(n))
    apuh = (util.apuh.copy() if util else np.zeros(n))
    if n:
        fh[0] = 0.0
        fc[0] = 0.0
        apuh[0] = 0.0
    have_util = util is not None
    # downtime intervals (start, end): the aircraft on the ground for an airframe event's turnaround
    # time (every other unit on that tail stops too), and this unit's own shop visits
    fh0, fc0, apuh0 = fh.copy(), fc.copy(), apuh.copy()
    off: list = []
    if kind != "AIRFRAME" and tail and n:
        for ev in out_events:
            if ev.get("Unit_Kind") == "AIRFRAME" and ev.get("Tail") == tail and ev.get("TAT_Days"):
                a = pd.Timestamp(ev["Date"]).normalize()
                off.append((a, a + pd.Timedelta(days=int(ev["TAT_Days"]))))
        if off:
            k = 1.0 - downtime_union(dates, off)
            fh, fc, apuh = fh0 * k, fc0 * k, apuh0 * k

    # forward 12-month utilisation at each step (for "years remaining" soft tests)
    annual_fh = np.array([fh[i:i + 12].sum() for i in range(n)]) if n else np.zeros(0)
    annual_fc = np.array([fc[i:i + 12].sum() for i in range(n)]) if n else np.zeros(0)
    annual_apuh = np.array([apuh[i:i + 12].sum() for i in range(n)]) if n else np.zeros(0)

    # Build the live event list: template events + per-engine LLPs
    live: dict[str, dict] = {}
    for e in events:
        st = init_status.get((str(unit_id), e["event_id"]), {})
        # FLEXIBILITY: the per-component Driver in Unit_Status wins over the per-type
        # Events rule, so the database fully controls behaviour per unit×event.
        driver = st.get("driver") or e["driver"]
        if driver.startswith("CALENDAR"):
            start = st.get("months")
        elif driver == "FH":
            start = st.get("fh")
        elif is_apuh(driver):
            start = st.get("apuh")
            if start is None or np.isnan(start):
                start = st.get("fh")
        else:  # FC — prefer the counter (CSN − CSN_At_LSV), else the stored value
            start = st.get("fc_counter")
            if start is None or np.isnan(start):
                start = st.get("fc")
        # tolerant pickup: if the driver's column is blank, use any present SLSV value
        # (so a column/driver placement mistake self-corrects instead of silently failing).
        if start is None or np.isnan(start):
            for alt in ("fh", "fc", "months"):
                v = st.get(alt)
                if v is not None and not np.isnan(v):
                    start = v
                    break
        if start is None or np.isnan(start):
            start = 0.0
        ev = {**e, "driver": driver, "slsv": start, "is_llp": False}
        if missing_out is not None and not has_status(st, (str(unit_id), e["event_id"]) in (hist_keys or set())):
            # no status: never projected (no shop visit, no reset, no redelivery check)
            ev["no_status"] = True
            ev["slsv"] = 0.0
            missing_out.append({"unit_id": str(unit_id), "tail": tail or "SPARE", "kind": kind,
                                "unit_type": unit_type, "event_id": e["event_id"],
                                "event_name": e.get("event_name") or e["event_id"],
                                "text": f"{unit_id}: no status for {e['event_id']} (no Unit_Status, Event_History "
                                        "or last shop visit date) — not projected."})
        rm = st.get("redeliv_min")
        if rm is not None and not np.isnan(rm):     # per-unit override of the event default
            ev["redeliv_min"] = rm
        live[e["event_id"]] = ev

    llp_ids: list[str] = []
    for llp in llp_rows:
        eid = f"LLP_{llp['sn']}"
        llp_ids.append(eid)
        label = llp.get("desc") or llp["pn"]       # prefer the part description
        live[eid] = {
            "event_id": eid, "event_name": f"LLP {label} ({llp['sn']})",
            "driver": "FC", "hard_limit": llp["limit"],
            "soft_years": np.nan, "slsv": llp["slsv"], "is_llp": True,
            "cost": llp.get("cost"), "currency": llp.get("currency"),
        }

    # Build link maps from Event_Links (supports many links per source).
    hard_children: dict[str, list[str]] = {}
    soft_children: dict[str, list[str]] = {}
    for src, tgt, lt in links:
        if src in live and tgt in live and not live[src].get("no_status") and not live[tgt].get("no_status"):
            (hard_children if lt == "HARD" else soft_children).setdefault(src, []).append(tgt)

    # LLP bundling rule: when an engine SV happens, opportunistically replace LLPs
    # that are within their soft threshold. With NO threshold set, LLPs are NOT
    # auto-bundled — they're only replaced when they reach their own cycle limit.
    if llp_rule and llp_ids:
        link_ev, thr = llp_rule
        if link_ev in live and not np.isnan(thr):
            soft_children.setdefault(link_ev, []).extend(llp_ids)
            for lid in llp_ids:              # bundle LLPs within `thr` years of their limit
                live[lid]["soft_years"] = thr
    # an LLP replaced on its own takes the turnaround time of the engine shop visit it links to
    if llp_rule and llp_ids and llp_rule[0] in live:
        for lid in llp_ids:
            live[lid]["tat"] = live[llp_rule[0]].get("tat")

    series = {eid: np.zeros(n) for eid in live}   # monthly SLSV snapshot per event

    # Per-component horizon: project only up to the component's redelivery date
    # (lease hand-back), not the global horizon. last_i = last in-service month.
    last_i = n - 1
    if redeliv_date is not None and n:
        rd = pd.Timestamp(redeliv_date)
        last_i = int(np.searchsorted([d.value for d in dates], rd.value, side="right")) - 1
        last_i = min(last_i, n - 1)

    for i in range(max(last_i, -1) + 1):
        date = dates[i]
        reset_now: set[str] = set()
        for eid, e in live.items():
            if e.get("no_status"):
                continue
            d = e["driver"]
            if d == "FH":
                e["slsv"] += fh[i]
            elif is_apuh(d):
                e["slsv"] += apuh[i]
            elif d == "FC":
                e["slsv"] += fc[i]
            elif d.startswith("CALENDAR"):
                e["slsv"] += 1.0 if i > 0 else 0.0
            else:
                continue
            lim = e["hard_limit"]
            # FH/FC events need utilisation to advance; skip if none
            if (d in ("FH", "FC") or is_apuh(d)) and not have_util:
                continue
            if not np.isnan(lim) and lim > 0 and e["slsv"] >= lim:
                reset_now.add(eid)

        n_before = len(out_events)
        if reset_now:
            _apply_resets(live, reset_now, hard_children, soft_children,
                          annual_fh[i], annual_fc[i], date, dates,
                          unit_id, unit_type, kind, tail, position, out_events,
                          annual_apuh_i=annual_apuh[i])
            # turnaround time: the unit is in the shop — no FH / FC until it is back. One downtime per
            # visit: the longest TAT of every event done in it (trigger + linked events + LLPs)
            done = [ev for ev in out_events[n_before:] if ev.get("Unit_ID") == unit_id]
            tat = max([int(ev.get("TAT_Days") or 0) for ev in done] or [0])
            if tat:
                a = pd.Timestamp(date).normalize()
                off.append((a, a + pd.Timedelta(days=tat)))
                k = 1.0 - downtime_union(dates, off)
                fh[i + 1:], fc[i + 1:], apuh[i + 1:] = fh0[i + 1:] * k[i + 1:], fc0[i + 1:] * k[i + 1:], apuh0[i + 1:] * k[i + 1:]
                # a calendar check counts from release, not from the start of the visit
                for ev in done:
                    le = live.get(ev.get("Event_ID"))
                    if le is not None and str(le.get("driver", "")).startswith("CALENDAR"):
                        le["slsv"] -= tat / (365.25 / 12)

        # Redelivery condition: at the hand-back month, any event that would be
        # returned with less than its required min-life gets a shop visit so it
        # meets the lease return condition. These cascade HARD links only — never
        # soft links (we don't pull extra work forward just to redeliver).
        if redeliv_date is not None and i == last_i:
            redeliv_now: set[str] = set()
            for eid, e in live.items():
                if e["is_llp"] or e.get("no_status"):
                    continue
                rm, lim = e.get("redeliv_min"), e["hard_limit"]
                if rm is None or np.isnan(rm) or rm <= 0 or np.isnan(lim) or lim <= 0:
                    continue
                # remaining life is already in the event's driver unit; the contractual
                # minimum is given in the same unit — compare directly, no conversion.
                remaining = lim - e["slsv"]
                if remaining < rm:
                    redeliv_now.add(eid)
            if redeliv_now:
                _apply_resets(live, redeliv_now, hard_children, soft_children,
                              annual_fh[i], annual_fc[i], date, dates,
                              unit_id, unit_type, kind, tail, position, out_events,
                              allow_soft=False, anchor_kind="REDELIVERY", annual_apuh_i=annual_apuh[i])

        # record the end-of-month snapshot for every event
        for eid, e in live.items():
            series[eid][i] = e["slsv"]

    # after redelivery the component has left the fleet — freeze its last state
    for i in range(max(last_i, -1) + 1, n):
        for eid, e in live.items():
            series[eid][i] = e["slsv"]

    for eid, e in live.items():
        out_status.append({
            "Unit_ID": unit_id, "Unit_Kind": kind, "Unit_Type": unit_type,
            "Tail": tail or "SPARE", "Position": position,
            "Event": e["event_name"], "Final_SLSV": None if e.get("no_status") else round(e["slsv"], 1),
            "Hard_Limit": e["hard_limit"],
            **({"Status": "missing"} if e.get("no_status") else {}),
        })
        series_out.append({
            "unit_id": unit_id, "tail": tail or "SPARE", "position": position,
            "unit_type": unit_type, "kind": kind, "event_id": e["event_id"],
            "event_name": e["event_name"], "driver": e["driver"],
            "is_llp": e["is_llp"], "series": series[eid],
            **({"no_status": True} if e.get("no_status") else {}),
        })


def _apply_resets(live, reset_now, hard_children, soft_children,
                  annual_fh_i, annual_fc_i, date, dates,
                  unit_id, unit_type, kind, tail, position, out_events,
                  allow_soft=True, anchor_kind="LIMIT", annual_apuh_i=0.0):
    # cascade HARD children (always) and SOFT children (if within threshold, and
    # only when allowed — redelivery-condition SVs never bundle soft links).
    # cascaded: child -> (trigger, source_event_id)
    cascaded: dict[str, tuple[str, str]] = {}
    frontier = list(reset_now)
    while frontier:
        p = frontier.pop()
        for child in hard_children.get(p, []):
            if child not in reset_now and child not in cascaded:
                cascaded[child] = ("HARD_LINK", p)
                frontier.append(child)
        if allow_soft:
            for child in soft_children.get(p, []):
                if (child not in reset_now and child not in cascaded
                        and _within_soft(live[child], annual_fh_i, annual_fc_i, annual_apuh_i)):
                    cascaded[child] = ("SOFT_BUNDLE", p)
                    frontier.append(child)

    for eid in list(reset_now) + list(cascaded):
        e = live[eid]
        if eid in reset_now:
            if anchor_kind == "REDELIVERY":
                trigger = "REDELIVERY"
                reason = "Redelivery condition — insufficient life remaining at hand-back"
            elif e["is_llp"]:
                trigger, reason = "LLP_REPLACEMENT", "Reached its cycle limit"
            else:
                trigger, reason = "LIMIT", "Reached its limit"
        else:
            trigger, src = cascaded[eid]
            src_name = live[src]["event_name"] if src in live else src
            if trigger == "SOFT_BUNDLE":
                yrs = e.get("soft_years")
                if yrs is not None and not np.isnan(yrs):
                    months = int(round(yrs * 12))
                    reason = f"Performed earlier with {src_name} — soft link (within {months} months of its limit)"
                else:
                    reason = f"Performed earlier with {src_name} — soft link"
            else:
                reason = f"Performed earlier with {src_name} — hard link"
        out_events.append({
            "Date": date, "Tail": tail or "SPARE", "Position": position,
            "TAT_Days": _tat(e), "Return_Date": pd.Timestamp(date) + pd.Timedelta(days=_tat(e)),
            "Unit_ID": unit_id, "Unit_Kind": kind, "Unit_Type": unit_type,
            "Event_ID": e["event_id"], "Event": e["event_name"],
            "Driver": e["driver"], "SLSV_at_SV": round(e["slsv"], 1),
            "Trigger": trigger, "Reason": reason,
            "Est_Cost": e.get("cost"), "Cost_Currency": e.get("currency"),
        })
        # reset (carry remainder for usage-based; zero for calendar/link)
        lim = e["hard_limit"]
        if eid in reset_now and (e["driver"] in ("FH", "FC") or is_apuh(e["driver"])) and not np.isnan(lim):
            e["slsv"] = max(0.0, e["slsv"] - lim)
        else:
            e["slsv"] = 0.0


# ─────────────────────────────────────────────────────────────
# Orchestration
# ─────────────────────────────────────────────────────────────

def run(ds: Dataset) -> Projection:
    as_of = _as_of(ds)
    fleet = ds.get("Fleet")
    # the Fleet sheet may also hold leased spare-engine / APU rows (rent tracking);
    # only actual aircraft rows are projected as airframes.
    if fleet is not None and not fleet.empty and "Asset_Kind" in fleet.columns:
        fleet = fleet[fleet["Asset_Kind"].astype(str).str.strip().str.lower()
                      .isin(["aircraft", "", "nan", "none"]) | fleet["Asset_Kind"].isna()]
    units = ds.get("Components")

    # per-component redelivery date (Extension_Date if the lease is extended, else
    # Redelivery_Date). Installed engines/APU inherit their aircraft's date; spare
    # Fleet rows are keyed by serial. Each unit projects only up to this date.
    redeliv_by_unit: dict[str, pd.Timestamp] = {}
    _fleet_all = ds.get("Fleet")
    if _fleet_all is not None and not _fleet_all.empty:
        for _, _r in _fleet_all.iterrows():
            _rd = pd.to_datetime(_r.get("Extension_Date"), errors="coerce")
            if pd.isna(_rd):
                _rd = pd.to_datetime(_r.get("Redelivery_Date"), errors="coerce")
            if pd.isna(_rd):
                continue
            _key = str(_r.get("Tail") or "").strip()
            if str(_r.get("Asset_Kind") or "Aircraft").strip().lower() in ("aircraft", "nan", "none"):
                if _key:
                    redeliv_by_unit[_key] = _rd
                for _col in ("LHENG_ESN", "RHENG_ESN", "APU_SN"):
                    _v = _r.get(_col)
                    if pd.notna(_v) and str(_v).strip():
                        redeliv_by_unit[str(_v).strip()] = _rd
            elif _key:
                redeliv_by_unit[_key] = _rd

    # horizon end = latest in-service date across the fleet. Period 1 runs to
    # Redelivery; if a lease is extended (Extension_Date), Period 2 runs to that.
    end = as_of + relativedelta(months=DEFAULT_HORIZON_MONTHS)
    if not fleet.empty:
        _ends = []
        for _c in ("Redelivery_Date", "Extension_Date"):
            if _c in fleet.columns:
                _ends.append(pd.to_datetime(fleet[_c], errors="coerce"))
        if _ends:
            _all = pd.concat(_ends).dropna()
            if not _all.empty:
                end = max(end, _all.max() + pd.offsets.MonthEnd(0))

    dates = list(pd.date_range(as_of, end, freq="ME"))

    util_map = _build_utilisation(ds, dates, as_of)
    events_by_type = _events_by_type(ds)
    links_by_type = _links_by_type(ds)
    llp_rules = _llp_rules(ds)
    init_status = _initial_status(ds)
    # status from Event_History (a unit × event with a recorded shop visit has a status even when
    # its counters could not be derived); missing = events not projected for lack of status
    hist_keys: set = set()
    try:
        from fleet_erp.consistency import event_history
        hist_keys = {(str(e["unit_id"]), str(e["event_id"])) for e in event_history(ds)}
    except Exception:
        pass
    missing: list | None = None if project_without_status(ds) else []

    # unit_type + kind lookups
    unit_type: dict[str, str] = {}
    unit_kind: dict[str, str] = {}
    def _cid(r):
        v = r.get("Component_ID")
        if pd.isna(v) or not str(v).strip():
            v = r.get("Unit_ID")
        return str(v)

    if not units.empty:
        for _, r in units.iterrows():
            unit_type[_cid(r)] = str(r.get("Unit_Type") or "")
            unit_kind[_cid(r)] = str(r.get("Unit_Kind") or "")
    # an installed engine / APU without a Unit_Type: from Thrust_Map / the aircraft family (#10)
    for _u, _inf in infer_unit_types(ds).items():
        _cur = unit_type.get(_u, "").strip()
        if _inf["type"] and (not _cur or _cur.lower() in ("nan", "none")):
            unit_type[_u] = _inf["type"]

    # LLPs grouped by Unit_ID; the manufacturer's catalogue (LLP_Catalog) gives the life limit
    # when the registry has none, and the catalogue price of each replacement
    cat = llp_catalog(ds)
    app_of = unit_application(ds)
    flown = cycles_by_application(ds) if prorate_on(ds) else {}
    prorate = prorate_on(ds)
    llp = ds.get("LLP_Registry")
    llp_by_unit: dict[str, list[dict]] = {}
    if not llp.empty and "Unit_ID" in llp.columns:
        for _, r in llp.iterrows():
            uid = str(r.get("Unit_ID"))
            c = catalog_entry(cat, unit_type.get(uid, ""), r.get("LLP_PN"), app_of.get(uid, ""))
            lim = _num(r.get("Limit_Cycles"))
            if np.isnan(lim) and c:
                lim = c["limit"]
            slsv = _num(r.get("SLSV"), 0.0)
            if np.isnan(lim):
                continue
            if prorate and c and np.isnan(_num(r.get("Limit_Cycles"))):     # catalogue limit: prorate across aircraft types
                slsv, _pct = prorated_used(cat, c, 0.0 if np.isnan(slsv) else slsv, flown.get(uid))
            desc = r.get("Description") if "Description" in llp.columns else None
            if not (isinstance(desc, str) and desc.strip()) and c and c.get("desc"):
                desc = c["desc"]
            llp_by_unit.setdefault(uid, []).append({
                "pn": r.get("LLP_PN"), "sn": r.get("LLP_SN"),
                "desc": desc if (isinstance(desc, str) and desc.strip()) else None,
                "limit": lim, "slsv": 0.0 if np.isnan(slsv) else slsv,
                "cost": c["price"] if c else None, "currency": c["currency"] if c else None,
            })

    out_events: list[dict] = []
    out_status: list[dict] = []
    out_series: list[dict] = []

    # 1) aircraft (airframe + their installed engines/APU)
    installed: set[str] = set()
    if not fleet.empty:
        for _, r in fleet.iterrows():
            tail = str(r.get("Tail"))
            fam = str(r.get("Aircraft_Family") or "")
            # airframe unit (keyed by tail)
            _project_unit(tail, fam, "AIRFRAME", tail, "AIRFRAME",
                          events_by_type.get((fam, "AIRFRAME"), []), util_map.get(tail),
                          init_status, [], links_by_type.get(fam, []), None,
                          dates, out_events, out_status, out_series,
                          redeliv_date=redeliv_by_unit.get(tail),
                          hist_keys=hist_keys, missing_out=missing)
            # engines + APU
            for col, pos in (("LHENG_ESN", "LHENG"), ("RHENG_ESN", "RHENG"), ("APU_SN", "APU")):
                uid = r.get(col)
                if pd.isna(uid) or not str(uid).strip():
                    continue
                uid = str(uid).strip()
                installed.add(uid)
                ut = unit_type.get(uid, "")
                kind = unit_kind.get(uid) or ("APU" if pos == "APU" else "ENGINE")
                # no own Utilization row → the host aircraft's (the finance side uses the same rule)
                _project_unit(uid, ut, kind, tail, pos,
                              events_by_type.get((ut, kind), []), unit_utilisation(util_map, uid, tail),
                              init_status, llp_by_unit.get(uid, []),
                              links_by_type.get(ut, []), llp_rules.get(ut),
                              dates, out_events, out_status, out_series,
                              redeliv_date=redeliv_by_unit.get(uid, redeliv_by_unit.get(tail)),
                          hist_keys=hist_keys, missing_out=missing)

    # 1b) installed propellers (fly with the aircraft; LH/RH)
    if not units.empty:
        for _, r in units.iterrows():
            uid = _cid(r)
            if uid in installed or str(r.get("Unit_Kind") or "") != "PROPELLER":
                continue
            tail = str(r.get("Installed_On_Tail") or "").strip()
            if not tail:
                continue
            installed.add(uid)
            ut = str(r.get("Unit_Type") or "")
            _project_unit(uid, ut, "PROPELLER", tail, str(r.get("Position") or ""),
                          events_by_type.get((ut, "PROPELLER"), []), unit_utilisation(util_map, uid, tail),
                          init_status, [], links_by_type.get(ut, []), None,
                          dates, out_events, out_status, out_series,
                          redeliv_date=redeliv_by_unit.get(uid, redeliv_by_unit.get(tail)),
                          hist_keys=hist_keys, missing_out=missing)

    # 1c) installed landing gear (belongs to the tail; nose + MLG LH/RH)
    if not units.empty:
        for _, r in units.iterrows():
            uid = _cid(r)
            if uid in installed or str(r.get("Unit_Kind") or "") != "LANDING_GEAR":
                continue
            tail = str(r.get("Installed_On_Tail") or "").strip()
            if not tail:
                continue
            installed.add(uid)
            ut = str(r.get("Unit_Type") or "")
            _project_unit(uid, ut, "LANDING_GEAR", tail, str(r.get("Position") or "LG"),
                          events_by_type.get((ut, "LANDING_GEAR"), []), util_map.get(tail),
                          init_status, [], links_by_type.get(ut, []), None,
                          dates, out_events, out_status, out_series,
                          redeliv_date=redeliv_by_unit.get(uid, redeliv_by_unit.get(tail)),
                          hist_keys=hist_keys, missing_out=missing)

    # 2) spares (units in the Units sheet not installed on any aircraft)
    if not units.empty:
        for _, r in units.iterrows():
            uid = _cid(r)
            if uid in installed:
                continue
            pos = str(r.get("Position") or "SPARE")
            if pos != "SPARE":
                continue
            ut = str(r.get("Unit_Type") or "")
            kind = str(r.get("Unit_Kind") or "")
            _project_unit(uid, ut, kind, None, "SPARE",
                          events_by_type.get((ut, kind), []), util_map.get(uid),
                          init_status, llp_by_unit.get(uid, []),
                          links_by_type.get(ut, []), llp_rules.get(ut),
                          dates, out_events, out_status, out_series,
                          redeliv_date=redeliv_by_unit.get(uid),
                          hist_keys=hist_keys, missing_out=missing)

    events_df = pd.DataFrame(out_events)
    if not events_df.empty:
        events_df = events_df.sort_values("Date").reset_index(drop=True)
    status_df = pd.DataFrame(out_status)

    v1, v2 = _build_sv_plans(events_df, dates, fleet)
    frames = _build_aircraft_frames(out_series, util_map, dates, fleet)

    return Projection(events=events_df, unit_status=status_df, dates=dates,
                      horizon_end=end, sv_plan_v1=v1, sv_plan_v2=v2,
                      aircraft_frames=frames, unit_series=out_series, missing_status=missing or [])


# ─────────────────────────────────────────────────────────────
# Structured outputs: SV calendar (v1), event×aircraft matrix (v2),
# per-aircraft monthly counter sheets.
# ─────────────────────────────────────────────────────────────

def _build_sv_plans(events_df, dates, fleet):
    tails = list(fleet["Tail"].dropna().astype(str)) if not fleet.empty else []
    v1 = pd.DataFrame({"DATE": dates})
    for t in tails:
        v1[t] = None
    if events_df is None or events_df.empty:
        return v1, pd.DataFrame({"Shop Visits": []})

    ev = events_df.copy()
    ev = ev[ev["Tail"].isin(tails)]
    ev["Month"] = pd.to_datetime(ev["Date"]) + pd.offsets.MonthEnd(0)
    ev["Label"] = [_sv_label(p, e, t == "LLP_REPLACEMENT" or str(ename).startswith("LLP"), uid)
                   for p, e, t, ename, uid in
                   zip(ev["Position"], ev["Event"], ev["Trigger"], ev["Event"], ev["Unit_ID"])]

    # v1: month × aircraft calendar (dedup labels per cell)
    date_to_row = {d: i for i, d in enumerate(dates)}
    for (month, tail), grp in ev.groupby(["Month", "Tail"]):
        ri = date_to_row.get(month)
        if ri is None or tail not in v1.columns:
            continue
        labels = sorted(set(grp["Label"]))
        v1.at[ri, tail] = ", ".join(labels)

    # v2: event label × aircraft, cell = sorted unique dates
    labels_all = sorted(ev["Label"].unique())
    v2 = pd.DataFrame({"Shop Visits": labels_all})
    idx = {lab: i for i, lab in enumerate(labels_all)}
    for t in tails:
        v2[t] = None
    for (label, tail), grp in ev.groupby(["Label", "Tail"]):
        if tail not in v2.columns:
            continue
        ds = sorted({pd.to_datetime(d).strftime("%Y-%m-%d") for d in grp["Date"]})
        v2.at[idx[label], tail] = ", ".join(ds)
    return v1, v2


def _build_aircraft_frames(out_series, util_map, dates, fleet):
    """One monthly DataFrame per aircraft: utilisation + every counter over time."""
    frames: dict[str, pd.DataFrame] = {}
    by_tail: dict[str, list[dict]] = {}
    for s in out_series:
        by_tail.setdefault(s["tail"], []).append(s)

    for tail, series_list in by_tail.items():
        if tail == "SPARE":
            continue
        data = {"DATE": dates}
        # utilisation columns (airframe + each installed unit)
        seen_util = set()
        for s in series_list:
            uid, pos = s["unit_id"], s["position"]
            if uid in seen_util:
                continue
            seen_util.add(uid)
            u = util_map.get(uid)
            if u is not None:
                tag = "REG" if pos == "AIRFRAME" else pos
                data[f"{tag}-UTIL FH"] = np.round(u.fh, 1)
                data[f"{tag}-UTIL FC"] = np.round(u.fc, 1)
        # counter columns
        for s in series_list:
            pos = s["position"]
            col = s["event_name"] if pos == "AIRFRAME" else f"{pos} {s['event_name']}"
            data[f"{col} SLSV"] = np.round(s["series"], 1)
        frames[tail] = pd.DataFrame(data)
    return frames


def llp_parts(ds) -> dict:
    """Engine / APU serial → its LLPs (LLP_Registry) with life limit (registry, else catalogue) and
    catalogue price — the parts an LLP rate is built from."""
    llp = ds.get("LLP_Registry") if hasattr(ds, "get") else None
    out: dict = {}
    if llp is None or llp.empty or "Unit_ID" not in llp.columns:
        return out
    cat, app_of, ut = llp_catalog(ds), unit_application(ds), _unit_types(ds)
    for _, r in llp.iterrows():
        uid = str(r.get("Unit_ID") or "").strip()
        if not uid or uid.lower() == "nan":
            continue
        c = catalog_entry(cat, ut.get(uid, ""), r.get("LLP_PN"), app_of.get(uid, ""))
        lim = _num(r.get("Limit_Cycles"))
        if np.isnan(lim) and c:
            lim = c["limit"]
        desc = r.get("Description") if "Description" in llp.columns else None
        if not (isinstance(desc, str) and desc.strip()):
            desc = c.get("desc") if c else None
        sn = r.get("LLP_SN")
        out.setdefault(uid, []).append({
            "pn": str(r.get("LLP_PN") or ""), "sn": "" if sn is None or (not isinstance(sn, str) and pd.isna(sn)) else str(sn),
            "desc": desc if isinstance(desc, str) and desc.strip() else None,
            "limit": None if lim is None or np.isnan(lim) else float(lim),
            "price": c["price"] if c else None, "currency": c["currency"] if c else None,
            "prices": dict(c.get("prices") or {}) if c else {},
        })
    return out


def llp_rate(parts: list[dict], stub_pct=None, year=None) -> dict:
    """Catalogue LLP rate per cycle: Σ price ÷ (limit × (1 − stub %)) over the parts with both a
    price and a limit; each part's own rate and share (weight) of the total. The price is the
    catalogue price of ``year`` (else the latest year before it, else the earliest)."""
    s = _num(stub_pct)
    k = 1.0 - (0.0 if np.isnan(s) else s) / 100.0
    rows, total = [], 0.0
    for p in parts:
        pr, py = price_in(p.get("prices") or {}, year, p.get("price"))
        p = {**p, "price": pr, "price_year": py}
        ok = p.get("price") is not None and p.get("limit") and k > 0
        life = p["limit"] * k if ok else None
        rate = p["price"] / life if ok else None
        total += rate or 0.0
        rows.append({**p, "life": None if life is None else round(life, 1), "rate": rate})
    for r in rows:
        r["weight"] = (r["rate"] / total) if (r["rate"] and total) else 0.0
        r["rate"] = None if r["rate"] is None else round(r["rate"], 4)
        r.pop("prices", None)
    years = sorted({y for p in parts for y in (p.get("prices") or {})})
    return {"parts": rows, "years": years, "total": round(total, 4),
            "missing": [r["sn"] or r["pn"] for r in rows if r["rate"] is None]}
