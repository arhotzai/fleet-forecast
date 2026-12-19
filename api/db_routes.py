"""
Database-mode routes (SCHEMA.md §8, track B): /db/*, /documents*, and /reconciliation
when api/main.py doesn't already provide it.

Mounted by api/main.py via ``db_routes.include(app, ...)``; main.py's global
``require_user`` dependency authenticates every request and pins the caller's user id
+ token in context vars, which this router reads to build the ``Principal``. The store
(src/fleet_erp/store) only ever acts for that principal.

Session mode (no saved database): /db/* other than /db/status, /db/preview (and
/db/save, which creates the database) answer 409 "no database"; /documents keeps
uploads in session memory only (extract works, nothing is stored).
"""
from __future__ import annotations

import hashlib
import io
import json
import threading
import time
import uuid

import pandas as pd
from fastapi import APIRouter, Body, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from fleet_erp.store import Principal, StoreError, get_store, schema
from fleet_erp.store.workbook import read_workbook

router = APIRouter(tags=["database"])
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_MAX_DOC_BYTES = 25 * 1024 * 1024
_H: dict = {}        # hooks bound by include()


def include(app, *, load_session, current_user, current_token, sessions, blank_session,
            finance=None, session_bytes=None, verify_password=None, snapshot=None) -> None:
    """Bind main.py's session hooks and mount the routes. ``/reconciliation`` is only
    added if the app doesn't already define it (track A's version wins)."""
    _H.update(load_session=load_session, current_user=current_user, current_token=current_token,
              sessions=sessions, blank_session=blank_session, finance=finance,
              session_bytes=session_bytes, verify_password=verify_password, snapshot=snapshot)
    # main.py's GET /notifications (track A, computed on the fly) becomes the "computed"
    # source of ours, which adds the stored ones + read / dismiss state in database mode.
    for r in list(app.router.routes):
        if getattr(r, "path", None) == "/notifications" and "GET" in (getattr(r, "methods", None) or ()):
            _H["session_notifications"] = r.endpoint
            app.router.routes.remove(r)
    app.include_router(router)
    rec = next((r for r in app.router.routes if getattr(r, "path", None) == "/reconciliation"
                and "GET" in (getattr(r, "methods", None) or ())), None)
    if rec is None:
        app.add_api_route("/reconciliation", reconciliation, methods=["GET"], tags=["database"])
    else:   # track A's route, wrapped to add doc_id + doc_status to every row
        _H["session_reconciliation"] = rec.endpoint
        app.router.routes.remove(rec)
        app.add_api_route("/reconciliation", reconciliation_with_docs, methods=["GET"], tags=["database"])


# ───────────────────────── helpers ─────────────────────────
def _ctx() -> Principal:
    uid = _H["current_user"].get() if _H else None
    if not uid:
        raise HTTPException(401, "Not authenticated")
    return Principal(str(uid), _H["current_token"].get())


def _bucket(ctx: Principal) -> dict:
    return _H["sessions"].setdefault(ctx.user_id, _H["blank_session"]())


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except StoreError as e:
        raise HTTPException(e.status, e.detail())


# Two data sources per signed-in user: the saved database and an uploaded Excel file (memory
# only — forgotten on sign-out). One is active (what Fleet, Utilisation, projections… show);
# the other waits in the bucket's "stash" until the user switches.
SRC_KEYS = ("ds", "ds0", "proj", "fin", "eff", "airline", "market_cfg")


def _snap(b: dict) -> dict:
    return {k: b.get(k) for k in SRC_KEYS}


def _active(b: dict) -> str | None:
    if b.get("ds") is None:
        return None
    return b.get("source") or ("database" if b.get("db_loaded") else "excel")


def _load_into_session(ctx: Principal, switch: bool = True) -> dict:
    """Open the database into the session. switch=False (after an edit while the Excel file is
    being viewed): refresh the database copy but keep showing the Excel file."""
    b = _bucket(ctx)
    stash = b.setdefault("stash", {})
    active = _active(b)
    if active == "excel":
        stash["excel"] = _snap(b)
    st = get_store()
    ver = _run(st.version, ctx)          # read BEFORE the data: a write in between shows as "not current"
    raw = _run(st.export_excel, ctx)
    out = _H["load_session"](raw)
    b["db_loaded"], b["source"] = True, "database"
    b["db_version"] = ver
    b.pop("db_stale", None)
    b.pop("db_stale_error", None)
    if not switch and active == "excel":
        stash["database"] = _snap(b)
        b.update(stash.pop("excel"))
        b["db_loaded"], b["source"] = False, "excel"
    else:
        stash.pop("database", None)
    return out


def auto_open(ctx: Principal) -> bool:
    """Open the saved database into an empty session (after a backend restart)."""
    if not _H or _bucket(ctx).get("ds") is not None:
        return False
    if not get_store().has_database(ctx):
        return False
    _load_into_session(ctx)
    return True


def use_excel(ctx: Principal, name: str | None) -> None:
    """Called after an Excel upload into the session: the database view (if any) waits."""
    b = _bucket(ctx)
    b["source"], b["db_loaded"], b["excel_name"] = "excel", False, name or "Excel file"


def stash_before_upload(ctx: Principal) -> None:
    b = _bucket(ctx)
    if _active(b) == "database":
        b.setdefault("stash", {})["database"] = _snap(b)
    else:
        b.setdefault("stash", {}).pop("excel", None)


def _sources(ctx: Principal, has_db: bool) -> dict:
    b = _bucket(ctx)
    act = _active(b)
    stash = b.get("stash") or {}
    excel = act == "excel" or "excel" in stash
    return {"source": act, "excel_name": b.get("excel_name") if excel else None,
            "sources": {"database": has_db, "excel": excel}}


def _session_ds(ctx):
    return _bucket(ctx).get("ds")


# ───────────────────────── /db ─────────────────────────
@router.get("/db/status")
def db_status():
    ctx = _ctx()
    st = _run(get_store().status, ctx)
    b = _bucket(ctx)
    st["session_loaded"] = b.get("ds") is not None
    st["session_from_database"] = _active(b) == "database"
    st.update(_sources(ctx, bool(st.get("has_database"))))
    st["pending_preview"] = get_store().has_preview(ctx)
    st.update(_version_fields(ctx, b))
    return st


def _version_fields(ctx, b: dict) -> dict:
    """db_version: stamp of the saved database now; session_version: stamp of the database copy
    this session holds (None = none); session_current: the copy is that version and not stale —
    a new tab can then skip clearData + dbLoad."""
    v = _run(get_store().version, ctx)
    sv = (b.get("db_version") or {}).get("stamp") if _db_slot(b) is not None else None
    cur = bool(v.get("stamp")) and sv == v.get("stamp") and not b.get("db_stale")
    return {"db_version": v.get("stamp"), "session_version": sv, "session_current": cur,
            "session_stale": bool(b.get("db_stale"))}


@router.get("/db/version")
def db_version():
    """Cheap check (no counts, no documents): is the session's database copy current?"""
    ctx = _ctx()
    b = _bucket(ctx)
    return {"has_database": _run(get_store().has_database, ctx), **_version_fields(ctx, b),
            "session_loaded": b.get("ds") is not None, "session_from_database": _active(b) == "database"}


@router.get("/db/sheets")
def db_sheets():
    """The sheet registry (SCHEMA §5) driving the generic Data editor."""
    _ctx()
    return [{"name": sp.name, "group": sp.group, "keys": list(sp.keys), "table": sp.table,
             "positional": sp.by_position, "columns": schema.columns(sp.name)} for sp in schema.SHEETS]


@router.post("/db/open")
def db_open():
    """Called on app open: loads the database into the session if the user has one;
    otherwise the app stays empty."""
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        return {"has_database": False, "loaded": False}
    return {"has_database": True, **_load_into_session(ctx)}


@router.post("/db/start")
def db_start(body: dict | None = Body(default=None)):
    """Create the user's database from inside the app: the workbook loaded in this session
    (same path as Upload → Save to my database), or an empty database if nothing is loaded."""
    ctx = _ctx()
    store = get_store()
    if _run(store.has_database, ctx):
        return {"ok": True, "created": False, "has_database": True}
    name = str((body or {}).get("name") or "My workspace")
    ds = _session_ds(ctx)
    if ds is not None and _H.get("session_bytes"):
        wb, ignored = read_workbook(_H["session_bytes"](ds))
        _run(store.preview, ctx, wb, ignored)
        out = _run(store.save, ctx, [], name)
        out["session"] = _load_into_session(ctx)
        out["from_session"] = True
    else:
        out = _run(store.create_empty, ctx, name)
        _bucket(ctx)["db_loaded"] = True
        _bucket(ctx)["source"] = "database"
        out["from_session"] = False
    out["has_database"] = True
    return out


@router.post("/db/preview")
async def db_preview(file: UploadFile = File(...)):
    ctx = _ctx()
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Empty file.")
    try:
        wb, ignored = read_workbook(raw)
    except Exception as e:
        raise HTTPException(422, f"Could not read workbook: {e}")
    return _run(get_store().preview, ctx, wb, ignored)


@router.post("/db/preview-excel")
def db_preview_excel(body: dict | None = Body(default=None)):
    """Excel Database → save chosen sheets of the Excel file being shown into the saved database.
    {sheets: [...]} → the same preview (conflicts, report) as an upload; then /db/save."""
    ctx = _ctx()
    b = _bucket(ctx)
    ds = b.get("ds")
    if ds is None or _active(b) != "excel":
        raise HTTPException(409, "Show your Excel file first (switch on Overview).")
    if not _H.get("session_bytes"):
        raise HTTPException(503, "Not available.")
    want = [str(x) for x in ((body or {}).get("sheets") or [])]
    wb, ignored = read_workbook(_H["session_bytes"](ds))
    sub = {k: v for k, v in wb.items() if not want or k in want}
    if not sub:
        raise HTTPException(400, f"None of {', '.join(want)} is in the Excel file.")
    return _run(get_store().preview, ctx, sub, ignored)


@router.post("/db/save")
def db_save(body: dict | None = Body(default=None)):
    body = body or {}
    ctx = _ctx()
    res = body.get("resolutions") or []
    if not isinstance(res, list):
        raise HTTPException(400, "resolutions must be a list.")
    out = _run(get_store().save, ctx, res, str(body.get("name") or ""))
    if body.get("load", False):       # the frontend calls /db/load itself after saving
        out["session"] = _load_into_session(ctx)
    elif body.get("keep_view") and _active(_bucket(ctx)) == "excel":
        try:                          # refresh the database copy; the Excel file stays shown
            out["session"] = _load_into_session(ctx, switch=False)
        except Exception as e:        # noqa: BLE001
            out["session_error"] = str(e)
    return out


@router.post("/db/load")
def db_load():
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        raise HTTPException(409, "no database")
    return {"ok": True, **_load_into_session(ctx)}


@router.post("/db/erase")
def db_erase(body: dict | None = Body(default=None)):
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        raise HTTPException(409, "no database")
    password = str((body or {}).get("password") or "")
    if not password:
        raise HTTPException(400, "Enter your login password to erase everything.")
    check = _H.get("verify_password")
    if check is None or not check(ctx.token, password):
        raise HTTPException(403, "Wrong password — nothing was erased.")
    out = _run(get_store().erase, ctx, "ERASE")
    _H["sessions"][ctx.user_id] = _H["blank_session"]()      # the app is empty again
    return out


@router.get("/db/export")
def db_export():
    ctx = _ctx()
    data = _run(get_store().export_excel, ctx)
    return StreamingResponse(io.BytesIO(data), media_type=_XLSX, headers={
        "Content-Disposition": "attachment; filename=fleet_database.xlsx"})


@router.get("/db/audit")
def db_audit():
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        raise HTTPException(409, "no database")
    return _run(get_store().audit_log, ctx)


@router.post("/data/source")
def data_source(body: dict = Body(...)):
    """{"source": "database" | "excel"} → show that source (Fleet, Utilisation, projections…)."""
    ctx = _ctx()
    want = str(body.get("source") or "").lower()
    if want not in ("database", "excel"):
        raise HTTPException(400, "source must be database or excel.")
    b = _bucket(ctx)
    stash = b.setdefault("stash", {})
    act = _active(b)
    has_db = _run(get_store().has_database, ctx)
    if want != act:
        if want == "excel":
            if "excel" not in stash:
                raise HTTPException(409, "No Excel file loaded in this session — upload one first.")
            if act == "database":
                stash["database"] = _snap(b)
            b.update(stash.pop("excel"))
            b["db_loaded"], b["source"] = False, "excel"
        else:
            if not has_db:
                raise HTTPException(409, "no database")
            if act == "excel":
                stash["excel"] = _snap(b)
            if "database" in stash:
                b.update(stash.pop("database"))
                b["db_loaded"], b["source"] = True, "database"
            else:
                _load_into_session(ctx)
    return {"ok": True, **_sources(ctx, has_db)}


# ───────────────────────── refresh after an edit ─────────────────────────
# A saved edit must reach the session (Cash Flows, Lease Manager…) before the next read. Two ways:
#   fast — every write since the session was loaded touched only contract / finance sheets (and
#          finance-only Config settings): those sheets (+ Documents) are rebuilt from the store
#          exactly as a full open builds them (same Excel round trip, per sheet) and swapped into
#          the session dataset; the finance cache is dropped. No technical re-projection.
#   full — anything else (Fleet, Components, Unit_Status, utilisation, Events, LLPs, Settings,
#          technical Config, a write this process did not log…): the whole database is reopened.
# The change log + version stamp live in the store (Store.version / changes_since).
FAST_SHEETS = {"Leases", "Lease_Periods", "Lease_Events", "Rate_Tables", "Rate_History", "MR_Opening_Balances",
               "MR_Ledger", "Lease_Provisions", "Invoice_Lines", "Event_Costs", "Accounting_Calendar", "_Lists"}
# Config settings read by the finance layer only (technical engine: As_Of_Date, Projection_*,
# LLP_Prorate_By_Aircraft, Project_Without_Status… → full).
FAST_CONFIG = {"mr_without_utilisation", "close_working_day", "close_reminder_working_days", "control_from",
               "base_currency"}
FAST_CONFIG_PREFIX = ("invoice_alias:",)
STALE_RETRY_S = 20.0
_LOCKS: dict = {}
_LOCKS_GUARD = threading.Lock()


def _lock(uid: str):
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(uid, threading.RLock())


def _db_slot(b: dict) -> dict | None:
    """Where the session keeps the database copy: the bucket itself (database shown) or the
    stash (an Excel file shown)."""
    if _active(b) == "database":
        return b
    return (b.get("stash") or {}).get("database")


def _fast_config_key(k: str) -> bool:
    k = str(k or "").strip().lower()
    return k in FAST_CONFIG or k.startswith(FAST_CONFIG_PREFIX)


def _fast_plan(ctx, b: dict):
    """(slot, sheets to rebuild, version) when a fast refresh is exact, else None."""
    slot, v0 = _db_slot(b), b.get("db_version")
    if slot is None or slot.get("ds") is None or not v0:
        return None
    st = get_store()
    v1 = st.version(ctx)
    log = st.changes_since(v0, v1)
    if log is None:
        return None
    touched: set[str] = set()
    for e in log:
        for sheet, keys in e["sheets"].items():
            if sheet == "Config":
                if not keys or not all(_fast_config_key(k) for k in keys):
                    return None
            elif sheet not in FAST_SHEETS:
                return None
            touched.add(sheet)
    return slot, touched, v1


def _patch(ctx, b: dict, slot: dict, touched: set[str], v1: dict) -> None:
    from fleet_erp.ingestion.loader import Dataset, read_database
    from fleet_erp.store.workbook import write_workbook
    order, frames = get_store().export_sheets(ctx, only=[s for s in touched if not s.startswith("_")])
    new = read_database(write_workbook(frames)) if frames else {}     # same per-sheet round trip as a full open
    old = slot["ds"]
    redo = {s[:31] for s in touched} | {schema.DOCUMENTS_SHEET}
    sheets = {}
    for name in (n[:31] for n in order):
        if name.startswith("_"):
            continue
        if name in redo:
            if name in new:
                sheets[name] = new[name]
        elif name in old.sheets:
            sheets[name] = old.sheets[name]
        else:                       # the session lacks a sheet the database has → not exact
            raise RuntimeError(f"session has no '{name}' sheet")
    if any(n not in sheets and n not in redo for n in old.sheets):
        raise RuntimeError("session sheets differ from the database")
    ds = Dataset(sheets=sheets, issues=list(old.issues))
    eff = slot.get("eff")
    if eff and eff[0] is old:       # Unit_Status derived from Event_History: technical, unchanged
        e = eff[1]
        eff = (ds, ds if e is old else Dataset(sheets={**sheets, "Unit_Status": e.sheets["Unit_Status"]},
                                              issues=list(e.issues)))
    else:
        eff = None
    slot.update(ds=ds, ds0=ds, fin=None, eff=eff)
    b["db_version"] = v1


def refresh_session(ctx, b: dict | None = None) -> dict:
    """Bring the session's database copy up to the saved database: fast when exact, else full.
    → {"mode": "fast"|"full", "ms", "error"?}. On error the session is marked stale (the next
    finance read tries again) and the error is returned — never silently stale."""
    b = b if b is not None else _bucket(ctx)
    t0 = time.perf_counter()
    mode, err, snap = "full", None, None
    with _lock(ctx.user_id):
        try:
            plan = None
            try:
                plan = _fast_plan(ctx, b)
                if plan:
                    _patch(ctx, b, *plan)
                    mode = "fast"
                    if _H.get("snapshot") and _active(b) == "database":
                        snap = _H["snapshot"](b["ds"])
            except HTTPException:
                raise
            except Exception:           # fast path not possible after all → the full open decides
                plan, mode = None, "full"
            if not plan:
                snap = _load_into_session(ctx, switch=False)
            b.pop("db_stale", None)
            b.pop("db_stale_error", None)
        except HTTPException as e:       # saved, but the engine could not run on it
            err = e.detail
        except Exception as e:           # noqa: BLE001 — reported, never raised after a saved edit
            err = str(e) or type(e).__name__
        if err is not None:
            b["db_stale"], b["db_stale_error"], b["db_stale_at"] = True, err, time.monotonic()
            slot = _db_slot(b)
            if slot is not None:
                slot["fin"] = None
    out = {"mode": mode, "ms": int(round((time.perf_counter() - t0) * 1000))}
    if err is not None:
        out["error"] = err
    return {"refresh": out, **({"session": snap} if snap is not None else {})}


def ensure_fresh() -> None:
    """Called before a finance read: if the last refresh after an edit failed (or was put off with
    reload=false), refresh now — at most every STALE_RETRY_S seconds after a failure."""
    if not _H:
        return
    uid = _H["current_user"].get()
    if not uid:
        return
    b = _H["sessions"].get(str(uid))
    if not b or not b.get("db_stale"):
        return
    if b.get("db_stale_error") is not None and time.monotonic() - b.get("db_stale_at", 0) < STALE_RETRY_S:
        return
    ctx = Principal(str(uid), _H["current_token"].get())
    with _lock(ctx.user_id):
        if b.get("db_stale"):
            refresh_session(ctx, b)


def _after_edit(ctx, out: dict, reload: bool) -> dict:
    b = _bucket(ctx)
    if reload:
        res = refresh_session(ctx, b)
        out["refresh"] = res["refresh"]
        if "session" in res:
            out["session"] = res["session"]
        if "error" in res["refresh"]:
            out["session_error"] = res["refresh"]["error"]
    else:      # the caller reloads later; until then the next finance read refreshes itself
        b["db_stale"] = True
        b.pop("db_stale_error", None)
        out["refresh"] = {"mode": "deferred", "ms": 0}
    return out


@router.get("/db/table/{sheet}")
def db_table(sheet: str, limit: int | None = None, offset: int = 0):
    return _run(get_store().table_get, _ctx(), sheet, limit, max(0, offset))


@router.get("/db/rates/{lease_id}")
def db_rates(lease_id: str):
    """Rates by asset: every rate of one lease, per event / unit, by year (escalated as the engine does),
    with the label (financial/labels.py) and the rate charged as the forecast charges it."""
    from fleet_erp.financial.rates_view import charged_from_lines, rates_view
    ctx = _ctx()
    st = get_store()
    rows = {s: _run(st.table_get, ctx, s)["rows"] for s in ("Leases", "Lease_Events", "Rate_Tables", "Rate_History",
                                                            "Fleet", "Components", "Events", "Unit_Movements")}
    out = rates_view(lease_id, rows["Leases"], rows["Lease_Events"], rows["Rate_Tables"], rows["Rate_History"],
                     fleet=rows["Fleet"], components=rows["Components"], events=rows["Events"],
                     movements=rows["Unit_Movements"])
    # the rate RUNNING now (this month, per unit) as the forecast computes it — only when the
    # database is what the session shows (an Excel file viewed instead holds other numbers)
    for c in out["cards"]:
        c["running"] = []
        c["history"] = []
    try:
        b = _bucket(ctx)
        res = _H["finance"]() if _H.get("finance") and _active(b) == "database" else None
        lines = getattr(res, "lines", None)
        for c in out["cards"]:
            own = [x["unit_id"] for x in out["cards"] if x["event_id"] == c["event_id"] and x["unit_id"]]
            charged_from_lines(c, lines, own_units=None if c.get("unit_id") else own)
    except Exception:
        pass
    return out


_EVENT_EDITABLE = {"Payment_Type", "Method", "Basis", "Rate", "Rate_Start_Date", "Escalation_Pct", "Escalation_Date",
                   "Escalation_Frequency", "Reimbursable", "Reimbursement_Cap", "Delivery_Condition", "EOL_Direction",
                   "Adjustment_Method", "Adjustment_Date", "Charge_From_Date", "Rate_End_Date"}
_PARAM_EDITABLE = {"reimbursement", "event_cost", "event_cost_escalation_pct", "event_cost_date", "lessor_contribution",
                   "lessor_contribution_escalated", "ratio_lookup", "initial_ratio",
                   "running_rate", "running_rate_date", "llp_source", "llp_reserve", "stub_pct", "llp_escalation",
                   "type_change_date", "type_change_to", "eol_to_reserve", "eol_paid_amount", "eol_paid_date",
                   "mr_balance_at_eol"}


def _txt_id(v) -> str:
    t = "" if v is None else str(v).strip()
    return "" if t.lower() in ("nan", "none") else t


def _same_rate(r: dict, lease_id: str, body: dict) -> bool:
    """A Lease_Events / Rate_History row of the rate (lease, event, unit) — ids compared trimmed."""
    return (_txt_id(r.get("Lease_ID")) == _txt_id(lease_id) and _txt_id(r.get("Event_ID")) == _txt_id(body.get("event_id"))
            and _txt_id(r.get("Unit_ID")) == _txt_id(body.get("unit_id")))


@router.post("/db/rates/{lease_id}/event")
def db_rates_event(lease_id: str, body: dict = Body(...), reload: bool = True):
    """Correct a rate's settings in place: {event_id, unit_id?, changes: {column: value},
    params: {key: value | null}} on every Lease_Events row of that lease / event / unit."""
    ctx = _ctx()
    ch = body.get("changes") or {}
    pa = body.get("params") or {}
    bad = [k for k in ch if k not in _EVENT_EDITABLE] + [k for k in pa if k not in _PARAM_EDITABLE]
    if bad:
        raise HTTPException(400, f"Cannot change {', '.join(bad)} here.")
    st = get_store()
    evs = [r for r in _run(st.table_get, ctx, "Lease_Events")["rows"] if _same_rate(r, lease_id, body)]
    if not evs:
        raise HTTPException(404, "No such rate.")
    mb = str(body.get("mr_balance_at_eol") or "offset_against_eol").strip().lower()
    if "mr_balance_at_eol" in body and mb not in ("offset_against_eol", "retained_by_lessor"):
        raise HTTPException(400, 'mr_balance_at_eol must be "offset_against_eol" or "retained_by_lessor".')
    links = []
    for r in evs:
        try:
            p = json.loads(r["Params"]) if isinstance(r.get("Params"), str) and r["Params"].strip() else dict(r.get("Params") or {})
        except ValueError:
            p = {}
        for k, v in pa.items():
            if v in (None, ""):
                p.pop(k, None)
            else:
                p[k] = v
        links.append({"sheet": "Lease_Events", "row": {**r, **ch, "Params": json.dumps(p) if p else None}})
    out = _run(st.put_rate_table, ctx, tables=[], links=links)
    return _after_edit(ctx, out, reload)


@router.post("/db/rates/{lease_id}/setting")
def db_rates_setting(lease_id: str, body: dict = Body(...), reload: bool = True):
    """{event_id, unit_id?, mode: "monthly" | "annual_reconciliation", adjustment_date?} → how the
    matrix rate is set: every month on that month's FH/FC, or an applied rate per year settled
    at the annual reconciliation."""
    ctx = _ctx()
    mode = str(body.get("mode") or "")
    if mode not in ("monthly", "annual_reconciliation"):
        raise HTTPException(400, "mode must be monthly or annual_reconciliation.")
    st = get_store()
    evs = [r for r in _run(st.table_get, ctx, "Lease_Events")["rows"] if _same_rate(r, lease_id, body)]
    if not evs:
        raise HTTPException(404, "No such rate.")
    links = []
    for r in evs:
        adj = body.get("adjustment_date") or r.get("Adjustment_Date")
        if mode == "annual_reconciliation" and not adj:
            start = str(r.get("Rate_Start_Date") or "")[:10]
            adj = f"{int(start[:4]) + 1}{start[4:]}" if len(start) == 10 else None
        links.append({"sheet": "Lease_Events", "row": {**r, "Adjustment_Method": "ANNUAL_TRUE_UP" if mode != "monthly" else None,
                                                       "Adjustment_Date": adj if mode != "monthly" else None}})
    out = _run(st.put_rate_table, ctx, tables=[], links=links)
    return _after_edit(ctx, out, reload)


@router.post("/db/rates/{lease_id}/escalation")
def db_rates_escalation(lease_id: str, body: dict = Body(...), reload: bool = True):
    """{event_id, unit_id?, year, pct (null = remove), onward: bool} → escalation for that year /
    from that year onward."""
    ctx = _ctx()
    pct = body.get("pct")
    return _after_edit(ctx, _run(get_store().set_escalation, ctx, lease_id, body.get("event_id"), body.get("unit_id"),
                                 body.get("year"), None if pct in (None, "") else float(str(pct).replace(",", ".")),
                                 bool(body.get("onward"))), reload)


# ───────────────────────── contracts read by Claude (plan §15) ─────────────────────────
def _contract_rows(ctx) -> dict:
    from fleet_erp.financial.contract_apply import PLAN_SHEETS
    st = get_store()
    return {s: _run(st.table_get, ctx, s)["rows"] for s in PLAN_SHEETS}


def _contract_plan(ctx, rows: dict, proposal: dict, *, lease_id=None, doc_id: str = "", choices=None) -> dict:
    """plan_contract on the database rows + Components following Fleet / installations (one change)."""
    from fleet_erp.financial.contract_apply import plan_contract
    src = "Contract"
    if doc_id:
        try:
            src = str(_run(get_store().doc_get, ctx, doc_id).get("file_name") or "Contract")[:80]
        except HTTPException:
            doc_id = ""
    plan = plan_contract(proposal, rows, lease_id=lease_id, source=src, doc_id=doc_id or None, choices=choices)
    planned = _planned(rows, plan["upserts"], plan["deletes"], only={"Fleet", "Components", "Unit_Movements",
                                                                      "Thrust_Map", "Events"})
    added, updated = components_changes(planned)
    if added or updated:
        have = {str(r.get("Component_ID")) for r in plan["upserts"].get("Components", [])}
        extra = [r for r in added + updated if str(r.get("Component_ID")) not in have]
        if extra:
            plan["upserts"].setdefault("Components", []).extend(extra)
    plan["doc_id"] = doc_id
    return plan


def _plan_out(plan: dict) -> dict:
    return {"lease_id": plan["lease_id"], "summary": plan["summary"], "diffs": plan["diffs"],
            "replacements": plan["replacements"], "still_needed": plan["still_needed"], "warnings": plan["warnings"]}


@router.post("/contracts/read")
async def contracts_read(file: UploadFile = File(...), amendment: bool = Form(False), lease_id: str = Form("")):
    """Upload a lease (or an amendment) → Claude reads it (knowing how the app is filled) → a PROPOSAL to
    review, with the dry run of what Save would write (summary, today vs contract items, replacements,
    still needed). Nothing is saved in the tables until POST /contracts/apply; the document itself is kept
    (kind Contract)."""
    from fleet_erp.store import extract
    from fleet_erp.store.contract_extract import contract_hints, extract_contract
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        raise HTTPException(409, "no database")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    if len(data) > _MAX_DOC_BYTES:
        raise HTTPException(413, "File too large (max 25 MB).")
    rows = _contract_rows(ctx)
    hints = contract_hints(rows, lease_id)
    store = get_store()
    doc = _run(store.doc_put, ctx, data, file.filename or "contract", file.content_type or "",
               {"kind": "Contract", "lease_id": lease_id.strip(), "asset_id": "", "year": None, "month": None,
                "notes": "Amendment" if amendment else "Lease agreement"})
    try:
        proposal = await run_in_threadpool(extract_contract, data, file.content_type or "", file.filename or "",
                                           hints, amendment)
    except (extract.ExtractionUnavailable, extract.ExtractionFailed) as e:
        _run(store.doc_update, ctx, doc["doc_id"], {"extraction_status": "failed"})
        raise HTTPException(getattr(e, "status", 502), str(e))
    _run(store.doc_update, ctx, doc["doc_id"], {"extraction_status": "extracted"})
    if amendment and proposal.get("document_type") != "amendment":
        proposal["document_type"] = "amendment"
    from fleet_erp.financial.contract_apply import lease_id_for
    out = {"doc_id": doc["doc_id"], "file_name": doc.get("file_name"),
           "lease_id": lease_id.strip() or lease_id_for(proposal.get("asset") or {}, rows["Leases"]), "proposal": proposal}
    try:
        out["preview"] = _plan_out(_contract_plan(ctx, rows, proposal, lease_id=lease_id.strip() or None,
                                                  doc_id=doc["doc_id"]))
    except ValueError as e:           # e.g. no MSN / serial, amendment without a date: the user fills it in
        out["preview"] = {"lease_id": out["lease_id"], "summary": None, "diffs": [], "replacements": [],
                          "still_needed": [{"code": "required", "text": str(e), "tab": "Overview"}], "warnings": []}
    return out


