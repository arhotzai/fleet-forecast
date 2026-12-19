"""Refresh after an edit (user report 2026-12-19: 12Y rate changed, Cash Flows unchanged; every edit
re-opened the whole database). Contract-only edits patch the session in place ("fast"); anything
technical re-opens the database ("full"). Fast must give exactly what a full re-open gives.
Fictional data only (tests/store/realistic_fixture.py)."""
import time

import pandas as pd
import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

import realistic_fixture as rf
from helpers import USERS, XLSX, make_store, principal
from api import db_routes, main
from fleet_erp import store as store_mod
from fleet_erp.financial import engine as fin_engine

A = {"x-test-user": "A"}
UID = USERS["A"][0]


def _client(n_aircraft):
    st, _ = make_store("sqlite")
    store_mod.set_store(st)

    async def fake_user(req: Request):
        uid, tok = USERS[req.headers.get("x-test-user", "A")]
        main._current_user.set(uid)
        main._current_token.set(tok)

    main.app.dependency_overrides[main.require_user] = fake_user
    for uid, _ in USERS.values():
        main.SESSIONS.pop(uid, None)
    c = TestClient(main.app)
    raw = rf.to_bytes(rf.build(n_aircraft))
    assert c.post("/db/preview", files={"file": ("db.xlsx", raw, XLSX)}, headers=A).status_code == 200
    r = c.post("/db/save", json={"resolutions": []}, headers=A)
    assert r.status_code == 200, r.text
    assert c.post("/db/open", headers=A).status_code == 200
    c.store = st
    return c


def _teardown():
    main.app.dependency_overrides.clear()
    store_mod.set_store(None)
    for uid, _ in USERS.values():
        main.SESSIONS.pop(uid, None)


@pytest.fixture
def small():
    c = _client(3)
    yield c
    _teardown()


@pytest.fixture(scope="module")
def big():
    c = _client(rf.N_AIRCRAFT)
    yield c
    _teardown()


def _bucket():
    return main.SESSIONS[UID]


def _same_ds(a, b):
    assert list(a.sheets) == list(b.sheets)
    for name in a.sheets:
        pd.testing.assert_frame_equal(a.sheets[name], b.sheets[name], check_exact=True, obj=name)
    assert a.issues == b.issues


def _cash(c, asset="FX-001"):
    r = c.get(f"/finance/cashflows/asset?asset={asset}&kind=AIRCRAFT&mode=combined", headers=A)
    assert r.status_code == 200, r.text
    return r.json()


def _assert_fast_equals_full(c, with_numbers=True):
    """The session after the fast refresh == the session after a full re-open (data + numbers)."""
    b = _bucket()
    fast_ds, fast_proj, fast_eff = b["ds"], b["proj"], b.get("eff")
    fast_lines = fin_engine.run_full(fast_ds, fast_proj).lines if with_numbers else None
    fast_cash = _cash(c) if with_numbers else None
    db_routes._load_into_session(principal("A"))
    b = _bucket()
    _same_ds(fast_ds, b["ds"])
    if fast_eff is not None:
        _same_ds(fast_eff[1], main._effective(b["ds"]))
    pd.testing.assert_frame_equal(fast_proj.events, b["proj"].events)
    if with_numbers:
        pd.testing.assert_frame_equal(fast_lines, fin_engine.run_full(b["ds"], b["proj"]).lines, check_exact=True)
        assert _cash(c) == fast_cash


def _edit_ok(r, mode):
    assert r.status_code == 200, r.text
    js = r.json()
    assert js["refresh"]["mode"] == mode, js["refresh"]
    assert "error" not in js["refresh"] and "session_error" not in js
    assert isinstance(js["refresh"]["ms"], int)
    return js


def _rate(c, lease="L-FX-001", event="12Y"):
    rows = c.get("/db/table/Lease_Events", headers=A).json()["rows"]
    return next(x for x in rows if x["Lease_ID"] == lease and x["Event_ID"] == event)


# ── fast == full, for each kind of contract edit ──
def test_rate_edit_fast_equals_full(small):
    c = small
    _cash(c)                                   # finance computed before the edit (cache to drop)
    _edit_ok(c.post("/db/rates/L-FX-001/event", json={"event_id": "12Y", "unit_id": "", "changes": {"Rate": 7123}},
                    headers=A), "fast")
    assert _bucket()["fin"] is None
    rates = {l["rate"] for l in _cash(c)["lines"] if l.get("event_id") == "12Y" and str(l.get("month")).startswith("2026")
             and l.get("rate") is not None}
    assert rates and all(abs(float(r) - 7123) < 1e-6 or float(r) > 7123 for r in rates)
    _assert_fast_equals_full(c)


