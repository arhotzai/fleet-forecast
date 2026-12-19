"""
Fleet Forecast — REST API (Phase 1, no database).

A thin FastAPI layer over the proven Python engine in ``src/fleet_erp``.
Endpoints and JSON shapes match the Lovable React UI's contract
(src/types.ts / src/lib/api.ts): a single "current" dataset, no session id.

IMPORTANT: nothing about the fleet is hardcoded. Unit kinds, types, events,
drivers and limits are all read from the uploaded file — the file dictates
everything, exactly like the Streamlit app.
"""
from __future__ import annotations

import asyncio
import contextvars
from starlette.concurrency import run_in_threadpool
import io
import os
import sys
import time

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

try:
    import httpx
except ImportError:          # httpx ships with fastapi/uvicorn[standard] but guard anyway
    httpx = None

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from fleet_erp.ingestion.loader import load, Dataset  # noqa: E402
from fleet_erp.technical import engine               # noqa: E402
from fleet_erp.export.excel import build_workbook     # noqa: E402
from fleet_erp import market as mkt                    # noqa: E402
from fleet_erp.market import excel as mkt_excel       # noqa: E402
from fleet_erp import financial as fin                 # noqa: E402
from fleet_erp.financial import engine as fin_engine   # noqa: E402
from fleet_erp.financial import loader as fin_loader   # noqa: E402
from fleet_erp.financial import reconcile as fin_reconcile  # noqa: E402
from fleet_erp.financial import cashflow_asset as fin_asset  # noqa: E402
from fleet_erp import consistency                      # noqa: E402
from fleet_erp import notifications as fin_notify      # noqa: E402

# ───────────────────────── auth + per-user isolation ─────────────────────────
# Each signed-in user gets their OWN in-memory dataset: nobody sees anyone else's
# uploaded fleet. Requests must carry the caller's Supabase access token
# (Authorization: Bearer …); we verify it against Supabase and key the data by user id.
SUPABASE_URL = os.environ.get(
    "SUPABASE_URL", "https://nnrgpymqfhotxmsfujms.supabase.co").rstrip("/")
SUPABASE_ANON_KEY = os.environ.get(
    "SUPABASE_ANON_KEY", "sb_publishable_EGefI_TNzU9x_TSqVo8Q5Q_om1V3pvG")
ALLOWED_ORIGINS = os.environ.get(
    "ALLOWED_ORIGINS",
    "https://fleet-forecast.vercel.app,http://localhost:8080,http://127.0.0.1:8080").split(",")

# public endpoints that don't need a session
_PUBLIC_PATHS = {"/", "/health", "/sample", "/docs", "/redoc", "/openapi.json"}

_current_user: contextvars.ContextVar = contextvars.ContextVar("current_user", default=None)
_current_token: contextvars.ContextVar = contextvars.ContextVar("current_token", default=None)
SESSIONS: dict[str, dict] = {}                 # user_id -> their dataset bucket
_TOKEN_CACHE: dict[str, tuple] = {}            # token -> (user_id, expiry_ts)

# ── Supabase Storage: each user's uploaded workbook persists here (per-user folder,
# protected by row-level security), so it survives backend restarts, redeploys and
# idle-sleep. The backend forwards the caller's own token — no service key needed.
STORAGE_BUCKET = os.environ.get("STORAGE_BUCKET", "fleet-data")
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _storage_url(uid: str) -> str:
    return f"{SUPABASE_URL}/storage/v1/object/{STORAGE_BUCKET}/{uid}/database.xlsx"


async def _storage_put(token: str, uid: str, data: bytes) -> None:
    if httpx is None or not token:
        return
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            await client.post(_storage_url(uid), content=data, headers={
                "Authorization": f"Bearer {token}", "apikey": SUPABASE_ANON_KEY,
                "Content-Type": _XLSX_MIME, "x-upsert": "true"})
    except Exception:
        pass


async def _storage_get(token: str, uid: str) -> bytes | None:
    if httpx is None or not token:
        return None
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(_storage_url(uid), headers={
                "Authorization": f"Bearer {token}", "apikey": SUPABASE_ANON_KEY})
        return r.content if r.status_code == 200 else None
    except Exception:
        return None


def _blank_session() -> dict:
    # market / market_prev: uploaded IBA exports (Market Intelligence); market_cfg: the
    # Settings tab of the uploaded fleet database — all in memory only, wiped by /data/clear.
    return {"ds": None, "ds0": None, "proj": None, "airline": "",
            "market": None, "market_prev": None, "market_cfg": None,
            "fin": None,     # cached finance result (lazy; reset on every data change)
            "eff": None,     # (id(ds), ds with Unit_Status derived from Event_History)
            "auto_checked": False}   # saved database re-opened after a backend restart?


class _UserState:
    """Proxy so existing STATE[...] code transparently reads/writes the CURRENT
    user's bucket (resolved from the request's verified token)."""
    def _bucket(self) -> dict:
        uid = _current_user.get() or "__anon__"
        return SESSIONS.setdefault(uid, _blank_session())

    def __getitem__(self, k):
        return self._bucket()[k]

    def __setitem__(self, k, v):
        self._bucket()[k] = v

    def get(self, k, default=None):
        return self._bucket().get(k, default)


STATE = _UserState()


_AUTH_UNREACHABLE = object()   # sign-in service could not be asked: not the user's fault


async def _verify_token(token: str):
    """Return the Supabase user id for a valid access token, else None. Cached briefly."""
    now = time.time()
    hit = _TOKEN_CACHE.get(token)
    if hit and hit[1] > now:
        return hit[0]
    if httpx is None:
        return None
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                f"{SUPABASE_URL}/auth/v1/user",
                headers={"Authorization": f"Bearer {token}", "apikey": SUPABASE_ANON_KEY})
    except Exception:
        return _AUTH_UNREACHABLE
    if r.status_code >= 500 or r.status_code == 429:
        return _AUTH_UNREACHABLE
    if r.status_code != 200:
        return None
    uid = (r.json() or {}).get("id")
    if uid:
        _TOKEN_CACHE[token] = (uid, now + 120)   # 2-min cache to avoid a round-trip per call
    return uid


def _verify_password(token: str, password: str) -> bool:
    """Re-check the signed-in user's login password (before Erase everything): looks up the
    token's email, then asks Supabase Auth to sign in with it. Fails closed."""
    if httpx is None or not token or not password:
        return False
    try:
        with httpx.Client(timeout=10) as client:
            u = client.get(f"{SUPABASE_URL}/auth/v1/user",
                           headers={"Authorization": f"Bearer {token}", "apikey": SUPABASE_ANON_KEY})
            email = (u.json() or {}).get("email") if u.status_code == 200 else None
            if not email:
                return False
            r = client.post(f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
                            headers={"apikey": SUPABASE_ANON_KEY},
                            json={"email": email, "password": password})
        return r.status_code == 200
    except Exception:
        return False


async def require_user(request: Request):
    """Global dependency: verify the caller on protected routes and pin their user id
    for this request so STATE resolves to their private dataset."""
    path = request.url.path
    if request.method == "OPTIONS" or path in _PUBLIC_PATHS or path.startswith("/docs"):
        return
    auth = request.headers.get("authorization") or ""
    token = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
    if not token:
        raise HTTPException(401, "Not authenticated")
    uid = await _verify_token(token)
    if uid is _AUTH_UNREACHABLE:
        # a network hiccup must not sign the user out: 503, the app retries
        raise HTTPException(503, "Could not check your sign-in just now — try again.")
    if not uid:
        raise HTTPException(401, "Invalid or expired session")
    _current_user.set(uid)
    _current_token.set(token)
    # SAFETY: the app must start EMPTY. Data is never auto-restored on page load /
    # refresh — a projection runs only when the user explicitly uploads a workbook.
    # (The uploaded file is still saved to the user's private storage so a future
    # explicit "restore last upload" action could use it, but nothing auto-loads.)
    SESSIONS.setdefault(uid, _blank_session())


_REOPEN_LOCKS: dict = {}


async def reopen_database(request: Request):
    """The backend keeps sessions in memory: after a restart / redeploy / idle sleep it is empty
    while the browser still shows the app. Re-open the user's SAVED database once (never an
    uploaded Excel file — that stays session-only), so every page and Ask Claude keep working."""
    uid = _current_user.get()
    if not uid or request.method == "OPTIONS" or request.url.path in ("/data/clear", "/db/open", "/db/erase"):
        return
    b = SESSIONS.setdefault(uid, _blank_session())
    if b.get("ds") is not None:
        return
    lock = _REOPEN_LOCKS.setdefault(uid, asyncio.Lock())
    async with lock:            # parallel requests wait for the one reopen instead of answering "empty"
        if b.get("auto_checked") or b.get("ds") is not None:
            return
        b["auto_checked"] = True
        try:
            await run_in_threadpool(db_routes.auto_open, db_routes.Principal(str(uid), _current_token.get()))
        except Exception:
            pass