@router.post("/contracts/apply")
def contracts_apply(body: dict = Body(...), reload: bool = True):
    """{proposal (as reviewed), lease_id?, doc_id?, dry_run?, choices? {item id: "keep" | "contract"}} → every
    row of the lease (Fleet, Components, Unit_Movements, Unit_Status, Leases, Lease_Periods, Lease_Events,
    Rate_Tables, Rate_History, MR_Opening_Balances) in ONE change (store.apply_rows).
    → {ok, dry_run, lease_id, summary {text, counts, items}, diffs, replacements, still_needed, warnings,
       changes, report}."""
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        raise HTTPException(409, "no database")
    prop = body.get("proposal")
    if not isinstance(prop, dict):
        raise HTTPException(400, "proposal is required.")
    ch = body.get("choices") or {}
    if not isinstance(ch, dict) or any(str(v).lower() not in ("keep", "contract") for v in ch.values()):
        raise HTTPException(400, 'choices must be {item id: "keep" | "contract"}.')
    rows = _contract_rows(ctx)
    try:
        plan = _contract_plan(ctx, rows, prop, lease_id=body.get("lease_id"), doc_id=str(body.get("doc_id") or ""),
                              choices=ch)
    except ValueError as e:
        raise HTTPException(400, str(e))
    dry = bool(body.get("dry_run"))
    res = {"ok": True, "dry_run": dry, **_plan_out(plan), "changes": [], "report": []}
    if not plan["upserts"] and not plan["deletes"]:
        return res
    out = _run(get_store().apply_rows, ctx, plan["upserts"], plan["deletes"], "contract", dry)
    res.update(changes=out.get("changes", []), report=out.get("report", []))
    if dry:
        return res
    doc_id = plan.get("doc_id")
    if doc_id:
        _run(get_store().doc_update, ctx, doc_id, {"lease_id": plan["lease_id"], "status": "approved",
                                                   "extraction_status": "reviewed"})
    return _after_edit(ctx, res, reload)


@router.post("/db/rate-table")
def db_rate_table(body: dict = Body(...), reload: bool = True):
    """Save a whole rate table (+ the Lease_Events / Rate_History row that uses it) at once."""
    ctx = _ctx()
    return _after_edit(ctx, _run(get_store().put_rate_table, ctx, body.get("table_id"),
                                 body.get("rows"), body.get("link"), tables=body.get("tables"),
                                 links=body.get("links"), lease=body.get("lease")), reload)


# sheets whose change can bring a new engine / APU serial (or move one): Components follows them
_COMPONENT_SOURCES = {"fleet", "unit_movements", "components", "thrust_map"}


def _txt0(v) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    s = str(v).strip()
    return "" if s.lower() in ("nan", "none", "nat") else s


def sync_components(ctx) -> dict:
    """Keep My Database → Components in step with the Fleet record and the installations
    (alignment 2026-12-18): every engine / APU serial named on a Fleet row (LHENG_ESN, RHENG_ESN,
    APU_SN) or on a Unit_Movements row gets a Components row; a row with no Unit_Type gets the type the
    forecast infers (Thrust_Map, then the aircraft family); Installed_On_Tail / Position follow the
    installation open today (else the Fleet record). Nothing is deleted and a Unit_Type already typed
    is never changed. Returns {"added": [...], "updated": [...]}."""
    st = get_store()
    rows = {s: _run(st.table_get, ctx, s)["rows"] for s in ("Fleet", "Components", "Unit_Movements",
                                                            "Thrust_Map", "Events")}
    added, updated = components_changes(rows)
    if added or updated:
        _run(st.upsert_records, ctx, {"Components": added + updated}, "components follow fleet / installations")
    return {"added": [r["Component_ID"] for r in added], "updated": [r["Component_ID"] for r in updated]}


def components_changes(rows: dict, today=None) -> tuple[list[dict], list[dict]]:
    """The Components rows sync_components writes (added, updated), from plain table rows (Fleet,
    Components, Unit_Movements, Thrust_Map, Events) — also used on the rows an engine / APU replacement is
    about to save, so everything goes in one change."""
    import pandas as pd
    from fleet_erp.technical.engine import infer_unit_types
    rows = {k: [{c: v for c, v in r.items() if not str(c).startswith("_")} for r in (rows.get(k) or [])]
            for k in ("Fleet", "Components", "Unit_Movements", "Thrust_Map", "Events")}
    comp = {_txt0(r.get("Component_ID")): r for r in rows["Components"] if _txt0(r.get("Component_ID"))}
    want: dict = {}     # serial -> {kind, tail, position}
    for r in rows["Fleet"]:
        tail = _txt0(r.get("Tail"))
        for col, kind, pos in (("LHENG_ESN", "ENGINE", "LH"), ("RHENG_ESN", "ENGINE", "RH"), ("APU_SN", "APU", "APU")):
            u = _txt0(r.get(col))
            if u:
                want[u] = {"kind": kind, "tail": tail, "position": pos}
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    for m in sorted(rows["Unit_Movements"], key=lambda r: _txt0(r.get("Installed_Date"))):
        u = _txt0(m.get("Unit_ID"))
        if not u:
            continue
        pos = _txt0(m.get("Position")).upper().replace("ENG", "")
        kind = "APU" if pos == "APU" else ("ENGINE" if pos in ("LH", "RH") else "")
        on = pd.to_datetime(m.get("Installed_Date"), errors="coerce")
        off = pd.to_datetime(m.get("Removed_Date"), errors="coerce")
        cur = pd.notna(on) and on <= today and (pd.isna(off) or off >= today)
        w = want.setdefault(u, {"kind": kind, "tail": "", "position": ""})
        w["kind"] = w["kind"] or kind
        if cur:
            w["tail"], w["position"] = _txt0(m.get("Tail")), pos
    ds = {k: pd.DataFrame(v) for k, v in rows.items()}
    try:
        guess = infer_unit_types(ds)
    except Exception:       # never block a save on the inference
        guess = {}
    added, updated = [], []
    for u, w in want.items():
        g = (guess.get(u) or {}).get("type") or ""
        old = comp.get(u)
        if old is None:
            added.append({"Component_ID": u, "Unit_Kind": w["kind"] or (guess.get(u) or {}).get("kind") or "",
                          "Unit_Type": g, "Installed_On_Tail": w["tail"], "Position": w["position"]})
            continue
        new = dict(old)
        if not _txt0(old.get("Unit_Kind")) and w["kind"]:
            new["Unit_Kind"] = w["kind"]
        if not _txt0(old.get("Unit_Type")) and g:
            new["Unit_Type"] = g
        if w["tail"] and (_txt0(old.get("Installed_On_Tail")) != w["tail"] or _txt0(old.get("Position")) != w["position"]):
            new["Installed_On_Tail"], new["Position"] = w["tail"], w["position"]
        if new != old:
            updated.append(new)
    return added, updated


def _maybe_sync(ctx, sheet: str, out: dict) -> dict:
    if str(sheet).strip().lower() in _COMPONENT_SOURCES:
        try:
            out["components"] = sync_components(ctx)
        except HTTPException:
            raise
        except Exception as e:      # the row itself is saved; report, never fail the save
            out["components_error"] = str(e)
    return out


@router.post("/db/table/{sheet}/row")
def db_row_insert(sheet: str, body: dict = Body(...), reload: bool = True):
    ctx = _ctx()
    warn = _check_balance_row(ctx, sheet, body.get("row"))
    _check_movement_row(ctx, sheet, body.get("row"))
    out = _run(get_store().table_insert, ctx, sheet, body.get("row"))
    if warn:
        out["warnings"] = warn
    return _after_edit(ctx, _maybe_sync(ctx, sheet, out), reload)


@router.put("/db/table/{sheet}/row")
def db_row_update(sheet: str, body: dict = Body(...), reload: bool = True):
    """Edit one row ({key, row, dry_run?}). A Lease_Events row whose Event_ID or Unit_ID changes takes its
    balances and ledger rows (MR_Opening_Balances, MR_Ledger, Rate_History) with it in the same change;
    dry_run returns that preview (``rekey``) and writes nothing."""
    ctx = _ctx()
    warn = _check_balance_row(ctx, sheet, body.get("row"))
    _check_movement_row(ctx, sheet, body.get("row"), body.get("key"))
    if str(sheet).strip().lower() == "lease_events":
        rk = _lease_event_rekey(ctx, body.get("key"), body.get("row"))
        if rk is not None:
            dry = bool(body.get("dry_run"))
            out = _run(get_store().apply_rows, ctx, rk["upserts"], rk["deletes"], "rate moved", dry)
            res = {"ok": True, "dry_run": dry, "rekey": rk["summary"], "changes": out.get("changes", []),
                   "report": out.get("report", [])}
            return res if dry else _after_edit(ctx, res, reload)
    if body.get("dry_run"):
        return {"ok": True, "dry_run": True, "rekey": None}
    out = _run(get_store().table_update, ctx, sheet, body.get("row"), body.get("key"))
    if warn:
        out["warnings"] = warn
    return _after_edit(ctx, _maybe_sync(ctx, sheet, out), reload)


def _lease_event_rekey(ctx, key, row) -> dict | None:
    """When a Lease_Events edit changes Event_ID / Unit_ID: the rows ONE change writes (the rate row re-keyed;
    its MR_Opening_Balances / MR_Ledger / Rate_History rows re-keyed too, unless another rate row keeps the old
    key). None when the key does not change."""
    if not isinstance(key, dict) or not isinstance(row, dict):
        return None
    if "Event_ID" not in row and "Unit_ID" not in row:
        return None
    from fleet_erp.financial import labels as L
    lid = _txt_id(key.get("Lease_ID"))
    oe, ou = _txt_id(key.get("Event_ID")), _txt_id(key.get("Unit_ID"))
    ne = _txt_id(row.get("Event_ID")) if "Event_ID" in row else oe
    nu = _txt_id(row.get("Unit_ID")) if "Unit_ID" in row else ou
    if (oe, ou) == (ne, nu):
        return None
    if not ne:
        raise HTTPException(400, "Event_ID cannot be blank.")
    t = _tables(ctx, ("Lease_Events", "MR_Opening_Balances", "MR_Ledger", "Rate_History", "Fleet", "Components",
                      "Unit_Movements"))
    pn = lambda v: str(int(float(v))) if _txt_id(v) and _num_ok(v) else _txt_id(v)  # noqa: E731
    kp = pn(key.get("Period_No"))
    same = lambda r, e, u: _txt_id(r.get("Lease_ID")) == lid and _txt_id(r.get("Event_ID")) == e and _txt_id(r.get("Unit_ID")) == u  # noqa: E731
    cur = next((r for r in t["Lease_Events"] if same(r, oe, ou) and pn(r.get("Period_No")) == kp), None)
    if cur is None:
        raise HTTPException(404, "No such rate row.")
    if any(same(r, ne, nu) and pn(r.get("Period_No")) == kp for r in t["Lease_Events"]):
        raise HTTPException(409, f"Lease {lid} already has a rate {ne}{' ' + nu if nu else ''} — change that one instead.")
    clean = lambda r: {k: v for k, v in r.items() if not str(k).startswith("_")}  # noqa: E731
    ups: dict = {"Lease_Events": [{**clean(cur), **{k: v for k, v in row.items() if k != "_key"},
                                   "Event_ID": ne, "Unit_ID": nu or None}]}
    dels: dict = {"Lease_Events": [clean(cur)]}
    others = [r for r in t["Lease_Events"] if same(r, oe, ou) and r is not cur]
    moved = {}
    if not others:
        for sheet in ("MR_Opening_Balances", "MR_Ledger", "Rate_History"):
            mine = [r for r in t[sheet] if same(r, oe, ou)]
            if mine:
                dels[sheet] = [clean(r) for r in mine]
                ups[sheet] = [{**clean(r), "Event_ID": ne, "Unit_ID": nu or None} for r in mine]
                moved[sheet] = len(mine)
    pos = L.positions(t["Fleet"], t["Components"], t["Unit_Movements"])
    a, b = L.rate_label(oe, ou or None, pos), L.rate_label(ne, nu or None, pos)
    n_bal, n_led = moved.get("MR_Opening_Balances", 0), moved.get("MR_Ledger", 0)
    text = f"{a} becomes {b}" + (f"; {n_bal} balance(s) and {n_led} ledger row(s) move with it." if n_bal or n_led else ".")
    return {"upserts": ups, "deletes": dels,
            "summary": {"from": {"event_id": oe, "unit_id": ou or None, "label": a},
                        "to": {"event_id": ne, "unit_id": nu or None, "label": b},
                        "balances": n_bal, "ledger": n_led, "rate_history": moved.get("Rate_History", 0),
                        "kept": bool(others), "text": text}}


@router.post("/db/components/sync")
def db_components_sync(reload: bool = True):
    """Fill / align Components from Fleet and Unit_Movements now (also runs after every Fleet,
    installation, Components or thrust-map edit)."""
    ctx = _ctx()
    return _after_edit(ctx, {"ok": True, **sync_components(ctx)}, reload)


@router.delete("/db/table/{sheet}/row")
def db_row_delete(sheet: str, body: dict = Body(...), reload: bool = True):
    ctx = _ctx()
    if body.get("key") is None:
        raise HTTPException(400, 'body {"key": {...}} is required.')
    return _after_edit(ctx, _run(get_store().table_delete, ctx, sheet, body["key"]), reload)


# ───────────────────────── /documents ─────────────────────────
def _session_docs(ctx) -> dict:
    return _bucket(ctx).setdefault("docs", {})


def _public(d: dict, stored: bool) -> dict:
    return {**{k: v for k, v in d.items() if not k.startswith("_")}, "stored": stored}


def _int_or_none(v, name):
    if v in (None, ""):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{name} must be a number.")


def _workbook_for(ctx, stored: bool) -> dict:
    ds = _session_ds(ctx)
    if ds is not None:
        return dict(ds.sheets)
    if stored:
        try:
            return get_store().load_workbook(ctx)
        except StoreError:
            return {}
    return {}


def _cashflows(ctx):
    """COMPUTED cash flows of the session workbook (ledger actuals ignored), or None."""
    ds = _session_ds(ctx)
    if ds is None or not _H.get("finance"):
        return None
    try:
        res = _H["finance"]()
        if res is None or not res.active:
            return None
        if getattr(res.model, "ledger", None):
            from fleet_erp.financial import engine as fin_engine
            return fin_engine.run_full(ds, _bucket(ctx).get("proj"), use_ledger=False).lines
        return res.lines
    except Exception:
        return None


def _reconcile(ctx, lines: list[dict], wb: dict) -> dict:
    """Track A's reconcile() for one invoice's lines. {rows, flags, differences}."""
    if not lines:
        return {"rows": [], "flags": [], "differences": []}
    try:
        from fleet_erp.financial import engine as fin_engine
        from fleet_erp.financial import reconcile as rec
    except ImportError:
        return {"rows": [], "flags": [], "differences": [], "error": "reconciliation not available"}
    cf = _cashflows(ctx)
    if cf is None:
        cf = fin_engine.empty_lines()
    try:
        out = rec.reconcile(pd.DataFrame(lines), cf, lease_events=wb.get("Lease_Events"), leases=wb.get("Leases"))
    except Exception as e:
        return {"rows": [], "flags": [], "differences": [], "error": f"reconciliation failed: {e}"}
    out = json.loads(json.dumps(out, default=str))
    rows = out.get("rows") or []
    return {"rows": rows, "flags": out.get("flags") or [], "summary": out.get("summary"),
            "differences": [r for r in rows if r.get("flagged")]}


def _is_readable(d: dict) -> bool:
    ct = (d.get("content_type") or "").lower()
    return d.get("kind") == "Invoice" and (ct in ("application/pdf", "image/png", "image/jpeg", "image/webp")
                                           or str(d.get("file_name") or "").lower().endswith(".pdf"))


def _process_invoice(ctx, d: dict, data: bytes, stored: bool, candidates: list | None = None,
                     assign=None) -> dict:
    """Read (AI) → allocate → store as pending_approval lines (database mode) → reconcile.
    Nothing reaches the calculations before approval. Invoice Controlling passes the lease's rate
    ``candidates`` (given to the model) and ``assign(lines, invoice, extraction)`` (its rate matching) in place
    of the asset / lease allocation; it gets the assigned lines back (no reconciliation)."""
    from fleet_erp.store import extract, invoices
    try:
        ex = extract.extract_invoice_lines(data, d.get("content_type") or "", d.get("file_name") or "",
                                           _hints(ctx), **({"candidates": candidates} if candidates else {}))
    except (extract.ExtractionUnavailable, extract.ExtractionFailed) as e:
        # reading is over (it failed): move off "uploaded" so the UI stops polling; the
        # lines can be typed in and saved with POST /documents/{id}/lines
        fields = {"status": "read", "extraction_status": "failed"}
        if stored:
            _run(get_store().doc_update, ctx, d["doc_id"], fields)
        else:
            d.update(fields)
        return {"lines": [], "reconciliation": None, "extraction_error": str(e),
                "extraction_status_code": e.status}
    wb = _workbook_for(ctx, stored)
    header = {"invoice_no": ex.get("invoice_no"), "invoice_date": ex.get("invoice_date"),
              "lessor": ex.get("issuer"), "currency": ex.get("currency"),
              "total_amount": round(sum(float(x.get("Amount") or 0) for x in ex["lines"]), 2),
              "extraction_status": "extracted"}
    lines = (assign(ex["lines"], {**d, **header}, ex) if assign is not None
             else invoices.allocate(ex["lines"], {**d, **header}, wb))
    for ln in lines:
        ln["Doc_ID"] = d["doc_id"]
    if stored:
        _run(get_store().save_invoice_lines, ctx, d["doc_id"], lines, header)
    else:
        d.update({k: v for k, v in header.items() if v not in (None, "")})
        d.update({"status": "read", "extraction_status": "extracted", "_lines": lines})
    if assign is not None:
        return {"lines": lines, "warnings": ex.get("warnings", []), "model": ex.get("model"),
                **{k: header[k] for k in ("invoice_no", "invoice_date", "lessor", "currency", "total_amount")}}
    rec = _reconcile(ctx, lines, wb)
    return {"lines": invoices.enrich(lines, rec["rows"], wb), "reconciliation": rec,
            "warnings": ex.get("warnings", []),
            "model": ex.get("model"), **{k: header[k] for k in ("invoice_no", "invoice_date", "lessor",
                                                                 "currency", "total_amount")}}


@router.post("/documents")
async def documents_upload(file: UploadFile = File(...), kind: str = Form("Invoice"),
                           lease_id: str = Form(""), asset_id: str = Form(""),
                           year: str = Form(""), month: str = Form(""), notes: str = Form(""),
                           auto_read: bool = Form(True)):
    """Upload a document. Invoices (PDF/image) are read, allocated and reconciled at once."""
    ctx = _ctx()
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    if len(data) > _MAX_DOC_BYTES:
        raise HTTPException(413, "File too large (max 25 MB).")
    meta = {"kind": kind, "lease_id": lease_id.strip(), "asset_id": asset_id.strip(),
            "year": _int_or_none(year, "year"), "month": _int_or_none(month, "month"),
            "notes": notes.strip()}
    if meta["month"] is not None and not 1 <= meta["month"] <= 12:
        raise HTTPException(400, "month must be 1–12.")
    store = get_store()
    stored = _run(store.has_database, ctx)
    if stored:
        doc = _run(store.doc_put, ctx, data, file.filename or "document", file.content_type or "", meta)
    else:
        k = str(kind or "Other").strip().title()
        if k not in schema.DOCUMENT_KINDS:
            raise HTTPException(400, f"kind must be one of {', '.join(schema.DOCUMENT_KINDS)}.")
        doc = {"doc_id": str(uuid.uuid4()), "kind": k, "file_path": None,
               "file_name": file.filename or "document", "content_type": file.content_type or "",
               "size_bytes": len(data), "lease_id": meta["lease_id"] or None,
               "asset_id": meta["asset_id"] or None, "year": meta["year"], "month": meta["month"],
               "uploaded_at": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
               "extraction_status": "none", "status": "uploaded", "notes": meta["notes"] or None,
               "_bytes": data}
        _session_docs(ctx)[doc["doc_id"]] = doc
    out = {}
    if auto_read and _is_readable(doc):
        out = _process_invoice(ctx, doc, data, stored)
        if stored:
            doc = _run(store.doc_get, ctx, doc["doc_id"])
    return {**_public(doc, stored), **out}


@router.get("/documents")
def documents_list(kind: str | None = None, invoice_no: str | None = None, doc_type: str | None = None,
                   category: str | None = None, frm: str | None = Query(None, alias="from"), to: str | None = None,
                   status: str | None = None):
    """Every document (database + this session). Lease Manager → Documents tabs (plan §8): kind
    (Contract | Invoice | Statement | Other), invoice_no (contains), doc_type (invoice | credit_note |
    debit_note), category (rent | maintenance | claims), from / to (YYYY-MM, the months the invoice
    covers overlap), status (board status to_review | approved | approved_with_difference | rejected,
    or the stored status). Invoices carry doc_type, doc_type_label, refers_to, categories, month_from,
    month_to, board_status. No filter → the full list as before."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import extract
    from fleet_erp.store.schema import DOCUMENT_KINDS
    ctx = _ctx()
    stored = [_public(d, True) for d in _run(get_store().doc_list, ctx)]
    docs = stored + [_public(d, False) for d in _session_docs(ctx).values()]
    kinds = {k.lower(): k for k in DOCUMENT_KINDS}
    if kind not in (None, "") and str(kind).strip().lower() not in kinds:
        raise HTTPException(400, "kind must be " + ", ".join(DOCUMENT_KINDS) + ".")
    if doc_type not in (None, "") and str(doc_type).strip().lower() not in ic.DOC_TYPES:
        raise HTTPException(400, "doc_type must be invoice, credit_note or debit_note.")
    f = extract.validate_search({"category": category, "from": frm, "to": to, "status": status,
                                 "invoice_no": invoice_no})
    if str(status or "").strip().lower() == "awaiting_invoice":
        raise HTTPException(400, _AWAITING_HINT)
    for k, v in (("category", category), ("from", frm), ("to", to), ("status", status)):
        if v not in (None, "") and f.get(k) is None:
            raise HTTPException(400, f"Invalid {k}: {v}.")
    f["doc_type"] = str(doc_type).strip().lower() if doc_type else None
    try:
        lines, _d = _ic_lines(ctx)
    except HTTPException:
        lines = []
    for d in _session_docs(ctx).values():
        lines = lines + [dict(x, Doc_ID=d["doc_id"]) for x in d.get("_lines") or []]
    inv_rows = {r["doc_id"]: r for r in ic.invoice_list({d["doc_id"]: d for d in docs}, lines, _session_ds(ctx),
                                                        {k: None for k in f})}
    keep = {r["doc_id"] for r in ic.invoice_list({d["doc_id"]: d for d in docs}, lines, _session_ds(ctx), f)}
    filt = any(v not in (None, "") for v in f.values())
    out = []
    for d in docs:
        r = inv_rows.get(d["doc_id"])
        if r is not None:
            d = {**d, **{k: r[k] for k in ("doc_type", "doc_type_label", "refers_to", "categories", "month_from",
                                          "month_to", "board_status")}}
        if kind and (d.get("kind") or "Invoice").lower() != str(kind).strip().lower():
            continue
        if filt and d["doc_id"] not in keep:
            continue
        out.append(d)
    return out


def _doc(ctx, doc_id: str) -> tuple[dict, bool]:
    sd = _session_docs(ctx).get(doc_id)
    if sd is not None:
        return sd, False
    store = get_store()
    if not _run(store.has_database, ctx):
        raise HTTPException(404, "Document not found.")
    return _run(store.doc_get, ctx, doc_id), True


def _doc_bytes(ctx, doc_id: str) -> tuple[bytes, dict, bool]:
    d, stored = _doc(ctx, doc_id)
    if not stored:
        return d["_bytes"], d, False
    data, d = _run(get_store().doc_file, ctx, doc_id)
    return data, d, True


@router.get("/documents/{doc_id}/file")
def documents_file(doc_id: str):
    ctx = _ctx()
    data, d, _ = _doc_bytes(ctx, doc_id)
    name = (d.get("file_name") or "document").replace('"', "")
    return StreamingResponse(io.BytesIO(data), media_type=d.get("content_type") or "application/octet-stream",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/documents/{doc_id}")
def documents_delete(doc_id: str):
    ctx = _ctx()
    if _session_docs(ctx).pop(doc_id, None) is not None:
        return {"ok": True}
    _doc(ctx, doc_id)
    return _run(get_store().doc_delete, ctx, doc_id)


def _hints(ctx) -> dict:
    ds = _session_ds(ctx)
    if ds is None:
        return {}
    out = {}
    try:
        for sheet, cols, key in (("Leases", ("Lease_ID", "Asset_ID", "Asset_Type", "Lessor", "Currency"), "leases"),
                                 ("Lease_Events", ("Lease_ID", "Event_ID", "Unit_ID", "Payment_Type", "Basis"),
                                  "lease_events"),
                                 ("Fleet", ("Tail", "MSN", "LHENG_ESN", "RHENG_ESN", "APU_SN"), "fleet")):
            df = ds.get(sheet)
            if df is not None and not df.empty:
                out[key] = df[[c for c in cols if c in df.columns]].astype(str).drop_duplicates() \
                    .head(400).to_dict("records")
    except Exception:
        pass
    return out


@router.post("/documents/{doc_id}/extract")
def documents_extract(doc_id: str):
    """(Re-)read an invoice: extract → allocate → (database mode) pending_approval lines →
    reconcile. 503 with a clear message when no ANTHROPIC_API_KEY is configured."""
    ctx = _ctx()
    data, d, stored = _doc_bytes(ctx, doc_id)
    if d.get("status") in schema.APPROVED_STATUSES:
        raise HTTPException(409, "This invoice is already approved.")
    out = _process_invoice(ctx, d, data, stored)
    if out.get("extraction_error"):
        raise HTTPException(out["extraction_status_code"], out["extraction_error"])
    return {"doc_id": d["doc_id"], "saved": stored, **out}


def _doc_lines(ctx, doc_id) -> tuple[list[dict], dict, bool]:
    d, stored = _doc(ctx, doc_id)
    if not stored:
        return list(d.get("_lines") or []), d, False
    return _run(get_store().invoice_lines, ctx, doc_id), d, True


@router.get("/documents/{doc_id}/lines")
def documents_lines_get(doc_id: str):
    ctx = _ctx()
    from fleet_erp.store import invoices
    lines, d, stored = _doc_lines(ctx, doc_id)
    wb = _workbook_for(ctx, stored)
    rec = _reconcile(ctx, lines, wb)
    return {"doc_id": d["doc_id"], "status": d.get("status"),
            "lines": invoices.enrich(lines, rec["rows"], wb), "reconciliation": rec}


@router.post("/documents/{doc_id}/lines")
def documents_lines(doc_id: str, body: dict = Body(...), reload: bool = False):
    """Save reviewed / re-allocated lines (Approved stays FALSE until approval)."""
    ctx = _ctx()
    lines = body.get("lines")
    if not isinstance(lines, list) or not all(isinstance(x, dict) for x in lines):
        raise HTTPException(400, "lines must be a list of objects.")
    d, stored = _doc(ctx, doc_id)
    for ln in lines:
        ln["Doc_ID"] = d["doc_id"]
        if ln.get("Lease_ID") and ln.get("Allocation") == "unallocated":
            ln["Allocation"] = "allocated"           # the user picked it
    if not stored:
        if d.get("status") in schema.APPROVED_STATUSES:
            raise HTTPException(409, "This invoice is already approved.")
        d["_lines"] = lines
        d["status"] = "read"
        return {"ok": True, "stored": False, "lines": len(lines),
                "reconciliation": _reconcile(ctx, lines, _workbook_for(ctx, False))}
    out = _run(get_store().save_invoice_lines, ctx, doc_id, lines)
    out["reconciliation"] = _reconcile(ctx, _run(get_store().invoice_lines, ctx, doc_id), _workbook_for(ctx, True))
    return _after_edit(ctx, out, reload)


def _approval(ctx, doc_id, post_to_ledger: bool, apply: bool, acknowledge: bool = False) -> dict:
    d, stored = _doc(ctx, doc_id)
    if not stored:
        raise HTTPException(409, "no database: invoices can only be approved in database mode")
    lines = _run(get_store().invoice_lines, ctx, doc_id)
    rec = _reconcile(ctx, lines, _workbook_for(ctx, True))
    out = _run(get_store().approve_invoice, ctx, doc_id, post_to_ledger, apply, rec["differences"],
               acknowledge, _cashflows(ctx))
    out["reconciliation"] = rec
    return out


@router.get("/documents/{doc_id}/approval-preview")
def documents_approval_preview(doc_id: str, post_to_ledger: bool = True):
    """What approving would change (MR_Ledger rows + MR balance change per component);
    nothing is applied. Utilisation is never changed by an invoice."""
    return _approval(_ctx(), doc_id, post_to_ledger, apply=False)


@router.post("/documents/{doc_id}/approve")
def documents_approve(doc_id: str, body: dict | None = Body(default=None), reload: bool = True):
    ctx = _ctx()
    body = body or {}
    out = _approval(ctx, doc_id, bool(body.get("post_to_ledger", True)), apply=True,
                    acknowledge=bool(body.get("acknowledge_differences", False)))
    return _after_edit(ctx, out, reload)


@router.post("/documents/{doc_id}/reject")
def documents_reject(doc_id: str, body: dict | None = Body(default=None)):
    ctx = _ctx()
    reason = str((body or {}).get("reason") or "").strip()
    d, stored = _doc(ctx, doc_id)
    if stored:
        return _run(get_store().reject_invoice, ctx, doc_id, reason)
    if not reason:
        raise HTTPException(400, "A reason is required to reject an invoice.")
    d.update({"status": "rejected", "reject_reason": reason})
    return {"ok": True, "status": "rejected", "doc_id": d["doc_id"], "stored": False}


# ───────────────────────── /db/invoice-control (Lease Manager → Invoice Controlling) ─────────────────────────
# cashflow_by_asset.md §9. Reuses the documents pipeline: doc_put → _process_invoice (extract.py with
# the lease's rate candidates) → save_invoice_lines; decisions post to MR_Ledger like approve_invoice.
_AWAITING_HINT = ("status awaiting_invoice is a board cell status (a month with no invoice yet), not an invoice: "
                  "open Invoice Controlling to see the awaiting months.")


def _ic_month(v, name="month"):
    """A month typed by the user (YYYY-MM, "Oct 2026", "10/2026", "Oct-26"); anything ambiguous → 400."""
    from fleet_erp.financial import invoice_control as ic
    if v in (None, ""):
        return None
    try:
        return ic.parse_month(v)
    except ValueError:
        raise HTTPException(400, f"{name}: '{v}' is not a month — " + ic.MONTH_HELP.replace("month must", "use") + ".")


def _ic_category(v) -> str:
    from fleet_erp.financial import invoice_control as ic
    c = str(v or "maintenance").strip().lower()
    if c not in ic.CATEGORIES:
        raise HTTPException(400, "category must be rent, maintenance or claims.")
    return c


def _ic_control(ctx, lease_id: str):
    """Estimates of one lease from the opened data (404 when the lease is unknown; an idle control
    when there are no finance sheets)."""
    from fleet_erp.financial import invoice_control as ic
    auto_open(ctx)
    b = _bucket(ctx)
    ds = b.get("ds")
    c = ic.Control(ds, b.get("proj"), lease_id)
    if c.lease is None and ds is not None:
        le = ds.get("Leases")
        if le is not None and not le.empty and "Lease_ID" in le.columns:
            raise HTTPException(404, f"Lease {lease_id} not found.")
    return c


def _ic_lines(ctx) -> tuple[list[dict], dict]:
    """(every invoice line, {doc_id: document}) — the database, else the opened workbook."""
    store = get_store()
    if _run(store.has_database, ctx):
        docs = {d["doc_id"]: d for d in _run(store.doc_list, ctx)}
        return _run(store.all_invoice_lines, ctx), docs
    ds = _session_ds(ctx)
    inv = ds.get("Invoice_Lines") if ds is not None else None
    if inv is None or inv.empty:
        return [], {}
    return json.loads(inv.to_json(orient="records", date_format="iso")), {}


def _ic_need_db(ctx):
    if not _run(get_store().has_database, ctx):
        raise HTTPException(409, "no database: Invoice Controlling saves invoices in the database — "
                                 "save or open it first.")


def _ic_doc_lines(ctx, lease_id: str, doc_id: str) -> tuple[dict, list[dict]]:
    store = get_store()
    d = _run(store.doc_get, ctx, str(doc_id))
    lines = _run(store.invoice_lines, ctx, d["doc_id"])
    if (d.get("lease_id") or "") != lease_id and not any(str(x.get("Lease_ID") or "") == lease_id for x in lines):
        raise HTTPException(404, f"Invoice {doc_id} is not on lease {lease_id}.")
    return d, lines


def _ic_view(c, lines: list[dict], docs: dict, all_lines: list[dict] | None = None) -> list[dict]:
    """Line views + the grid cell + the line's role among the documents of that cell (plan §8: original,
    credit_note, debit_note, possible_duplicate, additional, replacement, replaced, rejected)."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import invoices
    ok = c is not None and c.ok
    pool = all_lines if all_lines is not None else lines
    rl = ic.line_roles(c, pool, docs) if ok else {}
    out = []
    for ln in lines:
        k = ic.cell_key(ln, c) if ok else None
        r = rl.get((str(ln.get("Doc_ID") or ""), invoices.line_no(ln))) or {}
        chk = ic.line_checks(c, ln, pool, docs) if ok and invoices.line_state(ln) == "pending" else []
        out.append({**ic.line_view(ln, docs), "doc_type": ic.doc_type_of(ln), "role": r.get("role"),
                    "role_note": r.get("why"), "category": ic.line_category(ln) or (
                        "other" if (str(ln.get("Line_Type") or "Other") == "Other") else None),
                    "split_from": invoices._s(ln.get("Split_From")) or None,
                    "decision_note": invoices._s(ln.get("Decision_Note")) or None,
                    "checks": chk, "needs": _needs(chk),
                    "cell": {"category": k[0], "month": k[1], "rate_label": k[2]} if k else None})
    return out