def test_rate_history_edit_fast_equals_full(small):
    c = small
    _cash(c)
    row = {"Lease_ID": "L-FX-001", "Event_ID": "12Y", "Effective_From": "2026-05-01", "Rate": 8100,
           "Basis": "MONTH", "Currency": "USD", "Reason": "Amendment", "Source": "Letter"}
    _edit_ok(c.post("/db/table/Rate_History/row", json={"row": row}, headers=A), "fast")
    _assert_fast_equals_full(c)


def test_balance_and_claim_edit_fast_equals_full(small):
    c = small
    _cash(c)
    claim = {"Lease_ID": "L-FX-002", "Event_ID": "48MT", "Date": "2026-07-15", "Type": "Claim",
             "Reference": "CLM-T-1", "Amount": 15000, "Currency": "USD"}
    _edit_ok(c.post("/db/table/MR_Ledger/row", json={"row": claim}, headers=A), "fast")
    key = {"Lease_ID": "L-FX-002", "Event_ID": "24MT", "Unit_ID": "", "As_Of_Date": "2025-12-31"}
    _edit_ok(c.put("/db/table/MR_Opening_Balances/row", json={"key": key, "row": {"Balance": 61000}}, headers=A),
             "fast")
    _assert_fast_equals_full(c)


def test_lease_edit_fast_equals_full(small):
    c = small
    _cash(c)
    _edit_ok(c.put("/db/table/Leases/row", json={"key": {"Lease_ID": "L-FX-003"}, "row": {"Monthly_Rent": 199000}},
                   headers=A), "fast")
    _edit_ok(c.put("/db/table/Lease_Periods/row", json={"key": {"Lease_ID": "L-FX-003", "Period_No": 2},
                                                         "row": {"Monthly_Rent": 188000}}, headers=A), "fast")
    _assert_fast_equals_full(c)


def test_finance_config_setting_is_fast_technical_is_full(small):
    c = small
    _edit_ok(c.post("/db/table/Config/row", json={"row": {"Setting": "Control_From", "Value": "2026-01"}}, headers=A),
             "fast")
    _assert_fast_equals_full(c, with_numbers=False)
    _edit_ok(c.put("/db/table/Config/row", json={"key": {"Setting": "As_Of_Date"}, "row": {"Value": "2026-11-14"}},
                   headers=A), "full")


def test_technical_edit_reopens_in_full(small):
    c = small
    proj0 = _bucket()["proj"]
    key = {"Unit_ID": "FX-001", "Event_ID": "6Y"}
    _edit_ok(c.put("/db/table/Unit_Status/row", json={"key": key, "row": {"SLSV_Months": 12.5}}, headers=A), "full")
    assert _bucket()["proj"] is not proj0


def test_mixed_edits_since_open_fall_back_to_full(small):
    c = small
    # a technical change saved without a refresh, then a rate edit: the rate edit must re-open fully
    r = c.put("/db/table/Fleet/row?reload=false", json={"key": {"Tail": "FX-002"}, "row": {"MSN": 7999}}, headers=A)
    assert r.status_code == 200 and r.json()["refresh"]["mode"] == "deferred"
    _edit_ok(c.post("/db/rates/L-FX-001/event", json={"event_id": "12Y", "unit_id": "", "changes": {"Rate": 7001}},
                    headers=A), "full")
    fl = _bucket()["ds"].get("Fleet")
    assert int(fl.loc[fl["Tail"] == "FX-002", "MSN"].iloc[0]) == 7999