app = FastAPI(title="Fleet Forecast API", version="1.0",
              dependencies=[Depends(require_user), Depends(reopen_database)])
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])
_SAMPLE = os.path.join(_ROOT, "assets", "FLEET_FORECAST_TEST_DATABASE.xlsx")
# Guide & Templates downloads (built by scripts/build_release_files.py and docs/guide/build_deck.js)
_GUIDE_FILES = {
    "sample": (_SAMPLE, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "template": (os.path.join(_ROOT, "assets", "FLEET_FORECAST_TEMPLATE.xlsx"),
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "presentation": (os.path.join(_ROOT, "assets", "FLEET_FORECAST_OVERVIEW.pptx"),
                     "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
}
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# last-uploaded workbook, cached so a backend restart doesn't lose the session (gitignored)
_CACHE = os.path.join(_ROOT, "data", ".session_cache.xlsx")

# load backend secrets (ANTHROPIC_API_KEY, …) from .env.local if present — gitignored
_ENV = os.path.join(_ROOT, ".env.local")
if os.path.exists(_ENV):
    for _line in open(_ENV):
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))


# ───────────────────────── json helpers ─────────────────────────
def _num(v, default=0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if pd.isna(f):
        return default
    return int(f) if f == int(f) else round(f, 2)


def _numN(v):   # nullable number
    r = _num(v, None)
    return r


def _str(v, default=""):
    if v is None:
        return default
    try:
        if pd.isna(v):
            return default
    except (TypeError, ValueError):
        pass
    return str(v).strip() or default


def _date(v, default=""):
    try:
        if pd.isna(v):
            return default
    except (TypeError, ValueError):
        pass
    try:
        return pd.to_datetime(v).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return _str(v, default)


# ───────────────────── display mappers (data-driven) ─────────────────────
def _kind(k: str) -> str:
    u = str(k).upper()
    return {"AIRFRAME": "Airframe", "ENGINE": "Engine", "APU": "APU",
            "PROPELLER": "Propeller"}.get(u, u.replace("_", " ").title())


def _category(k: str) -> str:
    u = str(k).upper()
    return {"AIRFRAME": "Airframe check", "ENGINE": "Engine", "APU": "APU",
            "PROPELLER": "Propeller"}.get(u, u.replace("_", " ").title())


def _driver(d: str) -> str:
    u = str(d).upper()
    if u.startswith("CAL") or u == "CLND":
        return "Calendar"
    return "FC" if u == "FC" else "FH"


def _reason(trigger: str) -> str:
    return {"LLP_REPLACEMENT": "llp", "HARD_LINK": "hard",
            "SOFT_BUNDLE": "soft", "LIMIT": "limit"}.get(str(trigger), "limit")


def _big_cat(name: str) -> str:
    f = str(name).upper()
    if "NEO" in f:
        return "NEO"
    if "CEO" in f:
        return "CEO"
    if "ATR" in f or "DASH" in f or "DH" in f or "Q400" in f:
        return "ATR"
    return "Other"


_ENG_CAT = {"PW1100": "NEO", "PW1500": "NEO", "LEAP": "NEO",
            "V2500": "CEO", "CFM56": "CEO", "PW127": "ATR"}
_POSL = {"LHENG": "LH", "RHENG": "RH", "APU": "APU", "LHPROP": "LH", "RHPROP": "RH",
         "AIRFRAME": "—", "SPARE": "Spare"}


def _ds():
    if STATE["ds"] is None:
        return None
    return STATE["ds"]


def _is_spare(tail) -> bool:
    return tail is None or str(tail).strip() in ("", "nan", "None")


# ───────────────────── derived lookups (per request) ─────────────────────
def _aircraft_rows(ds):
    """Fleet rows that are actual aircraft (the sheet also holds leased spare-engine/APU rent rows)."""
    fl = ds.get("Fleet")
    if fl is None or fl.empty or "Asset_Kind" not in fl.columns:
        return fl
    return fl[fl["Asset_Kind"].astype(str).str.strip().str.lower().isin(["aircraft", "", "nan", "none"])
              | fl["Asset_Kind"].isna()]


def _tail_family(ds) -> dict:
    fleet = _aircraft_rows(ds)
    out = {}
    if fleet is not None and not fleet.empty:
        for _, r in fleet.iterrows():
            out[str(r["Tail"])] = _big_cat(r.get("Aircraft_Family"))
    return out


def _util_by_tail(ds) -> dict:
    u = ds.get("Utilization")
    out = {}
    if u is not None and not u.empty:
        for _, r in u.iterrows():
            out[str(r["Unit_ID"])] = (_num(r.get("Annual_FH")), _num(r.get("Annual_FC")))
    return out


def _snapshot_date(ds):
    cfg = ds.get("Config")
    if cfg is not None and not cfg.empty and "Setting" in cfg.columns:
        m = cfg[cfg["Setting"].astype(str) == "As_Of_Date"]
        if not m.empty:
            return _date(m.iloc[0]["Value"])
    return ""


def _snapshot_out(ds) -> dict:
    """/snapshot and upload answer. No As_Of_Date in Config (e.g. a database started in the
    app) → today, which is what the engine uses too."""
    d = _snapshot_date(ds)
    return {"date": d or _as_of_ts(ds).strftime("%Y-%m-%d"), "airline": STATE["airline"], "loaded": True,
            **({"date_is_default": True} if not d else {})}


def _as_of_ts(ds):
    """The reference date for 'active fleet' = the snapshot / as-of date from Config."""
    d = pd.to_datetime(_snapshot_date(ds), errors="coerce")
    return d if pd.notna(d) else pd.Timestamp.today().normalize()


def _active_today(fl, ref=None):
    if fl is None or fl.empty:
        return fl
    d = fl.copy()
    for c in ("Delivery_Date", "Redelivery_Date", "Extension_Date"):
        if c in d.columns:
            d[c] = pd.to_datetime(d[c], errors="coerce")
    today = ref if ref is not None else pd.Timestamp.today().normalize()
    end = d["Redelivery_Date"] if "Redelivery_Date" in d.columns else None
    if "Extension_Date" in d.columns:
        end = d["Extension_Date"].fillna(end) if end is not None else d["Extension_Date"]
    m = pd.Series(True, index=d.index)
    if "Delivery_Date" in d.columns:
        m &= d["Delivery_Date"].isna() | (d["Delivery_Date"] <= today)
    if end is not None:
        m &= end.isna() | (end >= today)
    return d[m]


# ───────────────────────── builders ─────────────────────────
def _aircraft_list(ds, ref=None) -> list[dict]:
    fleet = _aircraft_rows(ds)
    if fleet is None or fleet.empty:
        return []
    util = _util_by_tail(ds)
    active_tails = set(_active_today(fleet, ref if ref is not None else _as_of_ts(ds))["Tail"].astype(str))
    out = []
    for _, r in fleet.iterrows():
        tail = str(r["Tail"])
        fh, fc = util.get(tail, (0, 0))
        out.append({
            "tail": tail, "msn": _num(r.get("MSN")),
            "family": _big_cat(r.get("Aircraft_Family")),
            "type": _str(r.get("Aircraft_Family")),
            "owner": _str(r.get("Operator")), "lessor": _str(r.get("Owner")),
            "leasedOwned": _str(r.get("Leased_Owned")),
            "deliveryDate": _date(r.get("Delivery_Date")),
            "redeliveryDate": _date(r.get("Redelivery_Date")),
            "extensionDate": _date(r.get("Extension_Date")),
            "active": tail in active_tails,
            "monthlyRent": _num(r.get("Monthly_Rent_USD")),
            "rentType": _str(r.get("Rent_Type")),
            "fhYear": fh, "fcYear": fc,
        })
    return out


def _rent(ds) -> dict:
    fl = ds.get("Fleet")
    if fl is None or fl.empty or "Monthly_Rent_USD" not in fl.columns:
        return {}
    from collections import defaultdict
    rows = fl.to_dict("records")

    def kind_of(r):
        k = _str(r.get("Asset_Kind")).upper()          # AIRCRAFT/ENGINE typed in the app = same groups
        return {"": "Aircraft", "AIRCRAFT": "Aircraft", "ENGINE": "Spare Engine",
                "SPARE ENGINE": "Spare Engine", "APU": "APU"}.get(k, _str(r.get("Asset_Kind")))

    def usd(r):
        return _num(r.get("Monthly_Rent_USD")) or 0

    def agg(keyfn):
        d = defaultdict(lambda: [0, 0.0])
        for r in rows:
            k = keyfn(r)
            d[k][0] += 1
            d[k][1] += usd(r)
        return d
    by_owner = agg(lambda r: _str(r.get("Owner")))
    by_kind = agg(kind_of)
    by_type = agg(lambda r: _str(r.get("Aircraft_Family")) if kind_of(r) == "Aircraft" else None)
    by_type.pop(None, None)
    return {
        "totalMonthlyUsd": round(sum(usd(r) for r in rows)),
        "totalMonthlyEur": round(sum(_num(r.get("Monthly_Rent_EUR")) or 0 for r in rows)),
        "byOwner": [{"owner": o, "count": c, "monthlyUsd": round(v)}
                    for o, (c, v) in sorted(by_owner.items(), key=lambda x: -x[1][1])],
        "byKind": [{"kind": k, "count": c, "monthlyUsd": round(v)}
                   for k, (c, v) in sorted(by_kind.items(), key=lambda x: -x[1][1])],
        "byType": [{"type": t, "count": c, "monthlyUsd": round(v)}
                   for t, (c, v) in sorted(by_type.items(), key=lambda x: -x[1][1])],
    }


def _clean_type(t) -> str:
    """Landing-gear units are stored as '<family> LG' internally to separate their
    events; show just the aircraft type in the UI (kind=Landing Gear distinguishes)."""
    s = _str(t)
    return s[:-3].rstrip() if s.endswith(" LG") else s


def _effective(ds):
    """Dataset as the engine sees it: Unit_Status SLSV derived from Event_History (single
    source of truth, SCHEMA §4). Same object when there is no Event_History."""
    if ds is None:
        return None
    cached = STATE.get("eff")
    if cached and cached[0] is ds:
        return cached[1]
    eff = consistency.apply_derived(ds)
    STATE["eff"] = (ds, eff)
    return eff


def _status_rows(ds) -> list[dict]:
    ds = _effective(ds)
    us = ds.get("Unit_Status")
    comp = ds.get("Components")
    evdef = ds.get("Events")
    fleet = ds.get("Fleet")
    if us is None or us.empty:
        return []
    info = {}
    if comp is not None and not comp.empty:
        for _, r in comp.iterrows():
            info[str(r["Component_ID"])] = (str(r["Unit_Kind"]), str(r["Unit_Type"]),
                                            str(r.get("Position") or ""),
                                            str(r.get("Installed_On_Tail") or ""))
    if fleet is not None and not fleet.empty:
        for _, r in fleet.iterrows():
            info[str(r["Tail"])] = ("AIRFRAME", str(r.get("Aircraft_Family") or ""),
                                    "AIRFRAME", str(r["Tail"]))
    lim = {}
    if evdef is not None and not evdef.empty:
        for _, r in evdef.iterrows():
            lim[(str(r["Unit_Type"]), str(r["Event_ID"]))] = (r.get("Hard_Limit"),
                                                              str(r.get("Driver") or ""))
    rows = []
    for _, r in us.iterrows():
        uid = str(r["Unit_ID"])
        inf = info.get(uid)
        if not inf:
            continue
        kind, utype, pos, tail = inf
        evid = str(r["Event_ID"])
        hl, drv = lim.get((utype, evid), (None, str(r.get("Driver") or "")))
        drv = drv or str(r.get("Driver") or "")
        tsn = pd.to_numeric(r.get("TSN"), errors="coerce")
        csn = pd.to_numeric(r.get("CSN"), errors="coerce")
        tsn_l = pd.to_numeric(r.get("TSN_At_LSV"), errors="coerce")
        csn_l = pd.to_numeric(r.get("CSN_At_LSV"), errors="coerce")
        slsv_fh = pd.to_numeric(r.get("SLSV_FH"), errors="coerce")
        slsv_fc = pd.to_numeric(r.get("SLSV_FC"), errors="coerce")
        cyc = (csn - csn_l) if (pd.notna(csn) and pd.notna(csn_l) and csn_l) else slsv_fc
        if drv.startswith("CAL") or drv == "CLND":
            consumed = pd.to_numeric(r.get("SLSV_Months"), errors="coerce")
        elif drv == "FC":
            consumed = cyc
        else:
            consumed = (tsn - tsn_l) if (pd.notna(tsn) and pd.notna(tsn_l) and tsn_l) else slsv_fh
        hln = pd.to_numeric(hl, errors="coerce")
        remaining = (hln - consumed) if (pd.notna(hln) and pd.notna(consumed)) else None
        pct = round(consumed / hln * 100, 1) if (pd.notna(hln) and hln and pd.notna(consumed)) else None
        # spares have no tail — label them "Spare Engine" / "Spare APU" instead of "nan"
        tail_s = _str(tail)
        if not tail_s or tail_s.lower() == "nan":
            tail_s = f"Spare {_kind(kind)}"
        rows.append({
            "id": f"{uid}|{evid}", "tail": tail_s, "unit": uid,
            "kind": _kind(kind), "type": _clean_type(utype), "pos": _POSL.get(pos, pos),
            "event": evid, "driver": _driver(drv),
            "sinceLast": _num(consumed), "cyclesSinceSv": _num(cyc),
            "limit": _num(hln), "remaining": _num(remaining), "pctLimit": _num(pct),
            "tsnLsv": _num(tsn_l), "csnLsv": _num(csn_l),
            "tsnNow": _num(tsn), "csnNow": _num(csn), "lastSv": _date(r.get("Last_SV_Date")),
        })
    rows.sort(key=lambda x: -(x["pctLimit"] or 0))
    return rows


def _power_units(ds) -> list[dict]:
    ds = _effective(ds)
    comp = ds.get("Components")
    us = ds.get("Unit_Status")
    llp = ds.get("LLP_Registry")
    proj = STATE["proj"]
    if comp is None or comp.empty:
        return []
    pw = comp[comp["Unit_Kind"].isin(["ENGINE", "APU"])]
    posmap = {"LHENG": "LH", "RHENG": "RH", "APU": "APU", "SPARE": "Spare"}
    agg = {}
    if us is not None and not us.empty:
        acols = {"tsn": ("TSN", "first"), "csn": ("CSN", "first"),
                 "lastSvDate": ("Last_SV_Date", "first")}
        if "TSN_At_LSV" in us.columns:
            acols["tsnLsv"] = ("TSN_At_LSV", "first")
        if "WS_Type" in us.columns:
            acols["workscope"] = ("WS_Type", "first")
        agg = us.groupby(us["Unit_ID"].astype(str)).agg(**acols).to_dict("index")
    lc = llp.groupby(llp["Unit_ID"].astype(str)).size().to_dict() if (llp is not None and not llp.empty) else {}
    tfam = _tail_family(ds)
    # projected shop visits per unit (sorted) + the soonest = "next projected event"
    sv = {}
    nxt = {}
    if proj is not None and proj.events is not None and not proj.events.empty:
        for _, e in proj.events.sort_values("Date").iterrows():
            uid = str(e["Unit_ID"])
            sv.setdefault(uid, []).append({
                "date": _date(e.get("Date")), "workscope": _str(e.get("Event")),
                "reason": _reason(e.get("Trigger")), "reasonText": _str(e.get("Reason")),
                "tsn": 0, "csn": 0, "vendor": ""})
            if uid not in nxt:
                nxt[uid] = (_date(e.get("Date")), _str(e.get("Event")), _str(e.get("Reason")))
    out = []
    for _, r in pw.iterrows():
        cid = str(r["Component_ID"])
        pos = str(r.get("Position") or "")
        tail = None if _is_spare(r.get("Installed_On_Tail")) else str(r.get("Installed_On_Tail"))
        a = agg.get(cid, {})
        utype = _str(r.get("Unit_Type"))
        fam = tfam.get(tail) if tail else _ENG_CAT.get(utype, "Other")
        out.append({
            "serial": cid, "type": utype, "kind": _kind(r["Unit_Kind"]),
            "family": fam or "Other", "position": posmap.get(pos, pos),
            "state": "Spare" if not tail else "Installed", "onTail": tail,
            "tsn": _num(a.get("tsn")), "tsnLsv": _num(a.get("tsnLsv")),
            "csn": _num(a.get("csn")), "lastSvDate": _date(a.get("lastSvDate")),
            "workscope": _str(a.get("workscope")), "llpCount": int(lc.get(cid, 0)),
            "nextDate": nxt.get(cid, ("", "", ""))[0],
            "nextEvent": nxt.get(cid, ("", "", ""))[1],
            "nextReason": nxt.get(cid, ("", "", ""))[2],
            "shopVisits": sv.get(cid, []),
        })
    return out


def _events(ds) -> list[dict]:
    proj = STATE["proj"]
    if proj is None or proj.events is None or proj.events.empty:
        return []
    tfam = _tail_family(ds)
    out = []
    for i, e in proj.events.reset_index(drop=True).iterrows():
        raw_tail = _str(e.get("Tail"))
        unit = _str(e.get("Unit_ID"))
        is_spare = raw_tail in ("", "SPARE")
        tail = unit if is_spare else raw_tail      # spares shown by their own serial
        fam = "Spares" if is_spare else (tfam.get(raw_tail) or _ENG_CAT.get(_str(e.get("Unit_Type"))) or "Other")
        out.append({
            "id": str(i), "tail": tail, "unit": unit,
            "kind": _kind(e.get("Unit_Kind")), "family": fam,
            "event": _str(e.get("Event")) or _str(e.get("Event_ID")),
            "category": _category(e.get("Unit_Kind")),
            "dueDate": _date(e.get("Date")), "reason": _reason(e.get("Trigger")),
            "tatDays": int(_num(e.get("TAT_Days")) or 0), "returnDate": _date(e.get("Return_Date")) or _date(e.get("Date")),
            "reasonText": _str(e.get("Reason")),   # full descriptive wording from the engine
            "cost": _num(e.get("Est_Cost")), "costCurrency": _str(e.get("Cost_Currency")) or None,
            "position": {"AIRFRAME": "AIRFRAME", "LHENG": "LH", "RHENG": "RH", "APU": "APU",
                         "LHPROP": "LH", "RHPROP": "RH", "LG": "LG", "SPARE": "SPARE"}
                        .get(_str(e.get("Position")), _str(e.get("Position"))),
        })
    return out


def _life_used(cat, c, r, flown) -> dict:
    """% of life used, prorated across aircraft types when the catalogue gives one limit per type."""
    if not c:
        return {}
    used = _num(r.get("SLSV"), None)
    if used is None:
        return {}
    eq, pct = engine.prorated_used(cat, c, float(used), flown)
    if pct is None:
        return {}
    return {"lifeUsedPct": pct, "remainingProrated": round(c["limit"] - eq),
            "cyclesByAircraft": {k: round(v) for k, v in (flown or {}).items()}}


@app.get("/llp-rate")
def llp_rate_preview(units: str = "", stub: str = "", year: int | None = None):
    """LLP rate per cycle from the catalogue, per engine / APU: each LLP's price ÷ (limit × (1 − stub %))
    and the total. units = comma-separated serials (blank: every unit with LLPs)."""
    ds = _ds()
    if ds is None:
        return {"units": []}
    parts = engine.llp_parts(ds)
    want = [u.strip() for u in units.split(",") if u.strip()] or sorted(parts)
    return {"units": [{"unit_id": u, **engine.llp_rate(parts[u], stub or None, year)} for u in want if parts.get(u)]}


def _llps(ds) -> list[dict]:
    reg = ds.get("LLP_Registry")
    comp = ds.get("Components")
    proj = STATE["proj"]
    if reg is None or reg.empty:
        return []
    etype = {}
    if comp is not None and not comp.empty:
        etype = dict(zip(comp["Component_ID"].astype(str), comp["Unit_Type"].astype(str)))
    # projected SV date + reason per LLP come from the PROJECTION (same as Streamlit),
    # keyed by (engine serial, LLP SN) via the LLP_<SN> event id — NOT the file's Expected_Date.
    llp_proj = {}
    if proj is not None and proj.events is not None and not proj.events.empty:
        ev = proj.events
        # an LLP's next SV can be a standalone replacement OR bundled (soft/hard link) with the
        # engine SV — so match ALL LLP_<sn> events, not just Trigger==LLP_REPLACEMENT.
        pe = ev[ev["Event_ID"].astype(str).str.startswith("LLP_")].sort_values("Date")
        for _, e in pe.iterrows():
            sn = str(e.get("Event_ID"))[4:]
            key = (str(e.get("Unit_ID")), sn)
            if key not in llp_proj:   # keep the SOONEST (next-due) occurrence
                llp_proj[key] = (_date(e.get("Date")), _reason(e.get("Trigger")), _str(e.get("Reason")))
    out = []
    cat = engine.llp_catalog(ds)
    app_of = engine.unit_application(ds)
    prorate = engine.prorate_on(ds)
    flown = engine.cycles_by_application(ds) if prorate else {}
    for i, r in reg.reset_index(drop=True).iterrows():
        uid = _str(r.get("Unit_ID"))
        sn = _str(r.get("LLP_SN"))
        c = engine.catalog_entry(cat, etype.get(uid, ""), r.get("LLP_PN"), app_of.get(uid, ""))
        lim = _num(r.get("Limit_Cycles"))
        if not lim and c and c["limit"] == c["limit"]:
            lim = c["limit"]
        togo = _num(r.get("ToGo"))
        pdate, prs, prtext = llp_proj.get((uid, sn), ("", "llp", ""))
        out.append({
            "id": str(i), "unit": uid, "engineType": etype.get(uid, ""),
            "part": _str(r.get("Description")), "pn": _str(r.get("LLP_PN")),
            "sn": sn, "limit": lim,
            "csn": (lim - togo) if (isinstance(lim, (int, float)) and isinstance(togo, (int, float))) else _num(r.get("SLSV")),
            "remaining": togo,
            "projectedDate": pdate,                 # from the projection (correct), not Expected_Date
            "reason": prs, "reasonText": prtext or "Reached its cycle limit",
            "catalogPrice": c["price"] if c else None, "currency": c["currency"] if c else None,
            **(_life_used(cat, c, r, flown.get(uid)) if prorate else {}),
            "part": _str(r.get("Description")) or ((c or {}).get("desc") or ""),
        })
    return out


def _utilisation(ds) -> list[dict]:
    fleet = ds.get("Fleet")
    util = ds.get("Utilization")
    if fleet is None or fleet.empty:
        return []
    um = {}
    if util is not None and not util.empty:
        for _, r in util.iterrows():
            um[str(r["Unit_ID"])] = (_num(r.get("Annual_FH")), _num(r.get("Annual_FC")),
                                     _num(r.get("FH_FC_Ratio")))
    rows = {}
    for _, r in fleet.iterrows():
        typ = _str(r.get("Aircraft_Family"))
        tail = str(r["Tail"])
        fh, fc, ratio = um.get(tail, (0, 0, 0))
        g = rows.setdefault(typ, {"family": _big_cat(typ), "type": typ, "count": 0,
                                  "_fh": 0.0, "_fc": 0.0, "_ratio": 0.0})
        g["count"] += 1
        g["_fh"] += fh or 0
        g["_fc"] += fc or 0
        g["_ratio"] += ratio or 0
    out = []
    for g in rows.values():
        n = max(g["count"], 1)
        out.append({"family": g["family"], "type": g["type"], "count": g["count"],
                    "fhYear": round(g["_fh"] / n), "fcYear": round(g["_fc"] / n),
                    "ratio": round(g["_ratio"] / n, 2)})
    return out


_SKIP_SHEETS = {"Instructions", "_Lists"}


def _sheets(ds) -> list[dict]:
    out = []
    for name, df in ds.sheets.items():
        if df is None or name in _SKIP_SHEETS:
            continue
        cols = [str(c) for c in df.columns]
        rows = []
        if name in fin_loader.FINANCE_SHEETS or name == "Event_Costs":
            # contract sheets (+ Event_Costs): a blank stays blank (blank cap ≠ 0 cap) and rates /
            # escalation % keep full precision; dates as YYYY-MM-DD.
            for _, r in df.iterrows():
                rows.append([_fin_cell(r[c]) for c in df.columns])
            out.append({"name": name, "columns": cols, "rows": rows})
            continue
        for _, r in df.iterrows():
            row = []
            for c in df.columns:
                v = r[c]
                if isinstance(v, (int, float, np.integer, np.floating)):
                    # a blank number must stay blank: blank Max_Annual_FH / SLSV / limits mean
                    # "none", and turning them into 0 wiped the projection after Edit Data saves
                    row.append("" if pd.isna(v) else _num(v, 0))
                else:
                    row.append(_str(v))
            rows.append(row)
        out.append({"name": name, "columns": cols, "rows": rows})
    return out


def _fin_cell(v):
    if isinstance(v, (pd.Timestamp, np.datetime64)):
        return _date(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        if pd.isna(v):
            return ""
        f = float(v)
        return int(f) if f.is_integer() else f
    return _str(v)


def _sheets_to_bytes(sheets) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as w:
        for sh in sheets:
            name = sh["name"][:31] if isinstance(sh, dict) else sh.name[:31]
            cols = sh["columns"] if isinstance(sh, dict) else sh.columns
            rows = sh["rows"] if isinstance(sh, dict) else sh.rows
            pd.DataFrame(rows, columns=cols).to_excel(w, sheet_name=name, index=False)
    return buf.getvalue()


# ───────────────────────── routes ─────────────────────────
@app.get("/")
def root():
    return {"service": "Fleet Forecast API", "status": "ok",
            "loaded": STATE["ds"] is not None, "docs": "/docs"}


@app.get("/health")
def health():
    """Public: is the service up, and is Ask Claude configured (true/false only — never the key)."""
    return {"status": "ok", "ai_configured": bool(os.environ.get("ANTHROPIC_API_KEY"))}


@app.get("/snapshot")
def snapshot():
    ds = _ds()
    if ds is None:
        return {"date": "", "airline": "", "loaded": False}
    return _snapshot_out(ds)


@app.get("/fleet/summary")
def summary():
    ds = _ds()
    if ds is None:
        return {"liveTotal": 0, "neo": 0, "ceo": 0, "atr": 0,
                "spareNeoEngines": 0, "spareCeoEngines": 0, "spareAtrEngines": 0, "spareApus": 0}
    active = _active_today(_aircraft_rows(ds), _as_of_ts(ds))
    cat = {"NEO": 0, "CEO": 0, "ATR": 0}
    if active is not None and not active.empty and "Aircraft_Family" in active.columns:
        for fam, cnt in active["Aircraft_Family"].value_counts().items():
            c = _big_cat(fam)
            if c in cat:
                cat[c] += int(cnt)
    total = int(active["Tail"].nunique()) if (active is not None and not active.empty) else 0
    sp = {"NEO": 0, "CEO": 0, "ATR": 0}
    n_apu = 0
    comp = ds.get("Components")
    if comp is not None and not comp.empty and "Installed_On_Tail" in comp.columns:
        free = (comp["Installed_On_Tail"].isna()
                | comp["Installed_On_Tail"].astype(str).str.strip().isin(["", "nan", "None"]))
        for et, cnt in comp[(comp["Unit_Kind"] == "ENGINE") & free]["Unit_Type"].value_counts().items():
            c = _ENG_CAT.get(str(et))
            if c in sp:
                sp[c] += int(cnt)
        n_apu = int(((comp["Unit_Kind"] == "APU") & free).sum())
    return {"liveTotal": total, "neo": cat["NEO"], "ceo": cat["CEO"], "atr": cat["ATR"],
            "spareNeoEngines": sp["NEO"], "spareCeoEngines": sp["CEO"],
            "spareAtrEngines": sp["ATR"], "spareApus": n_apu}


@app.get("/fleet/aircraft")
def fleet_aircraft(as_of: str | None = None):
    ds = _ds()
    if ds is None:
        return []
    ref = pd.to_datetime(as_of, errors="coerce") if as_of else None
    return _aircraft_list(ds, ref if (ref is not None and not pd.isna(ref)) else None)


@app.get("/fleet/status")
def fleet_status():
    ds = _ds()
    return _status_rows(ds) if ds is not None else []


@app.get("/forecast/events")
def forecast_events():
    ds = _ds()
    return _events(ds) if ds is not None else []


@app.get("/forecast/missing-status")
def forecast_missing_status():
    """Unit × event with no status (no Unit_Status counter / Last_SV_Date, no Event_History): not
    projected anywhere (Event Log, dashboard, cash flows) — listed here so the user can add it."""
    ds = _ds()
    proj = STATE.get("proj") if ds is not None else None
    return list(getattr(proj, "missing_status", None) or [])


@app.get("/llps")
def llps():
    ds = _ds()
    return _llps(ds) if ds is not None else []


@app.get("/powerplant/units")
def powerplant_units():
    ds = _ds()
    return _power_units(ds) if ds is not None else []


@app.get("/fleet/utilisation")
def fleet_utilisation():
    ds = _ds()
    return _utilisation(ds) if ds is not None else []


@app.get("/fleet/rent")
def fleet_rent():
    ds = _ds()
    return _rent(ds) if ds is not None else {}


@app.get("/fleet/utilisation/units")
def utilisation_units():
    """Per-unit utilisation assumptions (every tail / engine / APU / propeller) for drill-down."""
    ds = _ds()
    if ds is None:
        return []
    util = ds.get("Utilization")
    if util is None or util.empty:
        return []
    comp = ds.get("Components")
    fleet = ds.get("Fleet")
    ctype = dict(zip(comp["Component_ID"].astype(str), comp["Unit_Type"].astype(str))) \
        if comp is not None and not comp.empty else {}
    ftype = dict(zip(fleet["Tail"].astype(str), fleet["Aircraft_Family"].astype(str))) \
        if fleet is not None and not fleet.empty else {}
    tails = {str(t) for t in fleet["Tail"]} if fleet is not None and not fleet.empty else set()
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    out = []
    for _, r in util.iterrows():
        uid = _str(r.get("Unit_ID"))
        out.append({
            "unitId": uid, "kind": _kind(r.get("Unit_Kind")),
            "type": _clean_type(ctype.get(uid) or ftype.get(uid) or ""),
            "onTail": uid if uid in tails else _str(comp.loc[comp["Component_ID"].astype(str) == uid, "Installed_On_Tail"].iloc[0]) if (comp is not None and not comp.empty and (comp["Component_ID"].astype(str) == uid).any()) else "",
            "annualFh": _num(r.get("Annual_FH")), "annualFc": _num(r.get("Annual_FC")),
            "ratio": _num(r.get("FH_FC_Ratio")), "evolutionPct": _num(r.get("Annual_Evolution_Pct")),
            "minFh": _num(r.get("Min_Annual_FH")), "maxFh": _num(r.get("Max_Annual_FH")),
            "aogLeadInMonths": _num(r.get("AOG_Lead_In_Months")),
            "monthly": [_num(r.get(m)) for m in months],
        })
    return out


_EMPTY_HISTORY = {"rows": [], "families": [], "years": [], "tails": [], "kinds": []}


def _historic_util(ds) -> dict:
    """Actual monthly flying history joined with each unit's family/type, for the
    historical-utilisation charts. 0-months (unit not flying) are dropped.

    Rows are airframe by default. Component history (engines, APUs, propellers …) is
    supported too: put the serial in `Unit_ID` (or `Tail`) and either give `Unit_Kind`
    or let it be picked up from the Components sheet. Each row carries its `kind`."""
    h = ds.get("Historic_Utilization")
    if h is None or h.empty:
        return dict(_EMPTY_HISTORY)
    fleet = ds.get("Fleet")
    fam, typ = {}, {}
    pref: dict[str, list] = {}
    if fleet is not None and not fleet.empty:
        from collections import Counter
        pc: dict[str, Counter] = {}
        for t, f in zip(fleet["Tail"].astype(str), fleet["Aircraft_Family"]):
            fam[t] = _big_cat(f)
            typ[t] = _str(f)
            pc.setdefault(t[:5], Counter())[(_big_cat(f), _str(f))] += 1   # e.g. 'SX-DG' -> CEO
        pref = {k: c.most_common(1)[0][0] for k, c in pc.items()}
    comp = ds.get("Components")
    ckind, ctype, ctail = {}, {}, {}
    if comp is not None and not comp.empty and "Component_ID" in comp.columns:
        ids = comp["Component_ID"].astype(str)
        for col, dst in (("Unit_Kind", ckind), ("Unit_Type", ctype), ("Installed_On_Tail", ctail)):
            if col in comp.columns:
                dst.update({i: _str(v) for i, v in zip(ids, comp[col])})
    rows = []
    for rec in h.to_dict("records"):
        fh, fc = _num(rec.get("FHs", 0)), _num(rec.get("FCs", 0))
        if (fh or 0) <= 0 and (fc or 0) <= 0:
            continue
        uid = _str(rec.get("Unit_ID")) or _str(rec.get("Tail"))
        if not uid:
            continue
        explicit = _str(rec.get("Unit_Kind"))
        if explicit:
            kind = _kind(explicit)
        elif uid not in fam and ckind.get(uid):
            kind = _kind(ckind[uid])
        else:
            kind = "Airframe"
        if kind == "Airframe":
            # departed aircraft aren't in the current Fleet — infer family from the reg prefix
            g, ty = fam.get(uid, ""), typ.get(uid, "")
            if not g and uid[:5] in pref:
                g, ty = pref[uid[:5]]
        else:
            g, ty = fam.get(ctail.get(uid, ""), ""), _clean_type(ctype.get(uid, ""))
        y, m = _num(rec.get("Year")), _num(rec.get("Month"))
        rows.append({"tail": uid, "kind": kind, "family": g, "type": ty,
                     "year": int(y) if y else None, "month": int(m) if m else None,
                     "fh": fh, "fc": fc})
    return {
        "rows": rows,
        "families": sorted({r["family"] for r in rows if r["family"]}),
        "years": sorted({r["year"] for r in rows if r["year"]}),
        "tails": sorted({r["tail"] for r in rows}),
        "kinds": sorted({r["kind"] for r in rows}),
    }


@app.get("/utilisation/historic")
def utilisation_historic():
    """Actual monthly FH/FC history per unit (airframe and, when uploaded, components)."""
    ds = _ds()
    return _historic_util(ds) if ds is not None else dict(_EMPTY_HISTORY)


@app.get("/data/sheets")
def data_sheets():
    ds = _ds()
    return _sheets(ds) if ds is not None else []


@app.get("/data/sheets/names")
def data_sheet_names():
    ds = _ds()
    return [s["name"] for s in _sheets(ds)] if ds is not None else []


@app.get("/data/sheets/{name}")
def data_sheet_one(name: str):
    ds = _ds()
    if ds is None:
        raise HTTPException(404, "No data loaded.")
    for s in _sheets(ds):
        if s["name"] == name:
            return s
    raise HTTPException(404, "Unknown sheet")


@app.get("/fleet/aircraft/{tail}")
def aircraft_detail(tail: str):
    ds = _ds()
    if ds is None:
        return None
    ac = next((a for a in _aircraft_list(ds) if a["tail"] == tail), None)
    if ac is None:
        raise HTTPException(404, "Unknown tail")
    status = _status_rows(ds)
    power = _power_units(ds)
    evs = _events(ds)
    engines = [u for u in power if u["onTail"] == tail and u["kind"] == "Engine"]
    apus = [u for u in power if u["onTail"] == tail and u["kind"] == "APU"]
    return {
        "aircraft": ac,
        "checks": [s for s in status if s["tail"] == tail and s["kind"] == "Airframe"],
        "engines": engines,
        "apu": apus[0] if apus else None,
        "propellers": [s for s in status if s["tail"] == tail and s["kind"] == "Propeller"],
        "events": [e for e in evs if e["tail"] == tail],
    }


@app.post("/data/upload")
async def data_upload(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Empty file.")
    uid = _current_user.get()
    ctx = db_routes.Principal(str(uid), _current_token.get()) if uid else None
    if ctx:
        db_routes.stash_before_upload(ctx)
    out = _load_session_workbook(raw)
    if ctx:
        db_routes.use_excel(ctx, file.filename)
    return {**out, "source": "excel", "excel_name": file.filename}


def _load_session_workbook(raw: bytes) -> dict:
    """Load workbook bytes into the CURRENT user's session (the Excel upload path; also
    used by api/db_routes.py to open the user's saved database)."""
    try:
        ds = load(raw)
        proj = engine.run(consistency.apply_derived(ds))
    except Exception as e:
        raise HTTPException(422, f"Could not process workbook: {e}")
    STATE["ds"], STATE["ds0"], STATE["proj"] = ds, ds, proj
    STATE["fin"] = None
    _mkt_set_settings(raw)
    fleet = ds.get("Fleet")
    STATE["airline"] = _str(fleet.iloc[0]["Operator"]) if (fleet is not None and not fleet.empty and "Operator" in fleet.columns) else ""
    # SAFETY: nothing is persisted. Data lives only in memory for the active session and
    # is cleared on open/sign-out (see /data/clear). The uploaded file is never stored.
    return _snapshot_out(ds)


def _restore_session():
    """No-op: data is now per-user and in-memory only (isolation). Nothing to restore
    on startup — each user uploads their own workbook, invisible to others."""
    return


@app.put("/data/sheets")
async def put_sheets(sheets: list[dict]):
    """Excel Database: edits the Excel file viewed in this session. Never the saved database —
    that changes only through Lease Manager (/db/*), which keeps the audit trail."""
    if STATE.get("source") == "database" or (STATE.get("db_loaded") and STATE.get("source") != "excel"):
        raise HTTPException(409, "Your saved database is shown — switch to the Excel file on Overview to edit it here, "
                                 "or change the saved database in Lease Manager.")
    try:
        raw = _sheets_to_bytes(sheets)
        ds = load(raw)
        proj = engine.run(consistency.apply_derived(ds))
    except Exception as e:
        raise HTTPException(422, f"Could not apply edits: {e}")
    STATE["ds"], STATE["proj"] = ds, proj
    STATE["fin"] = None
    _mkt_set_settings(raw)
    return {"ok": True}


@app.post("/data/clear")
async def data_clear():
    """Clear the signed-in user's in-memory data and delete any stored copy. Called by
    the app on open and on sign-out so the app is ALWAYS empty until a fresh upload."""
    uid, token = _current_user.get(), _current_token.get()
    if uid:
        SESSIONS[uid] = _blank_session()
        SESSIONS[uid]["auto_checked"] = True       # the app opens the database itself next
        try:                       # best-effort cleanup of any previously-stored file
            if token and httpx is not None:
                async with httpx.AsyncClient(timeout=15) as client:
                    await client.delete(_storage_url(uid), headers={
                        "Authorization": f"Bearer {token}", "apikey": SUPABASE_ANON_KEY})
        except Exception:
            pass
    return {"ok": True, "loaded": False}


_AI_SYSTEM = (
    "You are a senior fleet maintenance planning analyst for an airline. A summary of the current "
    "fleet is provided below, and you ALSO have tools to query the full projection and LLP data on "
    "demand — use them whenever a question needs detail beyond the summary. Tools: unit_events "
    "(all projected events for an engine/APU/landing-gear/propeller/tail), llps (life-limited parts "
    "for an engine, sorted soonest-first — use this to find which LLP hits first), search_events "
    "(filter projected events), unit_status (current readings for a unit or tail). Always call a "
    "tool rather than saying data is missing. Be concise and specific: cite numbers, tail/serial "
    "IDs and dates; flag risks. Never invent values — if a tool returns nothing, say so.\n"
    "You are also the lease-finance assistant: leases, rates (MR, escalation), reserves and claims, "
    "special provisions (rent reductions, replacement engines), cash flows and notifications. Tools: "
    "leases, lease_rates, lease_reserves, lease_provisions, cashflow_summary, notifications. "
    "The user may tell you the page they are on and the lease or aircraft open — start from that. "
    "When you see something worth acting on (money to claim, a rent reduction missing from an invoice, "
    "an escalation due, an inconsistent rate, missing data), say so plainly and suggest the change and "
    "where in the app to make it (e.g. Lease Manager → Rates → Edit). You cannot change data yourself: "
    "never say you changed anything. Keep answers short: a few lines or a small table."
)


# ── AI tools: let the analyst query the FULL uploaded data + projection ──
def _tool_unit_events(unit_id: str):
    proj = STATE["proj"]
    if proj is None or proj.events is None or proj.events.empty:
        return []
    ev = proj.events
    m = ev[ev["Unit_ID"].astype(str).str.upper() == str(unit_id).upper()]
    return [{"date": _date(r["Date"]), "event": _str(r["Event"]),
             "driver": _str(r["Driver"]), "reason": _str(r["Reason"])}
            for _, r in m.sort_values("Date").head(120).iterrows()]


def _tool_llps(unit_id: str):
    reg = STATE["ds"].get("LLP_Registry")
    if reg is None or reg.empty:
        return []
    m = reg[reg["Unit_ID"].astype(str).str.upper() == str(unit_id).upper()].copy()
    if m.empty:
        return []
    m["_togo"] = pd.to_numeric(m.get("ToGo"), errors="coerce")
    m = m.sort_values("_togo", na_position="last")
    return [{"part": _str(r.get("Description")), "pn": _str(r.get("LLP_PN")),
             "sn": _str(r.get("LLP_SN")), "limit_cycles": _num(r.get("Limit_Cycles")),
             "cycles_to_go": _num(r.get("ToGo")), "slsv": _num(r.get("SLSV")),
             "expected_date": _date(r.get("Expected_Date"))}
            for _, r in m.head(80).iterrows()]


def _tool_search_events(kind=None, unit_type=None, event=None, tail=None, unit=None, limit=60):
    evs = _events(STATE["ds"])

    def ok(e):
        return ((not kind or e["kind"].lower() == str(kind).lower())
                and (not unit_type or str(unit_type).lower() in e["type"].lower())
                and (not event or str(event).lower() in e["event"].lower())
                and (not tail or e["tail"].upper() == str(tail).upper())
                and (not unit or e["unit"].upper() == str(unit).upper()))
    return sorted([e for e in evs if ok(e)], key=lambda e: e["dueDate"])[: int(limit or 60)]


def _tool_unit_status(unit_or_tail: str):
    u = str(unit_or_tail).upper()
    return [r for r in _status_rows(STATE["ds"]) if r["unit"].upper() == u or r["tail"].upper() == u][:80]


_TOOLS = [
    {"name": "unit_events", "description": "All projected shop-visit/LLP events for one unit (engine serial, APU serial, landing-gear id, propeller id, or aircraft tail), sorted by date.",
     "input_schema": {"type": "object", "properties": {"unit_id": {"type": "string"}}, "required": ["unit_id"]}},
    {"name": "llps", "description": "Life-limited parts for an engine serial, sorted soonest-first (smallest cycles_to_go). Use to find which LLP hits first.",
     "input_schema": {"type": "object", "properties": {"unit_id": {"type": "string"}}, "required": ["unit_id"]}},
    {"name": "search_events", "description": "Search projected events with optional filters (kind, unit_type, event, tail, unit).",
     "input_schema": {"type": "object", "properties": {"kind": {"type": "string"}, "unit_type": {"type": "string"}, "event": {"type": "string"}, "tail": {"type": "string"}, "unit": {"type": "string"}, "limit": {"type": "integer"}}}},
    {"name": "unit_status", "description": "Current status (since-last, limit, remaining, TSN/CSN) for a unit serial or an aircraft tail.",
     "input_schema": {"type": "object", "properties": {"unit_or_tail": {"type": "string"}}, "required": ["unit_or_tail"]}},
    {"name": "leases", "description": "All leases: lease ID, asset (tail / serial), lessor, delivery and redelivery dates, rent, currency.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "lease_rates", "description": "Every rate of one lease (MR per event and unit, escalation, rate by year, rate charged now).",
     "input_schema": {"type": "object", "properties": {"lease_id": {"type": "string"}}, "required": ["lease_id"]}},
    {"name": "lease_reserves", "description": "Reserve balances, claims and reimbursements per event / unit of one lease, as of today or a date (YYYY-MM-DD).",
     "input_schema": {"type": "object", "properties": {"lease_id": {"type": "string"}, "as_of": {"type": "string"}}, "required": ["lease_id"]}},
    {"name": "lease_provisions", "description": "Special provisions of one lease (rent reductions, replacement engines), engine/APU installations on its aircraft and the rent reductions they give.",
     "input_schema": {"type": "object", "properties": {"lease_id": {"type": "string"}}, "required": ["lease_id"]}},
    {"name": "cashflow_summary", "description": "Cash flows totalled by year and line type (rent, MR accrual, claims, reductions…), optionally for one lease or asset and a YYYY-MM range.",
     "input_schema": {"type": "object", "properties": {"lease_id": {"type": "string"}, "asset_id": {"type": "string"}, "from": {"type": "string"}, "to": {"type": "string"}}}},
    {"name": "notifications", "description": "Current reminders and alerts (escalations due, rent reductions, redeliveries, invoices to check…).",
     "input_schema": {"type": "object", "properties": {}}},
]


def _fin_tool(name, inp):
    """Lease-finance tools for the assistant — the same data the Lease Manager pages show."""
    from api import db_routes as dbr
    lid = str(inp.get("lease_id") or "").strip()
    if name == "leases":
        try:
            rows = dbr.db_table("Leases").get("rows", [])
        except Exception:
            rows = (finance_leases() or {}).get("leases", [])
        keep = ("Lease_ID", "Asset_ID", "Asset_Kind", "Lessor", "Lessee", "Delivery_Date", "Redelivery_Date",
                "Monthly_Rent", "Currency", "Status")
        return [{k: r.get(k) for k in keep if k in r} for r in rows][:200]
    if name == "lease_rates":
        return dbr.db_rates(lid)
    if name == "lease_reserves":
        return dbr.db_reserves(lid, as_of=inp.get("as_of") or None)
    if name == "lease_provisions":
        return dbr.db_provisions(lid)
    if name == "cashflow_summary":
        df = _cashflow_df(lid or None, None, inp.get("asset_id") or None, inp.get("from"), inp.get("to"))
        if df is None or df.empty:
            return []
        d = df.copy()
        d["year"] = pd.to_datetime(d["month"]).dt.year
        g = d.groupby(["year", "type"], as_index=False)["amount"].sum()
        return [{"year": int(r.year), "type": r.type, "amount": round(float(r.amount), 2)} for r in g.itertuples()]
    if name == "notifications":
        res = dbr.notifications()
        items = res if isinstance(res, list) else (res or {}).get("notifications", [])
        return [{k: n.get(k) for k in ("kind", "severity", "title", "message", "due_date", "lease_id") if k in n}
                for n in items][:60]
    return {"error": "unknown tool"}


def _dispatch(name, inp):
    try:
        inp = inp or {}
        if name == "unit_events":
            return _tool_unit_events(inp.get("unit_id", ""))
        if name == "llps":
            return _tool_llps(inp.get("unit_id", ""))
        if name == "search_events":
            return _tool_search_events(**inp)
        if name == "unit_status":
            return _tool_unit_status(inp.get("unit_or_tail", ""))
        if name in ("leases", "lease_rates", "lease_reserves", "lease_provisions", "cashflow_summary", "notifications"):
            return _fin_tool(name, inp)
    except HTTPException as e:
        return {"error": str(e.detail)}
    except Exception as e:
        return {"error": str(e)}
    return {"error": "unknown tool"}


def _ai_context(ds) -> str:
    import json
    rows = _status_rows(ds)
    evs = _events(ds)
    overdue = sorted([r for r in rows if r["remaining"] is not None and r["remaining"] < 0],
                     key=lambda r: r["remaining"])
    upcoming = sorted(evs, key=lambda e: e["dueDate"])[:30]
    lines = [f"SNAPSHOT DATE: {_snapshot_date(ds)}",
             f"FLEET SUMMARY: {json.dumps(summary())}",
             f"COUNTS: {len(rows)} unit×event rows, {len(overdue)} overdue, {len(evs)} projected events."]
    # full aircraft roster with installed engines + APU (answers 'engines of tail X')
    fleet = ds.get("Fleet")
    if fleet is not None and not fleet.empty:
        lines.append("AIRCRAFT ROSTER (tail · type · family · LH engine · RH engine · APU · lessor):")
        for _, r in fleet.iterrows():
            lines.append(f"  {_str(r.get('Tail'))} · {_str(r.get('Aircraft_Family'))} · "
                         f"{_big_cat(r.get('Aircraft_Family'))} · LH:{_str(r.get('LHENG_ESN'))} · "
                         f"RH:{_str(r.get('RHENG_ESN'))} · APU:{_str(r.get('APU_SN'))} · {_str(r.get('Owner'))}")
    # spare engines
    comp = ds.get("Components")
    if comp is not None and not comp.empty and "Installed_On_Tail" in comp.columns:
        free = (comp["Installed_On_Tail"].isna()
                | comp["Installed_On_Tail"].astype(str).str.strip().isin(["", "nan", "None"]))
        sp = comp[(comp["Unit_Kind"] == "ENGINE") & free]
        if not sp.empty:
            lines.append(f"SPARE ENGINES ({len(sp)}): " +
                         ", ".join(f"{_str(r['Component_ID'])}({_str(r['Unit_Type'])})" for _, r in sp.iterrows()))
    lines.append("ALL OVERDUE ITEMS (tail · unit · type · event · remaining · %used):")
    lines += [f"  {r['tail']} · {r['unit']} · {r['type']} · {r['event']} · {r['remaining']} · {r['pctLimit']}%"
              for r in overdue[:40]]
    lines.append("NEXT UPCOMING SHOP VISITS (date · tail · unit · event · reason):")
    lines += [f"  {e['dueDate']} · {e['tail']} · {e['unit']} · {e['event']} · {e['reason']}" for e in upcoming]
    return "\n".join(lines)


def _ai_error(e: Exception) -> str:
    """Plain-language reason an Ask Claude / report request failed."""
    name, msg = type(e).__name__, str(e)
    if name == "AuthenticationError" or "invalid x-api-key" in msg:
        return ("Claude is not connected: the server's Anthropic API key is invalid or was revoked. "
                "Create a new key in the Claude Console and set ANTHROPIC_API_KEY on the backend (Render → Environment).")
    if "credit balance" in msg.lower():
        return "Claude is not available: the Anthropic account behind the server's API key is out of credit."
    if name == "RateLimitError":
        return "Claude is busy (rate limit) — try again in a minute."
    if name in ("APIConnectionError", "APITimeoutError"):
        return "Could not reach Claude — try again."
    return f"AI request failed: {e}"


@app.post("/ai/ask")
async def ai_ask(body: dict):
    question = str((body or {}).get("question", "")).strip()
    if not question:
        raise HTTPException(400, "Please include a question.")
    page = (body or {}).get("page") or {}
    history = [h for h in ((body or {}).get("history") or [])[-10:]
               if isinstance(h, dict) and h.get("role") in ("user", "assistant") and str(h.get("text") or "").strip()]
    ds = _ds()
    if ds is None:
        raise HTTPException(400, "Open your database or upload a workbook first.")
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise HTTPException(400, "No ANTHROPIC_API_KEY configured on the server.")
    try:
        import json as _json
        import anthropic
        import httpx2
        # Anaconda's bundled decompressor is broken for this SDK's httpx2 stack;
        # request identity (uncompressed) responses to bypass it.
        client = anthropic.Anthropic(
            api_key=key,
            http_client=httpx2.Client(headers={"accept-encoding": "identity"}, timeout=90))
        where = ""
        if isinstance(page, dict) and page:
            where = "\n\nTHE USER IS ON: " + ", ".join(f"{k}={str(v)[:80]}" for k, v in page.items() if v)
        messages = [{"role": "user", "content": f"{_ai_context(ds)}{where}\n\n(Conversation starts.)"},
                    {"role": "assistant", "content": "Understood."}]
        while history and history[0]["role"] == "assistant":
            history = history[1:]
        for h in history:
            messages.append({"role": h["role"], "content": str(h["text"])[:4000]})
        if messages[-1]["role"] == "user":
            messages.append({"role": "assistant", "content": "Noted."})
        messages.append({"role": "user", "content": question})
        answer = ""
        for _ in range(8):   # tool-use loop
            msg = client.messages.create(
                model="claude-opus-5-5", max_tokens=4000,
                thinking={"type": "adaptive"}, system=_AI_SYSTEM,
                tools=_TOOLS, messages=messages)
            if msg.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": msg.content})
                results = []
                for b in msg.content:
                    if getattr(b, "type", "") == "tool_use":
                        out = _dispatch(b.name, b.input)
                        results.append({"type": "tool_result", "tool_use_id": b.id,
                                        "content": _json.dumps(out)[:12000]})
                messages.append({"role": "user", "content": results})
                continue
            answer = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            break
        return {"answer": answer.strip() or "No answer produced."}
    except Exception as e:
        raise HTTPException(502, _ai_error(e))


@app.post("/report")
def fleet_report():
    """Claude-generated executive Fleet Update Report (markdown) from the loaded data."""
    ds = _ds()
    if ds is None:
        raise HTTPException(400, "Upload a workbook first.")
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise HTTPException(400, "No ANTHROPIC_API_KEY configured on the server.")
    try:
        import anthropic
        import httpx2
        client = anthropic.Anthropic(
            api_key=key,
            http_client=httpx2.Client(headers={"accept-encoding": "identity"}, timeout=120))
        instr = (
            "Write an executive FLEET MAINTENANCE UPDATE REPORT in clean markdown for a McKinsey-style "
            "briefing. Use '## ' section headings and short bullet lists. Sections: Executive Summary; "
            "Fleet Composition & Ownership; Near-Term Maintenance Outlook (next 12 months — due shop "
            "visits and clustering); Overdue & At-Risk Items (prioritised, with tail/serial and %used); "
            "Spare-Engine Coverage & Risk; Recommendations. Cite concrete numbers and IDs; be concise, "
            "insight-led and board-ready. Do not invent values.")
        msg = client.messages.create(
            model="claude-opus-4-8", max_tokens=4000, thinking={"type": "adaptive"},
            system=_AI_SYSTEM, tools=_TOOLS,
            messages=[{"role": "user", "content": f"{_ai_context(ds)}\n\n{instr}"}])
        import json as _json
        messages = [{"role": "user", "content": f"{_ai_context(ds)}\n\n{instr}"}]
        for _ in range(5):
            if msg.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": msg.content})
                results = [{"type": "tool_result", "tool_use_id": b.id,
                            "content": _json.dumps(_dispatch(b.name, b.input))[:12000]}
                           for b in msg.content if getattr(b, "type", "") == "tool_use"]
                messages.append({"role": "user", "content": results})
                msg = client.messages.create(
                    model="claude-opus-4-8", max_tokens=4000, thinking={"type": "adaptive"},
                    system=_AI_SYSTEM, tools=_TOOLS, messages=messages)
                continue
            break
        report = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return {"report": report.strip(), "snapshot": _snapshot_date(ds), "airline": STATE["airline"]}
    except Exception as e:
        raise HTTPException(502, f"Report failed: {e}")


# ───────────────────────── market intelligence ─────────────────────────
# The IBA asset export is uploaded here and kept ONLY in the caller's in-memory session
# (cleared by /data/clear on open and sign-out). The one stored artefact is the Settings
# mapping file (assets/market_settings.json). The airline relationship columns are derived
# on the fly from the loaded fleet database — never written anywhere.
_MKT_CFG: dict | None = None


def _mkt_default() -> dict:
    global _MKT_CFG
    if _MKT_CFG is None:
        _MKT_CFG = mkt.load_settings()
    return _MKT_CFG


def _mkt_cfg() -> dict:
    """The Settings tab of the uploaded fleet database; the bundled default until one is loaded."""
    return STATE.get("market_cfg") or _mkt_default()


def _mkt_set_settings(raw: bytes) -> None:
    """Take the Settings tab from a fleet-database workbook (if it has one) and re-map any
    IBA export already loaded, so the upload order doesn't matter."""
    try:
        cfg = mkt.settings_from_workbook(raw)
    except Exception:
        cfg = None
    STATE["market_cfg"] = cfg
    use = cfg or _mkt_default()
    for slot in ("market", "market_prev"):
        m = STATE.get(slot)
        if m:
            m["df"] = mkt.apply_settings(m["df"], use)


def _mkt_df():
    m = STATE.get("market")
    if not m:
        raise HTTPException(404, "No market data loaded. Upload an asset report first.")
    return m["df"]


def _mkt_meta() -> dict:
    cur, prev = STATE.get("market"), STATE.get("market_prev")
    ds = _ds()
    return {
        "loaded": bool(cur),
        "file": cur["file"] if cur else "", "at": cur["at"] if cur else "",
        "rows": cur["rows"] if cur else 0,
        "previous": {"file": prev["file"], "at": prev["at"], "rows": prev["rows"]} if prev else None,
        "fleetLoaded": ds is not None, "airline": STATE.get("airline", "") if ds is not None else "",
        "settingsSource": "database" if STATE.get("market_cfg") else "default",
    }


def _mkt_relationship(focus: str = ""):
    """Airline relationship for the league table: an operator picked from the export,
    else the loaded fleet database. Computed per request, never stored."""
    cfg = _mkt_cfg()
    if focus:
        return mkt.relationship_from_operator(_mkt_df(), cfg, focus)
    ds = _ds()
    if ds is None:
        return None
    return mkt.relationship_from_fleet(_aircraft_list(ds), cfg, STATE.get("airline", ""))


def _mkt_report(focus: str = "") -> dict:
    df, cfg = _mkt_df(), _mkt_cfg()
    prev = STATE.get("market_prev")
    rel = _mkt_relationship(focus)
    rep = mkt.report(df, cfg, prev["df"] if prev else None, rel)
    rep["fit"] = mkt.fleet_fit(df, cfg, rep, rel) if rel else None
    rep["meta"] = _mkt_meta()
    rep["focus"] = focus
    return rep


@app.post("/market/upload")
def market_upload(file: UploadFile = File(...), slot: str = "current"):
    """Load an IBA asset export into the session. slot=previous holds an older export
    for the year-on-year columns."""
    if slot not in ("current", "previous"):
        raise HTTPException(400, "slot must be 'current' or 'previous'.")
    raw = file.file.read()
    if not raw:
        raise HTTPException(400, "Empty file.")
    try:
        df = mkt.parse_iba(raw, _mkt_cfg())
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(422, f"Could not read the export: {e}")
    STATE["market" if slot == "current" else "market_prev"] = {
        "df": df, "file": file.filename or "Asset report", "rows": int(df["n"].sum()),
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    return _mkt_meta()


@app.delete("/market/upload")
def market_remove(slot: str = "previous"):
    if slot == "current":
        STATE["market"], STATE["market_prev"] = None, None
    else:
        STATE["market_prev"] = None
    return _mkt_meta()


@app.get("/market/status")
def market_status():
    return _mkt_meta()


@app.get("/market/report")
def market_report(focus: str = ""):
    return _mkt_report(focus.strip())


@app.get("/market/operators")
def market_operators(q: str = "", limit: int = 40):
    return mkt.operators(_mkt_df(), q.strip(), max(1, min(limit, 200)))


@app.get("/market/operator")
def market_operator(name: str):
    out = mkt.operator_view(_mkt_df(), _mkt_cfg(), name.strip())
    if out is None:
        raise HTTPException(404, "Operator not found in the export.")
    return out


@app.get("/market/lessor")
def market_lessor(name: str):
    out = mkt.lessor_view(_mkt_df(), _mkt_cfg(), name.strip())
    if out is None:
        raise HTTPException(404, "Lessor not found in the export.")
    return out


@app.get("/market/types")
def market_types():
    return mkt.types(_mkt_df())


@app.get("/market/type")
def market_type(family: str, models: str = ""):
    """One family; `models` (|-separated) narrows it server-side — used for the big "Other" family."""
    picked = [m.strip() for m in models.split("|") if m.strip()]
    out = mkt.type_view(_mkt_df(), _mkt_cfg(), family.strip(), picked or None)
    if out is None:
        raise HTTPException(404, "No aircraft of this type in the asset report.")
    return out


@app.get("/market/settings")
def market_settings():
    """The Settings mappings in use (read-only)."""
    cfg = _mkt_cfg()
    groups: dict[str, list[str]] = {}
    for manager, group in cfg["managers"].items():
        groups.setdefault(group, []).append(manager)
    return {
        "lessors": [{"group": g, "funding": cfg["_funding"].get(g.casefold(), ""), "managers": sorted(ms)}
                    for g, ms in sorted(groups.items(), key=lambda kv: kv[0].casefold())],
        "models": [{"model": k, "family": v} for k, v in cfg["models"].items()],
        "statuses": [{"status": k, "mapped": v} for k, v in cfg["statuses"].items()],
        "families": cfg["familyOrder"],
        "source": "database" if STATE.get("market_cfg") else "default",
    }


@app.get("/market/export")
def market_export(focus: str = ""):
    rep = _mkt_report(focus.strip())
    data = mkt_excel.build(rep, rep["fit"], rep["meta"])
    return StreamingResponse(io.BytesIO(data), media_type=_XLSX, headers={
        "Content-Disposition": "attachment; filename=LESSORS_UPDATE_market_intelligence.xlsx",
        "Access-Control-Expose-Headers": "Content-Disposition"})


_MKT_SYSTEM = (
    "You are a senior aircraft-leasing market analyst briefing the fleet and finance management "
    "of an airline. You receive aggregated tables built from an asset report export (refer to it only as 'the asset report'; never name the data provider): aircraft counted "
    "by lessor group (the manager, not necessarily the owner), status (Active = in service, stored "
    "or parked; On Order = firm orders, LOIs and MOUs) and aircraft family, mapped with the airline's "
    "own Settings. When present, an `airline` block gives the airline's current fleet by type, its "
    "lessor relationships, lease expiries and a computed sourcing shortlist.\n\n"
    "Write real market intelligence, not a restatement of the tables: who dominates and why it "
    "matters, where the orderbook (future supply and negotiating leverage) sits, how concentrated "
    "the market and its capital sources are, which lessors are growing or shrinking, and — when the "
    "airline block is present — how the airline's fleet composition maps onto that market: which "
    "lessors can realistically fill its gaps (replacing older types with their successors, covering "
    "lease expiries, growth), where it is over-exposed to one lessor, and which large lessors with "
    "relevant aircraft or orders it has no relationship with yet.\n\n"
    "Rules: every figure you cite must come from the data provided — never invent lease rates, "
    "values, delivery dates, deals or news. You may add widely known industry context (for example "
    "who owns a lessor) but phrase it as context, not as data. The family 'Other' groups every type "
    "outside the Settings families (for example 737s and most widebodies), so do not read it as one "
    "type. 'idle' means stored or parked airframes — the nearest-term supply. Be specific, name "
    "lessors, quantify, and keep each point tight enough for a management slide.")

_MKT_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "One sentence: the single most important takeaway."},
        "summary": {"type": "string", "description": "3-4 sentence executive summary."},
        "insights": {
            "type": "array",
            "description": "6-9 distinct insights, most important first.",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": [
                        "Lessor landscape", "Orderbook", "Capital & ownership",
                        "Fleet fit", "Risk", "Opportunity"]},
                    "title": {"type": "string"},
                    "metric": {"type": "string", "description": "The key figure, e.g. '497 on order'."},
                    "body": {"type": "string", "description": "2-4 sentences with the supporting numbers."},
                },
                "required": ["category", "title", "metric", "body"],
                "additionalProperties": False,
            },
        },
        "gapPlan": {
            "type": "array",
            "description": "How the airline's fleet gaps could be filled. Empty when no airline data was provided.",
            "items": {
                "type": "object",
                "properties": {
                    "need": {"type": "string", "description": "The fleet need, e.g. 'Replace A320ceo with A320neo'."},
                    "rationale": {"type": "string"},
                    "candidates": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "lessor": {"type": "string"},
                                "relationship": {"type": "string", "enum": ["Existing", "New"]},
                                "why": {"type": "string"},
                            },
                            "required": ["lessor", "relationship", "why"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["need", "rationale", "candidates"],
                "additionalProperties": False,
            },
        },
        "watchlist": {
            "type": "array",
            "description": "Lessors worth watching and why (growth, shrinkage, concentration, idle aircraft).",
            "items": {
                "type": "object",
                "properties": {"lessor": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["lessor", "reason"],
                "additionalProperties": False,
            },
        },
        "actions": {"type": "array", "items": {"type": "string"},
                    "description": "3-6 concrete next steps for the fleet team."},
    },
    "required": ["headline", "summary", "insights", "gapPlan", "watchlist", "actions"],
    "additionalProperties": False,
}