def _needs(checks: list[dict]) -> str | None:
    """What approving the line takes: "blocked" | "approve_over_limit" | "confirm" | None."""
    open_ = [x for x in checks if not x.get("confirmed")]
    if any(x["severity"] == "blocking" for x in open_):
        return "blocked"
    if any(x["needs"] == "approve_over_limit" for x in open_):
        return "approve_over_limit"
    return "confirm" if open_ else None


def _ic_known(ctx) -> dict:
    """{invoice_no (lower): {lease_id, month}} of the invoices already uploaded (a note refers to one)."""
    from fleet_erp.financial import invoice_control as ic
    lines, docs = _ic_lines(ctx)
    out: dict = {}
    for did, d in docs.items():
        no = str(d.get("invoice_no") or "").strip().lower()
        if not no:
            continue
        lns = [x for x in lines if str(x.get("Doc_ID") or "") == did]
        lid = d.get("lease_id") or next((str(x["Lease_ID"]) for x in lns if x.get("Lease_ID")), None)
        ms = sorted({ic.line_month(x) for x in lns} - {None})
        if lid:
            out.setdefault(no, {"lease_id": lid, "month": ms[0] if ms else ic._month_of_doc(d), "doc_id": did})
    return out


@router.get("/db/invoice-control/invoices")
def invoice_control_invoices(category: str | None = None, lease_id: str | None = None, asset: str | None = None,
                             lessor: str | None = None, frm: str | None = Query(None, alias="from"),
                             to: str | None = None, status: str | None = None, min_amount: float | None = None,
                             max_amount: float | None = None, invoice_no: str | None = None,
                             text: str | None = None, doc_type: str | None = None):
    """All invoices across leases, newest first: {invoices: [...], total, filters}. Filters: category
    (rent | maintenance | claims), lease_id, asset, lessor, from / to (YYYY-MM, months overlap), status
    (to_review | approved | approved_with_difference | rejected), min / max_amount (|total|),
    invoice_no, text (every word in the invoice or its lines), doc_type (invoice | credit_note |
    debit_note)."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import extract
    ctx = _ctx()
    raw = {"category": category, "lease_id": lease_id, "asset": asset, "lessor": lessor, "from": frm, "to": to,
           "status": status, "min_amount": min_amount, "max_amount": max_amount, "invoice_no": invoice_no,
           "text": text}
    if str(status or "").strip().lower() == "awaiting_invoice":
        raise HTTPException(400, _AWAITING_HINT)
    f = extract.validate_search(raw)
    bad = [k for k, v in raw.items() if v not in (None, "") and f[k] is None]
    if doc_type not in (None, "") and str(doc_type).strip().lower() not in ic.DOC_TYPES:
        bad.append("doc_type")
    if bad:
        raise HTTPException(400, f"invalid filter value: {', '.join(bad)}.")
    f["doc_type"] = str(doc_type).strip().lower() if doc_type else None
    auto_open(ctx)
    lines, docs = _ic_lines(ctx)
    docs = dict(docs)
    for d in _session_docs(ctx).values():
        docs[d["doc_id"]] = _public(d, False)
        lines += [dict(x, Doc_ID=d["doc_id"]) for x in d.get("_lines") or []]
    rows = ic.invoice_list(docs, lines, _session_ds(ctx), f)
    return json.loads(json.dumps({"invoices": rows, "total": len(rows), "filters": f}, default=str))


@router.get("/db/invoice-control/close-estimates")
def invoice_control_close_estimates(month: str | None = None, format: str | None = None, today: str | None = None):
    """Estimates for close: every rent / maintenance reserve / claim of the month (default: the month
    closing next) without an approved invoice, across all leases — {month, close_date, lines, totals};
    format=xlsx | csv exports it with the screen's labels."""
    from fleet_erp.financial import accounting_close as ac
    ctx = _ctx()
    auto_open(ctx)
    ds = _session_ds(ctx)
    t = today or pd.Timestamp.now().strftime("%Y-%m-%d")
    if pd.isna(pd.to_datetime(t, errors="coerce")):
        raise HTTPException(400, "today must be YYYY-MM-DD.")
    m = _ic_month(month) or ac.month_closing_next(t, ds)
    lines, docs = _ic_lines(ctx)
    res = json.loads(json.dumps(ac.close_estimates(ds, _bucket(ctx).get("proj"), m, lines, docs), default=str))
    fmt = (format or "").lower()
    if not fmt:
        return res
    if fmt not in ("xlsx", "csv"):
        raise HTTPException(400, "format must be xlsx or csv.")
    name = f"estimates_for_close_{res['month'][:7] if res['month'] else ''}"
    if fmt == "csv":
        return StreamingResponse(io.BytesIO(ac.export_csv(res).encode("utf-8")), media_type="text/csv",
                                 headers={"Content-Disposition": f"attachment; filename={name}.csv"})
    return StreamingResponse(io.BytesIO(ac.export_xlsx(res)), media_type=_XLSX,
                             headers={"Content-Disposition": f"attachment; filename={name}.xlsx"})


@router.get("/db/invoice-control/inbox")
def invoice_control_inbox():
    """Invoices waiting for a lease: {invoices: [invoice row + lease_candidates, lease_reason], total}.
    Choose one with POST /db/invoice-control/documents/{doc_id}/lease."""
    ctx = _ctx()
    if not _run(get_store().has_database, ctx):
        return {"invoices": [], "total": 0}
    auto_open(ctx)
    rows = _inbox(ctx)
    return json.loads(json.dumps({"invoices": rows, "total": len(rows)}, default=str))


@router.get("/db/invoice-control/{lease_id}")
def invoice_control_grid(lease_id: str, category: str = "maintenance",
                         frm: str | None = Query(None, alias="from"), to: str | None = None):
    """Invoice Controlling grid of one lease: {lease_id, category, idle, asset_id, currency,
    status_month, threshold, columns, rows: [{month, cells: {rate_label: cell}, totals}],
    other_lines, documents, issues}. Estimates never include invoiced amounts."""
    from fleet_erp.financial import invoice_control as ic
    ctx = _ctx()
    cat = _ic_category(category)
    a, b = _ic_month(frm, "from"), _ic_month(to, "to")
    c = _ic_control(ctx, lease_id)
    lines, docs = _ic_lines(ctx)
    return json.loads(json.dumps(ic.grid(c, cat, lines, docs, a, b), default=str))


_IC_NOTE = "Invoice Controlling"


def _doc_category(d: dict) -> str | None:
    from fleet_erp.financial import invoice_control as ic
    return ic.doc_meta(d)["category"]


def _ic_response(ctx, c, doc_id: str, lines: list[dict], cat, m, extra: dict, resolution: dict | None) -> dict:
    """Upload / set-lease answer: the invoice, its lines (match, confidence, grid cell) and the cells."""
    from fleet_erp.financial import invoice_control as ic
    store = get_store()
    doc = _run(store.doc_get, ctx, doc_id)
    all_lines, docs = _ic_lines(ctx)
    views = _ic_view(c, lines, docs, all_lines)
    res = {"doc_id": doc["doc_id"], "status": doc.get("status"), "category": cat, "month": ic._ymd(m),
           "file_name": doc.get("file_name"), "model": extra.get("model"), "warnings": extra.get("warnings") or [],
           **{k: extra.get(k) if extra.get(k) is not None else doc.get(k)
              for k in ("invoice_no", "invoice_date", "lessor", "currency", "total_amount")},
           "lease_id": c.lease_id if c is not None else None,
           "asset_id": c.lease["asset_id"] if c is not None else None,
           "doc_type": ic.doc_meta(doc)["doc_type"], "refers_to": ic.doc_meta(doc)["refers_to"],
           "needs_lease": c is None,
           "lease_candidates": (resolution or {}).get("candidates") or [],
           "lease_reason": (resolution or {}).get("reason"),
           "detected": extra.get("detected") or {},
           "lines": [{**v, "matched": (ln.get("match") or {}).get("rate_label") is not None,
                      "confidence": (ln.get("match") or {}).get("confidence", v["confidence"])}
                     for v, ln in zip(views, lines)],
           "cells": ic.cells_for(c, lines, all_lines, docs) if c is not None else []}
    return json.loads(json.dumps(res, default=str))


def _ic_ingest(ctx, data: bytes, file_name: str, content_type: str, lease_hint: str = "", month=None,
               category: str | None = None) -> dict:
    """Store → read (AI, with rate candidates) → find the lease (given, else from the asset + month the
    invoice names) → match each line to a rate → pending lines. 503 / 502 when reading fails (the
    document is not kept)."""
    from fleet_erp.financial import invoice_control as ic
    if not data:
        raise HTTPException(400, "Empty file.")
    if len(data) > _MAX_DOC_BYTES:
        raise HTTPException(413, "File too large (max 25 MB).")
    _ic_need_db(ctx)
    auto_open(ctx)
    m = month
    b = _bucket(ctx)
    ds = b.get("ds")
    c = None
    if lease_hint:
        c = _ic_control(ctx, lease_hint)
        if not c.ok:
            raise HTTPException(409, f"Lease {lease_hint}: no rates or rent to check an invoice against.")
    store = get_store()
    h = hashlib.sha256(data).hexdigest()[:32]
    same = _same_file(ctx, data, h)
    if same is not None:                               # identical file: never read (and paid for) twice
        when = pd.to_datetime(same.get("uploaded_at"), errors="coerce")
        on = f"{when.day} {when:%b %Y}" if not pd.isna(when) else "earlier"
        raise HTTPException(409, {"message": f"Already uploaded on {on} as "
                                             f"{same.get('invoice_no') or same.get('file_name')}.",
                                  "doc_id": same["doc_id"], "invoice_no": same.get("invoice_no"),
                                  "uploaded_at": same.get("uploaded_at"), "duplicate_file": True})
    meta = {"kind": "Invoice", "lease_id": lease_hint or "", "asset_id": c.lease["asset_id"] if c else "",
            "year": m.year if m is not None else None, "month": m.month if m is not None else None,
            "notes": ic.doc_notes(category, file_hash=h)}
    doc = _run(store.doc_put, ctx, data, file_name or "invoice", content_type or "", meta)
    if not _is_readable(doc):
        _run(store.doc_delete, ctx, doc["doc_id"])
        raise HTTPException(415, "Only PDF (or PNG/JPEG) invoices can be read.")
    st = {"c": c, "resolution": None, "category": category, "detected": {}}
    known = _ic_known(ctx)

    def assign(lines, invoice, ex):
        return _ic_allocate(ctx, st, lines, invoice, ex, m, category, known)

    cands = c.candidates(m) if c is not None else ic.global_candidates(ds, m)
    out = _process_invoice(ctx, doc, data, True, candidates=cands, assign=assign)
    if out.get("extraction_error"):
        _run(store.doc_delete, ctx, doc["doc_id"])          # nothing kept: upload again, or enter it by hand
        raise HTTPException(out["extraction_status_code"],
                            out["extraction_error"] + " — or enter the lines by hand "
                                                      "(POST /db/invoice-control/documents/manual).")
    return _ic_finish(ctx, st, doc, out, lease_hint, m, meta["notes"], h)


def _same_file(ctx, data: bytes, h: str) -> dict | None:
    """An invoice already uploaded with exactly these bytes (content hash in its Notes; older uploads of
    the same size are hashed from their stored file)."""
    from fleet_erp.financial import invoice_control as ic
    store = get_store()
    for d in _run(store.doc_list, ctx):
        if (d.get("kind") or "Invoice") != "Invoice":
            continue
        dh = ic.doc_meta(d)["hash"]
        if dh:
            if dh == h:
                return d
            continue
        if d.get("size_bytes") == len(data) and not ic.doc_meta(d)["manual"]:
            try:
                raw, _ = store.doc_file(ctx, d["doc_id"])
            except StoreError:
                continue
            if hashlib.sha256(raw).hexdigest()[:32] == h:
                return d
    return None


def _ic_allocate(ctx, st: dict, lines: list[dict], invoice: dict, ex: dict, m, category, known: dict) -> list[dict]:
    """The lines read (or typed) → tagged (doc type / category), the lease found (given, the invoice a
    note refers to, else the asset + month) and each line matched to a rate. ``st`` collects c,
    resolution, category, detected, month."""
    from fleet_erp.financial import invoice_control as ic
    b = _bucket(ctx)
    ds = b.get("ds")
    cat = category or ex.get("category")
    st["category"] = cat
    st["detected"] = {"lessor": ex.get("issuer"), "asset_ref": ex.get("asset_ref"),
                      "lease_id": ex.get("lease_id"), "category": ex.get("category"),
                      "doc_type": ex.get("doc_type") or "invoice",
                      "refers_to_invoice_no": ex.get("refers_to_invoice_no")}
    lines = ic.tag_lines(lines, cat, ex.get("doc_type"), ex.get("refers_to_invoice_no"))
    cc = st["c"]
    if cc is None:
        res = ic.resolve_lease(ds, st["detected"], lines, m, known=known)
        st["resolution"] = {k: v for k, v in res.items() if k != "month"}
        if res["lease_id"]:
            cc = ic.Control(ds, b.get("proj"), res["lease_id"])
            cc = cc if cc.ok else None
            st["c"] = cc
        if m is None and res.get("month") is not None:        # a note inherits its invoice's month
            m = res["month"]
    else:
        st["resolution"] = {"lease_id": cc.lease_id, "reason": "lease given",
                            "candidates": [{"lease_id": cc.lease_id, "asset": cc.lease["asset_id"],
                                            "label": ic._lease_label(cc.lease)}]}
    st["month"] = m
    if cc is None:
        return ic.unassigned_lines(lines, m, invoice.get("invoice_date"))
    return ic.match_lines(lines, cc, m, invoice.get("invoice_date"))


def _ic_finish(ctx, st: dict, doc: dict, out: dict, lease_hint: str, m, old_notes: str, h: str | None,
               manual: bool = False) -> dict:
    from fleet_erp.financial import invoice_control as ic
    store = get_store()
    c = st["c"]
    fields = {}
    if c is not None and not lease_hint:
        fields.update({"lease_id": c.lease_id, "asset_id": c.lease["asset_id"]})
    det = st["detected"]
    notes = ic.doc_notes(st["category"], det.get("doc_type"), det.get("refers_to_invoice_no"), h, manual)
    if notes != old_notes:
        fields["notes"] = notes
    m = st.get("month", m)
    if m is not None and not doc.get("year"):
        fields.update({"year": m.year, "month": m.month})
    if fields:
        _run(store.doc_update, ctx, doc["doc_id"], fields)
    return _ic_response(ctx, c, doc["doc_id"], out["lines"], st["category"], m,
                        {**out, "detected": st["detected"]}, st["resolution"])


def _ic_opt_category(v):
    return _ic_category(v) if str(v or "").strip() else None


@router.post("/db/invoice-control/upload")
def invoice_control_upload_any(file: UploadFile = File(...), lease_id: str = Form(""), month: str = Form(""),
                               category: str = Form("")):
    """Upload an invoice from anywhere: the AI also detects lessor, asset, month(s) and category; the
    lease is found from the asset + month (``lease_id`` / ``month`` / ``category`` = optional hints).
    Not sure → ``needs_lease`` with ``lease_candidates``; then POST …/documents/{doc_id}/lease."""
    ctx = _ctx()
    return _ic_ingest(ctx, file.file.read(), file.filename, file.content_type, lease_id.strip(),
                      _ic_month(month), _ic_opt_category(category))


@router.post("/db/invoice-control/{lease_id}/upload")
def invoice_control_upload(lease_id: str, file: UploadFile = File(...), category: str = Form("maintenance"),
                           month: str = Form("")):
    """Upload a lessor invoice for this lease (the global upload with the lease given)."""
    ctx = _ctx()
    return _ic_ingest(ctx, file.file.read(), file.filename, file.content_type, lease_id,
                      _ic_month(month), _ic_category(category))


@router.post("/db/invoice-control/documents/{doc_id}/lease")
def invoice_control_set_lease(doc_id: str, body: dict = Body(...)):
    """The user picks the lease of an uploaded invoice: {lease_id, month?, category?} → its lines are
    matched to that lease's rates (no new AI call)."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import invoices
    ctx = _ctx()
    lease_id = str(body.get("lease_id") or "").strip()
    if not lease_id:
        raise HTTPException(400, "lease_id is required.")
    _ic_need_db(ctx)
    auto_open(ctx)
    c = _ic_control(ctx, lease_id)
    if not c.ok:
        raise HTTPException(409, f"Lease {lease_id}: no rates or rent to check an invoice against.")
    store = get_store()
    d = _run(store.doc_get, ctx, doc_id)
    lines = _run(store.invoice_lines, ctx, d["doc_id"])
    if any(invoices.line_state(x) == "approved" for x in lines):
        raise HTTPException(409, "Lines of this invoice are already approved.")
    m = _ic_month(body.get("month")) or ic._month_of_doc(d)
    meta = ic.doc_meta(d)
    cat = _ic_opt_category(body.get("category")) or meta["category"]
    if cat != meta["category"]:
        lines = ic.tag_lines(lines, cat, meta["doc_type"], meta["refers_to"])
    lines = ic.match_lines(lines, c, m, d.get("invoice_date"))
    _run(store.save_invoice_lines, ctx, d["doc_id"], lines)
    fields = {"lease_id": lease_id, "asset_id": c.lease["asset_id"],
              "notes": ic.doc_notes(cat, meta["doc_type"], meta["refers_to"], meta["hash"], meta["manual"])}
    _run(store.doc_update, ctx, d["doc_id"], fields)
    return _ic_response(ctx, c, d["doc_id"], lines, cat, m, {},
                        {"lease_id": lease_id, "reason": "lease chosen", "candidates": []})


@router.get("/db/invoice-control/documents/{doc_id}")
def invoice_control_document(doc_id: str):
    """Review screen of one invoice: {document, file_url, lease_id, asset_id, category, needs_lease,
    lease_candidates, lines (with their grid cell), cells (estimate, invoiced, difference, flag, why)}."""
    from fleet_erp.financial import invoice_control as ic
    ctx = _ctx()
    _ic_need_db(ctx)
    auto_open(ctx)
    store = get_store()
    d = _run(store.doc_get, ctx, doc_id)
    lines = _run(store.invoice_lines, ctx, d["doc_id"])
    lease_id = d.get("lease_id") or next((str(x["Lease_ID"]) for x in lines if x.get("Lease_ID")), None)
    c = None
    if lease_id:
        try:
            c = _ic_control(ctx, lease_id)
        except HTTPException:
            c = None
        c = c if c is not None and c.ok else None
    res = None if c is not None else ic.resolve_lease(_session_ds(ctx), {"lessor": d.get("lessor"),
                                                                        "asset_ref": d.get("asset_id")}, lines)
    all_lines, docs = _ic_lines(ctx)
    out = {"document": {**_public(d, True), "board_status": ic.BOARD_DOC_STATUS.get(d.get("status") or "",
                                                                                   d.get("status"))},
           "file_url": f"/db/invoice-control/documents/{d['doc_id']}/file",
           "lease_id": c.lease_id if c is not None else None,
           "asset_id": c.lease["asset_id"] if c is not None else None,
           "category": _doc_category(d), "needs_lease": c is None,
           "lease_candidates": (res or {}).get("candidates") or [],
           "lines": _ic_view(c, lines, docs, all_lines),
           "cells": ic.cells_for(c, lines, all_lines, docs) if c is not None else []}
    return json.loads(json.dumps(out, default=str))


@router.get("/db/invoice-control/documents/{doc_id}/file")
def invoice_control_document_file(doc_id: str):
    """The stored invoice file, inline (shown next to the review table)."""
    ctx = _ctx()
    data, d, _ = _doc_bytes(ctx, doc_id)
    name = (d.get("file_name") or "invoice").replace('"', "")
    return StreamingResponse(io.BytesIO(data), media_type=d.get("content_type") or "application/octet-stream",
                             headers={"Content-Disposition": f'inline; filename="{name}"'})


@router.post("/db/invoice-control/search/parse")
def invoice_control_search_parse(body: dict = Body(...)):
    """A description ("PRSV claims for SX-DVS in the first half of 2026") → the filters of GET
    /db/invoice-control/invoices (AI, structured output, validated) — never a query. 503 without the
    AI key."""
    from fleet_erp.store import extract
    ctx = _ctx()
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text is required.")
    ds = _session_ds(ctx)
    context = {}
    le = ds.get("Leases") if ds is not None else None
    if le is not None and not le.empty:
        context["leases"] = le[[c for c in ("Lease_ID", "Asset_ID", "Lessor") if c in le.columns]] \
            .astype(str).head(300).to_dict("records")
    try:
        out = extract.parse_invoice_search(text, context, pd.Timestamp.now().strftime("%Y-%m-%d"))
    except (extract.ExtractionUnavailable, extract.ExtractionFailed) as e:
        raise HTTPException(e.status, str(e))
    return {"filters": extract.validate_search(out.get("filters")), "model": out.get("model")}


def _learn_alias(ctx, desc: str, event_id) -> dict | None:
    """Remember the line's wording as another name of the event (Config 'Invoice_Alias: <wording>' =
    Event_ID), so the next invoice that words it so is matched by itself. Never fails the assign."""
    from fleet_erp.financial import invoice_control as ic
    key = ic.alias_key(desc)
    eid = str(event_id or "").strip()
    if not key or not eid:
        return None
    try:
        b = _bucket(ctx)
        ds = b.get("ds")
        if ic.learned_aliases(ds).get(key, "").upper() == eid.upper():
            return None
        row = {"Setting": f"{ic.ALIAS_PREFIX} {key}", "Value": eid,
               "Notes": f"Invoice wording '{desc}' taught as {eid}"}
        _run(get_store().upsert_records, ctx, {"Config": [row]}, "invoice wording taught")
        if ds is not None and hasattr(ds, "get"):           # the open data sees it at once
            import pandas as pd
            cfg = ds.get("Config")
            base = cfg if cfg is not None else pd.DataFrame(columns=["Setting", "Value", "Notes"])
            if "Setting" in base.columns:
                base = base[base["Setting"].astype(str).str.strip() != row["Setting"]]
            ds["Config"] = pd.concat([base, pd.DataFrame([row])], ignore_index=True)
        return {"wording": key, "event_id": eid}
    except Exception:
        return None


@router.post("/db/invoice-control/{lease_id}/assign")
def invoice_control_assign(lease_id: str, body: dict = Body(...)):
    """Assign one line to a rate (or "rent") and / or a month: {doc_id, line_no, rate_label?, month?,
    confirm?}. rate_label may be left out to change only the month (the line keeps its rate). An
    interest / fee line (category other) is never assigned to rent or reserves (422). The answer carries
    the line's ``checks`` (currency differs, amount implausible for the rate, unit mismatch, claim over
    the limit): approval then needs confirm = true (or approve_over_limit); confirm = true here confirms
    them at once."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import invoices
    ctx = _ctx()
    doc_id, n = str(body.get("doc_id") or "").strip(), str(body.get("line_no") or "").strip()
    label = str(body.get("rate_label") or "").strip()
    if not doc_id or not n:
        raise HTTPException(400, "doc_id and line_no are required.")
    m = _ic_month(body.get("month"))
    _ic_need_db(ctx)
    c = _ic_control(ctx, lease_id)
    d, lines = _ic_doc_lines(ctx, lease_id, doc_id)
    ln = next((x for x in lines if invoices.line_no(x) == invoices._s(n)), None)
    if ln is None:
        raise HTTPException(404, f"Line {n} not found on this invoice.")
    if not label:
        label = invoices._s(ln.get("Rate_Label")) or (ic.RENT if invoices._s(ln.get("Line_Type")) == "Rent" else "")
        if not label:
            raise HTTPException(400, "rate_label is required: the line has no rate yet.")
    col = c.column(label) if c.ok else None
    if col is None:
        raise HTTPException(400, f"Lease {lease_id} has no rate '{label}'.")
    desc = invoices._s(ln.get("Description")) or invoices._s(ln.get("Notes"))
    if ic.is_other_charge(desc):
        raise HTTPException(422, f"Line {n} is an other charge ('{desc}'): interest, fees and taxes never count as "
                                 "rent or maintenance reserves — leave it as other or reject it.")
    m = m or ic.line_month(ln)
    if m is None:
        raise HTTPException(400, "month is required (YYYY-MM): the line has none.")
    rent = col["rate_label"] == ic.RENT
    lt = invoices._s(ln.get("Line_Type")) or "Other"
    lt = "Rent" if rent else ("MR" if lt in ("Other", "Rent") else lt)
    cat = invoices._s(ln.get("Category")).lower()
    change = {"Line_No": ln.get("Line_No"), "Lease_ID": lease_id, "Line_Type": lt,
              "Event_ID": None if rent else col["event_id"], "Unit_ID": None if rent else col["unit_id"],
              "Rate_Label": col["rate_label"], "Year": m.year, "Month": m.month,
              "Allocation": "allocated", "Allocation_Confidence": 1.0, "Confirmed": None}
    if cat == "other" or (rent and cat):
        change["Category"] = (_doc_category(d) if not rent and _doc_category(d) in ("maintenance", "claims")
                              else None)
    if invoices.line_state(ln) == "rejected":
        change["Notes"] = None                              # assigned again → pending
    all_lines, docs = _ic_lines(ctx)
    key = (d["doc_id"], invoices.line_no(ln))
    after = [{**x, **change} if (str(x.get("Doc_ID")), invoices.line_no(x)) == key else x for x in all_lines]
    if body.get("confirm") is True:
        new_ln = next(x for x in after if (str(x.get("Doc_ID")), invoices.line_no(x)) == key)
        ids = [x["id"] for x in ic.line_checks(c, new_ln, after, docs) if x["needs"] == "confirm"]
        change["Confirmed"] = ",".join(ids) or None
        after = [{**x, "Confirmed": change["Confirmed"]} if (str(x.get("Doc_ID")), invoices.line_no(x)) == key
                 else x for x in after]
    flagged = {k[1] for k, f in ic.line_flags(c, after).items() if f and k[0] == d["doc_id"]}
    out = _run(get_store().update_invoice_lines, ctx, d["doc_id"], [change], flagged)
    learned = None if rent else _learn_alias(ctx, desc, col["event_id"])
    all_lines, docs = _ic_lines(ctx)
    new = next(x for x in all_lines if (str(x.get("Doc_ID")), invoices.line_no(x)) == key)
    view = _ic_view(c, [new], docs, all_lines)[0]
    res = {"doc_id": d["doc_id"], "status": out["status"], "line": view, "checks": view["checks"],
           "needs_confirmation": view["needs"] is not None, "cells": ic.cells_for(c, [new], all_lines, docs),
           "learned": learned}
    return json.loads(json.dumps(res, default=str))