# ── never silently stale ──
def test_refresh_error_is_reported_and_next_finance_read_retries(small, monkeypatch):
    c = small
    good = db_routes._H["load_session"]

    def broken(raw):
        raise HTTPException(422, "Could not process workbook: test")
    monkeypatch.setitem(db_routes._H, "load_session", broken)
    r = c.put("/db/table/Unit_Status/row", json={"key": {"Unit_ID": "FX-001", "Event_ID": "6Y"},
                                                  "row": {"SLSV_Months": 13.0}}, headers=A)
    assert r.status_code == 200
    js = r.json()
    assert js["refresh"]["mode"] == "full" and "test" in str(js["refresh"]["error"])
    assert "test" in str(js["session_error"])
    assert _bucket()["db_stale"] is True
    st = c.get("/db/status", headers=A).json()
    assert st["session_current"] is False and st["session_stale"] is True
    monkeypatch.setitem(db_routes._H, "load_session", good)
    monkeypatch.setattr(db_routes, "STALE_RETRY_S", 0.0)
    _cash(c)                                   # the finance read brings the session up to date
    assert not _bucket().get("db_stale")
    us = _bucket()["ds"].get("Unit_Status")
    m = (us["Unit_ID"] == "FX-001") & (us["Event_ID"] == "6Y")
    assert float(us.loc[m, "SLSV_Months"].iloc[0]) == 13.0
    assert c.get("/db/status", headers=A).json()["session_current"] is True


def test_deferred_refresh_happens_on_next_finance_read(small):
    c = small
    _cash(c)
    r = c.post("/db/rates/L-FX-001/event?reload=false", json={"event_id": "12Y", "unit_id": "",
                                                              "changes": {"Rate": 6543}}, headers=A)
    assert r.status_code == 200 and r.json()["refresh"]["mode"] == "deferred"
    assert c.get("/db/version", headers=A).json()["session_current"] is False
    rates = {float(l["rate"]) for l in _cash(c)["lines"] if l.get("event_id") == "12Y"
             and str(l.get("month")).startswith("2026") and l.get("rate") is not None}
    assert 6543.0 in rates or min(rates) >= 6543.0
    assert c.get("/db/version", headers=A).json()["session_current"] is True


# ── version stamp for the frontend ──
def test_status_version_stamp(small):
    c = small
    st = c.get("/db/status", headers=A).json()
    assert st["db_version"] and st["session_version"] == st["db_version"] and st["session_current"] is True
    v = c.get("/db/version", headers=A).json()
    assert v["session_current"] is True and v["db_version"] == st["db_version"]
    # a write the session has not seen (no refresh) → not current
    c.store.upsert_records(principal("A"), {"Rate_History": [{"Lease_ID": "L-FX-001", "Event_ID": "24MT",
                                                               "Effective_From": "2026-09-01", "Rate": 2500}]})
    v2 = c.get("/db/version", headers=A).json()
    assert v2["db_version"] != v["db_version"] and v2["session_current"] is False
    # an edit through the app refreshes the session (fast: both writes were contract-only) → current again
    _edit_ok(c.post("/db/rates/L-FX-001/event", json={"event_id": "12Y", "unit_id": "", "changes": {"Rate": 7002}},
                    headers=A), "fast")
    assert c.get("/db/version", headers=A).json()["session_current"] is True
    # a new browser tab: cleared session → not current until opened again
    assert c.post("/data/clear", headers=A).status_code == 200
    v3 = c.get("/db/version", headers=A).json()
    assert v3["session_current"] is False and v3["session_version"] is None


def test_write_from_elsewhere_forces_full(small):
    c = small
    st = c.store
    t = st.tenant(principal("A"))
    st._update_tenant(principal("A"), t["id"], {"last_updated_at": "2099-01-01T00:00:00+00:00"})  # not logged here
    assert c.get("/db/version", headers=A).json()["session_current"] is False
    _edit_ok(c.post("/db/rates/L-FX-001/event", json={"event_id": "12Y", "unit_id": "", "changes": {"Rate": 7003}},
                    headers=A), "full")


def test_document_change_moves_the_stamp(small):
    c = small
    v = c.get("/db/version", headers=A).json()["db_version"]
    r = c.post("/documents", files={"file": ("inv.pdf", b"%PDF-1.4 fictional", "application/pdf")},
               data={"kind": "Invoice", "lease_id": "L-FX-001"}, headers=A)
    assert r.status_code == 200, r.text
    assert c.get("/db/version", headers=A).json()["db_version"] != v


# ── realistic size: exact and fast ──
def test_realistic_rate_edit_refresh_is_fast_and_exact(big):
    c = big
    ev = _rate(c)
    t = time.perf_counter()
    js = _edit_ok(c.post("/db/rates/L-FX-001/event", json={"event_id": "12Y", "unit_id": "",
                                                           "changes": {"Rate": ev["Rate"] + 11}}, headers=A), "fast")
    route_s = time.perf_counter() - t
    assert js["refresh"]["ms"] < 2000, js["refresh"]
    assert route_s < 2.0, route_s
    _assert_fast_equals_full(c, with_numbers=False)