def _mkt_context(rep: dict) -> dict:
    def slim(r: dict) -> dict:
        out = {"lessor": r["name"], "funding": r["funding"], "active": r["activeTotal"],
               "orders": r["ordersTotal"], "ordersPctOfFleet": r["backlog"], "avgAgeYears": r["avgAge"],
               "idle": r["idle"], "customers": r["customers"],
               "activeByFamily": r["active"], "ordersByFamily": r["orders"]}
        if rep["hasPrev"]:
            out["previousActive"], out["delta"] = r["prevTotal"], r["delta"]
        if r["relTotal"]:
            out["aircraftWithAirline"] = r["rel"]
        return out

    lessors = rep["lessors"]
    by_orders = [r for r in sorted(lessors, key=lambda r: -r["ordersTotal"]) if r["ordersTotal"]]
    ctx = {
        "market": rep["kpis"],
        "families": rep["familyTable"],
        "lessorsBySize": [slim(r) for r in lessors[:30]],
        "orderbookRanking": [{"lessor": r["name"], "orders": r["ordersTotal"], "active": r["activeTotal"],
                              "ordersByFamily": r["orders"]} for r in by_orders[:15]],
        "capitalOrigin": rep["origins"],
        "listedLessorsTotal": {"active": rep["lessorTotal"]["activeTotal"], "orders": rep["lessorTotal"]["ordersTotal"]},
        "thirdPartyManagersNotInSettings": rep["quality"]["unmappedManagers"][:10],
    }
    if rep["hasPrev"]:
        moved = sorted((r for r in lessors if r["delta"]), key=lambda r: -abs(r["delta"]))[:12]
        ctx["biggestMovesVsPrevious"] = [{"lessor": r["name"], "previous": r["prevTotal"],
                                          "now": r["activeTotal"], "delta": r["delta"]} for r in moved]
    fit = rep.get("fit")
    if fit:
        rel = rep.get("relationship") or {}
        ctx["airline"] = {
            "name": fit["airline"], "dataSource": "fleet database" if fit["source"] == "fleet" else "asset report",
            "fleetByType": rel.get("composition", {}), "aircraft": fit["total"],
            "owned": fit["ownedTotal"], "leased": fit["leasedTotal"],
            "lessorConcentration": fit["concentration"],
            "leaseExpiriesByYear": fit["expiries"],
            "targetFamilies": fit["targets"],
            "familyPosition": [{k: v for k, v in f.items() if k != "topLessors"} | {"topLessors": f["topLessors"][:6]}
                               for f in fit["families"]],
            "sourcingShortlist": [{k: s[k] for k in ("lessor", "funding", "existing", "relTotal", "active",
                                                     "orders", "idle")} for s in fit["shortlist"][:15]],
        }
    return ctx