def _reserve_balances(ctx, keys) -> dict:
    """{(lease, event, unit): balance} from the session's finance run, at its status month (as Reserves)."""
    out = {}
    try:
        res = _H["finance"]() if _H.get("finance") else None
        ll = getattr(res, "lines", None)
        if ll is None or ll.empty:
            return out
        at = getattr(getattr(res, "ctx", None), "as_of_month", None)
        bl = ll[ll["type"] == "MR_BALANCE"]
        if at is not None:
            bl = bl[pd.to_datetime(bl["month"]) <= at]
        for k in keys:
            g = bl[(bl["lease_id"].astype(str) == k[0]) & (bl["event_id"].astype(str) == k[1])]
            if k[2]:
                g = g[g["unit_id"].astype(str) == k[2]]
            if not g.empty:
                out[k] = round(float(g.sort_values("month").iloc[-1]["amount"]), 2)
    except Exception:
        return {}
    return out


@router.post("/db/invoice-control/{lease_id}/decide")
def invoice_control_decide(lease_id: str, body: dict = Body(...), reload: bool = True):
    """Approve / reject / reopen lines or a whole invoice: {doc_id, line_nos: [..] | "all", decision:
    approve | approve_over_limit | approve_additional | reject | reject_duplicate | reopen, reason?,
    confirm?}. Before approving, each line's checks run (claim guard SCHEMA §B5.12, currency, implausible
    assignment): a claim over the most claimable needs approve_over_limit + reason; currency / plausibility
    warnings need confirm = true; blocking checks always block. "all" skips such lines (``skipped``).
    reopen (reason required): approved lines back to review, their MR_Ledger postings taken back.
    ``balances`` = the reserve before / after from the finance run (signed)."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import invoices
    ctx = _ctx()
    doc_id = str(body.get("doc_id") or "").strip()
    if not doc_id:
        raise HTTPException(400, "doc_id is required.")
    line_nos = body.get("line_nos", "all")
    decision = str(body.get("decision") or "").strip().lower()
    reason = str(body.get("reason") or "").strip()
    confirm = body.get("confirm") is True
    if decision == "approve_over_limit" and not reason:
        raise HTTPException(400, "A reason is required to approve over the limit.")
    _ic_need_db(ctx)
    c = _ic_control(ctx, lease_id)
    d, _lines = _ic_doc_lines(ctx, lease_id, doc_id)
    all_lines, _docs = _ic_lines(ctx)
    flagged = ({k[1] for k, f in ic.line_flags(c, all_lines).items() if f and k[0] == d["doc_id"]}
               if c.ok else set())
    rl = ic.line_roles(c, all_lines, _docs) if c.ok else {}
    mine_r = {k[1]: v for k, v in rl.items() if k[0] == d["doc_id"]}
    dups = {n: v["why"] for n, v in mine_r.items() if v["role"] == "possible_duplicate"}
    repl = {n: v["replaced"] for n, v in mine_r.items() if v["replaced"]}
    holds, notes, confirmed = {}, {}, {}
    if decision in ("approve", "approve_additional", "approve_over_limit") and c.ok:
        for ln in _lines:
            if invoices.line_state(ln) != "pending":
                continue
            n = invoices.line_no(ln)
            chk = ic.line_checks(c, ln, all_lines, _docs)
            left = ic.open_checks(chk, decision, confirm)
            if left:
                holds[n] = {"message": left[0]["text"], "checks": left, "needs": _needs(left)}
                continue
            done = [x["id"] for x in chk if x["severity"] != "blocking" and not x.get("confirmed")]
            if done:
                confirmed[n] = ",".join(sorted(set(done) | ic._confirmed(ln)))
            if decision == "approve_over_limit" and any(x["needs"] == "approve_over_limit" for x in chk):
                notes[n] = f"Approved over limit: {reason}"
            elif done:
                notes[n] = "Confirmed: " + "; ".join(x["text"] for x in chk if x["id"] in done)
    store_decision = "approve" if decision == "approve_over_limit" else decision
    out = _run(get_store().decide_invoice_lines, ctx, d["doc_id"], line_nos, store_decision,
               reason, flagged, duplicates=dups, replaces=repl, holds=holds, notes=notes, confirmed=confirmed)
    keys = [(b["lease_id"], b["event_id"], b["unit_id"] or "") for b in out["balances"]]
    before = _reserve_balances(ctx, keys)
    all_lines, docs = _ic_lines(ctx)
    mine = [x for x in all_lines if str(x.get("Doc_ID")) == d["doc_id"]]
    decided = [x for x in mine if invoices.line_no(x) in set(out["line_nos"])]
    res = {"doc_id": d["doc_id"], "decision": decision, "status": out["status"],
           "line_nos": out["line_nos"], "lines": _ic_view(c, decided, docs, all_lines), "replaced": out.get("replaced", []),
           "skipped": out.get("skipped", []), "ledger": out["ledger"], "balances": out["balances"],
           "cells": ic.cells_for(c, decided, all_lines, docs) if c.ok else []}
    res = _after_edit(ctx, json.loads(json.dumps(res, default=str)), reload)
    after = _reserve_balances(ctx, keys) if reload else {}
    for bl in res["balances"]:
        k = (bl["lease_id"], bl["event_id"], bl["unit_id"] or "")
        if k in before:                                  # the finance run's balance (as Reserves), signed
            bl["before"] = before[k]
            bl["after"] = after.get(k, round(before[k] + bl["change"], 2))
            bl["source"] = "cash flow"
        else:
            bl["source"] = "ledger"
    return res


@router.post("/db/invoice-control/{lease_id}/split")
def invoice_control_split(lease_id: str, body: dict = Body(...)):
    """Split one combined line across rates (P2-2): {doc_id, line_no, parts: [{rate_label, amount,
    quantity?, month?}]} — at least two parts whose amounts add up to the line's; each part becomes its
    own line ("<n>-1", "<n>-2" …, Split_From = n), matched to its rate and decided on its own."""
    from fleet_erp.financial import invoice_control as ic
    from fleet_erp.store import invoices
    ctx = _ctx()
    doc_id, n = str(body.get("doc_id") or "").strip(), str(body.get("line_no") or "").strip()
    parts = body.get("parts")
    if not doc_id or not n or not isinstance(parts, list) or len(parts) < 2:
        raise HTTPException(400, "doc_id, line_no and at least two parts are required.")
    _ic_need_db(ctx)
    c = _ic_control(ctx, lease_id)
    if not c.ok:
        raise HTTPException(409, f"Lease {lease_id}: no rates or rent to check an invoice against.")
    d, lines = _ic_doc_lines(ctx, lease_id, doc_id)
    ln = next((x for x in lines if invoices.line_no(x) == invoices._s(n)), None)
    if ln is None:
        raise HTTPException(404, f"Line {n} not found on this invoice.")
    amt = invoices._s(ln.get("Amount"))
    try:
        total = float(amt)
    except ValueError:
        raise HTTPException(400, f"Line {n} has no amount to split.")
    sign = -1.0 if total < 0 else 1.0
    new, got = [], 0.0
    base_m = ic.line_month(ln)
    for i, p in enumerate(parts, start=1):
        if not isinstance(p, dict):
            raise HTTPException(400, "each part must be {rate_label, amount, quantity?}.")
        lab = str(p.get("rate_label") or "").strip()
        col = c.column(lab) if lab else None
        if col is None:
            raise HTTPException(400, f"Part {i}: lease {lease_id} has no rate '{lab}'.")
        try:
            a = abs(float(p.get("amount")))
        except (TypeError, ValueError):
            raise HTTPException(400, f"Part {i}: amount must be a number.")
        q = p.get("quantity")
        try:
            q = float(q) if q not in (None, "") else None
        except (TypeError, ValueError):
            raise HTTPException(400, f"Part {i}: quantity must be a number.")
        m = _ic_month(p.get("month")) or base_m
        if m is None:
            raise HTTPException(400, f"Part {i}: month is required (the line has none).")
        got += a
        rent = col["rate_label"] == ic.RENT
        lt = invoices._s(ln.get("Line_Type")) or "MR"
        lt = "Rent" if rent else ("MR" if lt in ("Other", "Rent") else lt)
        new.append({**{k: v for k, v in ln.items() if k not in ("row_no",)},
                    "Line_No": f"{n}-{i}", "Split_From": n, "Line_Type": lt, "Lease_ID": lease_id,
                    "Event_ID": None if rent else col["event_id"], "Unit_ID": None if rent else col["unit_id"],
                    "Rate_Label": col["rate_label"], "Year": m.year, "Month": m.month,
                    "Amount": round(sign * a, 2), "Quantity": q, "Allocation": "allocated",
                    "Allocation_Confidence": 1.0, "Approved": False, "Confirmed": None, "Decision_Note": None,
                    "Description": f"{invoices._s(ln.get('Description'))} (part {i}/{len(parts)})".strip()})
    if abs(round(got, 2) - round(abs(total), 2)) >= 0.005:
        raise HTTPException(400, f"The parts add up to {got:,.2f}; the line is {abs(total):,.2f}.")
    all_lines, docs = _ic_lines(ctx)
    after = [x for x in all_lines if not (str(x.get("Doc_ID")) == d["doc_id"] and invoices.line_no(x) == n)] \
        + [dict(x, Doc_ID=d["doc_id"]) for x in new]
    flagged = {k[1] for k, f in ic.line_flags(c, after).items() if f and k[0] == d["doc_id"]}
    out = _run(get_store().replace_invoice_line, ctx, d["doc_id"], n, new, flagged)
    all_lines, docs = _ic_lines(ctx)
    mine = [x for x in all_lines if str(x.get("Doc_ID")) == d["doc_id"] and invoices._s(x.get("Split_From")) == n]
    res = {"doc_id": d["doc_id"], "status": out["status"], "split_from": n,
           "lines": _ic_view(c, mine, docs, all_lines), "cells": ic.cells_for(c, mine, all_lines, docs)}
    return json.loads(json.dumps(res, default=str))


_MANUAL_LINE = {"description": "Description", "line_type": "Line_Type", "rate_label": "Rate_Label",
                "quantity": "Quantity", "quantity_unit": "Quantity_Unit", "rate": "Rate", "amount": "Amount",
                "currency": "Currency", "event_id": "Event_ID", "unit_id": "Unit_ID"}


@router.post("/db/invoice-control/documents/manual")
def invoice_control_manual(body: dict = Body(...)):
    """Enter an invoice by hand when reading is unavailable (P2-9): {header: {invoice_no, invoice_date?,
    lessor?, currency?, lease_id?, month?, category?, doc_type?, refers_to?, asset_ref?, total_amount?},
    lines: [{description, amount, line_type? (Rent | MR | Other …), rate_label?, month?, quantity?,
    quantity_unit?, rate?, currency?}]} → the same lease finding, rate matching and review as an upload."""
    from fleet_erp.financial import invoice_control as ic
    ctx = _ctx()
    header = body.get("header") if isinstance(body.get("header"), dict) else {}
    rows = body.get("lines")
    if not isinstance(rows, list) or not rows or not all(isinstance(x, dict) for x in rows):
        raise HTTPException(400, "lines must be a non-empty list of {description, amount, …}.")
    inv_no = str(header.get("invoice_no") or "").strip()
    if not inv_no:
        raise HTTPException(400, "header.invoice_no is required.")
    dt = str(header.get("doc_type") or "invoice").strip().lower()
    if dt not in ic.DOC_TYPES:
        raise HTTPException(400, "doc_type must be invoice, credit_note or debit_note.")
    m = _ic_month(header.get("month"))
    cat = _ic_opt_category(header.get("category"))
    lease_hint = str(header.get("lease_id") or "").strip()
    _ic_need_db(ctx)
    auto_open(ctx)
    c = None
    if lease_hint:
        c = _ic_control(ctx, lease_hint)
        if not c.ok:
            raise HTTPException(409, f"Lease {lease_hint}: no rates or rent to check an invoice against.")
    lines = []
    for i, r in enumerate(rows, start=1):
        try:
            amt = float(r.get("amount"))
        except (TypeError, ValueError):
            raise HTTPException(400, f"Line {i}: amount must be a number.")
        ln = {col: r.get(k) for k, col in _MANUAL_LINE.items() if r.get(k) not in (None, "")}
        ln.update({"Line_No": i, "Invoice_No": inv_no, "Amount": amt,
                   "Line_Type": str(r.get("line_type") or ("Rent" if str(r.get("rate_label") or "").lower() == "rent"
                                                           else "MR" if r.get("rate_label") else "Other")),
                   "Currency": r.get("currency") or header.get("currency")})
        lm = _ic_month(r.get("month"), f"line {i} month")
        if lm is not None:
            ln.update({"Year": lm.year, "Month": lm.month})
        if ln["Line_Type"] not in schema.INVOICE_LINE_TYPES:
            raise HTTPException(400, f"Line {i}: line_type must be one of {', '.join(schema.INVOICE_LINE_TYPES)}.")
        lines.append(ln)
    store = get_store()
    payload = json.dumps({"header": header, "lines": rows}, default=str, sort_keys=True).encode()
    meta = {"kind": "Invoice", "lease_id": lease_hint, "asset_id": c.lease["asset_id"] if c else "",
            "year": m.year if m is not None else None, "month": m.month if m is not None else None,
            "notes": ic.doc_notes(cat, manual=True)}
    doc = _run(store.doc_put, ctx, payload, f"{inv_no} (entered by hand).json", "application/json", meta)
    st = {"c": c, "resolution": None, "category": cat, "detected": {}}
    ex = {"issuer": header.get("lessor"), "asset_ref": header.get("asset_ref"), "lease_id": lease_hint or None,
          "category": cat, "doc_type": dt, "refers_to_invoice_no": header.get("refers_to") or None}
    hdr = {"invoice_no": inv_no, "invoice_date": header.get("invoice_date"), "lessor": header.get("lessor"),
           "currency": header.get("currency"),
           "total_amount": header.get("total_amount") if header.get("total_amount") not in (None, "")
           else round(sum(x["Amount"] for x in lines), 2), "extraction_status": "reviewed"}
    try:
        got = _ic_allocate(ctx, st, lines, {**doc, **hdr}, ex, m, cat, _ic_known(ctx))
    except Exception:
        _run(store.doc_delete, ctx, doc["doc_id"])
        raise
    for ln in got:
        ln["Doc_ID"] = doc["doc_id"]
    _run(store.save_invoice_lines, ctx, doc["doc_id"], got, hdr)
    out = {"lines": got, "warnings": [], "model": None, **{k: hdr[k] for k in ("invoice_no", "invoice_date", "lessor",
                                                                              "currency", "total_amount")}}
    res = _ic_finish(ctx, st, doc, out, lease_hint, m, meta["notes"], None, manual=True)
    res["entered_by_hand"] = True
    return res


def _inbox(ctx) -> list[dict]:
    """Invoices left without a lease ("Which lease? → Later"), newest first, with the lease candidates."""
    from fleet_erp.financial import invoice_control as ic
    lines, docs = _ic_lines(ctx)
    ds = _session_ds(ctx)
    rows = ic.invoice_list(docs, lines, ds, {})
    out = []
    for r in rows:
        if r["lease_ids"] or r["status"] in ("rejected",):
            continue
        lns = [x for x in lines if str(x.get("Doc_ID") or "") == r["doc_id"]]
        d = docs.get(r["doc_id"]) or {}
        res = ic.resolve_lease(ds, {"lessor": d.get("lessor"), "asset_ref": d.get("asset_id")}, lns) \
            if ds is not None else {"candidates": [], "reason": "no data opened"}
        out.append({**r, "lease_candidates": res.get("candidates") or [], "lease_reason": res.get("reason"),
                    "review_url": f"/db/invoice-control/documents/{r['doc_id']}"})
    return out


# ───────────────────────── /notifications ─────────────────────────
def _invoice_notifications(ctx, today=None, days: int = 90) -> list[dict]:
    """Invoice Controlling bell items (plan §5.4, §6): invoice_not_received per lease + category + month,
    month_close_due before the accounting close. [] when there is no finance data."""
    ds = _session_ds(ctx)
    try:
        fin = _H["finance"]() if _H.get("finance") else None
    except Exception:
        fin = None
    if ds is None or fin is None or not getattr(fin, "active", False):
        return []
    try:
        from fleet_erp.financial import accounting_close as ac
        lines, _docs = _ic_lines(ctx)
        return _norm_notifications(ac.invoice_notifications(ds, fin.lines, lines, today, days))
    except HTTPException:
        raise
    except Exception:
        return []


def _computed_notifications(ctx, today=None, days: int = 90) -> list[dict]:
    """Track A's computed notifications for the session workbook ([] if unavailable) + the invoice
    reminders."""
    return (_ic_filter(ctx, _track_a_notifications(ctx, today, days)) + _invoice_notifications(ctx, today, days)
            + _inbox_notification(ctx))


_UUID_RX = __import__("re").compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", 2)


def _ic_filter(ctx, items: list[dict]) -> list[dict]:
    """One notice per invoice (review P1-9): the legacy per-document "waits for approval" items of
    documents the database already notifies (or handled by Invoice Controlling) and the per-line
    "differs from calculation" items of months covered by Invoice Controlling documents are dropped;
    titles never show internal ids or keys."""
    from fleet_erp.financial import invoice_control as ic
    try:
        lines, docs = _ic_lines(ctx)
    except Exception:
        lines, docs = [], {}
    ic_docs = {d for d, x in docs.items() if ic.doc_meta(x)["controlled"]}
    covered = {(str(x.get("Lease_ID") or ""), f"{int(float(x['Year'])):04d}-{int(float(x['Month'])):02d}")
               for x in lines if str(x.get("Doc_ID") or "") in ic_docs and x.get("Lease_ID")
               and x.get("Year") not in (None, "") and x.get("Month") not in (None, "")}
    out = []
    for n in items:
        k = str(n.get("key") or "")
        if n.get("kind") == "invoice_pending_approval":
            if k in docs or n.get("doc_id") in docs:
                continue                                    # the stored notice of that invoice covers it
            if _UUID_RX.search(str(n.get("title") or "")):
                n = {**n, "title": "Invoice waiting for approval"}
        elif n.get("kind") == "invoice_difference" and "|" in k:
            parts = k.split("|")
            if len(parts) >= 4 and (parts[0], parts[3]) in covered:
                continue                                    # Invoice Controlling shows that invoice
            mon = pd.to_datetime(parts[3] + "-01", errors="coerce") if len(parts) >= 4 else None
            what = " ".join(x for x in (parts[0], parts[1] if len(parts) > 1 and parts[1] != "-" else "",
                                        parts[2] if len(parts) > 2 and parts[2] != "-" else "",
                                        f"{mon:%b %Y}" if mon is not None and not pd.isna(mon) else "") if x)
            n = {**n, "title": f"Invoice differs from calculation: {what}"}
        out.append(n)
    return out


def _inbox_notification(ctx) -> list[dict]:
    """"Invoices waiting for a lease (n)" when uploaded invoices have no lease yet."""
    try:
        if not _run(get_store().has_database, ctx):
            return []
        rows = _inbox(ctx)
    except Exception:
        return []
    if not rows:
        return []
    n = len(rows)
    return [{"id": "invoice_waiting_for_lease", "kind": "invoice_pending_approval", "severity": "info",
             "lease_id": None, "asset_id": None, "due_date": None, "doc_id": None, "reason": "waiting_for_lease",
             "count": n, "title": f"Invoices waiting for a lease ({n})",
             "message": f"{n} uploaded invoice{'' if n == 1 else 's'} not filed to a lease yet: choose the lease to "
                        f"check {'it' if n == 1 else 'them'}.",
             "created_at": None, "read_at": None, "dismissed_at": None}]


def _track_a_notifications(ctx, today=None, days: int = 90) -> list[dict]:
    ds = _session_ds(ctx)
    if ds is None:
        return []
    if _H.get("session_notifications"):
        try:
            res = _H["session_notifications"](today=today, days=days)
        except HTTPException:
            raise
        except Exception:
            res = []
        return _norm_notifications(res)
    try:
        import importlib
        fn = getattr(importlib.import_module("fleet_erp.notifications"), "build_notifications")
    except Exception:
        return []
    res = None
    fin = None
    try:
        fin = _H["finance"]() if _H.get("finance") else None
    except Exception:
        fin = None
    for args in ((ds, fin), (ds,), (dict(ds.sheets),)):
        try:
            res = fn(*args)
            break
        except TypeError:
            continue
        except Exception:
            return []
    return _norm_notifications(res)


def _norm_notifications(res) -> list[dict]:
    if isinstance(res, pd.DataFrame):
        res = res.to_dict("records")
    out = []
    for n in json.loads(json.dumps(res or [], default=str)):
        if not isinstance(n, dict) or not n.get("kind"):
            continue
        extra = {c: n[c] for c in ("category", "month", "close_date", "not_received", "to_review", "reason", "count",
                                   "key") if c in n}
        n = {c: n.get(c) for c in ("id", "kind", "severity", "lease_id", "asset_id", "due_date", "title",
                                   "message", "doc_id", "created_at", "read_at", "dismissed_at")}
        n.update(extra)
        n["id"] = n["id"] or ":".join(str(n.get(k) or "") for k in ("kind", "lease_id", "asset_id", "due_date"))
        n["severity"] = n["severity"] or "info"
        n["title"] = n["title"] or n["kind"].replace("_", " ")
        out.append(n)
    return out


def _dedupe_key(n):
    if n.get("kind") in ("invoice_not_received", "month_close_due") or n.get("id") == "invoice_waiting_for_lease":
        return (n.get("kind"), n.get("id"))
    if str(n.get("kind") or "").startswith("invoice_") and n.get("doc_id"):
        return (n.get("kind"), "doc", n.get("doc_id"))
    return (n.get("kind"), n.get("lease_id") or "", n.get("asset_id") or "", str(n.get("due_date") or "")[:10])


def _all_notifications(ctx, today=None, days: int = 90) -> list[dict]:
    computed = _computed_notifications(ctx, today, days)
    if _run(get_store().has_database, ctx):
        stored = [dict(n, stored=True) for n in _run(get_store().notifications, ctx)]
    else:
        state = _bucket(ctx).setdefault("notif_state", {})
        stored = []
        computed = [{**n, **state.get(n["id"], {})} for n in computed]
    seen = {_dedupe_key(n) for n in stored}
    return stored + [dict(n, stored=False) for n in computed if _dedupe_key(n) not in seen]


@router.get("/notifications")
def notifications(include_dismissed: bool = False, today: str | None = None, days: int = 90):
    """Notifications: computed (main.py / fleet_erp.notifications) + stored (database mode:
    invoice_pending_approval, invoice_difference, and computed ones once read/dismissed),
    deduplicated by kind + lease + asset + due date. Dismissed ones hidden by default."""
    ctx = _ctx()
    out = _all_notifications(ctx, today, days)
    if not include_dismissed:
        out = [n for n in out if not n.get("dismissed_at")]
    return sorted(out, key=lambda n: (n.get("read_at") is not None, str(n.get("due_date") or "9999"),
                                      str(n.get("created_at") or "")))


def _mark(nid: str, what: str):
    ctx = _ctx()
    allx = {n["id"]: n for n in _all_notifications(ctx)}
    n = allx.get(nid)
    if n is None:
        raise HTTPException(404, "Notification not found.")
    if _run(get_store().has_database, ctx):
        return _run(get_store().notification_mark, ctx, nid, what, None if n.get("stored") else n)
    ts = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
    _bucket(ctx).setdefault("notif_state", {}).setdefault(nid, {})[f"{what}_at"] = ts
    return {**n, f"{what}_at": ts}


@router.post("/notifications/{nid}/read")
def notification_read(nid: str):
    return _mark(nid, "read")


@router.post("/notifications/{nid}/dismiss")
def notification_dismiss(nid: str):
    return _mark(nid, "dismissed")


# ───────────────────────── /reconciliation ─────────────────────────
def _doc_index(ctx) -> dict:
    idx = {}
    try:
        for d in _run(get_store().doc_list, ctx):
            idx[d["doc_id"]] = d
    except HTTPException:
        pass
    idx.update(_session_docs(ctx))
    by_no = {str(d.get("invoice_no")): d for d in idx.values() if d.get("invoice_no")}
    return {**by_no, **idx}


def reconciliation_with_docs(lease_id: str | None = None, year: int | None = None,
                             month: int | None = None, lease: str | None = None):
    """main.py's GET /reconciliation (track A) + doc_id / doc_status per row."""
    ctx = _ctx()
    rows = _H["session_reconciliation"](lease_id=lease_id, year=year, month=month, lease=lease)
    docs = _doc_index(ctx) if rows else {}
    for r in rows or []:
        ref = (r.get("documents") or [None])[0] or (str((r.get("lines") or [""])[0]).split("|")[0] or None)
        d = docs.get(ref) if ref else None
        r["doc_id"] = d["doc_id"] if d else r.get("doc_id") or ref
        r["doc_status"] = d.get("status") if d else None
    return rows



def reconciliation(lease_id: str | None = None, year: int | None = None, month: int | None = None):
    """Invoice vs calculated (SCHEMA §7) via track A's fleet_erp.financial.reconcile —
    registered only when main.py doesn't define /reconciliation itself."""
    ctx = _ctx()
    ds = _session_ds(ctx)
    if ds is None:
        raise HTTPException(404, "No data loaded. Upload a workbook or open your database first.")
    try:
        from fleet_erp.financial import reconcile as rec
    except ImportError:
        raise HTTPException(501, "The reconciliation engine is not available yet.")
    fn = next((getattr(rec, n) for n in ("reconcile", "reconcile_invoices", "run")
               if callable(getattr(rec, n, None))), None)
    if fn is None:
        raise HTTPException(501, "The reconciliation engine is not available yet.")
    res = _H["finance"]() if _H.get("finance") else None
    lines = getattr(res, "lines", None)
    for args in ((ds, res), (ds,), (lines, ds.get("Invoice_Lines"))):
        try:
            out = fn(*args)
            break
        except TypeError:
            continue
    else:
        raise HTTPException(500, "Could not run the reconciliation engine.")
    if isinstance(out, pd.DataFrame):
        out = out.to_dict("records")
    if isinstance(out, list):
        def _get(r, k):
            return r.get(k, r.get(k.title(), r.get(k.upper())))
        if lease_id:
            out = [r for r in out if str(_get(r, "lease_id")) == lease_id]
        if year is not None:
            out = [r for r in out if str(_get(r, "year")) in (str(year), f"{year}.0")]
        if month is not None:
            out = [r for r in out if str(_get(r, "month")) in (str(month), f"{month}.0")]
    return json.loads(json.dumps(out, default=str))


# ───────────────────────── MR reserves & claims (Lease Manager) ─────────────────────────

@router.get("/db/reserves/{lease_id}")
def db_reserves(lease_id: str, as_of: str | None = None, last_invoice: bool = False):
    """Per MR event / unit of a lease: the balance entered (MR_Opening_Balances), the claims
    entered (MR_Ledger Claim rows) and — when the saved database is shown — the forecast's
    balance at a date (``as_of``, default today; a future date = projected) or at the last month
    with an invoice / ledger entry (``last_invoice``), and the claims it computes at projected
    shop visits."""
    try:
        at = pd.Timestamp(as_of).normalize().replace(day=1) if as_of else None
    except ValueError:
        raise HTTPException(400, "as_of must be a date (YYYY-MM-DD).")
    from fleet_erp.financial import labels as L
    from fleet_erp.financial.rates_view import rate_window_fields
    ctx = _ctx()
    st = get_store()
    t = {s: _run(st.table_get, ctx, s)["rows"] for s in ("Lease_Events", "MR_Opening_Balances", "MR_Ledger", "Leases",
                                                         "Fleet", "Components", "Events", "Unit_Movements")}

    def has_reserve(r) -> bool:
        """An MR rate, or an EOL rate that changes to MR / whose EOL payment goes to the reserve."""
        if str(r.get("Payment_Type") or "MR").upper() != "EOL":
            return True
        f = rate_window_fields(r)
        return f["eol_to_reserve"] or bool(f["type_change"] and f["type_change"]["to"] == "MR")
    same = lambda r: _txt_id(r.get("Lease_ID")) == _txt_id(lease_id)
    keyof = lambda r: (_txt_id(r.get("Event_ID")), _txt_id(r.get("Unit_ID")))
    lease = next((r for r in t["Leases"] if same(r)), None)
    pos = L.positions(t["Fleet"], t["Components"], t["Unit_Movements"])
    items: dict = {}
    for r in t["Lease_Events"]:
        if same(r) and has_reserve(r):
            w = rate_window_fields(r)
            items.setdefault(keyof(r), {"event_id": keyof(r)[0], "unit_id": keyof(r)[1] or None,
                                        "payment_type": str(r.get("Payment_Type") or "MR").upper(),
                                        "charge_from": w["charge_from"], "rate_end": w["rate_end"],
                                        "type_change": w["type_change"], "type_change_text": w["type_change_text"],
                                        "eol_to_reserve": w["eol_to_reserve"],
                                        # the one label rule (financial/labels.py): same text as Rates / Cash Flows
                                        "label": L.label_for_row(r, lease, t["Lease_Events"], t["Fleet"], t["Components"],
                                                                 t["Events"], pos),
                                        "opening": [], "claims": [], "transfers": [], "closed": [],
                                        "balance_now": [], "projected_claims": []})
    # a balance / claim of a unit belongs to that unit's rate, else to the all-units rate when that rate
    # covers the unit now; anything else has no rate (an orphan — listed apart, never mixed in)
    covered = {}
    for (e, u) in items:
        if not u and lease is not None:
            covered[e] = set(L.covered_now(lease, e, t["Lease_Events"], t["Fleet"], t["Components"], t["Events"])[0])

    def target(k):
        if k in items:
            return items[k]
        e, u = k
        if u and (e, "") in items and u in covered.get(e, set()):
            return items[(e, "")]
        return None
    orphans: dict = {}

    def orphan(k):
        return orphans.setdefault(k, {"event_id": k[0], "unit_id": k[1] or None,
                                      "label": L.rate_label(k[0], k[1] or None, pos), "opening": [], "claims": [],
                                      "transfers": [], "closed": [], "entries": []})
    for r in t["MR_Opening_Balances"]:
        if not same(r):
            continue
        k = keyof(r)
        row = {"as_of": str(r.get("As_Of_Date") or "")[:10], "balance": r.get("Balance"), "currency": r.get("Currency"),
               "notes": r.get("Notes"), **({"unit_id": k[1]} if k[1] else {})}
        (target(k) or orphan(k))["opening"].append(row)
    from fleet_erp.financial.loader import ledger_type
    for r in t["MR_Ledger"]:
        if not same(r):
            continue
        k = keyof(r)
        typ = ledger_type(r.get("Type"))
        row = {"date": str(r.get("Date") or "")[:10], "amount": r.get("Amount"), "reference": r.get("Reference") or "",
               "currency": r.get("Currency"), "notes": r.get("Notes"), "type": r.get("Type"),
               **({"unit_id": k[1]} if k[1] else {})}
        it = target(k)
        if typ == "CLAIM":
            (it or orphan(k))["claims"].append({c: v for c, v in row.items() if c != "type"})
        elif typ in ("TRANSFER", "CLOSE_PAID", "CLOSE_KEPT"):
            key = "transfers" if typ == "TRANSFER" else "closed"
            (it or orphan(k)).setdefault(key, []).append(
                {**row, "kind": None if typ == "TRANSFER" else ("paid" if typ == "CLOSE_PAID" else "kept")})
        elif it is None:
            orphan(k).setdefault("entries", []).append(row)          # any other ledger row with no rate
    try:
        res = _H["finance"]() if _H.get("finance") and _active(_bucket(ctx)) == "database" else None
        lines = getattr(res, "lines", None)
        if lines is not None and not lines.empty:
            today = pd.Timestamp.today().normalize().replace(day=1)
            ll = lines[lines["lease_id"].astype(str) == lease_id]
            for it in items.values():
                sub = ll[ll["event_id"].astype(str) == it["event_id"]]
                if it["unit_id"]:
                    sub = sub[sub["unit_id"].astype(str) == it["unit_id"]]
                else:      # the all-units rate: not the units shown on their own rate's line
                    own = {x["unit_id"] for x in items.values() if x["event_id"] == it["event_id"] and x["unit_id"]}
                    sub = sub[~sub["unit_id"].astype(str).isin(own)]
                for uid, g in sub.groupby(sub["unit_id"].astype(str)):
                    b = g[(g["type"] == "MR_BALANCE") & (pd.to_datetime(g["month"]) <= (at if at is not None else today))]
                    if last_invoice:
                        b = b[b["tag"].astype(str) == "actual"]
                    b = b.sort_values("month")
                    if not b.empty:
                        r = b.iloc[-1]
                        own_any = any(x["unit_id"] for x in items.values() if x["event_id"] == it["event_id"])
                        lab = it["label"] if it["unit_id"] or uid in ("", lease_id, (lease or {}).get("Asset_ID")) \
                            else L.rate_label(it["event_id"], None, pos, covered=[uid], others=own_any)
                        it["balance_now"].append({"unit_id": uid, "month": pd.Timestamp(r["month"]).strftime("%Y-%m"),
                                                  "balance": float(r["amount"]), "tag": str(r["tag"]), "label": lab})
                    c = g[(g["type"] == "MR_CLAIM") & (g["tag"].astype(str) != "actual") & (pd.to_datetime(g["month"]) > today)]
                    for _, r in c.sort_values("month").iterrows():
                        it["projected_claims"].append({"unit_id": uid, "month": pd.Timestamp(r["month"]).strftime("%Y-%m"),
                                                       "amount": float(r["amount"])})
    except Exception:
        pass
    for it in list(items.values()) + list(orphans.values()):
        it["opening"].sort(key=lambda x: x["as_of"])
        for k in ("claims", "transfers", "closed", "entries"):
            if k in it:
                it[k].sort(key=lambda x: x["date"])
    order = lambda x: (x["event_id"], x["unit_id"] or "")      # noqa: E731
    rf = str((lease or {}).get("Record_From") or "")[:10] or None
    return {"lease_id": lease_id, "record_from": rf, "items": sorted(items.values(), key=order),
            "orphans": sorted(orphans.values(), key=order)}


@router.post("/db/reserves/{lease_id}/orphans/move")
def db_reserves_orphan_move(lease_id: str, body: dict = Body(...), reload: bool = True):
    """Move to rate. A balance: {event_id, unit_id, as_of, to_event_id, to_unit_id, dry_run?}
    (MR_Opening_Balances). A claim / ledger row: {sheet: "MR_Ledger", event_id, unit_id, date, type?,
    reference?, to_event_id, to_unit_id, dry_run?} (all rows of that reserve on that date with that type /
    reference). One change either way. Remove = the usual row delete."""
    ctx = _ctx()
    if str(body.get("sheet") or "").strip().lower() == "mr_ledger":
        return _move_ledger(ctx, lease_id, body, reload)
    if not body.get("as_of"):
        raise HTTPException(400, "as_of is required (the balance date).")
    out = _run(get_store().move_opening_balance, ctx, lease_id, body.get("event_id"), body.get("unit_id"),
               body.get("as_of"), body.get("to_event_id"), body.get("to_unit_id"), bool(body.get("dry_run")))
    return out if body.get("dry_run") else _after_edit(ctx, out, reload)


def _move_ledger(ctx, lease_id: str, body: dict, reload: bool):
    from fleet_erp.financial import replacement as R
    from fleet_erp.financial.loader import ledger_type
    e, u = _txt_id(body.get("event_id")), _txt_id(body.get("unit_id"))
    te, tu = _txt_id(body.get("to_event_id")), _txt_id(body.get("to_unit_id"))
    d = _iso(body.get("date"))
    if d is None:
        raise HTTPException(400, "date is required (the date of the claim / ledger row).")
    if not te:
        raise HTTPException(400, "to_event_id is required.")
    if (te, tu) == (e, u):
        raise HTTPException(400, "The row is already on that rate.")
    t = _tables(ctx, ("Leases", "Lease_Events", "Fleet", "Components", "Events", "Unit_Movements", "MR_Ledger"))
    if R.lease_row(t, lease_id) is None:
        raise HTTPException(404, f"Lease {lease_id} not found.")
    typ = ledger_type(body.get("type")) if body.get("type") not in (None, "") else None
    ref = _txt_id(body.get("reference")) if body.get("reference") not in (None,) else None
    src = [r for r in t["MR_Ledger"] if _txt_id(r.get("Lease_ID")) == _txt_id(lease_id) and _txt_id(r.get("Event_ID")) == e
           and _txt_id(r.get("Unit_ID")) == u and _iso(r.get("Date")) == d
           and (typ is None or ledger_type(r.get("Type")) == typ) and (ref is None or _txt_id(r.get("Reference")) == ref)]
    if not src:
        raise HTTPException(404, f"No ledger row {e}{' ' + u if u else ''} on {d} for lease {lease_id}.")
    err = R.check_rate_key(lease_id, te, tu, t, "claim")
    if err:
        raise HTTPException(400, err)
    for r in src:
        if ledger_type(r.get("Type")) in ("CLAIM", "CLOSE_PAID", "CLOSE_KEPT"):
            err = R.check_window(lease_id, te, tu, d, t, "claim")
            if err:
                raise HTTPException(400, err)
    clean = lambda r: {k: v for k, v in r.items() if not str(k).startswith("_")}  # noqa: E731
    moved_from = f"{e}{' ' + u if u else ''}"
    ups = [{**clean(r), "Event_ID": te, "Unit_ID": tu or None,
            "Notes": "; ".join(x for x in (_txt_id(r.get("Notes")), f"moved from {moved_from}") if x)} for r in src]
    dry = bool(body.get("dry_run"))
    out = _run(get_store().apply_rows, ctx, {"MR_Ledger": ups}, {"MR_Ledger": [clean(r) for r in src]}, "move claim", dry)
    res = {**out, "ok": True, "dry_run": dry, "moved": {"from": {"event_id": e, "unit_id": u or None, "date": d},
                                                       "to": {"event_id": te, "unit_id": tu or None, "date": d},
                                                       "rows": len(src)}}
    return res if dry else _after_edit(ctx, res, reload)


class RentStep(BaseModel):
    date: str
    rent: float
    currency: str | None = None
    esc_pct: float | None = None
    esc_date: str | None = None
    esc_freq: str | None = None
    reason: str | None = "Amendment"
    notes: str | None = None


def _iso(v) -> str | None:
    try:
        t = pd.Timestamp(v)
        return None if pd.isna(t) else t.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def _lease_periods(ctx, st, lease_id: str):
    lease = next((r for r in _run(st.table_get, ctx, "Leases")["rows"] if str(r.get("Lease_ID") or "") == lease_id), None)
    if lease is None:
        raise HTTPException(404, f"Lease {lease_id} not found.")
    per = sorted([dict(r) for r in _run(st.table_get, ctx, "Lease_Periods")["rows"] if str(r.get("Lease_ID") or "") == lease_id],
                 key=lambda r: int(float(r.get("Period_No") or 0)))
    if not per:       # the lease header is one implicit period: write it out as Period 1
        if not _iso(lease.get("Delivery_Date")) or not _iso(lease.get("Redelivery_Date")):
            raise HTTPException(400, "Set the lease's delivery and redelivery dates first.")
        rent, ccy = lease.get("Monthly_Rent"), lease.get("Currency")
        if not _num_ok(rent) or rent in (None, ""):      # no rent on the lease: the aircraft's fleet record
            f = next((r for r in _run(st.table_get, ctx, "Fleet")["rows"] if str(r.get("Tail") or "") == str(lease.get("Asset_ID") or "")), {})
            for col, c in (("Monthly_Rent_USD", "USD"), ("Monthly_Rent_EUR", "EUR")):
                if f.get(col) not in (None, "") and _num_ok(f.get(col)):
                    rent, ccy = f.get(col), ccy or c
                    break
        per = [{"Lease_ID": lease_id, "Period_No": 1, "Period_Start": _iso(lease.get("Delivery_Date")),
                "Period_End": _iso(lease.get("Redelivery_Date")), "Monthly_Rent": rent,
                "Currency": ccy, "Rent_Escalation_Pct": lease.get("Rent_Escalation_Pct"),
                "Rent_Escalation_Date": _iso(lease.get("Rent_Escalation_Date")),
                "Escalation_Frequency": lease.get("Escalation_Frequency"), "Reason": "Original"}]
    return lease, per


def _pno(r) -> int | None:
    v = r.get("Period_No")
    return int(float(v)) if v not in (None, "") and _num_ok(v) else None


def _period_rates(ctx, st, lease_id: str, *, split: int | None = None, removed: int | None = None) -> None:
    """Rate rows (Lease_Events) set for one period follow the rent steps: a split period's rows are
    copied to the new part; a removed period's rows go to the period it joins (unless that period
    already has its own row for the event, which then applies)."""
    rows = [dict(r) for r in _run(st.table_get, ctx, "Lease_Events")["rows"] if str(r.get("Lease_ID") or "") == lease_id]
    if split is not None:
        add = [{**r, "Period_No": split + 1} for r in rows if _pno(r) == split]
        if add:
            _run(st.upsert_records, ctx, {"Lease_Events": add}, "rent-schedule")
    if removed is not None:
        mine = [r for r in rows if _pno(r) == removed]
        if mine:
            k = lambda r: (str(r.get("Event_ID")), str(r.get("Unit_ID") or ""))
            prev = {k(r) for r in rows if _pno(r) == removed - 1}
            _run(st.table_delete_where, ctx, "Lease_Events", lambda r: str(r.get("Lease_ID") or "") == lease_id and _pno(r) == removed)
            move = [{**r, "Period_No": removed - 1} for r in mine if k(r) not in prev]
            if move:
                _run(st.upsert_records, ctx, {"Lease_Events": move}, "rent-schedule")
        # rate changes recorded for the removed period now belong to the period it joins
        rh = [dict(r) for r in _run(st.table_get, ctx, "Rate_History")["rows"]
              if str(r.get("Lease_ID") or "") == lease_id and _pno(r) == removed]
        if rh:
            _run(st.upsert_records, ctx, {"Rate_History": [{**r, "Period_No": removed - 1} for r in rh]}, "rent-schedule")


def _write_periods(ctx, st, lease_id: str, per: list, shift_from: int | None, by: int, reload: bool):
    """Replace the lease's periods; Period_No of rates / rate history after ``shift_from`` move by ``by``."""
    for i, r in enumerate(per, start=1):
        r["Period_No"] = i
    _run(st.table_delete_where, ctx, "Lease_Periods", lambda r: str(r.get("Lease_ID") or "") == lease_id)
    if shift_from is not None and by:
        for sheet in ("Lease_Events", "Rate_History"):
            rows = [dict(r) for r in _run(st.table_get, ctx, sheet)["rows"] if str(r.get("Lease_ID") or "") == lease_id
                    and _num_ok(r.get("Period_No")) and r.get("Period_No") not in (None, "")
                    and int(float(r["Period_No"])) > shift_from]
            if rows:
                keys = {id(r) for r in rows}
                old = [(str(r.get("Event_ID")), str(r.get("Unit_ID") or ""), int(float(r["Period_No"])), str(r.get("Effective_From") or "")) for r in rows]
                _run(st.table_delete_where, ctx, sheet, lambda r, old=old: str(r.get("Lease_ID") or "") == lease_id
                     and (str(r.get("Event_ID")), str(r.get("Unit_ID") or ""), int(float(r.get("Period_No") or 0)) if _num_ok(r.get("Period_No")) and r.get("Period_No") not in (None, "") else -1,
                          str(r.get("Effective_From") or "")) in old)
                for r in rows:
                    r["Period_No"] = int(float(r["Period_No"])) + by
                _run(st.upsert_records, ctx, {sheet: rows}, "rent-schedule")
    return _after_edit(ctx, _run(st.upsert_records, ctx, {"Lease_Periods": per}, "rent-schedule"), reload)