@app.post("/market/insights")
def market_insights(body: dict | None = None):
    """Claude-written market intelligence over the generated tables and, when a fleet
    database (or a focus operator) is available, the airline's own fleet composition."""
    rep = _mkt_report(str((body or {}).get("focus", "")).strip())
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise HTTPException(400, "No ANTHROPIC_API_KEY configured on the server.")
    import json as _json
    import anthropic
    import httpx2
    brief = str((body or {}).get("brief", "")).strip()[:600]
    prompt = (
        "Market tables (JSON):\n" + _json.dumps(_mkt_context(rep), separators=(",", ":"), default=str)
        + ("\n\nManagement asked to focus on: " + brief if brief else "")
        + ("\n\nNo airline fleet data is loaded: leave gapPlan empty and keep the insights market-wide."
           if not rep.get("fit") else
           "\n\nThe airline block is present: make at least three insights about its fleet fit and fill gapPlan."))
    try:
        # identity encoding: Anaconda's bundled decompressor is broken for this SDK's HTTP stack
        client = anthropic.Anthropic(
            api_key=key, http_client=httpx2.Client(headers={"accept-encoding": "identity"}, timeout=300))
        with client.beta.messages.stream(
            model="claude-opus-5-5", max_tokens=16000,
            thinking={"type": "adaptive"},
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": _MKT_SCHEMA}},
            # a declined request is re-run server-side on Anthropic's recommended fallback model
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            system=_MKT_SYSTEM, messages=[{"role": "user", "content": prompt}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.RateLimitError:
        raise HTTPException(429, "The AI service is rate-limited right now — try again in a minute.")
    except anthropic.APIStatusError as e:
        raise HTTPException(502, f"AI request failed ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise HTTPException(502, "Could not reach the AI service.")
    if msg.stop_reason == "refusal":
        raise HTTPException(502, "The AI declined this request.")
    if msg.stop_reason == "max_tokens":
        raise HTTPException(502, "The AI answer was cut off — try again.")
    text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), "")
    try:
        out = _json.loads(text)
    except ValueError:
        raise HTTPException(502, "The AI returned an unreadable answer — try again.")
    return {"insights": out, "model": msg.model, "withFleet": bool(rep.get("fit")),
            "airline": (rep.get("fit") or {}).get("airline", ""),
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


# ───────────────────────── Finance (leases: rent / MR / EOL) ─────────────────────────
# Idle unless the workbook has a Leases sheet. Computed lazily from the session's
# dataset + projection and cached in the session; /data/upload and PUT /data/sheets
# reset the cache.

def _fin():
    # the saved database changed and the session copy is behind (a refresh failed or was put
    # off): bring it up to date first, so finance never answers from old contract data
    db_routes.ensure_fresh()
    ds = _ds()
    if ds is None:
        return None
    res = STATE.get("fin")
    if res is None:
        res = fin_engine.run_full(ds, STATE.get("proj"))
        STATE["fin"] = res
    return res


def _fin_json(v):
    if v is None:
        return None
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.strftime("%Y-%m-%d")
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


@app.get("/finance/methods")
def finance_methods(category: str | None = None):
    """Registry of calculation methods + their parameter schemas (drives the app's forms)."""
    return fin.methods(category)


@app.get("/finance/status")
def finance_status():
    res = _fin()
    if res is None or not res.active:
        return {"active": False, "leases": [],
                "issues": [] if res is None else [{"level": l, "message": m} for l, m in res.issues]}
    leases = [{k: _fin_json(v) for k, v in l.items()} for l in res.model.leases]
    for l in leases:
        l["events"] = len([e for e in res.model.lease_events if e["lease_id"] == l["lease_id"]])
    return {"active": True, "leases": leases,
            "issues": [{"level": l, "message": m} for l, m in res.issues]}


def _month_arg(v: str | None, name: str):
    if not v:
        return None
    t = pd.to_datetime(v if len(v) > 7 else f"{v}-01", errors="coerce")
    if pd.isna(t):
        raise HTTPException(400, f"{name} must be YYYY-MM or YYYY-MM-DD")
    return pd.Timestamp(t).normalize().replace(day=1)


def _cashflow_df(lease_id=None, lease=None, asset=None, frm=None, to=None) -> pd.DataFrame:
    res = _fin()
    if res is None or not res.active or res.lines.empty:
        return fin_engine.empty_lines()
    df = res.lines
    lid = lease_id or lease
    if lid:
        df = df[df["lease_id"] == lid]
    if asset:
        df = df[(df["asset_id"] == asset) | (df["unit_id"] == asset)]
    a, b = _month_arg(frm, "from"), _month_arg(to, "to")
    if a is not None:
        df = df[df["month"] >= a]
    if b is not None:
        df = df[df["month"] <= b]
    return df


@app.get("/finance/cashflows")
def finance_cashflows(lease_id: str | None = None, lease: str | None = None, asset_id: str | None = None,
                      asset: str | None = None,
                      frm: str | None = Query(None, alias="from"), to: str | None = None):
    """Monthly cash-flow lines. Filters: lease_id (or lease), asset_id (or asset; asset or unit id),
    from / to (YYYY-MM, inclusive). Each line also carries the SCHEMA §6 fields year,
    month_no, period_no, line_type, quantity, balance_after and tag."""
    df = _cashflow_df(lease_id, lease, asset_id or asset, frm, to)
    if df.empty:
        return []
    out = []
    for r in df.to_dict("records"):
        row = {k: _fin_json(v) for k, v in r.items()}
        m = r.get("month")
        row["year"] = int(m.year) if isinstance(m, pd.Timestamp) else None
        row["month_no"] = int(m.month) if isinstance(m, pd.Timestamp) else None
        row["quantity"] = row.get("units")
        if row.get("period_no") is not None:
            row["period_no"] = int(row["period_no"])
        out.append(row)
    return out


# ── Cash flow by asset (docs/finance/specs/cashflow_by_asset.md) — the rebuilt /cashflows page.
# Same session dataset + projection as every finance route (database mode included: the opened
# database IS the session dataset); the three mode runs are cached on the finance result, so any
# data change (which resets STATE["fin"]) drops them too.

def _asset_cache() -> dict | None:
    res = _fin()
    if res is None:
        return None
    cache = getattr(res, "_asset_modes", None)
    if cache is None:
        cache = {}
        res._asset_modes = cache
    return cache


def _asset_cf(asset: str, kind: str | None, mode: str, frm: str | None, to: str | None, rates: str | None) -> dict:
    if kind and kind.upper() not in fin_asset.KINDS:
        raise HTTPException(400, "kind must be AIRCRAFT, ENGINE or APU")
    if (mode or "combined").lower() not in fin_asset.MODES:
        raise HTTPException(400, "mode must be performed, projection or combined")
    _month_arg(frm, "from")
    _month_arg(to, "to")
    ds = _ds()
    if ds is None:
        return fin_asset._empty(asset, kind, (mode or "combined").lower())
    return fin_asset.cashflow_by_asset(ds, STATE.get("proj"), asset, kind, mode, frm, to, rates, cache=_asset_cache())


@app.get("/finance/cashflows/assets")
def finance_cashflow_assets():
    """Assets for the Cash Flows picker: [{kind AIRCRAFT|ENGINE|APU, id, label, lease_ids,
    first_month, last_month, has_status}]. Empty when no Leases / Event_Costs."""
    ds = _ds()
    if ds is None:
        return []
    return fin_asset.list_assets(ds, STATE.get("proj"), cache=_asset_cache())


@app.get("/finance/cashflows/asset")
def finance_cashflow_asset(asset: str, kind: str | None = None, mode: str = "combined",
                           frm: str | None = Query(None, alias="from"), to: str | None = None,
                           rates: str | None = None):
    """Cash flow of one aircraft (its own rates + the engines / APU installed on it) or one engine /
    APU: {asset, kind, mode, status_month, last_utilisation_month, lease_ids, rates, lines, visits,
    totals, missing_status, skipped, issues}. mode = performed | projection | combined; from / to
    (YYYY-MM) and rates (comma-separated labels) only filter — amounts and balances never change."""
    return _asset_cf(asset, kind, mode, frm, to, rates)


@app.get("/finance/cashflows/asset/export")
def finance_cashflow_asset_export(asset: str, kind: str | None = None, mode: str = "combined",
                                  frm: str | None = Query(None, alias="from"), to: str | None = None,
                                  rates: str | None = None, format: str = "xlsx"):
    """The same cash flow as a file: xlsx = sheet "Cash flow" (one row per month, a column group per
    rate, month totals) + sheet "Lines" (every line); csv = the lines."""
    fmt = (format or "xlsx").lower()
    if fmt not in ("xlsx", "csv"):
        raise HTTPException(400, "format must be xlsx or csv")
    out = _asset_cf(asset, kind, mode, frm, to, rates)
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in f"cashflow_{asset}_{out['mode']}")
    if fmt == "csv":
        return StreamingResponse(io.BytesIO(fin_asset.export_csv(out).encode("utf-8")), media_type="text/csv",
                                 headers={"Content-Disposition": f"attachment; filename={name}.csv"})
    return StreamingResponse(io.BytesIO(fin_asset.export_xlsx(out)), media_type=_XLSX_MIME,
                             headers={"Content-Disposition": f"attachment; filename={name}.xlsx"})


def _recon():
    """Reconciliation of the workbook's Invoice_Lines against COMPUTED cash flows (MR_Ledger
    actuals ignored — invoice_reconciliation.md). Cached on the finance result."""
    ds = _ds()
    if ds is None:
        return None
    inv = ds.get("Invoice_Lines")
    if inv is None or inv.empty:
        return None
    res = _fin()
    if res is None:
        return None
    cached = getattr(res, "_recon", None)
    if cached is not None:
        return cached
    if res.active and res.model.ledger:
        lines = fin_engine.run_full(ds, STATE.get("proj"), use_ledger=False).lines
    else:
        lines = res.lines if res.active else fin_engine.empty_lines()
    inv = inv.copy()
    inv.columns = [str(c).strip() for c in inv.columns]
    out = fin_reconcile.reconcile(inv, lines, lease_events=ds.get("Lease_Events"), leases=ds.get("Leases"))
    res._recon = out
    return out


@app.get("/consistency")
def consistency_report():
    """Consistency report for the session workbook: a list of {code, severity, sheet, key, field,
    file_value, derived_value, db_value, message}. C01–C08, C11, C12 from the workbook; C10 from
    the cash-flow engine; C09 from invoice reconciliation. Empty list when nothing is loaded."""
    ds = _ds()
    if ds is None:
        return []
    items = consistency.check(ds)
    res = _fin()
    if res is not None and res.active:
        items += [_jsonify(f) for f in res.flags]
    rec = _recon()
    if rec is not None:
        items += _jsonify(rec["flags"])
    return items


@app.get("/notifications")
def notifications(today: str | None = None, days: int = 90):
    """Notifications computed on the fly (session mode, SCHEMA §7.2): off_lease_gap,
    escalation_due, adjustment_due, redelivery_due, period_ending, invoice_pending_approval,
    invoice_difference, consistency_error. Storage / read / dismiss = database mode (track B)."""
    ds = _ds()
    if ds is None:
        return []
    ref = pd.to_datetime(today, errors="coerce") if today else pd.Timestamp.today()
    if pd.isna(ref):
        raise HTTPException(400, "today must be a date (YYYY-MM-DD)")
    report = consistency_report()
    res = _fin()
    lines = res.lines if (res is not None and res.active) else None
    return _jsonify(fin_notify.build_notifications(ds, lines, report, ref, max(0, min(int(days), 3650))))


@app.get("/reconciliation")
def reconciliation(lease_id: str | None = None, year: int | None = None, month: int | None = None,
                   lease: str | None = None):
    """Invoice_Lines (from the workbook) vs calculated cash flows (SCHEMA §7): a list of rows
    {lease_id, event_id, unit_id, year, month, line_type, invoiced_*, calculated_*, difference,
    difference_pct, currency, status: matched | invoice_only | calculated_only, flagged,
    result: OK | C09 | UNMATCHED_INVOICE | NOT_INVOICED, message, …}."""
    rec = _recon()
    if rec is None:
        return []
    lid = lease_id or lease
    rows = [r for r in rec["rows"]
            if (not lid or r["lease_id"] == lid) and (year is None or r["year"] == year)
            and (month is None or r["month"] == month)]
    return _jsonify(rows)


def _jsonify(v):
    if isinstance(v, dict):
        return {k: _jsonify(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_jsonify(x) for x in v]
    return _fin_json(v)


@app.get("/finance/reminders")
def finance_reminders(days: int = 90, start: str | None = None):
    """Upcoming escalation / adjustment / redelivery dates within `days` of `start`
    (default today)."""
    res = _fin()
    if res is None or not res.active:
        return []
    ref = pd.to_datetime(start, errors="coerce") if start else pd.Timestamp.today()
    if pd.isna(ref):
        raise HTTPException(400, "start must be a date (YYYY-MM-DD)")
    return fin_engine.reminders(res.model, ref, max(0, min(int(days), 3650)))


# ── Leases tab: read / upsert / delete contract rows in the session workbook ──
# Finance-only edits change STATE["ds"] sheets (a new Dataset object — the original
# upload in STATE["ds0"] is left as it was) and reset the finance cache. The technical
# projection (STATE["proj"]) is NOT re-run: finance sheets are not projection inputs.

_FIN_KINDS = ("AIRCRAFT", "ENGINE", "APU")


def _fin_records(df) -> list[dict]:
    if df is None or df.empty:
        return []
    return [{str(k): _fin_cell(v) for k, v in r.items()} for r in df.to_dict("records")]


_KIND_OF = {"AIRFRAME": "AIRCRAFT", "AIRCRAFT": "AIRCRAFT", "ENGINE": "ENGINE", "APU": "APU"}


def _fin_assets(ds) -> dict:
    """Assets per kind, their types, and the Event_IDs that apply to each asset / type."""
    assets = {k: [] for k in _FIN_KINDS}
    utype: dict[str, tuple[str, str]] = {}      # asset -> (Unit_Type, Unit_Kind)

    def add(kind, aid, ut=None, uk=None):
        aid = _str(aid)
        if not aid:
            return
        if aid not in assets[kind]:
            assets[kind].append(aid)
        if ut and aid not in utype:
            utype[aid] = (ut, uk)

    fleet = ds.get("Fleet")
    if fleet is not None and not fleet.empty and "Tail" in fleet.columns:
        for r in fleet.to_dict("records"):
            ak = _str(r.get("Asset_Kind")).upper()
            ak = "ENGINE" if "ENGINE" in ak else ak      # "Spare Engine" rows
            if ak in ("ENGINE", "APU"):           # leased spare rows (rent tracking)
                add(ak, r.get("Tail"))
                continue
            add("AIRCRAFT", r.get("Tail"), _str(r.get("Aircraft_Family")), "AIRFRAME")
            for col, k in (("LHENG_ESN", "ENGINE"), ("RHENG_ESN", "ENGINE"), ("APU_SN", "APU")):
                add(k, r.get(col))
    comp = ds.get("Components")
    if comp is not None and not comp.empty:
        idc = "Component_ID" if "Component_ID" in comp.columns else "Unit_ID"
        for r in comp.to_dict("records"):
            uk = _str(r.get("Unit_Kind")).upper()
            if uk in ("ENGINE", "APU"):
                add(uk, r.get(idc), _str(r.get("Unit_Type")), uk)
    by_type: dict[tuple[str, str], list[str]] = {}
    ev = ds.get("Events")
    if ev is not None and not ev.empty:
        for r in ev.to_dict("records"):
            key = (_str(r.get("Unit_Type")), _str(r.get("Unit_Kind")).upper())
            eid = _str(r.get("Event_ID"))
            if eid and eid not in by_type.setdefault(key, []):
                by_type[key].append(eid)
    llp_units = set()
    llp = ds.get("LLP_Registry")
    if llp is not None and not llp.empty and "Unit_ID" in llp.columns:
        llp_units = {_str(u) for u in llp["Unit_ID"]}
    us = ds.get("Unit_Status")
    per_unit: dict[str, list[str]] = {}
    if us is not None and not us.empty and {"Unit_ID", "Event_ID"} <= set(us.columns):
        for u, e in zip(us["Unit_ID"], us["Event_ID"]):
            per_unit.setdefault(_str(u), []).append(_str(e))
    events: dict[str, list[str]] = {}
    for k, ids in assets.items():
        for a in ids:
            lst = list(by_type.get(utype.get(a, ("", "")), []))
            for e in per_unit.get(a, []):
                if e and e not in lst:
                    lst.append(e)
            if k in ("ENGINE", "APU") and a in llp_units and "LLP" not in lst:
                lst.append("LLP")
            events[a] = lst

    # types per kind (Unit_Types, Events, Fleet families) + events per type
    types = {k: [] for k in _FIN_KINDS}

    def add_type(uk, ut):
        k = _KIND_OF.get(_str(uk).upper())
        ut = _str(ut)
        if k and ut and ut not in types[k]:
            types[k].append(ut)

    llp_types = set()
    utt = ds.get("Unit_Types")
    if utt is not None and not utt.empty:
        for r in utt.to_dict("records"):
            add_type(r.get("Unit_Kind"), r.get("Unit_Type"))
            if _str(r.get("LLP_Link_To_Event")) and _KIND_OF.get(_str(r.get("Unit_Kind")).upper()) in ("ENGINE", "APU"):
                llp_types.add(_str(r.get("Unit_Type")))
    for (ut, uk) in by_type:
        add_type(uk, ut)
    for a, (ut, uk) in utype.items():
        add_type(uk, ut)
        if a in llp_units and _KIND_OF.get(uk) in ("ENGINE", "APU"):
            llp_types.add(ut)
    events_by_type: dict[str, list[str]] = {}
    for (ut, uk), ids in by_type.items():
        lst = events_by_type.setdefault(ut, [])
        lst += [e for e in ids if e not in lst]
    for ut in llp_types:
        lst = events_by_type.setdefault(ut, [])
        if "LLP" not in lst:
            lst.append("LLP")
    for k in types:
        types[k].sort()
    return {"assets": assets, "eventsByAsset": events,
            "assetTypes": {a: ut for a, (ut, _uk) in utype.items()},
            "types": types, "eventsByType": events_by_type}


@app.get("/finance/leases")
def finance_leases():
    empty = {"active": False, "leases": [], "rateTables": {},
             "assets": {k: [] for k in _FIN_KINDS}, "eventsByAsset": {}, "issues": [],
             "types": {k: [] for k in _FIN_KINDS}, "eventsByType": {}, "assetTypes": {}}
    ds = _ds()
    if ds is None:
        return empty
    res = _fin()
    events = _fin_records(ds.get("Lease_Events"))
    leases = _fin_records(ds.get("Leases"))
    for l in leases:
        l["events"] = [e for e in events if _str(e.get("Lease_ID")) == _str(l.get("Lease_ID"))]
    tables: dict[str, list] = {}
    for r in _fin_records(ds.get("Rate_Tables")):
        tid = _str(r.get("Rate_Table_ID"))
        if tid:
            tables.setdefault(tid, []).append(
                {k: r.get(k) for k in ("Ratio", "Derate", "Derate_To", "Rate")})
    info = _fin_assets(ds)
    return {"active": bool(res and res.active), "leases": leases, "rateTables": tables,
            **info,
            "issues": [{"level": l, "message": m} for l, m in (res.issues if res else [])]}


def _fin_value(col, v):
    """Normalise one incoming cell: blanks → None, dates → YYYY-MM-DD, Params → JSON."""
    if isinstance(v, str):
        v = v.strip()
    if v is None or v == "":
        return None
    if col == "Params" and isinstance(v, (dict, list)):
        import json
        return json.dumps(v)
    if col in fin_loader.DATE_COLUMNS:
        d = pd.to_datetime(v, errors="coerce")
        if pd.isna(d):
            raise ValueError(f"{col} '{v}' is not a date")
        return d.strftime("%Y-%m-%d")
    return v


def _fin_row(cols, data: dict, where: str, errors: list) -> dict:
    row = {}
    for k, v in (data or {}).items():
        try:
            row[str(k)] = _fin_value(str(k), v)
        except ValueError as e:
            errors.append(f"{where}: {e}")
    for c in cols:
        row.setdefault(c, None)
    return row


def _fin_sheet(sheets, name) -> pd.DataFrame:
    df = sheets.get(name)
    if df is None or not isinstance(df, pd.DataFrame):
        return pd.DataFrame(columns=fin_loader.SHEET_COLUMNS[name])
    df = df.copy()
    for c in fin_loader.SHEET_COLUMNS[name]:
        if c not in df.columns:
            df[c] = None
    return df


def _fin_key(series) -> pd.Series:
    return series.map(lambda v: _str(_fin_cell(v)))


def _fin_commit(sheets: dict) -> dict:
    """Swap in a new Dataset with the edited sheets; reset + recompute finance only."""
    old = STATE["ds"]
    STATE["ds"] = Dataset(sheets=sheets, issues=list(old.issues))
    STATE["fin"] = None
    res = _fin()
    return {"ok": True, "active": bool(res and res.active),
            "issues": [{"level": l, "message": m} for l, m in (res.issues if res else [])]}


@app.put("/finance/leases/{lease_id}")
def finance_lease_put(lease_id: str, body: dict):
    ds = _ds()
    if ds is None:
        raise HTTPException(404, "No data loaded. Upload a workbook first.")
    body = body or {}
    errors: list[str] = []
    lease = _fin_row(fin_loader.SHEET_COLUMNS["Leases"], body.get("lease") or {}, "Lease", errors)
    lid = _str(lease.get("Lease_ID")) or _str(lease_id)
    if lid != _str(lease_id):
        errors.append(f"Lease_ID '{lid}' does not match the URL ('{lease_id}').")
    lease["Lease_ID"] = lid
    if not lid:
        errors.append("Lease_ID is required.")
    if not _str(lease.get("Asset_ID")):
        errors.append("Asset_ID is required.")
    kind = _str(lease.get("Asset_Kind")).upper() or "AIRCRAFT"
    if kind not in _FIN_KINDS:
        errors.append(f"Asset_Kind must be one of {', '.join(_FIN_KINDS)}.")
    lease["Asset_Kind"] = kind
    # existing asset → Asset_Type auto-filled from the database; a NEW asset (not in
    # Fleet/Components) needs an Asset_Type and stays contract-only (no projection).
    if _str(lease.get("Asset_ID")) and kind in _FIN_KINDS:
        info = _fin_assets(ds)
        aid = _str(lease.get("Asset_ID"))
        known = aid in info["assets"][kind]
        if known and not _str(lease.get("Asset_Type")):
            lease["Asset_Type"] = info["assetTypes"].get(aid)
        elif not known and not _str(lease.get("Asset_Type")):
            errors.append(f"Asset '{aid}' is not in the fleet database: Asset_Type is required "
                          "for a new asset.")
    for c in ("Delivery_Date", "Redelivery_Date"):
        if not lease.get(c):
            errors.append(f"{c} is required.")
    if lease.get("Delivery_Date") and lease.get("Redelivery_Date") and \
            lease["Redelivery_Date"] < lease["Delivery_Date"]:
        errors.append("Redelivery_Date is before Delivery_Date.")

    events = []
    for i, e in enumerate(body.get("events") or [], start=1):
        row = _fin_row(fin_loader.SHEET_COLUMNS["Lease_Events"], e, f"Event {i}", errors)
        row["Lease_ID"] = lid
        if not _str(row.get("Event_ID")):
            errors.append(f"Event {i}: Event_ID is required.")
        mid = _str(row.get("Method")).upper() or "FLAT"
        m = fin.get(mid)
        if m is None or m.category != "RATE":
            errors.append(f"Event {i}: Method '{mid}' is not a registered rate method.")
        row["Method"] = mid
        adj = _str(row.get("Adjustment_Method")).upper()
        if adj:
            a = fin.get(adj)
            if a is None or a.category != "ADJUSTMENT":
                errors.append(f"Event {i}: Adjustment_Method '{adj}' is not a registered adjustment method.")
            row["Adjustment_Method"] = adj
        events.append(row)

    tables = body.get("rateTables") or {}
    if not isinstance(tables, dict):
        errors.append("rateTables must be an object {Rate_Table_ID: [rows]}.")
        tables = {}
    trows = []
    for tid, rows in tables.items():
        if not _str(tid):
            errors.append("rateTables: empty Rate_Table_ID.")
            continue
        for j, r in enumerate(rows or [], start=1):
            row = _fin_row(fin_loader.SHEET_COLUMNS["Rate_Tables"], r, f"Rate table {tid} row {j}", errors)
            row["Rate_Table_ID"] = _str(tid)
            trows.append(row)
    if errors:
        raise HTTPException(422, {"errors": errors})

    sheets = dict(ds.sheets)
    df = _fin_sheet(sheets, "Leases")
    df = df[_fin_key(df["Lease_ID"]) != lid]
    sheets["Leases"] = pd.concat([df, pd.DataFrame([lease])], ignore_index=True)
    df = _fin_sheet(sheets, "Lease_Events")
    df = df[_fin_key(df["Lease_ID"]) != lid]
    sheets["Lease_Events"] = pd.concat([df, pd.DataFrame(events, columns=list(df.columns))],
                                       ignore_index=True) if events else df.reset_index(drop=True)
    df = _fin_sheet(sheets, "Rate_Tables")
    if tables:
        df = df[~_fin_key(df["Rate_Table_ID"]).isin({_str(t) for t in tables})]
        df = pd.concat([df, pd.DataFrame(trows, columns=list(df.columns))], ignore_index=True) \
            if trows else df.reset_index(drop=True)
    sheets["Rate_Tables"] = df
    sheets["Derate"] = _fin_sheet(sheets, "Derate")
    return _fin_commit(sheets)


@app.delete("/finance/leases/{lease_id}")
def finance_lease_delete(lease_id: str):
    ds = _ds()
    if ds is None:
        raise HTTPException(404, "No data loaded. Upload a workbook first.")
    sheets = dict(ds.sheets)
    leases = _fin_sheet(sheets, "Leases")
    keep = _fin_key(leases["Lease_ID"]) != _str(lease_id)
    if keep.all():
        raise HTTPException(404, f"Unknown lease '{lease_id}'.")
    sheets["Leases"] = leases[keep].reset_index(drop=True)
    ev = _fin_sheet(sheets, "Lease_Events")
    sheets["Lease_Events"] = ev[_fin_key(ev["Lease_ID"]) != _str(lease_id)].reset_index(drop=True)
    for name in ("Lease_Periods", "Rate_History", "MR_Opening_Balances", "MR_Ledger"):
        df = sheets.get(name)
        if isinstance(df, pd.DataFrame) and not df.empty and "Lease_ID" in df.columns:
            sheets[name] = df[_fin_key(df["Lease_ID"]) != _str(lease_id)].reset_index(drop=True)
    return _fin_commit(sheets)


@app.get("/export/{name}")
def export(name: str):
    ds = _ds()
    if name in _GUIDE_FILES:
        path, media = _GUIDE_FILES[name]
        if not os.path.exists(path):
            raise HTTPException(404, "File not bundled.")
        return StreamingResponse(open(path, "rb"), media_type=media,
                                 headers={"Content-Disposition": f"attachment; filename={os.path.basename(path)}"})
    if ds is None:
        raise HTTPException(404, "No data loaded. Upload a workbook first.")
    if name == "projection":
        data = build_workbook(STATE["proj"])
        fn = "FLEET_MAINTENANCE_PROJECTION.xlsx"
    elif name == "workbook":
        data = _sheets_to_bytes(_sheets(ds))
        fn = "fleet_database.xlsx"
    else:
        raise HTTPException(404, "Unknown export")
    return StreamingResponse(io.BytesIO(data), media_type=_XLSX,
                             headers={"Content-Disposition": f"attachment; filename={fn}"})


# restore the last session on startup (survives restarts)
_restore_session()


# ── database mode (track B): /db/*, /documents*, /notifications — api/db_routes.py. Kept LAST:
# it wraps the GET /reconciliation and GET /notifications defined above (adds doc status /
# stored + read/dismissed state) instead of replacing their logic.
from api import db_routes  # noqa: E402
db_routes.include(app, load_session=_load_session_workbook, current_user=_current_user,
                  current_token=_current_token, sessions=SESSIONS, blank_session=_blank_session,
                  finance=_fin, session_bytes=lambda ds: _sheets_to_bytes(_sheets(ds)),
                  verify_password=lambda tok, pw: _verify_password(tok, pw), snapshot=_snapshot_out)