@router.post("/db/leases/{lease_id}/rent-steps")
def db_rent_step(lease_id: str, body: RentStep, reload: bool = True):
    """The rent changes from a date (amendment, step-up / step-down, end of a reduced-rent period):
    the period containing the date is split there and the new part gets the new rent. Earlier rent
    stays as it was (history); a date on a period's first day changes that period's rent."""
    ctx = _ctx()
    st = get_store()
    d = _iso(body.date)
    if d is None:
        raise HTTPException(400, "date must be a date (YYYY-MM-DD).")
    if body.rent < 0:
        raise HTTPException(400, "The rent cannot be negative.")
    lease, per = _lease_periods(ctx, st, lease_id)
    idx = next((i for i, r in enumerate(per) if _iso(r.get("Period_Start")) <= d <= _iso(r.get("Period_End"))), None)
    if idx is None:
        raise HTTPException(400, f"{d} is outside the lease ({_iso(per[0].get('Period_Start'))} to {_iso(per[-1].get('Period_End'))}).")
    cur = per[idx]
    new = {"Lease_ID": lease_id, "Monthly_Rent": body.rent, "Currency": (body.currency or cur.get("Currency") or lease.get("Currency")),
           "Rent_Escalation_Pct": body.esc_pct, "Rent_Escalation_Date": _iso(body.esc_date) if body.esc_date else None,
           "Escalation_Frequency": body.esc_freq or cur.get("Escalation_Frequency"),
           "Reason": body.reason or "Amendment", "Notes": body.notes}
    if _iso(cur.get("Period_Start")) == d:
        per[idx] = {**cur, **new, "Period_Start": cur.get("Period_Start"), "Period_End": cur.get("Period_End")}
        return _write_periods(ctx, st, lease_id, per, None, 0, reload)
    new.update(Period_Start=d, Period_End=_iso(cur.get("Period_End")))
    cur["Period_End"] = (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    per.insert(idx + 1, new)
    out = _write_periods(ctx, st, lease_id, per, idx + 1, 1, False)
    _period_rates(ctx, st, lease_id, split=idx + 1)
    return _after_edit(ctx, out, reload)


@router.delete("/db/leases/{lease_id}/rent-steps/{period_no}")
def db_rent_step_delete(lease_id: str, period_no: int, reload: bool = True):
    """Remove a rent step: the period joins the one before it (that rent carries on)."""
    ctx = _ctx()
    st = get_store()
    _lease, per = _lease_periods(ctx, st, lease_id)
    if not 2 <= period_no <= len(per):
        raise HTTPException(400, "Only a later step can be removed (the first period has no step before it).")
    per[period_no - 2]["Period_End"] = per[period_no - 1].get("Period_End")
    per.pop(period_no - 1)
    _period_rates(ctx, st, lease_id, removed=period_no)
    return _write_periods(ctx, st, lease_id, per, period_no, -1, reload)


# ───────────────────────── rent periods (plan §2) ─────────────────────────

class Period(BaseModel):
    start: str | None = None
    end: str | None = None
    rent: float | None = None
    currency: str | None = None
    esc_pct: float | None = None
    esc_date: str | None = None
    esc_freq: str | None = None
    reason: str | None = None
    notes: str | None = None
    move_redelivery: bool | None = None


def _rent_gaps(lease: dict, per: list[dict], redelivery: str | None = None) -> list[dict]:
    """Days of the lease with no rent period: [{from, to, text "No rent from … to …"}]."""
    from fleet_erp.financial.replacement import nice
    dl, rl = _iso(lease.get("Delivery_Date")), redelivery or _iso(lease.get("Redelivery_Date"))
    rf = _iso(lease.get("Record_From"))
    if rf and dl and rf > dl:
        dl = rf
    if not dl or not rl:
        return []
    spans = sorted((a, b) for a, b in ((_iso(p.get("Period_Start")), _iso(p.get("Period_End"))) for p in per) if a and b)
    out, cur = [], pd.Timestamp(dl)
    end = pd.Timestamp(rl)
    for a, b in spans:
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        if a > cur:
            g1 = min(a - pd.Timedelta(days=1), end)
            if g1 >= cur:
                out.append((cur, g1))
        cur = max(cur, b + pd.Timedelta(days=1))
        if cur > end:
            break
    if cur <= end:
        out.append((cur, end))
    return [{"from": x.strftime("%Y-%m-%d"), "to": y.strftime("%Y-%m-%d"), "text": f"No rent from {nice(x)} to {nice(y)}"}
            for x, y in out]


def _period_row(lease_id: str, p: Period, base: dict | None = None) -> dict:
    row = dict(base or {"Lease_ID": lease_id})
    sent = p.model_dump(exclude_unset=True) if hasattr(p, "model_dump") else p.dict(exclude_unset=True)
    sent.pop("move_redelivery", None)
    m = {"start": "Period_Start", "end": "Period_End", "rent": "Monthly_Rent", "currency": "Currency",
         "esc_pct": "Rent_Escalation_Pct", "esc_date": "Rent_Escalation_Date", "esc_freq": "Escalation_Frequency",
         "reason": "Reason", "notes": "Notes"}
    for k, col in m.items():
        if k in sent:
            v = sent[k]
            if k in ("start", "end", "esc_date") and v not in (None, ""):
                d = _iso(v)
                if d is None:
                    raise HTTPException(400, f"{k} must be a date (YYYY-MM-DD).")
                v = d
            row[col] = None if v == "" else v
    return row


def _check_periods(lease: dict, per: list[dict], idx: int, redelivery: str | None = None) -> None:
    """The period at ``idx`` (in start order): start ≤ end, inside the lease (``redelivery`` = a moved
    redelivery), no overlap, rent ≥ 0, the escalation date inside the period."""
    from fleet_erp.financial.replacement import nice
    p = per[idx]
    a, b = _iso(p.get("Period_Start")), _iso(p.get("Period_End"))
    if a is None or b is None:
        raise HTTPException(400, "A rent period needs a start and an end date.")
    if b < a:
        raise HTTPException(400, "The period must end on or after its start.")
    rent = p.get("Monthly_Rent")
    if rent not in (None, "") and _num_ok(rent) and float(rent) < 0:
        raise HTTPException(400, "The rent cannot be negative.")
    ed = _iso(p.get("Rent_Escalation_Date"))
    if ed and not a <= ed <= b:
        raise HTTPException(400, f"The escalation date ({nice(ed)}) must be inside the period ({nice(a)} to {nice(b)}).")
    dl, rl = _iso(lease.get("Delivery_Date")), redelivery or _iso(lease.get("Redelivery_Date"))
    if (dl and a < dl) or (rl and b > rl):
        if rl and b > rl and not redelivery and str(p.get("Reason") or "").strip().lower() == "extension" and (not dl or a >= dl):
            raise HTTPException(400, f"The period ends after redelivery ({nice(rl)}). For an extension, send "
                                     f"move_redelivery: true — redelivery then moves to {nice(b)}.")
        raise HTTPException(400, f"The period must be inside the lease ({nice(dl) if dl else '?'} to {nice(rl) if rl else '?'}).")
    for j, q in enumerate(per):
        if j == idx:
            continue
        qa, qb = _iso(q.get("Period_Start")), _iso(q.get("Period_End"))
        if qa and qb and a <= qb and qa <= b:
            n = q.get("_no", j + 1)
            raise HTTPException(400, f"Overlaps Period {n} ({nice(qa)} – {nice(qb)}). Shorten Period {n} first, "
                                     "or use Rent changes from a date.")


@router.post("/db/leases/{lease_id}/periods")
def db_period_add(lease_id: str, body: Period, reload: bool = True):
    """+ Add rent period: {start, end, rent, currency?, esc_pct?, esc_date?, esc_freq?, reason?, notes?}. The
    periods are numbered by start date (Period 1, 2 …); rates set for a later period keep following it."""
    ctx = _ctx()
    st = get_store()
    lease, per = _lease_periods(ctx, st, lease_id)
    for i, r in enumerate(per, start=1):
        r["_no"] = i
    new = _period_row(lease_id, body)
    new.setdefault("Reason", "Extension")
    if new.get("Monthly_Rent") is None:
        raise HTTPException(400, "Enter the monthly rent of the period.")
    if not new.get("Currency"):
        new["Currency"] = lease.get("Currency") or None             # the lease currency unless another is sent
    per.append(new)
    per.sort(key=lambda r: _iso(r.get("Period_Start")) or "")
    idx = per.index(new)
    rl = _iso(lease.get("Redelivery_Date"))
    end = _iso(new.get("Period_End"))
    move = bool(body.move_redelivery) and str(new.get("Reason") or "").lower() == "extension" and rl and end and end > rl
    if body.move_redelivery and not move:
        raise HTTPException(400, "move_redelivery is for an Extension period that ends after redelivery.")
    _check_periods(lease, per, idx, redelivery=end if move else None)
    for r in per:
        r.pop("_no", None)
    gaps = _rent_gaps(lease, per, end if move else None)
    if move:
        if idx != len(per) - 1:
            raise HTTPException(400, "An extension after redelivery must be the last period.")
        # ONE change: the periods, Leases.Redelivery_Date and the Fleet record's redelivery
        for i, r in enumerate(per, start=1):
            r["Period_No"] = i
        old = [r for r in _run(st.table_get, ctx, "Lease_Periods")["rows"] if str(r.get("Lease_ID") or "") == lease_id]
        ups = {"Lease_Periods": per,
               "Leases": [{**{k: v for k, v in lease.items() if not k.startswith("_")}, "Redelivery_Date": end}]}
        tail = _txt_id(lease.get("Asset_ID"))
        fl = next((r for r in _run(st.table_get, ctx, "Fleet")["rows"] if _txt_id(r.get("Tail")) == tail), None)
        if fl is not None:
            ups["Fleet"] = [{"Tail": fl.get("Tail"), "Redelivery_Date": end}]
        dels = {"Lease_Periods": [{"Lease_ID": r.get("Lease_ID"), "Period_No": r.get("Period_No")} for r in old]}
        out = _after_edit(ctx, _run(st.apply_rows, ctx, ups, dels, "rent-schedule"), reload)
        out["redelivery"] = {"from": rl, "to": end, "fleet_updated": fl is not None}
    else:
        out = _write_periods(ctx, st, lease_id, per, idx, 1, reload)
    out["period_no"] = idx + 1
    out["gaps"] = gaps
    out["warnings"] = [g["text"] for g in gaps]
    return out


@router.put("/db/leases/{lease_id}/periods/{period_no}")
def db_period_edit(lease_id: str, period_no: int, body: Period, reload: bool = True):
    """Edit a rent period (only the fields sent change). It must stay between its neighbours."""
    ctx = _ctx()
    st = get_store()
    lease, per = _lease_periods(ctx, st, lease_id)
    if not 1 <= period_no <= len(per):
        raise HTTPException(404, f"Lease {lease_id} has no Period {period_no}.")
    for i, r in enumerate(per, start=1):
        r["_no"] = i
    per[period_no - 1] = _period_row(lease_id, body, per[period_no - 1])
    order = sorted(per, key=lambda r: _iso(r.get("Period_Start")) or "")
    if order != per:
        raise HTTPException(400, f"Period {period_no} must stay after Period {period_no - 1} and before Period "
                                 f"{period_no + 1}." if 1 < period_no < len(per) else
                                 f"Period {period_no} cannot move past another period.")
    _check_periods(lease, per, period_no - 1)
    for r in per:
        r.pop("_no", None)
    gaps = _rent_gaps(lease, per)
    out = _write_periods(ctx, st, lease_id, per, None, 0, reload)
    out["gaps"] = gaps
    out["warnings"] = [g["text"] for g in gaps]
    return out


@router.delete("/db/leases/{lease_id}/periods/{period_no}")
def db_period_delete(lease_id: str, period_no: int, dry_run: bool = False, reload: bool = True,
                     join: str | None = None):
    """Delete a rent period. ``join``: "previous" (default when there is one: the period before runs on to the
    deleted one's end), "next" (the next period starts on the deleted one's start) or "none" (the days are
    left without rent). The rates set for that period only (Lease_Events / Rate_History rows with its
    Period_No) go with it; later periods are renumbered. dry_run lists what goes and every month left with no
    rent (``gaps`` "No rent from … to …")."""
    ctx = _ctx()
    st = get_store()
    lease, per = _lease_periods(ctx, st, lease_id)
    if not 1 <= period_no <= len(per):
        raise HTTPException(404, f"Lease {lease_id} has no Period {period_no}.")
    if len(per) == 1:
        raise HTTPException(400, "A lease keeps at least one rent period.")
    j = (join or ("previous" if period_no > 1 else "next")).strip().lower()
    if j not in ("previous", "next", "none"):
        raise HTTPException(400, 'join must be "previous", "next" or "none".')
    if j == "previous" and period_no == 1:
        raise HTTPException(400, "Period 1 has no period before it: join next or none.")
    if j == "next" and period_no == len(per):
        raise HTTPException(400, f"Period {period_no} has no period after it: join previous or none.")
    gone_p = per[period_no - 1]
    rest = [dict(r) for i, r in enumerate(per) if i != period_no - 1]
    if j == "previous":
        rest[period_no - 2]["Period_End"] = gone_p.get("Period_End")
    elif j == "next":
        rest[period_no - 1]["Period_Start"] = gone_p.get("Period_Start")
    gaps = _rent_gaps(lease, rest)
    mine = lambda r: str(r.get("Lease_ID") or "") == lease_id and _pno(r) == period_no      # noqa: E731
    gone = {sh: [{"event_id": r.get("Event_ID"), "unit_id": r.get("Unit_ID") or None,
                  **({"effective_from": str(r.get("Effective_From") or "")[:10]} if sh == "Rate_History" else {})}
                 for r in _run(st.table_get, ctx, sh)["rows"] if mine(r)]
            for sh in ("Lease_Events", "Rate_History")}
    removed = {"period": {"period_no": period_no, "start": _iso(per[period_no - 1].get("Period_Start")),
                          "end": _iso(per[period_no - 1].get("Period_End"))},
               "rates": gone["Lease_Events"], "rate_history": gone["Rate_History"]}
    if dry_run:
        return {"ok": True, "dry_run": True, "removed": removed, "join": j, "gaps": gaps,
                "warnings": [g["text"] for g in gaps]}
    for sh in ("Lease_Events", "Rate_History"):
        if gone[sh]:
            _run(st.table_delete_where, ctx, sh, mine)
    out = _write_periods(ctx, st, lease_id, rest, period_no, -1, reload)
    out.update(removed=removed, join=j, gaps=gaps, warnings=[g["text"] for g in gaps])
    return out


@router.post("/db/leases/{lease_id}/record-from")
def db_record_from(lease_id: str, body: dict = Body(...), reload: bool = True):
    """{date: "YYYY-MM-DD" | null, use_as_opening?: bool, dry_run?: bool} → Leases.Record_From: nothing (rent,
    MR, balances, claims, invoice checks, Cash Flows) is recorded before it; a balance dated on or before it is
    the opening balance. ``balances`` = per rate, the balance at the start of that date as the forecast has it
    now — it becomes 0 unless entered: ``use_as_opening`` writes them as opening balances on the date (same
    change). ``balances_before`` = entered balances dated before the date."""
    from fleet_erp.financial import labels as L
    from fleet_erp.financial import replacement as R
    from fleet_erp.financial.replacement import nice
    ctx = _ctx()
    st = get_store()
    t = _tables(ctx, ("Leases", "MR_Opening_Balances", "MR_Ledger", "Fleet", "Components", "Unit_Movements"))
    lease = next((r for r in t["Leases"] if _txt_id(r.get("Lease_ID")) == _txt_id(lease_id)), None)
    if lease is None:
        raise HTTPException(404, f"Lease {lease_id} not found.")
    raw = body.get("date")
    d = _iso(raw) if raw not in (None, "") else None
    if raw not in (None, "") and d is None:
        raise HTTPException(400, "date must be a date (YYYY-MM-DD).")
    dl, rl = _iso(lease.get("Delivery_Date")), _iso(lease.get("Redelivery_Date"))
    if d and ((dl and d < dl) or (rl and d > rl)):
        raise HTTPException(400, f"Record from must be inside the lease ({nice(dl) if dl else '?'} to {nice(rl) if rl else '?'}).")
    mine = [r for r in t["MR_Opening_Balances"] if _txt_id(r.get("Lease_ID")) == _txt_id(lease_id)]
    before = [{"event_id": r.get("Event_ID"), "unit_id": r.get("Unit_ID") or None, "as_of": str(r.get("As_Of_Date") or "")[:10],
               "balance": r.get("Balance")} for r in mine if d and str(r.get("As_Of_Date") or "")[:10] < d]
    balances = []
    if d:
        lines = _forecast_lines(ctx)
        pos = L.positions(t["Fleet"], t["Components"], t["Unit_Movements"])
        if lines is not None and not lines.empty:
            ll = lines[(lines["lease_id"].astype(str) == str(lease_id)) & (lines["type"] == "MR_BALANCE")]
            prev = (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            keys = sorted({(str(e), "" if u is None or str(u) in ("nan", "None") else str(u))
                           for e, u in zip(ll["event_id"], ll["unit_id"])})
            for e, u in keys:
                b = R.balance_at(lines, lease_id, e, u, prev, t["MR_Ledger"])
                if b is None:
                    continue
                entered = any(_txt_id(r.get("Event_ID")) == e and _txt_id(r.get("Unit_ID")) in (u, "")
                              and str(r.get("As_Of_Date") or "")[:10] <= d for r in mine)
                balances.append({"event_id": e, "unit_id": u or None, "label": L.rate_label(e, u or None, pos), "date": d,
                                 "balance": round(b, 2), "entered": entered,
                                 "text": (f"{L.rate_label(e, u or None, pos)}: {R.money(b)} on {nice(d)}"
                                          + ("" if entered or abs(b) < 0.005 else " — becomes 0 unless entered"))})
    use = body.get("use_as_opening") in (True, "true", "yes", 1)
    ups = {"Leases": [{**{k: v for k, v in lease.items() if not k.startswith("_")}, "Record_From": d}]}
    written = []
    if use and d:
        cur = lease.get("Currency")
        for b in balances:
            if not b["entered"] and abs(b["balance"]) >= 0.005:
                ups.setdefault("MR_Opening_Balances", []).append(
                    {"Lease_ID": lease.get("Lease_ID"), "Event_ID": b["event_id"], "Unit_ID": b["unit_id"], "As_Of_Date": d,
                     "Balance": b["balance"], "Currency": cur, "Notes": f"Balance at Record from {nice(d)}"})
                written.append(b)
    dry = bool(body.get("dry_run"))
    out = _run(st.apply_rows, ctx, ups, None, "record from", dry)
    res = {**out, "ok": True, "dry_run": dry, "record_from": d, "balances": balances, "balances_before": before,
           "opening_written": written, "text": f"Recorded from {nice(d)}" if d else "Recorded from delivery"}
    return res if dry else _after_edit(ctx, res, reload)


# ───────────────────────── EOL ↔ MR by date (plan §3) ─────────────────────────

@router.post("/db/rates/{lease_id}/payment-type")
def db_rates_payment_type(lease_id: str, body: dict = Body(...), reload: bool = True):
    """{event_id, unit_id?, change_date: "YYYY-MM-DD" | null, to: "MR" | "EOL", eol_to_reserve?: bool,
    eol_paid_amount?: number | null, eol_paid_date?: date | null} on every Lease_Events row of the rate:
    "Changes from <date> to MR / EOL" (null date = no change) and the switch "EOL paid becomes MR reserve"
    (stored in Params: type_change_date, type_change_to, eol_to_reserve, eol_paid_amount, eol_paid_date)."""
    from fleet_erp.financial.replacement import nice
    ctx = _ctx()
    st = get_store()
    evs = [r for r in _run(st.table_get, ctx, "Lease_Events")["rows"] if _same_rate(r, lease_id, body)]
    if not evs:
        raise HTTPException(404, "No such rate.")
    lease = next((r for r in _run(st.table_get, ctx, "Leases")["rows"] if _txt_id(r.get("Lease_ID")) == _txt_id(lease_id)), {})
    cur = str(evs[0].get("Payment_Type") or "MR").strip().upper()
    to = str(body.get("to") or "").strip().upper()
    raw = body.get("change_date")
    d = _iso(raw) if raw not in (None, "") else None
    if raw not in (None, "") and d is None:
        raise HTTPException(400, "change_date must be a date (YYYY-MM-DD).")
    if d:
        if to not in ("MR", "EOL"):
            raise HTTPException(400, 'to must be "MR" or "EOL".')
        if to == cur:
            raise HTTPException(400, f"This rate is already {cur}.")
        dl, rl = _iso(lease.get("Delivery_Date")), _iso(lease.get("Redelivery_Date"))
        if (dl and d <= dl) or (rl and d > rl):
            raise HTTPException(400, f"The change date must be after delivery and by redelivery "
                                     f"({nice(dl) if dl else '?'} to {nice(rl) if rl else '?'}).")
        if to == "EOL" and any(r.get("Delivery_Condition") in (None, "") for r in evs):
            raise HTTPException(400, "Enter the delivery condition first (EOL needs it).")
    amt_raw, pd_raw = body.get("eol_paid_amount"), body.get("eol_paid_date")
    paid_sent = "eol_paid_amount" in body or "eol_paid_date" in body
    if paid_sent and (amt_raw in (None, "")) != (pd_raw in (None, "")):
        raise HTTPException(400, "EOL paid: enter both the amount and the date (or neither).")
    if amt_raw not in (None, "") and not _num_ok(amt_raw):
        raise HTTPException(400, "EOL paid: the amount must be a number.")
    if pd_raw not in (None, "") and _iso(pd_raw) is None:
        raise HTTPException(400, "EOL paid: the date must be a date (YYYY-MM-DD).")
    mb = str(body.get("mr_balance_at_eol") or "offset_against_eol").strip().lower()
    if "mr_balance_at_eol" in body and mb not in ("offset_against_eol", "retained_by_lessor"):
        raise HTTPException(400, 'mr_balance_at_eol must be "offset_against_eol" or "retained_by_lessor".')
    links = []
    for r in evs:
        try:
            p = json.loads(r["Params"]) if isinstance(r.get("Params"), str) and r["Params"].strip() else dict(r.get("Params") or {})
        except ValueError:
            p = {}
        if "change_date" in body:
            if d:
                p["type_change_date"], p["type_change_to"] = d, to
            else:
                p.pop("type_change_date", None)
                p.pop("type_change_to", None)
        if "eol_to_reserve" in body:
            if body.get("eol_to_reserve") in (True, "true", "yes", "Yes", 1):
                p["eol_to_reserve"] = True
            else:
                p.pop("eol_to_reserve", None)
        if "mr_balance_at_eol" in body:
            p["mr_balance_at_eol"] = mb
        if paid_sent:
            if amt_raw in (None, ""):
                p.pop("eol_paid_amount", None)
                p.pop("eol_paid_date", None)
            else:
                p["eol_paid_amount"], p["eol_paid_date"] = float(str(amt_raw).replace(",", "")), _iso(pd_raw)
        links.append({"sheet": "Lease_Events", "row": {**{k: v for k, v in r.items() if not k.startswith("_")},
                                                       "Params": json.dumps(p) if p else None}})
    out = _run(st.put_rate_table, ctx, tables=[], links=links)
    from fleet_erp.financial.rates_view import rate_window_fields
    f = rate_window_fields(links[0]["row"])
    out.update({"type_change": f["type_change"], "type_change_text": f["type_change_text"],
                "eol_to_reserve": f["eol_to_reserve"], "eol_paid": f["eol_paid"],
                "mr_balance_at_eol": f["mr_balance_at_eol"]})
    return _after_edit(ctx, out, reload)


# ───────────────────────── engine / APU replacement, balance carry (plan §1) ─────────────────────────

_REPLACE_SHEETS = ("Leases", "Fleet", "Unit_Movements", "Lease_Events", "Rate_History", "Rate_Tables", "Components",
                   "Events", "MR_Opening_Balances", "MR_Ledger", "Thrust_Map")


def _tables(ctx, sheets) -> dict:
    st = get_store()
    return {s: _run(st.table_get, ctx, s)["rows"] for s in sheets}


def _planned(t: dict, ups: dict, dels: dict, only=None) -> dict:
    """Table rows as they will be after a change (upserts merged by key, deletes removed)."""
    from fleet_erp.store.workbook import normalize_key
    out = {}
    for sheet in (only if only is not None else set(t) | set(ups) | set(dels)):
        sp = schema.spec(sheet)
        by: dict = {}
        for r in t.get(sheet) or []:
            rr = {c: v for c, v in r.items() if not str(c).startswith("_")}
            by[normalize_key(sp, rr)] = rr
        for kd in dels.get(sheet) or []:
            by.pop(normalize_key(sp, kd), None)
        for r in ups.get(sheet) or []:
            k = normalize_key(sp, r)
            by[k] = {**by.get(k, {}), **r}
        out[sheet] = list(by.values())
    return out


def _simulate(ctx, planned: dict):
    """The forecast run on the session's data with ``planned`` sheets replaced (only when the saved database
    is what the session shows). None when it cannot run."""
    b = _bucket(ctx)
    if _active(b) != "database" or b.get("ds") is None:
        return None
    from fleet_erp.financial import engine as fe
    from fleet_erp.ingestion.loader import Dataset
    sheets = dict(getattr(b["ds"], "sheets", None) or {})
    for k, rows in planned.items():
        sheets[k] = pd.DataFrame(rows)
    try:
        return fe.run_full(Dataset(sheets=sheets), b.get("proj"))
    except Exception:
        return None


def _forecast_lines(ctx):
    try:
        res = _H["finance"]() if _H.get("finance") and _active(_bucket(ctx)) == "database" else None
    except Exception:
        res = None
    return getattr(res, "lines", None)


@router.post("/db/leases/{lease_id}/replace-unit")
def db_replace_unit(lease_id: str, body: dict = Body(...), reload: bool = True):
    """Replace engine / APU (Overview). Body: {position LH | RH | APU, old_unit?, new_unit, date (installation),
    removal_date? (default the day before), removed_tsn?, removed_csn?, installed_tsn?, installed_csn?, notes?,
    rate_mode "same" | "new", new_rate? (the Rates form: {event_id?, tables, links}, or a list of them),
    delivery_condition? (an EOL rate's condition of the installed unit; default the removed unit's),
    opening_balance? {amount, date?, event_id?} (or a list), carry_balance? bool | [event_ids] (default false),
    carry_amounts? {event_id: amount} (default the whole balance), close_balance? {amount? (default the whole
    balance at removal), date?, event_id?, kind "paid" | "kept"} (or a list), dry_run?}.
    ONE change: Unit_Movements (removal + installation), Fleet position (when the date is today or earlier),
    Components, Lease_Events (old rate ends on the removal date, new rate from the installation date),
    Rate_History / Rate_Tables of a new rate, balances (MR_Opening_Balances / MR_Ledger).
    → {ok, dry_run, summary {…, texts [lines to show]}, changes, report}."""
    from fleet_erp.financial import replacement as R
    ctx = _ctx()
    t = _tables(ctx, _REPLACE_SHEETS)
    try:
        plan = R.plan_replacement(lease_id, body, t)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    s = plan["summary"]
    touched = set(plan["upserts"]) | set(plan["deletes"])
    sim = _simulate(ctx, _planned(t, plan["upserts"], plan["deletes"], only=touched))
    lines = getattr(sim, "lines", None)
    bal = {r["event_id"]: R.balance_month_end(lines, lease_id, r["event_id"], s["old_unit"], s["removal_date"])
           for r in s["rates"] if r.get("old_label")}
    manual = body.get("carry_amounts") or {}
    try:
        typed = {e: float(str(manual[e]).replace(",", "")) for e in plan["carry_events"] if manual.get(e) not in (None, "")}
    except (ValueError, AttributeError):
        raise HTTPException(400, "carry_amounts: each amount must be a number.")
    try:
        R.add_carry(plan, bal, typed)
        R.add_close(plan, bal)
    except ValueError as e:
        raise HTTPException(400, str(e))
    closed = {c["event_id"] for c in s["close_balance"]}
    for r in s["rates"]:
        e = r["event_id"]
        if r.get("old_label") and r.get("payment_type") != "EOL" and e not in plan["carry_events"] and e not in closed:
            s["balances_stay"].append({"event_id": e, "label": r["old_label"], "unit_id": s["old_unit"], "amount": bal.get(e)})
    planned = _planned(t, plan["upserts"], plan["deletes"])
    added, updated = components_changes(planned)
    if added or updated:
        plan["upserts"]["Components"] = added + updated
    s["components"] = {"added": [r["Component_ID"] for r in added], "updated": [r["Component_ID"] for r in updated]}
    s["texts"] = R.texts(s)
    dry = bool(body.get("dry_run"))
    out = _run(get_store().apply_rows, ctx, plan["upserts"], plan["deletes"], "replace unit", dry)
    res = {"ok": True, "dry_run": dry, "summary": s, "changes": out.get("changes", []), "report": out.get("report", [])}
    return res if dry else _after_edit(ctx, res, reload)


@router.post("/db/reserves/{lease_id}/carry")
def db_reserves_carry(lease_id: str, body: dict = Body(...), reload: bool = True):
    """Carry balance to… (Reserves & claims, on a balance line): {event_id, from_unit, to_unit, date, amount?
    (default the from-unit's whole balance at the close of the date), dry_run?} → a Transfer pair in MR_Ledger
    (−amount on the from-unit, +amount on the to-unit, Reference CARRY-…; no cash; one change). The from-unit
    keeps its balance − the amount (never forced to 0); more than its balance is refused. Both must be rates
    of the lease and the date inside both units' dates on it."""
    from fleet_erp.financial import replacement as R
    ctx = _ctx()
    e, fu, tu = _txt_id(body.get("event_id")), _txt_id(body.get("from_unit")), _txt_id(body.get("to_unit"))
    d = _iso(body.get("date")) if body.get("date") else None
    if d is None:
        raise HTTPException(400, "date must be a date (YYYY-MM-DD).")
    if not e or not fu or not tu:
        raise HTTPException(400, "event_id, from_unit and to_unit are required.")
    if fu == tu:
        raise HTTPException(400, "Pick another unit to carry the balance to.")
    t = _tables(ctx, ("Leases", "Lease_Events", "Fleet", "Components", "Events", "Unit_Movements", "MR_Ledger"))
    lease = R.lease_row(t, lease_id)
    if lease is None:
        raise HTTPException(404, f"Lease {lease_id} not found.")
    for u in (fu, tu):
        err = R.check_rate_key(lease_id, e, u, t, "balance")
        if err:
            raise HTTPException(400, err)
    err = R.check_window(lease_id, e, fu, d, t, "carry") or R.check_window(lease_id, e, tu, d, t, "carry", receiving=True)
    if err:
        raise HTTPException(400, err)
    lines = _forecast_lines(ctx)
    bal = R.balance_at(lines, lease_id, e, fu, d, t.get("MR_Ledger"))
    if body.get("amount") not in (None, ""):
        try:
            amount = float(str(body["amount"]).replace(",", ""))
        except ValueError:
            raise HTTPException(400, "amount must be a number.")
        if amount <= 0:
            raise HTTPException(400, "amount must be more than 0.")
    else:
        amount = bal
    if amount is None:
        raise HTTPException(400, f"The {e} balance of {fu} on {R.nice(d)} is not known — open the database (or type the amount).")
    if abs(amount) < 0.005:
        raise HTTPException(400, f"Nothing to carry: the {e} balance of {fu} on {R.nice(d)} is 0.00.")
    if bal is not None and amount > bal + 0.005:
        raise HTTPException(400, f"{R.money(amount)} is more than the {e} balance of {fu} on {R.nice(d)} ({R.money(bal)}).")
    to_bal = R.balance_at(lines, lease_id, e, tu, d, t.get("MR_Ledger")) or 0.0
    cur = next((r.get("Currency") for r in t["Lease_Events"] if _txt_id(r.get("Lease_ID")) == _txt_id(lease_id)
                and _txt_id(r.get("Event_ID")) == e and r.get("Currency")), None) or lease.get("Currency")
    rows = R.transfer_rows(lease_id, e, fu, tu, d, amount, cur)
    dry = bool(body.get("dry_run"))
    out = _run(get_store().apply_rows, ctx, {"MR_Ledger": rows}, None, "carry balance", dry)
    summary = {"event_id": e, "from_unit": fu, "to_unit": tu, "date": d, "amount": round(amount, 2),
               "from_balance_before": round(bal, 2) if bal is not None else None,
               "from_balance_after": round(bal - amount, 2) if bal is not None else None,
               "to_balance_before": round(to_bal, 2), "to_balance_after": round(to_bal + amount, 2),
               "reference": rows[0]["Reference"],
               "text": f"{R.money(amount)} from {fu} → {tu} on {R.nice(d)}"}
    res = {"ok": True, "dry_run": dry, "summary": summary, "changes": out.get("changes", []), "report": out.get("report", [])}
    return res if dry else _after_edit(ctx, res, reload)


@router.post("/db/assets")
def db_assets(body: dict = Body(...), reload: bool = True):
    """Add an asset (Lease Manager → one guided form; financial/assets.py has the body). Aircraft: {aircraft
    {tail, msn?, type?, family?, delivery?, manufacture_date?, owner?, operator?}, units [{position, serial,
    type?, thrust?, tsn?, csn?, installed?, status?}]}; spare engine / APU: {spare {serial, kind?, type?,
    thrust?, manufacture_date?, owner?, location {kind ground | installed | shop | leased_out, …}, status
    {tsn, csn, as_of, last_sv {event, date, tsn, csn}, llp_limiting_remaining?, apu_hours?, apu_cycles?}}}.
    dry_run? → nothing written. ONE change: Fleet + Components (type from the Thrust map when blank) +
    Unit_Movements (refused when a unit is fitted elsewhere on overlapping dates) + Unit_Status (the status
    entered). → {ok, dry_run, summary {kind, tail, units, status_rows, texts}, still_needed [{code, text, tab,
    unit?}], changes, report}."""
    from fleet_erp.financial import assets as A
    ctx = _ctx()
    t = _tables(ctx, ("Fleet", "Components", "Unit_Movements", "Events", "Thrust_Map", "LLP_Registry", "Unit_Status"))
    try:
        plan = A.plan_assets(body, t)
    except ValueError as e:
        raise HTTPException(400, str(e))
    ups = plan["upserts"]
    planned = _planned(t, ups, {}, only={"Fleet", "Components", "Unit_Movements", "Thrust_Map", "Events"})
    added, updated = components_changes(planned)
    mine = {str(r.get("Component_ID")).upper(): i for i, r in enumerate(ups.get("Components", []))}
    for r in added + updated:
        i = mine.get(str(r.get("Component_ID")).upper())
        if i is None:
            ups.setdefault("Components", []).append(r)
        else:
            ups["Components"][i] = {**ups["Components"][i], **{k: v for k, v in r.items()
                                                               if k in ("Unit_Type", "Unit_Kind") and v}}
    types = {str(r.get("Component_ID")): r.get("Unit_Type") for r in ups.get("Components", [])}
    for u in plan["summary"]["units"]:
        u["type"] = u.get("type") or types.get(u["serial"]) or None
    dry = bool(body.get("dry_run"))
    out = _run(get_store().apply_rows, ctx, ups, None, "add asset", dry)
    res = {"ok": True, "dry_run": dry, "summary": plan["summary"], "still_needed": plan["still_needed"],
           "changes": out.get("changes", []), "report": out.get("report", [])}
    return res if dry else _after_edit(ctx, res, reload)


_RATE_KEYED = {"mr_opening_balances": "balance", "mr_ledger": "entry"}


def _check_balance_row(ctx, sheet: str, row) -> list[str]:
    """A balance (MR_Opening_Balances) or claim / ledger row (MR_Ledger) entered in the app must name one of
    the lease's rates (plan §1): 400 with the rates it can go to. A claim / closed balance / transfer must be
    dated inside the unit's dates on the lease (400). Returns warnings: a row dated before the lease's
    Record from."""
    what = _RATE_KEYED.get(str(sheet).strip().lower())
    if not what or not isinstance(row, dict) or "Event_ID" not in row or not _txt_id(row.get("Lease_ID")):
        return []
    from fleet_erp.financial import replacement as R
    from fleet_erp.financial.loader import ledger_type
    typ = ledger_type(row.get("Type")) if what == "entry" else ""
    if what == "entry":
        what = {"CLAIM": "claim", "CLOSE_PAID": "closed balance", "CLOSE_KEPT": "closed balance",
                "TRANSFER": "carry"}.get(typ, "ledger entry")
    t = _tables(ctx, ("Leases", "Lease_Events", "Fleet", "Components", "Events", "Unit_Movements"))
    lid = _txt_id(row.get("Lease_ID"))
    lease = R.lease_row(t, lid)
    if lease is None:
        return []                    # not a lease of the database (a raw sheet edit): nothing to tie it to
    err = R.check_rate_key(lid, row.get("Event_ID"), row.get("Unit_ID"), t, what)
    if err:
        raise HTTPException(400, err)
    d = _iso(row.get("Date") if sheet.strip().lower() == "mr_ledger" else row.get("As_Of_Date"))
    if typ in ("CLAIM", "CLOSE_PAID", "CLOSE_KEPT", "TRANSFER") and d:
        err = R.check_window(lid, row.get("Event_ID"), _txt_id(row.get("Unit_ID")), d, t, what,
                             receiving=typ == "TRANSFER" and _num_ok(row.get("Amount")) and float(row.get("Amount") or 0) > 0)
        if err:
            raise HTTPException(400, err)
    rf = _iso(lease.get("Record_From"))
    warn = []
    if rf and d and d < rf:
        if what == "balance":
            warn.append(f"Dated before Record from ({R.nice(rf)}): it is used as the opening balance on {R.nice(rf)}.")
        else:
            warn.append(f"Dated before Record from ({R.nice(rf)}): this {what} is not recorded.")
    return warn


def _check_movement_row(ctx, sheet: str, row, key=None) -> None:
    """A Unit_Movements row: the unit cannot be fitted elsewhere on overlapping dates; TSN / CSN at removal not
    below TSN / CSN at installation (400)."""
    if str(sheet).strip().lower() != "unit_movements" or not isinstance(row, dict):
        return
    from fleet_erp.financial import assets as A
    rows = _tables(ctx, ("Unit_Movements",))["Unit_Movements"]
    if isinstance(key, dict):
        k = (_txt_id(key.get("Unit_ID")), _iso(key.get("Installed_Date")))
        rows = [r for r in rows if (_txt_id(r.get("Unit_ID")), _iso(r.get("Installed_Date"))) != k]
    k = (_txt_id(row.get("Unit_ID")), _iso(row.get("Installed_Date")))
    rows = [r for r in rows if (_txt_id(r.get("Unit_ID")), _iso(r.get("Installed_Date"))) != k]
    err = A.movement_error(row, rows)
    if err:
        raise HTTPException(400, err)


@router.get("/db/claims/check")
def db_claim_check(lease_id: str, event_id: str, date: str, amount: float | None = None, unit_id: str = "",
                   currency: str = "", invoice: float | None = None, contribution: float | None = None,
                   reference: str = "", old_reference: str = ""):
    """Checks a claim before it is saved: Max claimable (and which limit binds), the balance before /
    after, and warnings (above the reserve, cap, invoice; not reimbursable; no shop visit near the
    date; visit outside the lease; currency; duplicate). Reads only."""
    from fleet_erp.financial.claim_check import check_claim
    ctx = _ctx()
    st = get_store()
    t = {s: _run(st.table_get, ctx, s)["rows"] for s in ("Leases", "Lease_Events", "MR_Ledger", "Event_History")}
    lease = next((r for r in t["Leases"] if str(r.get("Lease_ID") or "") == lease_id), None)
    if lease is None:
        raise HTTPException(404, f"Lease {lease_id} not found.")
    same = lambda r: str(r.get("Lease_ID") or "") == lease_id and str(r.get("Event_ID") or "") == event_id \
        and str(r.get("Unit_ID") or "") in (unit_id, "")
    rates = [r for r in t["Lease_Events"] if same(r)]
    rate = next((r for r in rates if str(r.get("Unit_ID") or "") == unit_id), rates[0] if rates else None)
    claims = [{"date": str(r.get("Date") or "")[:10], "amount": r.get("Amount"), "reference": r.get("Reference")}
              for r in t["MR_Ledger"] if same(r) and str(r.get("Type") or "").lower() == "claim"
              and str(r.get("Reference") or "") != old_reference]
    d = pd.Timestamp(date).normalize()
    m = d.replace(day=1)
    balance = None
    visits: list = []
    tail = str(lease.get("Asset_ID") or "")
    try:
        res = _H["finance"]() if _H.get("finance") else None
        ll = getattr(res, "lines", None)
        if ll is not None and not ll.empty:
            g = ll[(ll["lease_id"].astype(str) == lease_id) & (ll["event_id"].astype(str) == event_id)]
            if unit_id:
                g = g[g["unit_id"].astype(str) == unit_id]
            mo = pd.to_datetime(g["month"])
            b = g[(g["type"] == "MR_BALANCE") & (mo < m)].sort_values("month")
            balance = float(b.iloc[-1]["amount"]) if not b.empty else 0.0
            acc = g[(g["type"] == "MR_ACCRUAL") & (mo == m)]["amount"].sum()
            days = (m + pd.offsets.MonthBegin(1) - m).days
            balance += float(acc) * d.day / days
            # actual claims entered earlier in the claim month
            balance -= sum(abs(float(c["amount"] or 0)) for c in claims          # claims are stored as positive amounts
                           if c["date"][:7] == d.strftime("%Y-%m") and c["date"] < date[:10] and _num_ok(c["amount"]))
        from api import main as _m
        ev = getattr(_m.STATE.get("proj"), "events", None)
        if ev is not None and not ev.empty:
            ids = ev["Event_ID"].astype(str)
            sel = ev[(ids.str.startswith("LLP_") if event_id.upper() == "LLP" else ids == event_id)
                     & ((ev["Unit_ID"].astype(str) == unit_id) if unit_id else (ev["Tail"].astype(str) == tail))]
            visits += [{"start": r["Date"], "back": r.get("Return_Date")} for _, r in sel.iterrows()]
    except Exception:
        pass
    visits += [{"start": r.get("Date"), "back": r.get("Return_Date") or r.get("Date")} for r in t["Event_History"]
               if str(r.get("Event_ID") or "") == event_id and str(r.get("Unit_ID") or "") in ((unit_id,) if unit_id else (tail,))]
    return check_claim(lease=lease, rate=rate, date=date, amount=amount, currency=currency or None, invoice=invoice,
                       contribution=contribution, reference=reference, balance=balance, claims=claims, visits=visits)


def _num_ok(v) -> bool:
    try:
        float(v or 0)
        return True
    except (TypeError, ValueError):
        return False


@router.post("/db/leases/{lease_id}/rename")
def db_lease_rename(lease_id: str, body: dict = Body(...), reload: bool = True):
    """{new_id} → the Lease_ID changes everywhere (rates, reserves, claims, provisions, documents)."""
    ctx = _ctx()
    return _after_edit(ctx, _run(get_store().rename_lease, ctx, lease_id, str(body.get("new_id") or "").strip()), reload)


# ───────────────────────── special provisions ─────────────────────────
def _prov_data(ctx):
    from fleet_erp.financial import provisions as pv
    st = get_store()
    t = {s: _run(st.table_get, ctx, s)["rows"] for s in ("Lease_Provisions", "Unit_Movements", "Fleet", "Components", "Leases")}
    return pv, t, pv.load(t)


@router.get("/db/provisions/{lease_id}")
def db_provisions(lease_id: str):
    """Special provisions of a lease + the engine / APU installations on its aircraft + the
    rent reductions they give (per installation: from, to, per month, total to date)."""
    ctx = _ctx()
    pv, t, data = _prov_data(ctx)
    lr = next((r for r in t["Leases"] if str(r.get("Lease_ID") or "") == lease_id), None)
    if lr is None:
        raise HTTPException(404, "No such lease.")
    def d(v):
        t = pd.to_datetime(v, errors="coerce") if v not in (None, "") else pd.NaT
        return None if pd.isna(t) else pd.Timestamp(t).normalize()
    lease = {"lease_id": lease_id, "asset_id": str(lr.get("Asset_ID") or ""), "delivery": d(lr.get("Delivery_Date")),
             "redelivery": d(lr.get("Redelivery_Date")), "currency": str(lr.get("Currency") or "USD")}
    today = pd.Timestamp.today().normalize()
    # the rent of each month from the forecast (when the saved database is shown), else the lease's rent
    rent: dict = {}
    try:
        res = _H["finance"]() if _H.get("finance") and _active(_bucket(ctx)) == "database" else None
        lines = getattr(res, "lines", None)
        if lines is not None and not lines.empty:
            rl = lines[(lines["lease_id"].astype(str) == lease_id) & (lines["type"] == "RENT")]
            rent = {pd.Timestamp(m): float(r) for m, r in zip(rl["month"], rl["rate"]) if r is not None and not pd.isna(r)}
    except Exception:
        rent = {}
    flat = None
    try:
        flat = float(lr.get("Monthly_Rent")) if lr.get("Monthly_Rent") not in (None, "") else None
    except (TypeError, ValueError):
        flat = None
    segs = []
    for sg in pv.segments(data, lease):
        horizon = lease["redelivery"] or (today + pd.DateOffset(years=1))
        by_month = rent or ({m: flat for m, _f in pv.monthly(sg, horizon)} if flat else {})
        lines = pv.reduction_lines(sg, by_month, horizon, lease["currency"])
        done = [x for x in lines if x["month"] <= today]
        f = lambda v: None if v is None else v.strftime("%Y-%m-%d")
        segs.append({"provision_id": sg["provision_id"], "unit_id": sg["unit_id"], "position": sg["position"],
                     "installed": f(sg["installed"]), "removed": f(sg["removed"]), "start": f(sg["start"]),
                     "end": f(sg["end"]) if not sg["open"] else None, "open": sg["open"],
                     "active": sg["start"] <= today and (sg["end"] is None or sg["end"] >= today or sg["open"]),
                     "per_month": lines[-1]["rate"] if lines else None, "settlement": sg["settlement"],
                     "period": sg.get("period") or "",
                     "settle_on": f(lease["redelivery"]) if sg["settlement"] == "end_of_lease" else None,
                     "to_date": round(-sum(x["amount"] for x in done), 2),
                     "this_month": round(-sum(x["amount"] for x in lines if x["month"] == today.replace(day=1)), 2)})
    provs = [{**{k: r.get(k) for k in ("Lease_ID", "Provision_ID", "Type", "Start_Date", "End_Date", "Notes")},
              "params": pv.params(r.get("Params"))}
             for r in t["Lease_Provisions"] if str(r.get("Lease_ID") or "") == lease_id]
    moves = [r for r in t["Unit_Movements"] if str(r.get("Tail") or "") == lease["asset_id"]]
    spares = [{"unit_id": u, "kind": k} for u, k in sorted(data["spares"].items())]
    repl = [{"unit_id": r["unit_id"], "position": r["position"], "provision_id": r["provision_id"],
             "start": r["start"].strftime("%Y-%m-%d") if r["start"] is not None else None,
             "end": r["end"].strftime("%Y-%m-%d") if r["end"] is not None else None} for r in pv.replaced(data, lease)]
    return {"lease_id": lease_id, "tail": lease["asset_id"], "currency": lease["currency"], "types": pv.PROVISION_TYPES,
            "replaced": repl,
            "provisions": provs, "movements": moves, "spares": spares, "reductions": segs}


_MOVE_COLS = {"Unit_ID": ("esn", "serial", "unit", "engine", "apu", "s/n", "sn", "unit_id", "component"),
              "Tail": ("tail", "aircraft", "registration", "reg", "a/c", "ac", "msn"),
              "Position": ("position", "pos", "slot"),
              "Installed_Date": ("install", "on date", "on wing", "fitted", "installation", "date on"),
              "Removed_Date": ("remov", "off date", "off wing", "date off"),
              "Notes": ("note", "remark", "comment", "reason")}


def _read_movements(data: bytes, name: str) -> tuple[list[dict], list[str]]:
    import io
    if name.lower().endswith((".csv", ".txt")):
        frames = {"csv": pd.read_csv(io.BytesIO(data), sep=None, engine="python")}
    else:
        frames = pd.read_excel(io.BytesIO(data), sheet_name=None)
    best, cols = None, {}
    for _n, df in frames.items():
        m: dict = {}
        for c in df.columns:
            lc = str(c).strip().lower()
            ctr = _move_col(lc)
            if ctr is not None:
                m.setdefault(ctr, c)
                continue
            for k, keys in _MOVE_COLS.items():
                if k not in m and any(x in lc for x in keys):
                    m[k] = c
                    break
        if "Unit_ID" in m and "Installed_Date" in m and (best is None or len(m) > len(cols)):
            best, cols = df, m
    if best is None:
        return [], ["No sheet with an engine / APU serial and an installation date column was found."]
    rows, issues = [], []
    for i, r in best.iterrows():
        g = lambda k: r.get(cols[k]) if k in cols else None
        uid = "" if pd.isna(g("Unit_ID")) else str(g("Unit_ID")).strip()
        on = pd.to_datetime(g("Installed_Date"), errors="coerce", dayfirst=True)
        if not uid or pd.isna(on):
            continue
        off = pd.to_datetime(g("Removed_Date"), errors="coerce", dayfirst=True) if "Removed_Date" in cols else pd.NaT
        tail = "" if "Tail" not in cols or pd.isna(g("Tail")) else str(g("Tail")).strip()
        if not tail:
            issues.append(f"Row {i + 2}: {uid} has no aircraft — skipped.")
            continue
        rows.append({"Unit_ID": uid, "Tail": tail,
                     "Position": "" if "Position" not in cols or pd.isna(g("Position")) else str(g("Position")).strip(),
                     "Installed_Date": on.strftime("%Y-%m-%d"),
                     "Removed_Date": None if pd.isna(off) else off.strftime("%Y-%m-%d"),
                     "Notes": "" if "Notes" not in cols or pd.isna(g("Notes")) else str(g("Notes")).strip(),
                     # TSN / CSN at installation (and at removal) — TSN as hours (h:mm text or a number)
                     "Installed_TSN": _hours(g("Installed_TSN")), "Installed_CSN": _num_or_none(g("Installed_CSN")),
                     "Removed_TSN": _hours(g("Removed_TSN")), "Removed_CSN": _num_or_none(g("Removed_CSN"))})
    return rows, issues


def _move_col(lc: str) -> str | None:
    """Counter columns of an installations file: TSN / CSN at installation or at removal."""
    for ctr in ("tsn", "csn"):
        if ctr in lc.replace("_", " ").split() or lc.startswith(ctr) or f"_{ctr}" in lc or f" {ctr}" in lc \
                or lc.endswith(ctr):
            return ("Removed_" if "remov" in lc or "off" in lc.split() else "Installed_") + ctr.upper()
    return None


@router.get("/db/movements/template")
def db_movements_template():
    """Sample installations file: every Unit_Movements column (fictional serials)."""
    cols = schema.columns("Unit_Movements")
    rows = [{"Unit_ID": "V10001", "Tail": "TS-ABC", "Position": "LH", "Installed_Date": "2024-03-15", "Removed_Date": None,
             "Notes": "Example — replace", "Part_No": "V2527-A5", "Installed_TSN": "35120:00", "Installed_CSN": 16020,
             "Removed_TSN": None, "Removed_CSN": None},
            {"Unit_ID": "V10002", "Tail": "TS-ABC", "Position": "RH", "Installed_Date": "2021-06-02", "Removed_Date": "2024-03-14",
             "Notes": "", "Part_No": "V2527-A5", "Installed_TSN": "28010:30", "Installed_CSN": 13100,
             "Removed_TSN": "33250:15", "Removed_CSN": 15400}]
    buf = io.BytesIO()
    pd.DataFrame(rows, columns=cols).to_excel(buf, index=False, sheet_name="Unit_Movements")
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX,
                             headers={"Content-Disposition": 'attachment; filename="installations_sample.xlsx"'})


@router.post("/db/movements/read")
async def db_movements_read(file: UploadFile = File(...)):
    """An installations / removals file (Excel or CSV) → rows to review. Nothing is saved."""
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        rows, issues = await run_in_threadpool(_read_movements, data, file.filename or "")
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")
    return {"rows": rows, "issues": issues}


@router.post("/db/movements/save")
def db_movements_save(body: dict = Body(...), reload: bool = True):
    """{rows: [{Unit_ID, Tail, Position, Installed_Date, Removed_Date, Notes}]} → merged into
    Unit_Movements by (Unit_ID, Installed_Date)."""
    ctx = _ctx()
    rows = [r for r in (body.get("rows") or []) if r.get("Unit_ID") and r.get("Installed_Date")]
    if not rows:
        raise HTTPException(400, "No rows to save.")
    out = _run(get_store().upsert_records, ctx, {"Unit_Movements": rows}, "movements")
    return _after_edit(ctx, _maybe_sync(ctx, "Unit_Movements", out), reload)


@router.post("/claims/read")
async def claims_read(file: UploadFile = File(...), lease_id: str = Form(""), event_id: str = Form("")):
    """Upload a claim invoice: kept with the lease in Documents; Claude reads the date, amount and
    reference to prefill the claim. Nothing is saved in MR_Ledger until the user confirms."""
    ctx = _ctx()
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    if len(data) > _MAX_DOC_BYTES:
        raise HTTPException(413, "File too large (max 25 MB).")
    st = get_store()
    if not _run(st.has_database, ctx):
        raise HTTPException(409, "Create your saved database first.")
    doc = _run(st.doc_put, ctx, data, file.filename or "claim", file.content_type or "",
               {"kind": "Invoice", "lease_id": lease_id.strip(), "asset_id": "", "year": None, "month": None,
                "notes": f"MR claim{(' ' + event_id) if event_id else ''}"})
    from fleet_erp.store import extract
    out = {"doc_id": doc["doc_id"], "file_name": doc.get("file_name"), "suggestion": None, "error": None}
    try:
        ex = await run_in_threadpool(extract.extract_invoice_lines, data, file.content_type or "",
                                     file.filename or "", _hints(ctx))
    except (extract.ExtractionUnavailable, extract.ExtractionFailed) as e:
        out["error"] = str(e)
        _run(st.doc_update, ctx, doc["doc_id"], {"status": "read", "extraction_status": "failed"})
        return out
    lines = ex.get("lines") or []
    mine = [x for x in lines if not event_id or str(x.get("Event_ID") or "").upper() == event_id.upper()] or lines
    y, m = next(((x.get("Year"), x.get("Month")) for x in mine if x.get("Year") and x.get("Month")), (None, None))
    date = str(ex.get("invoice_date") or "")[:10] or (f"{int(y):04d}-{int(m):02d}-01" if y and m else None)
    out["suggestion"] = {
        "date": date, "amount": round(sum(abs(float(x.get("Amount") or 0)) for x in mine), 2) or None,
        "reference": ex.get("invoice_no") or file.filename, "currency": ex.get("currency"),
        "event_id": next((str(x.get("Event_ID")) for x in mine if x.get("Event_ID")), event_id or None),
        "unit_id": next((str(x.get("Unit_ID")) for x in mine if x.get("Unit_ID")), None),
        "lines": [{"description": x.get("Notes") or x.get("Line_Type"), "amount": x.get("Amount"),
                   "event_id": x.get("Event_ID")} for x in lines],
    }
    _run(st.doc_update, ctx, doc["doc_id"], {"status": "read", "extraction_status": "extracted"})
    return out


# ───────────────────────── utilisation upload (aircraft, engines, APUs) ─────────────────────────
# One row per unit and period: Tail (aircraft) or serial (engine / APU), From, To, FH, FC, TSN, CSN.
# Saved into Historic_Utilization by calendar month (a longer period is split by days); the
# latest TSN / CSN can also update the unit's Unit_Status rows.
_UTIL_HEAD = ["Tail / Serial", "From", "To", "FH", "FC", "TSN", "CSN"]
_UTIL_COLS = {"Unit": ("tail / serial", "tail", "serial", "esn", "s/n", "sn", "unit", "registration", "reg", "aircraft", "msn"),
              "From": ("from", "start", "period start", "date from"),
              "To": ("to", "end", "period end", "date to", "until"),
              "FH": ("fh", "flight hour", "hours", "hrs"),
              "FC": ("fc", "flight cycle", "cycles", "cyc", "landings"),
              "TSN": ("tsn", "time since new"),
              "CSN": ("csn", "cycles since new")}


def _util_units(ctx) -> list[dict]:
    """The user's aircraft, engines and APUs (from Fleet and Components), for the sample file."""
    st = get_store()
    out, seen = [], set()

    def add(uid, kind):
        uid = str(uid or "").strip()
        if uid and uid.lower() not in ("nan", "none") and uid not in seen:
            seen.add(uid)
            out.append({"Unit": uid, "Kind": kind})
    try:
        fleet = _run(st.table_get, ctx, "Fleet", None, 0)["rows"]
    except HTTPException:
        fleet = []
    for r in fleet:
        k = str(r.get("Asset_Kind") or "Aircraft").strip().lower()
        if k.startswith("air") or not k:
            add(r.get("Tail"), "Aircraft")
            add(r.get("LHENG_ESN"), "Engine")
            add(r.get("RHENG_ESN"), "Engine")
            add(r.get("APU_SN"), "APU")
        else:
            add(r.get("Tail"), "APU" if "apu" in k else "Engine")
    try:
        comps = _run(st.table_get, ctx, "Components", None, 0)["rows"]
    except HTTPException:
        comps = []
    for r in comps:
        uk = str(r.get("Unit_Kind") or "").upper()
        if uk in ("ENGINE", "APU"):
            add(r.get("Component_ID"), "APU" if uk == "APU" else "Engine")
    return out


@router.get("/db/utilisation/template")
def db_utilisation_template():
    """Sample utilisation file: one row per aircraft, engine and APU of the database, figures blank."""
    ctx = _ctx()
    units = [u["Unit"] for u in _util_units(ctx)][:3] or ["SX-ABC", "V10001", "P-1001"]
    ex = [(310.5, 142, 41250.5, 19820), (305.0, 140, 38110.0, 17405), (295.0, 160, 21030.0, 30210)]
    df = pd.DataFrame([{"Tail / Serial": u, "From": "2026-10-01", "To": "2026-10-31", "FH": fh, "FC": fc, "TSN": tsn, "CSN": csn}
                       for u, (fh, fc, tsn, csn) in zip(units, ex)], columns=_UTIL_HEAD)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Utilisation", index=False)
        ws = xw.sheets["Utilisation"]
        for col, w in zip("ABCDEFG", (18, 12, 12, 10, 10, 12, 12)):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX, headers={
        "Content-Disposition": "attachment; filename=utilisation_sample.xlsx"})


def _num_or_none(v):
    try:
        if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
            return None
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _read_utilisation(data: bytes, name: str, sheet: str | None, colmap: dict | None = None,
                      values: tuple = ("FH", "FC", "TSN", "CSN"), need: tuple = ("FH", "FC")) -> dict:
    colmap = colmap or _UTIL_COLS
    if name.lower().endswith((".csv", ".txt")):
        frames = {"csv": pd.read_csv(io.BytesIO(data), sep=None, engine="python")}
    else:
        frames = pd.read_excel(io.BytesIO(data), sheet_name=None)

    def match(df):
        m: dict = {}
        for c in df.columns:
            lc = str(c).strip().lower()
            for k, keys in colmap.items():
                if k in m:
                    continue
                if lc in keys or any(lc.startswith(x) for x in keys if len(x) > 2):
                    m[k] = c
                    break
        return m
    names = list(frames)
    if sheet and sheet in frames:
        pick, cols = sheet, match(frames[sheet])
    else:
        pick, cols = None, {}
        for n, df in frames.items():
            m = match(df)
            if "Unit" in m and any(x in m for x in need) and len(m) > len(cols):
                pick, cols = n, m
    if pick is None or "Unit" not in cols:
        return {"sheets": names, "sheet": pick, "rows": [],
                "issues": [f"No tab with a Tail / Serial column and {' or '.join(need)} was found — choose the tab."]}
    df = frames[pick]
    rows, issues = [], []
    for i, r in df.iterrows():
        g = lambda k: r.get(cols[k]) if k in cols else None
        uid = g("Unit")
        uid = "" if uid is None or (not isinstance(uid, str) and pd.isna(uid)) else str(uid).strip()
        vals = {k: _num_or_none(g(k)) for k in values}
        if not uid or all(v is None for v in vals.values()):
            continue
        d0 = pd.to_datetime(g("From"), errors="coerce", dayfirst=True)
        d1 = pd.to_datetime(g("To"), errors="coerce", dayfirst=True)
        if pd.isna(d0) and pd.isna(d1):
            issues.append(f"Row {i + 2}: {uid} has no From / To date — skipped.")
            continue
        if pd.isna(d0):
            d0 = d1.replace(day=1)
        if pd.isna(d1):
            d1 = d0 + pd.offsets.MonthEnd(0)
        if d1 < d0:
            issues.append(f"Row {i + 2}: {uid} To is before From — skipped.")
            continue
        rows.append({"Unit": uid, "From": d0.strftime("%Y-%m-%d"), "To": d1.strftime("%Y-%m-%d"), **vals})
    return {"sheets": names, "sheet": pick, "rows": rows, "issues": issues}


@router.post("/db/utilisation/read")
async def db_utilisation_read(file: UploadFile = File(...), sheet: str = Form("")):
    """A utilisation file (Excel — any tab — or CSV) → rows to review. Nothing is saved."""
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        return await run_in_threadpool(_read_utilisation, data, file.filename or "", sheet.strip() or None)
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")


def _util_kind(k) -> str:
    """Kind as Historic_Utilization keeps it: blank = airframe, else ENGINE / APU / …"""
    k = str(k or "").strip().upper()
    return "" if not k or k.startswith(("AIR", "A/C", "AC")) else ("ENGINE" if k.startswith("ENG") else k)


def utilisation_months(row: dict) -> list[dict]:
    """One period → Historic_Utilization rows by calendar month (FH / FC split by days)."""
    d0, d1 = pd.Timestamp(row["From"]), pd.Timestamp(row["To"])
    days = (d1 - d0).days + 1
    out, m = [], d0.replace(day=1)
    while m <= d1:
        a, b = max(d0, m), min(d1, m + pd.offsets.MonthEnd(0))
        share = ((b - a).days + 1) / days
        rec = {"Tail": row["Unit"], "Year": int(m.year), "Month": int(m.month), "Unit_Kind": _util_kind(row.get("Kind")),
               "Period_From": row["From"], "Period_To": row["To"]}
        for k, col in (("FH", "FHs"), ("FC", "FCs")):
            v = row.get(k)
            rec[col] = None if v is None else round(float(v) * share, 2)
        last = b == d1
        rec["TSN"] = row.get("TSN") if last else None
        rec["CSN"] = row.get("CSN") if last else None
        out.append(rec)
        m = m + pd.offsets.MonthBegin(1)
    return out


@router.post("/db/utilisation/save")
def db_utilisation_save(body: dict = Body(...), reload: bool = True):
    """{rows: [{Unit, Kind, From, To, FH, FC, TSN, CSN}], update_status: bool} → Historic_Utilization
    (by Tail / serial, Year, Month). With update_status, the latest TSN / CSN of each unit goes into
    its Unit_Status rows (with TSN_CSN_As_Of = the period end)."""
    ctx = _ctx()
    rows = [r for r in (body.get("rows") or []) if r.get("Unit") and (r.get("From") or r.get("To"))]
    if not rows:
        raise HTTPException(400, "No rows to save.")
    # the kind (aircraft / engine / APU) comes from the database: tails and serials are unique
    kinds = {u["Unit"].upper(): u["Kind"] for u in _util_units(ctx)}
    hist: list[dict] = []
    for r in rows:
        hist += utilisation_months({**r, "Kind": kinds.get(str(r["Unit"]).strip().upper(), r.get("Kind") or "")})
    recs: dict = {"Historic_Utilization": hist}
    if body.get("update_status"):
        latest: dict[str, dict] = {}
        for r in rows:
            if r.get("TSN") is None and r.get("CSN") is None:
                continue
            if r["Unit"] not in latest or r["To"] > latest[r["Unit"]]["To"]:
                latest[r["Unit"]] = r
        if latest:
            us = _run(get_store().table_get, ctx, "Unit_Status", None, 0)["rows"]
            st = []
            for u in us:
                lr = latest.get(str(u.get("Unit_ID") or "").strip())
                if lr:
                    rec = {"Unit_ID": u["Unit_ID"], "Event_ID": u["Event_ID"], "TSN_CSN_As_Of": lr["To"]}
                    if lr.get("TSN") is not None:
                        rec["TSN"] = lr["TSN"]
                    if lr.get("CSN") is not None:
                        rec["CSN"] = lr["CSN"]
                    st.append(rec)
            if st:
                recs["Unit_Status"] = st
    res = _run(get_store().upsert_records, ctx, recs, "utilisation")
    out = _after_edit(ctx, res, reload)
    if isinstance(out, dict):
        out = {**out, "months": len(hist), "status_rows": len(recs.get("Unit_Status", []))}
    return out


# ───────────────────────── derate upload (engines) ─────────────────────────
# Tail / Serial, From, To, Average derate %. A tail stands for the engines installed on it; each
# calendar month of the period gets the average. Saved into Derate (Unit_ID, Year, Month, Derate_Pct).
_DERATE_HEAD = ["Tail / Serial", "From", "To", "Average derate %"]
_DERATE_COLS = {"Unit": _UTIL_COLS["Unit"], "From": _UTIL_COLS["From"], "To": _UTIL_COLS["To"],
                "Derate": ("average derate", "avg derate", "derate", "average", "%")}


@router.get("/db/derate/template")
def db_derate_template():
    """Sample derate file: one row per engine of the database, figures blank."""
    ctx = _ctx()
    units = [u["Unit"] for u in _util_units(ctx) if u["Kind"] == "Engine"][:2] or ["V10001", "V10002"]
    df = pd.DataFrame([{"Tail / Serial": u, "From": "2026-10-01", "To": "2026-10-31", "Average derate %": d}
                       for u, d in zip(units, (12.5, 10.0))], columns=_DERATE_HEAD)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Derate", index=False)
        ws = xw.sheets["Derate"]
        for col, w in zip("ABCD", (18, 12, 12, 18)):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX, headers={
        "Content-Disposition": "attachment; filename=derate_sample.xlsx"})


@router.post("/db/derate/read")
async def db_derate_read(file: UploadFile = File(...), sheet: str = Form("")):
    """A derate file (Excel — any tab — or CSV) → rows to review. Nothing is saved."""
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        out = await run_in_threadpool(_read_utilisation, data, file.filename or "", sheet.strip() or None,
                                      _DERATE_COLS, ("Derate",), ("Derate",))
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")
    for r in out["rows"]:                      # a cell formatted as % arrives as 0.12 → 12
        v = r.get("Derate")
        if v is not None and 0 < v < 1:
            r["Derate"] = round(v * 100, 4)
    return out


def _engines_of(ctx) -> dict[str, list[str]]:
    """Tail → the ESNs installed on it (Fleet LH / RH, Components installed on the tail)."""
    st, out = get_store(), {}
    try:
        for r in _run(st.table_get, ctx, "Fleet", None, 0)["rows"]:
            es = [str(r.get(c) or "").strip() for c in ("LHENG_ESN", "RHENG_ESN")]
            out.setdefault(str(r.get("Tail") or "").strip().upper(), []).extend(e for e in es if e and e.lower() != "nan")
    except HTTPException:
        pass
    try:
        for r in _run(st.table_get, ctx, "Components", None, 0)["rows"]:
            if str(r.get("Unit_Kind") or "").upper() == "ENGINE" and r.get("Installed_On_Tail"):
                lst = out.setdefault(str(r["Installed_On_Tail"]).strip().upper(), [])
                if str(r["Component_ID"]) not in lst:
                    lst.append(str(r["Component_ID"]))
    except HTTPException:
        pass
    return out


@router.post("/db/derate/save")
def db_derate_save(body: dict = Body(...), reload: bool = True):
    """{rows: [{Unit, From, To, Derate}]} → Derate rows (Unit_ID, Year, Month, Derate_Pct). A tail is
    saved for each engine on it."""
    ctx = _ctx()
    rows = [r for r in (body.get("rows") or []) if r.get("Unit") and r.get("Derate") is not None and (r.get("From") or r.get("To"))]
    if not rows:
        raise HTTPException(400, "No rows to save.")
    engines = _engines_of(ctx)
    recs, skipped = [], []
    for r in rows:
        u = str(r["Unit"]).strip()
        units = engines.get(u.upper()) or [u]
        d0, d1 = pd.Timestamp(r.get("From") or r["To"]), pd.Timestamp(r.get("To") or r["From"])
        m = d0.replace(day=1)
        while m <= d1:
            for uid in units:
                recs.append({"Unit_ID": uid, "Year": int(m.year), "Month": int(m.month), "Derate_Pct": float(r["Derate"])})
            m = m + pd.offsets.MonthBegin(1)
    res = _run(get_store().upsert_records, ctx, {"Derate": recs}, "derate")
    out = _after_edit(ctx, res, reload)
    if isinstance(out, dict):
        out = {**out, "months": len(recs)}
    return out


# ───────────────────────── engines location (installation / removal log) ─────────────────────────
# A log with one row per event — Date, Booking (INSTALLATION / REMOVAL), SN / BN, A/C, Position, TSN,
# CSN … (the format of the engine removals report). Each installation is paired with the next removal
# of the same engine → Unit_Movements (on wing from … to …). The latest record of an engine says
# where it is now. Rent reductions (special provisions) read Unit_Movements directly.
_LOG_COLS = {"Date": ("date", "event date", "movement date"),
             "Booking": ("booking", "action", "event", "movement", "transaction"),
             "Unit": ("sn / bn", "sn/bn", "esn", "sn", "serial", "s/n", "serial no", "engine"),
             "Tail": ("a/c", "ac", "aircraft", "tail", "registration", "reg"),
             "Position": ("position", "pos"),
             "TSN": ("tsn",), "CSN": ("csn",),
             "Part": ("partno", "part no", "p/n", "pn", "part number")}


def _hours(v):
    """TSN as hours: a duration ([h]:mm in Excel), a number or 'h:mm' text."""
    try:
        if v is None or pd.isna(v) or str(v).strip() == "":
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, pd.Timedelta) or hasattr(v, "total_seconds"):
        return round(v.total_seconds() / 3600, 2)
    if hasattr(v, "hour") and hasattr(v, "minute") and not hasattr(v, "year"):
        return round(v.hour + v.minute / 60, 2)
    t = str(v).strip()
    if ":" in t:
        try:
            h, m = t.split(":")[:2]
            return round(int(h) + int(m) / 60, 2)
        except ValueError:
            return None
    return _num_or_none(t)


def _fleet_tails(ctx) -> dict[str, str]:
    """Tail code (DVS) → Fleet tail (SX-DVS), and every tail → itself."""
    from fleet_erp.financial.contract_apply import tail_code
    out = {}
    for sheet, col in (("Fleet", "Tail"), ("Leases", "Asset_ID")):
        try:
            for r in _run(get_store().table_get, ctx, sheet, None, 0)["rows"]:
                t = str(r.get(col) or "").strip()
                if t:
                    out[t.upper()] = t
                    out.setdefault(tail_code(t).upper(), t)
        except HTTPException:
            pass
    return out


def read_engine_log(data: bytes, name: str, tails: dict[str, str]) -> dict:
    if name.lower().endswith((".csv", ".txt")):
        frames = {"csv": pd.read_csv(io.BytesIO(data), sep=None, engine="python")}
    else:
        frames = pd.read_excel(io.BytesIO(data), sheet_name=None)
    best, cols = None, {}
    for _n, df in frames.items():
        m: dict = {}
        heads = [(c, str(c).strip().lower()) for c in df.columns]
        for k, keys in _LOG_COLS.items():
            hit = next((c for c, lc in heads if lc in keys and c not in m.values()), None)
            if hit is None:
                hit = next((c for c, lc in heads if c not in m.values() and any(lc.startswith(x) for x in keys if len(x) > 3)), None)
            if hit is not None:
                m[k] = hit
        if all(k in m for k in ("Date", "Booking", "Unit", "Tail")) and len(m) > len(cols):
            best, cols = df, m
    if best is None:
        return {"movements": [], "events": 0, "issues": ["No tab with Date, Booking (installation / removal), serial and aircraft columns was found."]}
    ev, issues = [], []
    for i, r in best.iterrows():
        g = lambda k: r.get(cols[k]) if k in cols else None
        d = pd.to_datetime(g("Date"), errors="coerce", dayfirst=True)
        b = str(g("Booking") or "").strip().upper()
        uid = g("Unit")
        uid = "" if uid is None or (not isinstance(uid, str) and pd.isna(uid)) else str(uid).strip()
        ac = g("Tail")
        ac = "" if ac is None or (not isinstance(ac, str) and pd.isna(ac)) else str(ac).strip()
        if pd.isna(d) or not uid or not b:
            continue
        kind = "IN" if b.startswith("INST") or b in ("ON", "FIT", "FITTED") else "OUT" if b.startswith("REM") or b in ("OFF",) else ""
        if not kind:
            continue
        pos = g("Position")
        ev.append({"date": pd.Timestamp(d).normalize(), "kind": kind, "unit": uid,
                   "tail": tails.get(ac.upper(), ac), "pos": "" if pos is None or (not isinstance(pos, str) and pd.isna(pos)) else str(pos).strip(),
                   "tsn": _hours(g("TSN")), "csn": _num_or_none(g("CSN")),
                   "part": "" if g("Part") is None or (not isinstance(g("Part"), str) and pd.isna(g("Part"))) else str(g("Part")).strip()})
    if not ev:
        return {"movements": [], "events": 0, "issues": ["No installation or removal rows were found."]}
    first = min(e["date"] for e in ev)
    ev.sort(key=lambda e: (e["unit"], e["date"], 0 if e["kind"] == "OUT" else 1))
    moves: list[dict] = []
    open_: dict[str, dict] = {}
    f = lambda t: t.strftime("%Y-%m-%d")
    for e in ev:
        cur = open_.get(e["unit"])
        if e["kind"] == "IN":
            if cur is not None:                # installed again without a removal in between
                cur["Removed_Date"] = f(e["date"])
                issues.append(f"{e['unit']}: installed on {e['tail']} on {f(e['date'])} without a removal from {cur['Tail']} — closed that day.")
                moves.append(cur)
            open_[e["unit"]] = {"Unit_ID": e["unit"], "Tail": e["tail"], "Position": e["pos"], "Installed_Date": f(e["date"]),
                                "Removed_Date": None, "Notes": "", "Part_No": e["part"],
                                "Installed_TSN": e["tsn"], "Installed_CSN": e["csn"], "Removed_TSN": None, "Removed_CSN": None}
        else:
            if cur is not None and (not e["tail"] or cur["Tail"] == e["tail"]):
                cur.update({"Removed_Date": f(e["date"]), "Removed_TSN": e["tsn"], "Removed_CSN": e["csn"]})
                moves.append(cur)
                open_.pop(e["unit"])
            else:                              # on wing before the first record of the file
                moves.append({"Unit_ID": e["unit"], "Tail": e["tail"], "Position": e["pos"], "Installed_Date": f(first),
                              "Removed_Date": f(e["date"]), "Notes": f"Installed before {first:%d/%m/%Y} (first record of the file)",
                              "Part_No": e["part"], "Installed_TSN": None, "Installed_CSN": None,
                              "Removed_TSN": e["tsn"], "Removed_CSN": e["csn"]})
    moves += list(open_.values())
    moves.sort(key=lambda m: (m["Installed_Date"], m["Unit_ID"]))
    return {"movements": moves, "events": len(ev), "issues": issues}


@router.post("/db/engines/read")
async def db_engines_read(file: UploadFile = File(...)):
    """An engine installations / removals log (Excel or CSV) → on-wing periods to review. Nothing is saved."""
    ctx = _ctx()
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    tails = _fleet_tails(ctx)
    try:
        out = await run_in_threadpool(read_engine_log, data, file.filename or "", tails)
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")
    out["locations"] = engine_locations(out["movements"])
    return out


def engine_locations(moves: list[dict]) -> list[dict]:
    """Where each engine is now: its latest on-wing period — open = on that aircraft."""
    last: dict[str, dict] = {}
    for m in moves:
        k = str(m.get("Unit_ID") or "")
        key = (str(m.get("Removed_Date") or "9999"), str(m.get("Installed_Date") or ""))
        if k and (k not in last or key > last[k][0]):
            last[k] = (key, m)
    out = []
    for k, (_key, m) in sorted(last.items()):
        on = not m.get("Removed_Date")
        out.append({"unit_id": k, "status": "On wing" if on else "Removed", "tail": m.get("Tail") or "",
                    "position": m.get("Position") or "", "since": str(m.get("Installed_Date") if on else m.get("Removed_Date"))[:10],
                    "tsn": m.get("Installed_TSN") if on else m.get("Removed_TSN"),
                    "csn": m.get("Installed_CSN") if on else m.get("Removed_CSN")})
    return out


@router.get("/db/engines/locations")
def db_engines_locations():
    ctx = _ctx()
    rows = _run(get_store().table_get, ctx, "Unit_Movements", None, 0)["rows"]
    return engine_locations(rows)


@router.post("/db/engines/save")
def db_engines_save(body: dict = Body(...), reload: bool = True):
    """{movements: [...]} from /db/engines/read → Unit_Movements. A removal whose installation was
    before the file closes the matching open period already in the database."""
    ctx = _ctx()
    moves = [m for m in (body.get("movements") or []) if m.get("Unit_ID") and m.get("Installed_Date")]
    if not moves:
        raise HTTPException(400, "No rows to save.")
    have = _run(get_store().table_get, ctx, "Unit_Movements", None, 0)["rows"]
    open_db = {}
    for r in have:
        if not r.get("Removed_Date"):
            open_db.setdefault(str(r.get("Unit_ID")), []).append(r)
    recs = []
    for m in moves:
        if str(m.get("Notes") or "").lower().startswith("installed before"):
            hit = [r for r in open_db.get(str(m["Unit_ID"]), [])
                   if str(r.get("Tail")) == str(m.get("Tail")) and str(r.get("Installed_Date"))[:10] <= str(m["Removed_Date"])]
            if hit:
                r = hit[0]
                recs.append({"Unit_ID": r["Unit_ID"], "Installed_Date": str(r["Installed_Date"])[:10],
                             "Removed_Date": m["Removed_Date"], "Removed_TSN": m.get("Removed_TSN"), "Removed_CSN": m.get("Removed_CSN")})
                continue
        recs.append(m)
    res = _run(get_store().upsert_records, ctx, {"Unit_Movements": recs}, "engines")
    out = _after_edit(ctx, res, reload)
    if isinstance(out, dict):
        out = {**out, "saved": len(recs)}
    return out


@router.delete("/db/table/{sheet}/rows")
def db_table_clear(sheet: str, reload: bool = True):
    """Erase every row of one table (the rest of the database is kept)."""
    ctx = _ctx()
    return _after_edit(ctx, _run(get_store().table_clear, ctx, sheet), reload)


# ───────────────────────── LLP catalogue (manufacturer limits and prices) ─────────────────────────
_CAT_COLS = {"Engine_Type": ("engine type", "engine model", "engine_type", "model", "type"),
             "LLP_PN": ("llp_pn", "part number", "part no", "partno", "p/n", "pn", "part"),
             "Description": ("description", "part name", "name", "nomenclature"),
             "Thrust": ("thrust", "thrust rating", "rating", "application", "variant", "note"),
             "Life_Limit_Cycles": ("life_limit_cycles", "life limit", "limit", "cycle limit", "certified life", "life", "cycles"),
             "Catalog_Price": ("catalog_price", "catalogue price", "catalog price", "list price", "price", "cost", "clp"),
             "Currency": ("currency", "ccy"),
             "Price_Year": ("price_year", "price year", "catalogue year", "catalog year", "year"),
             "Manufacturer": ("manufacturer", "oem", "mfr")}


@router.get("/db/llp-catalog/template")
def db_llp_catalog_template():
    from fleet_erp.store.schema import _STATUS_COLUMNS
    buf = io.BytesIO()
    pd.DataFrame([
        {"Engine_Type": "V2500-A5", "LLP_PN": "PN-0001", "Thrust": "", "Description": "Fan disk", "Life_Limit_Cycles": 20000,
         "Catalog_Price": 520000, "Currency": "USD", "Price_Year": 2026, "Manufacturer": "IAE", "Notes": "Example — replace"},
        {"Engine_Type": "V2500-A5", "LLP_PN": "PN-0001", "Thrust": "", "Description": "Fan disk", "Life_Limit_Cycles": 20000,
         "Catalog_Price": 548600, "Currency": "USD", "Price_Year": 2027, "Manufacturer": "IAE", "Notes": "Same part, next year's price"},
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "PN-0101", "Thrust": "33K", "Description": "HPT stage 1 disk", "Life_Limit_Cycles": 15000,
         "Catalog_Price": 690000, "Currency": "USD", "Price_Year": 2026, "Manufacturer": "Pratt & Whitney", "Notes": "Limit for the 33K thrust"},
    ], columns=[c for c in _STATUS_COLUMNS["LLP_Catalog"] if c != "Price_History"]).to_excel(buf, index=False, sheet_name="LLP_Catalog")
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX,
                             headers={"Content-Disposition": 'attachment; filename="LLP_catalogue_sample.xlsx"'})


def read_llp_catalog(data: bytes, name: str, engine_type: str = "") -> dict:
    if name.lower().endswith((".csv", ".txt")):
        frames = {"csv": pd.read_csv(io.BytesIO(data), sep=None, engine="python")}
    else:
        frames = pd.read_excel(io.BytesIO(data), sheet_name=None)
    best, cols, tab = None, {}, ""
    for n, df in frames.items():
        for skip in range(0, 6):                 # header may sit under a title block
            d = df if skip == 0 else pd.read_excel(io.BytesIO(data), sheet_name=n, skiprows=skip) if not name.lower().endswith((".csv", ".txt")) else df
            heads = [(c, str(c).strip().lower()) for c in d.columns]
            m: dict = {}
            for k, keys in _CAT_COLS.items():
                hit = next((c for c, lc in heads if lc in keys and c not in m.values()), None)
                if hit is None:
                    hit = next((c for c, lc in heads if c not in m.values() and any(x in lc for x in keys if len(x) > 4)), None)
                if hit is not None:
                    m[k] = hit
            if "LLP_PN" in m and "Life_Limit_Cycles" in m and len(m) > len(cols):
                best, cols, tab = d, m, n
            if "LLP_PN" in m:
                break
    if best is None:
        return {"rows": [], "issues": ["No tab with part number and life limit columns was found."]}
    import re as _re
    year_cols = []
    for c in best.columns:
        mm = _re.search(r"(?<!\d)(19|20)(\d\d)(?!\d)", str(c))
        if mm and (c not in cols.values() or c == cols.get("Catalog_Price")):
            year_cols.append((c, int(mm.group(0))))
            if c == cols.get("Catalog_Price"):          # "Price 2027" is a year column, not the price
                cols.pop("Catalog_Price")
    rows, issues = [], []
    for _, r in best.iterrows():
        g = lambda k: r.get(cols[k]) if k in cols else None
        pn = g("LLP_PN")
        if pn is None or (not isinstance(pn, str) and pd.isna(pn)) or not str(pn).strip():
            continue
        lim = _num_or_none(g("Life_Limit_Cycles"))
        et = str(engine_type or "").strip() or ("" if g("Engine_Type") is None or (not isinstance(g("Engine_Type"), str) and pd.isna(g("Engine_Type"))) else str(g("Engine_Type")).strip())
        if not et:
            issues.append(f"{pn}: no engine type — choose one before saving.")
        row = {"Engine_Type": et, "LLP_PN": str(pn).strip(), "Life_Limit_Cycles": lim,
               "Catalog_Price": _num_or_none(g("Catalog_Price"))}
        row["Thrust"] = ""
        for k in ("Thrust", "Description", "Currency", "Price_Year", "Manufacturer"):
            v = g(k)
            if v is not None and not (not isinstance(v, str) and pd.isna(v)) and str(v).strip():
                row[k] = str(v).strip() if k != "Price_Year" else (_num_or_none(v) and int(_num_or_none(v)))
        if row["Thrust"]:
            from fleet_erp.technical.engine import norm_thrust
            row["Thrust"] = norm_thrust(row["Thrust"])
        row.setdefault("Currency", "USD")
        if lim is None:
            issues.append(f"{pn}: no life limit.")
        hist = {}
        if row.get("Catalog_Price") is not None and row.get("Price_Year"):
            hist[int(row["Price_Year"])] = row["Catalog_Price"]
        for c, y in year_cols:                     # prices side by side: "2025", "Price 2026" …
            v = _num_or_none(r.get(c))
            if v is not None:
                hist[y] = v
        row["_hist"] = hist
        rows.append(row)
    # one row per part: the years of a part (one row per year, or year columns) → Price_History
    out: dict = {}
    for row in rows:
        k = (row["Engine_Type"], row["LLP_PN"], row.get("Thrust") or "")
        cur = out.get(k)
        if cur is None:
            out[k] = cur = {**row, "_hist": {}}
        cur["_hist"].update(row["_hist"])
        for f in ("Description", "Life_Limit_Cycles", "Manufacturer", "Currency"):
            if cur.get(f) in (None, "") and row.get(f) not in (None, ""):
                cur[f] = row[f]
    rows = []
    for row in out.values():
        h = row.pop("_hist")
        if h:
            y = max(h)
            row["Price_Year"], row["Catalog_Price"] = y, h[y]
            row["Price_History"] = json.dumps({str(k): h[k] for k in sorted(h)})
        rows.append(row)
    return {"rows": rows, "sheet": tab, "issues": issues}


@router.post("/db/llp-catalog/read")
async def db_llp_catalog_read(file: UploadFile = File(...), engine_type: str = ""):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        return await run_in_threadpool(read_llp_catalog, data, file.filename or "", engine_type)
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")


@router.post("/db/llp-catalog/save")
def db_llp_catalog_save(body: dict = Body(...), reload: bool = True):
    ctx = _ctx()
    rows = [r for r in (body.get("rows") or []) if r.get("LLP_PN") and r.get("Engine_Type")]
    if not rows:
        raise HTTPException(400, "No rows with an engine type and part number.")
    # keep the price years already saved for a part: a new year adds to its history
    from fleet_erp.technical.engine import price_history
    old = {(str(r.get("Engine_Type") or ""), str(r.get("LLP_PN") or ""), str(r.get("Thrust") or "")): r
           for r in _run(get_store().table_get, ctx, "LLP_Catalog")["rows"]}
    for r in rows:
        o = old.get((str(r.get("Engine_Type") or ""), str(r.get("LLP_PN") or ""), str(r.get("Thrust") or "")))
        h = price_history(o.get("Price_History")) if o else {}
        if o and o.get("Catalog_Price") not in (None, "") and o.get("Price_Year") not in (None, ""):
            h.setdefault(int(float(o["Price_Year"])), float(o["Catalog_Price"]))
        h.update(price_history(r.get("Price_History")))
        if r.get("Catalog_Price") is not None and r.get("Price_Year"):
            h[int(r["Price_Year"])] = float(r["Catalog_Price"])
        if h:
            y = max(h)
            r["Price_Year"], r["Catalog_Price"] = y, h[y]
            r["Price_History"] = json.dumps({str(k): h[k] for k in sorted(h)})
    out = _after_edit(ctx, _run(get_store().upsert_records, ctx, {"LLP_Catalog": rows}, "llp-catalog"), reload)
    return {**out, "saved": len(rows)} if isinstance(out, dict) else out


# ───────────────────────── thrust map (aircraft type → engine thrust) ─────────────────────────
_TM_COLS = {"Aircraft_Type": ("aircraft type", "aircraft_type", "ac type", "a/c type", "aircraft", "type", "family"),
            "Engine_Type": ("engine type", "engine_type", "engine model", "engine"),
            "Thrust": ("thrust", "thrust rating", "rating"),
            "Notes": ("notes", "note", "comment")}


def read_thrust_map(data: bytes, name: str) -> dict:
    from fleet_erp.technical.engine import norm_thrust
    frames = {"csv": pd.read_csv(io.BytesIO(data), sep=None, engine="python")} if name.lower().endswith((".csv", ".txt")) \
        else pd.read_excel(io.BytesIO(data), sheet_name=None)
    for _n, df in frames.items():
        heads = [(c, str(c).strip().lower()) for c in df.columns]
        m: dict = {}
        for k, keys in _TM_COLS.items():      # most specific first: "engine type" before "type"
            hit = next((c for c, lc in heads if lc in keys and c not in m.values()), None)
            if hit is not None:
                m[k] = hit
        if m.get("Engine_Type") is not None and m.get("Aircraft_Type") == m.get("Engine_Type"):
            m.pop("Aircraft_Type")
        if "Aircraft_Type" not in m or "Thrust" not in m:
            continue
        rows, issues = [], []
        for _, r in df.iterrows():
            def g(k):
                v = r.get(m[k]) if k in m else None
                return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v).strip()
            ac, th = g("Aircraft_Type"), norm_thrust(g("Thrust"))
            if not ac:
                continue
            if not th:
                issues.append(f"{ac}: no thrust.")
                continue
            rows.append({"Aircraft_Type": ac, "Engine_Type": g("Engine_Type"), "Thrust": th, "Notes": g("Notes")})
        return {"rows": rows, "issues": issues}
    return {"rows": [], "issues": ["No tab with aircraft type and thrust columns was found."]}


@router.post("/db/thrust-map/read")
async def db_thrust_map_read(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        return await run_in_threadpool(read_thrust_map, data, file.filename or "")
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")


@router.post("/db/thrust-map/save")
def db_thrust_map_save(body: dict = Body(...), reload: bool = True):
    ctx = _ctx()
    rows = [r for r in (body.get("rows") or []) if r.get("Aircraft_Type") and r.get("Thrust")]
    if not rows:
        raise HTTPException(400, "No rows with an aircraft type and thrust.")
    out = _after_edit(ctx, _run(get_store().upsert_records, ctx, {"Thrust_Map": rows}, "thrust-map"), reload)
    return {**out, "saved": len(rows)} if isinstance(out, dict) else out


@router.delete("/db/rates/{lease_id}/event")
def db_rates_delete(lease_id: str, event_id: str, unit_id: str = "", drop_tables: bool = False,
                    dry_run: bool = False, reload: bool = True):
    """Delete one rate in ONE change: its Lease_Events rows (every period) and its Rate_History rows;
    drop_tables=true also removes the rate tables no other rate (any lease) uses. Ids compared trimmed.
    dry_run=true → what would go, nothing written. → {ok, removed: {lease_events, rate_history, rate_tables}}."""
    ctx = _ctx()
    out = _run(get_store().delete_rate, ctx, lease_id, event_id, unit_id, drop_tables, dry_run)
    return out if dry_run else _after_edit(ctx, out, reload)


@router.delete("/db/rates/{lease_id}/setting")
def db_rates_delete_setting(lease_id: str, event_id: str, unit_id: str = "", drop_tables: bool = False,
                            dry_run: bool = False, reload: bool = True):
    """Same as DELETE /db/rates/{lease_id}/event (the rate card's other route)."""
    return db_rates_delete(lease_id, event_id, unit_id, drop_tables, dry_run, reload)


_REG_COLS = {"Unit_ID": ("unit_id", "esn", "engine serial", "engine s/n", "engine sn", "engine", "apu serial", "apu s/n", "unit"),
             "LLP_PN": ("llp_pn", "part number", "part no", "partno", "p/n", "pn"),
             "LLP_SN": ("llp_sn", "serial number", "serial no", "s/n", "sn", "part serial"),
             "Description": ("description", "part name", "name", "nomenclature"),
             "CSN": ("csn", "cycles since new", "cycles used", "slsv", "cycles"),
             "Limit_Cycles": ("limit_cycles", "life limit", "limit", "cycle limit", "certified life"),
             "ToGo": ("togo", "to go", "cycles remaining", "remaining", "cycles to go"),
             "Unit_Kind": ("unit_kind", "unit kind", "kind"),
             "Counter": ("counter",)}


@router.get("/db/llp-registry/template")
def db_llp_registry_template():
    """Sample LLP list: every LLP_Registry column the table shows (fictional parts)."""
    buf = io.BytesIO()
    pd.DataFrame([
        {"Unit_ID": "V10001", "Unit_Kind": "ENGINE", "LLP_PN": "PN-0001", "LLP_SN": "SN-0001", "Description": "Fan disk",
         "Counter": "FC", "Limit_Cycles": 20000, "ToGo": 5800, "SLSV": 14200, "Expected_Date": None},
        {"Unit_ID": "V10001", "Unit_Kind": "ENGINE", "LLP_PN": "PN-0002", "LLP_SN": "SN-0002", "Description": "HPT stage 1 disk",
         "Counter": "FC", "Limit_Cycles": 20000, "ToGo": 650, "SLSV": 19350, "Expected_Date": None},
        {"Unit_ID": "A20001", "Unit_Kind": "APU", "LLP_PN": "PN-0501", "LLP_SN": "SN-0501", "Description": "Turbine wheel",
         "Counter": "FC", "Limit_Cycles": None, "ToGo": None, "SLSV": 8100, "Expected_Date": None},
    ], columns=schema.columns("LLP_Registry")).to_excel(buf, index=False, sheet_name="LLP_Registry")
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX,
                             headers={"Content-Disposition": 'attachment; filename="LLP_registry_sample.xlsx"'})


def read_llp_registry(data: bytes, name: str, unit_id: str = "") -> dict:
    """An engine / APU LLP status sheet → LLP_Registry rows (SLSV = cycles used)."""
    csv = name.lower().endswith((".csv", ".txt"))
    frames = {"csv": pd.read_csv(io.BytesIO(data), sep=None, engine="python")} if csv else pd.read_excel(io.BytesIO(data), sheet_name=None)
    best, cols, tab = None, {}, ""
    for n, df in frames.items():
        for skip in range(0, 8):                 # header may sit under a title block
            d = df if skip == 0 or csv else pd.read_excel(io.BytesIO(data), sheet_name=n, skiprows=skip)
            heads = [(c, str(c).strip().lower()) for c in d.columns]
            m: dict = {}
            for k, keys in _REG_COLS.items():
                hit = next((c for c, lc in heads if lc in keys and c not in m.values()), None)
                if hit is None:
                    hit = next((c for c, lc in heads if c not in m.values() and any(x in lc for x in keys if len(x) > 4)), None)
                if hit is not None:
                    m[k] = hit
            if "LLP_PN" in m and len(m) > len(cols):
                best, cols, tab = d, m, n
            if "LLP_PN" in m:
                break
    if best is None:
        return {"rows": [], "issues": ["No tab with a part number column was found."]}
    blank = lambda v: v is None or (not isinstance(v, str) and pd.isna(v)) or not str(v).strip()
    rows, issues = [], []
    for _, r in best.iterrows():
        g = lambda k: r.get(cols[k]) if k in cols else None
        pn = g("LLP_PN")
        if blank(pn):
            continue
        uid = str(unit_id or "").strip() or ("" if blank(g("Unit_ID")) else str(g("Unit_ID")).strip())
        sn = "" if blank(g("LLP_SN")) else str(g("LLP_SN")).strip()
        lim, togo, csn = _num_or_none(g("Limit_Cycles")), _num_or_none(g("ToGo")), _num_or_none(g("CSN"))
        if csn is None and lim is not None and togo is not None:
            csn = lim - togo
        if togo is None and lim is not None and csn is not None:
            togo = lim - csn
        if not uid:
            issues.append(f"{pn}: no engine / APU serial — choose one before saving.")
        if not sn:
            issues.append(f"{pn}: no part serial number.")
        if csn is None:
            issues.append(f"{pn} {sn}: no cycles used (CSN) — counted as 0.")
        kind = "ENGINE" if blank(g("Unit_Kind")) else str(g("Unit_Kind")).strip().upper()
        rows.append({"Unit_ID": uid, "Unit_Kind": kind, "LLP_PN": str(pn).strip(), "LLP_SN": sn,
                     "Description": None if blank(g("Description")) else str(g("Description")).strip(),
                     "Counter": "FC" if blank(g("Counter")) else str(g("Counter")).strip().upper(),
                     "Limit_Cycles": lim, "ToGo": togo, "SLSV": csn if csn is not None else 0})
    return {"rows": rows, "sheet": tab, "issues": issues}


@router.post("/db/llp-registry/read")
async def db_llp_registry_read(file: UploadFile = File(...), unit_id: str = ""):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        return await run_in_threadpool(read_llp_registry, data, file.filename or "", unit_id)
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")


@router.post("/db/llp-registry/save")
def db_llp_registry_save(body: dict = Body(...), reload: bool = True):
    """Save LLP rows; replace=True first removes the engine's LLPs that are not in the file
    (parts replaced since the last list)."""
    ctx = _ctx()
    rows = [r for r in (body.get("rows") or []) if r.get("LLP_PN") and r.get("Unit_ID") and r.get("LLP_SN")]
    if not rows:
        raise HTTPException(400, "No rows with an engine / APU serial, part number and serial number.")
    st = get_store()
    removed = 0
    if body.get("replace", True):
        units = {str(r["Unit_ID"]) for r in rows}
        keep = {(str(r["Unit_ID"]), str(r["LLP_PN"]), str(r["LLP_SN"])) for r in rows}
        old = lambda r: str(r.get("Unit_ID") or "") in units and \
            (str(r.get("Unit_ID") or ""), str(r.get("LLP_PN") or ""), str(r.get("LLP_SN") or "")) not in keep
        removed = sum(1 for r in _run(st.table_get, ctx, "LLP_Registry")["rows"] if old(r))
        if removed:
            _run(st.table_delete_where, ctx, "LLP_Registry", old)
    out = _after_edit(ctx, _run(st.upsert_records, ctx, {"LLP_Registry": rows}, "llp-registry"), reload)
    return {**out, "saved": len(rows), "removed": removed} if isinstance(out, dict) else out


@router.get("/db/thrust-map/template")
def db_thrust_map_template():
    buf = io.BytesIO()
    pd.DataFrame([{"Aircraft_Type": "A320neo", "Engine_Type": "PW1100G-JM", "Thrust": "27K", "Notes": "Example — replace"},
                  {"Aircraft_Type": "A321neo", "Engine_Type": "PW1100G-JM", "Thrust": "33K", "Notes": ""},
                  {"Aircraft_Type": "A320ceo", "Engine_Type": "V2500-A5", "Thrust": "27K", "Notes": ""}],
                 columns=["Aircraft_Type", "Engine_Type", "Thrust", "Notes"]).to_excel(buf, index=False, sheet_name="Thrust_Map")
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX,
                             headers={"Content-Disposition": 'attachment; filename="thrust_map_sample.xlsx"'})


@router.get("/db/engines/template")
def db_engines_template():
    buf = io.BytesIO()
    pd.DataFrame([{"Date": "2025-03-14", "Booking": "Removal", "SN / BN": "V10001", "A/C": "SX-ABC", "Position": "LH", "TSN": "40210:30", "CSN": 19310, "PartNo": "V2527-A5"},
                  {"Date": "2025-03-15", "Booking": "Installation", "SN / BN": "V10003", "A/C": "SX-ABC", "Position": "LH", "TSN": "35120:00", "CSN": 16020, "PartNo": "V2527-A5"},
                  {"Date": "2025-06-02", "Booking": "Installation", "SN / BN": "V10001", "A/C": "SX-ABD", "Position": "RH", "TSN": "40210:30", "CSN": 19310, "PartNo": "V2527-A5"}],
                 columns=["Date", "Booking", "SN / BN", "A/C", "Position", "TSN", "CSN", "PartNo"]).to_excel(buf, index=False, sheet_name="Engine_Movements")
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type=_XLSX,
                             headers={"Content-Disposition": 'attachment; filename="engines_location_sample.xlsx"'})
