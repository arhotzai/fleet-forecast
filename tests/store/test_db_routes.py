"""API: /db/*, /documents* through FastAPI with two users on both backends.
Isolation: user B can neither read, write, erase nor download user A's rows or files
through ANY route."""
import json
import io

import pandas as pd
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from helpers import USERS, XLSX, make_store, needs_test_db, read_test_db, sample_bytes, to_xlsx
from api import main
from fleet_erp import store as store_mod
from fleet_erp.store.workbook import read_workbook


@pytest.fixture(params=["sqlite", "supabase"])
def api(request, monkeypatch):
    # The bundled SAMPLE workbook trips track A's C05 (blank SLSV, no Event_History); C-check
    # blocking is covered in test_store_core, so the API tests run without C-checks.
    from fleet_erp.store import checks
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [])
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)     # never call the real API in tests
    st, fake = make_store(request.param)
    store_mod.set_store(st)

    async def fake_user(req: Request):
        who = req.headers.get("x-test-user", "A")
        uid, tok = USERS[who]
        main._current_user.set(uid)
        main._current_token.set(tok)

    main.app.dependency_overrides[main.require_user] = fake_user
    monkeypatch.setattr(main, "_verify_password", lambda tok, pw: pw == "pw")
    for uid, _ in USERS.values():
        main.SESSIONS.pop(uid, None)
    client = TestClient(main.app)
    client.store, client.fake = st, fake
    try:
        yield client
    finally:
        main.app.dependency_overrides.clear()
        store_mod.set_store(None)
        for uid, _ in USERS.values():
            main.SESSIONS.pop(uid, None)


def as_(who):
    return {"x-test-user": who}


def _preview(c, raw, who="A"):
    return c.post("/db/preview", files={"file": ("db.xlsx", raw, XLSX)}, headers=as_(who))


def _create_db(c, who="A", raw=None):
    r = _preview(c, raw or sample_bytes(), who)
    assert r.status_code == 200, r.text
    r = c.post("/db/save", json={"resolutions": []}, headers=as_(who))
    assert r.status_code == 200, r.text
    return r.json()


def _upload_doc(c, who="A", data=b"%PDF-1.4 secret of A", kind="Invoice"):
    r = c.post("/documents", files={"file": ("inv.pdf", data, "application/pdf")},
               data={"kind": kind, "lease_id": "L1", "year": "2026", "month": "3"}, headers=as_(who))
    assert r.status_code == 200, r.text
    return r.json()


def test_session_mode_returns_409(api):
    st = api.get("/db/status", headers=as_("A")).json()
    assert st["has_database"] is False and st["counts"] == {}
    for m, path, kw in [("post", "/db/load", {}), ("get", "/db/export", {}),
                        ("post", "/db/erase", {"json": {"confirm": "ERASE"}}),
                        ("get", "/db/table/Fleet", {}),
                        ("post", "/db/table/Fleet/row", {"json": {"row": {"Tail": "X"}}}),
                        ("put", "/db/table/Fleet/row", {"json": {"key": {"Tail": "X"}, "row": {}}}),
                        ("delete", "/db/table/Fleet/row", {"json": {"key": {"Tail": "X"}}}),
                        ("get", "/db/audit", {}), ("post", "/db/save", {"json": {}})]:
        r = api.request(m.upper(), path, headers=as_("A"), **kw)
        assert r.status_code == 409, (path, r.status_code, r.text)
    # open on an empty account keeps the app empty
    assert api.post("/db/open", headers=as_("A")).json() == {"has_database": False, "loaded": False}


def test_preview_save_load_open_export(api):
    r = _preview(api, sample_bytes())
    body = r.json()
    assert r.status_code == 200 and body["conflicts"] == [] and body["changes"]
    assert all(set(c) >= {"sheet", "new", "changed", "unchanged"} for c in body["changes"])
    r = api.post("/db/save", json={"resolutions": []}, headers=as_("A"))
    assert r.status_code == 200 and r.json()["ok"]
    st = api.get("/db/status", headers=as_("A")).json()
    assert st["has_database"] and st["counts"]["Fleet"] > 0 and st["last_updated_at"]
    # app start: session cleared, then /db/open loads the database
    api.post("/data/clear", headers=as_("A"))
    assert api.get("/snapshot", headers=as_("A")).json()["loaded"] is False
    r = api.post("/db/open", headers=as_("A"))
    assert r.status_code == 200 and r.json()["loaded"] is True
    assert api.get("/snapshot", headers=as_("A")).json()["loaded"] is True
    assert api.post("/db/load", headers=as_("A")).json()["loaded"] is True
    r = api.get("/db/export", headers=as_("A"))
    assert r.status_code == 200 and "filename=" in r.headers["content-disposition"]
    orig, _ = read_workbook(sample_bytes())
    back, _ = read_workbook(r.content)
    for k, df in orig.items():
        pd.testing.assert_frame_equal(back[k], df.dropna(how="all").reset_index(drop=True), obj=k)


def test_conflict_resolution_via_api(api):
    _create_db(api)
    wb, _ = read_workbook(sample_bytes())
    fleet = wb["Fleet"].copy()
    tail = str(fleet.iloc[0]["Tail"])
    fleet.loc[0, "Operator"] = "Changed Air"
    r = _preview(api, to_xlsx({"Fleet": fleet}))
    conf = r.json()["conflicts"]
    assert [(c["sheet"], c["key"], c["field"]) for c in conf] == [("Fleet", tail, "Operator")]
    r = api.post("/db/save", json={"resolutions": []}, headers=as_("A"))
    assert r.status_code == 409 and r.json()["detail"]["unresolved"]
    r = api.post("/db/save", json={"resolutions": [{"sheet": "Fleet", "key": conf[0]["key"],
                                                    "choice": "database"}]}, headers=as_("A"))
    assert r.status_code == 200
    rows = api.get("/db/table/Fleet", headers=as_("A")).json()["rows"]
    assert rows[0]["Operator"] != "Changed Air"
    _preview(api, to_xlsx({"Fleet": fleet}))
    api.post("/db/save", json={"resolutions": [{"sheet": "Fleet", "key": tail, "choice": "file"}]},
             headers=as_("A"))
    assert api.get("/db/table/Fleet", headers=as_("A")).json()["rows"][0]["Operator"] == "Changed Air"


def test_table_crud_via_api(api):
    _create_db(api)
    t = api.get("/db/table/Fleet", headers=as_("A")).json()
    assert t["key"] == ["Tail"] and t["columns"] and t["rows"]
    r = api.post("/db/table/Fleet/row?reload=false", json={"row": {"Tail": "ZZ-NEW", "Operator": "Q"}},
                 headers=as_("A"))
    assert r.status_code == 200 and r.json()["ok"] and "report" in r.json()
    r = api.put("/db/table/Fleet/row?reload=false", json={"key": {"Tail": "ZZ-NEW"},
                                                          "row": {"Operator": "R"}}, headers=as_("A"))
    assert r.status_code == 200
    r = api.request("DELETE", "/db/table/Fleet/row", json={"key": {"Tail": "ZZ-NEW"}}, headers=as_("A"))
    assert r.status_code == 200 and r.json().get("session", {}).get("loaded") is True
    assert api.get("/db/table/Nope", headers=as_("A")).status_code == 404
    r = api.post("/db/table/Fleet/row", json={"row": {"Operator": "no key"}}, headers=as_("A"))
    assert r.status_code == 422


def test_erase_via_api(api):
    _create_db(api)
    _upload_doc(api)
    assert api.post("/db/erase", json={"confirm": "ERASE"}, headers=as_("A")).status_code == 400
    assert api.post("/db/erase", json={"password": "wrong"}, headers=as_("A")).status_code == 403
    assert api.get("/db/status", headers=as_("A")).json()["has_database"] is True
    r = api.post("/db/erase", json={"password": "pw"}, headers=as_("A"))
    assert r.status_code == 200 and r.json()["files_deleted"] == 1
    st = api.get("/db/status", headers=as_("A")).json()
    assert st["has_database"] is False and st["documents"] == 0
    assert api.get("/snapshot", headers=as_("A")).json()["loaded"] is False
    log = api.store.audit_log(api.store and __import__("helpers").principal("A"))
    assert len(log) == 1 and log[0]["action"] == "erase"
    assert api.get("/documents", headers=as_("A")).json() == []


def test_documents_session_mode_and_lines(api, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = _upload_doc(api)                               # no database → session only
    assert d["stored"] is False and d["month"] == 3
    assert "ANTHROPIC_API_KEY" in d["extraction_error"] and d["status"] == "read"   # off "uploaded"
    assert api.get(f"/documents/{d['doc_id']}/file", headers=as_("A")).content == b"%PDF-1.4 secret of A"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = api.post(f"/documents/{d['doc_id']}/extract", headers=as_("A"))
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    r = api.post(f"/documents/{d['doc_id']}/lines", json={"lines": [{"Line_No": 1, "Line_Type": "Rent",
                                                                      "Amount": 5}]}, headers=as_("A"))
    assert r.status_code == 200 and r.json()["stored"] is False
    assert api.get(f"/documents/{d['doc_id']}/lines", headers=as_("A")).json()["lines"][0]["Amount"] == 5
    assert api.post(f"/documents/{d['doc_id']}/approve", json={}, headers=as_("A")).status_code == 409
    assert api.get(f"/documents/{d['doc_id']}/approval-preview", headers=as_("A")).status_code == 409
    assert api.request("DELETE", f"/documents/{d['doc_id']}", headers=as_("A")).json()["ok"]
    bad = api.post("/documents", files={"file": ("x.pdf", b"x", "application/pdf")},
                   data={"month": "13"}, headers=as_("A"))
    assert bad.status_code == 400


def test_documents_stored_extract_and_lines(api, monkeypatch):
    _create_db(api)
    d = _upload_doc(api)
    assert d["stored"] is True and d["extraction_status"] == "failed" and d["status"] == "read"
    assert [x["doc_id"] for x in api.get("/documents", headers=as_("A")).json()] == [d["doc_id"]]

    from fleet_erp.store import extract
    seen = {}

    def fake_extract(data, ct, name, hints=None, client=None):
        seen["data"] = data
        return {"model": "fake", "invoice_no": "INV-1", "invoice_date": None, "issuer": None,
                "currency": "USD", "warnings": [], "saved": False,
                "lines": [{"Invoice_No": "INV-1", "Line_No": 1, "Lease_ID": "L1", "Event_ID": "6Y",
                           "Unit_ID": None, "Year": 2026, "Month": 3, "Line_Type": "MR",
                           "Quantity": 300, "Quantity_Unit": "FH", "Rate": 100.5, "Amount": 30150,
                           "Currency": "USD", "Notes": None}]}
    monkeypatch.setattr(extract, "extract_invoice_lines", fake_extract)
    r = api.post(f"/documents/{d['doc_id']}/extract", headers=as_("A"))
    assert r.status_code == 200, r.text
    lines = r.json()["lines"]
    assert seen["data"] == b"%PDF-1.4 secret of A" and lines[0]["Doc_ID"] == d["doc_id"]
    assert lines[0]["Approved"] is False if "Approved" in lines[0] else True
    assert api.get("/db/status", headers=as_("A")).json()["counts"]["Invoice_Lines"] == 1  # pending lines
    r = api.post(f"/documents/{d['doc_id']}/lines?reload=false", json={"lines": lines}, headers=as_("A"))
    assert r.status_code == 200 and r.json()["ok"]
    t = api.get("/db/table/Invoice_Lines", headers=as_("A")).json()
    assert t["total"] == 1 and t["rows"][0]["Amount"] == 30150 and t["rows"][0]["Doc_ID"] == d["doc_id"]
    # re-saving replaces the document's lines
    lines2 = [dict(lines[0], Line_No=1, Amount=1), dict(lines[0], Line_No=2, Amount=2)]
    api.post(f"/documents/{d['doc_id']}/lines?reload=false", json={"lines": lines2}, headers=as_("A"))
    t = api.get("/db/table/Invoice_Lines", headers=as_("A")).json()
    assert sorted(r["Amount"] for r in t["rows"]) == [1, 2]
    doc = next(x for x in api.get("/documents", headers=as_("A")).json() if x["doc_id"] == d["doc_id"])
    assert doc["extraction_status"] == "reviewed" and doc["status"] == "pending_approval"
    # Documents listed in the Excel export (metadata only)
    xl = pd.ExcelFile(io.BytesIO(api.get("/db/export", headers=as_("A")).content))
    assert "Documents" in xl.sheet_names and "Invoice_Lines" in xl.sheet_names


def test_isolation_every_route(api, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    _create_db(api, "A")
    doc = _upload_doc(api, "A")
    did = doc["doc_id"]
    assert api.post(f"/documents/{did}/lines?reload=false", json={"lines": [{"Line_No": 1, "Line_Type": "Other",
                    "Amount": 1}]}, headers=as_("A")).status_code == 200
    assert [n["id"] for n in api.get("/notifications", headers=as_("A")).json()] == [f"invoice_pending_approval:{did}"]
    a_counts = api.get("/db/status", headers=as_("A")).json()["counts"]

    # B without a database: nothing of A's is visible, every db route says 409
    st = api.get("/db/status", headers=as_("B")).json()
    assert st["has_database"] is False and st["counts"] == {} and st["documents"] == 0
    assert api.post("/db/load", headers=as_("B")).status_code == 409
    assert api.get("/db/export", headers=as_("B")).status_code == 409
    assert api.get("/db/table/Fleet", headers=as_("B")).status_code == 409
    assert api.post("/db/erase", json={"confirm": "ERASE"}, headers=as_("B")).status_code == 409
    assert api.get("/documents", headers=as_("B")).json() == []
    assert api.get(f"/documents/{did}/file", headers=as_("B")).status_code == 404
    assert api.request("DELETE", f"/documents/{did}", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/extract", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/lines", json={"lines": []}, headers=as_("B")).status_code == 404
    assert api.get(f"/documents/{did}/lines", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/approve", json={}, headers=as_("B")).status_code == 404
    assert api.get(f"/documents/{did}/approval-preview", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/reject", json={"reason": "x"}, headers=as_("B")).status_code == 404
    # A's pending preview is not B's
    _preview(api, sample_bytes(), "A")
    assert api.post("/db/save", json={}, headers=as_("B")).status_code == 409

    # B with its own database: still only B's data
    _create_db(api, "B", to_xlsx({"Fleet": pd.DataFrame({"Tail": ["B-ONLY"]})}))
    assert api.get("/db/status", headers=as_("B")).json()["counts"] == {"Fleet": 1}
    rows = api.get("/db/table/Fleet", headers=as_("B")).json()["rows"]
    assert [r["Tail"] for r in rows] == ["B-ONLY"]
    back, _ = read_workbook(api.get("/db/export", headers=as_("B")).content)
    assert list(back) == ["Fleet"] and list(back["Fleet"]["Tail"]) == ["B-ONLY"]
    a_tail = api.get("/db/table/Fleet", headers=as_("A")).json()["rows"][0]["Tail"]
    # B tries to edit / delete A's key → only B's own table is touched
    assert api.put("/db/table/Fleet/row?reload=false", json={"key": {"Tail": a_tail}, "row": {"Operator": "hacked"}},
                   headers=as_("B")).status_code == 404
    assert api.request("DELETE", "/db/table/Fleet/row?reload=false", json={"key": {"Tail": a_tail}},
                       headers=as_("B")).status_code == 404
    assert api.get("/documents", headers=as_("B")).json() == []
    for path in (f"/documents/{did}/file",):
        assert api.get(path, headers=as_("B")).status_code == 404
    assert api.request("DELETE", f"/documents/{did}", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/extract", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/lines", json={"lines": [{"Line_No": 1}]}, headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/approve", json={}, headers=as_("B")).status_code == 404
    assert api.get(f"/documents/{did}/approval-preview", headers=as_("B")).status_code == 404
    assert api.post(f"/documents/{did}/reject", json={"reason": "x"}, headers=as_("B")).status_code == 404
    assert api.get("/notifications", headers=as_("B")).json() == []
    nid = f"invoice_pending_approval:{did}"
    assert api.post(f"/notifications/{nid}/read", headers=as_("B")).status_code == 404
    assert api.post(f"/notifications/{nid}/dismiss", headers=as_("B")).status_code == 404
    # B erases its database: A is untouched
    assert api.post("/db/erase", json={"password": "pw"}, headers=as_("B")).status_code == 200
    assert api.get("/db/status", headers=as_("A")).json()["counts"] == a_counts
    assert api.get(f"/documents/{did}/file", headers=as_("A")).content == b"%PDF-1.4 secret of A"
    rows = api.get("/db/table/Fleet", headers=as_("A")).json()["rows"]
    assert all(r.get("Operator") != "hacked" for r in rows)
    if api.fake is not None:      # direct table access with B's JWT (RLS)
        import httpx
        tid_a = api.store.tenant(__import__("helpers").principal("A"))["id"]
        cl = httpx.Client(transport=api.fake.transport())
        h = {"Authorization": "Bearer tok-B", "apikey": "anon-test-key"}
        r = cl.get(f"https://x/rest/v1/wb_fleet?tenant_id=eq.{tid_a}", headers=h)
        assert r.json() == []
        r = cl.post("https://x/rest/v1/wb_fleet", json=[{"tenant_id": tid_a, "k_tail": "EVIL", "data": {}}], headers=h)
        assert r.status_code == 403
        r = cl.get(f"https://x/storage/v1/object/fleet-docs/{doc['file_path']}", headers=h)
        assert r.status_code == 400


@needs_test_db
def test_round_trip_test_database_via_api(api):
    if api.fake is not None:
        pytest.skip("covered for the Supabase backend in test_store_core")
    raw = read_test_db()
    _create_db(api, "A", raw)
    out, _ = read_workbook(api.get("/db/export", headers=as_("A")).content)
    orig, _ = read_workbook(raw)
    assert list(out) == list(orig)
    for k, df in orig.items():
        pd.testing.assert_frame_equal(out[k], df.dropna(how="all").reset_index(drop=True), obj=k)
    r = api.post("/db/load", headers=as_("A"))
    assert r.status_code == 200 and r.json()["loaded"] is True


# ───────────────────────── invoice workflow (§7.1) ─────────────────────────
def _db_with_lease(api):
    wb, _ = read_workbook(sample_bytes())
    wb["Leases"] = pd.DataFrame([{"Lease_ID": "TL1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "DEMO-02",
                                  "Lessor": "Acme Leasing", "Leased_Owned": "Leased",
                                  "Delivery_Date": "2026-01-01", "Redelivery_Date": "2027-12-31",
                                  "Currency": "USD", "Monthly_Rent": 50000}])
    wb["Lease_Events"] = pd.DataFrame([{"Lease_ID": "TL1", "Event_ID": "6Y", "Payment_Type": "MR",
                                        "Method": "FLAT", "Basis": "MONTH", "Rate": 1000}])
    wb["Historic_Utilization"] = pd.DataFrame({"Tail": ["DEMO-02"], "Month": [3], "Year": [2026],
                                               "FHs": [250.0], "FCs": [100.0]})
    _create_db(api, "A", to_xlsx(wb))
    assert api.post("/db/load", headers=as_("A")).status_code == 200


def _fake_reader(monkeypatch, amount):
    from fleet_erp.store import extract

    def fake(data, ct, name, hints=None, client=None):
        return {"model": "fake", "invoice_no": "INV-7", "invoice_date": "2026-03-31", "issuer": "Acme Leasing Ltd",
                "currency": "USD", "warnings": [], "saved": False,
                "lines": [{"Invoice_No": "INV-7", "Line_No": 1, "Lease_ID": None, "Event_ID": "6Y",
                           "Unit_ID": "DEMO-02", "Year": 2026, "Month": 3, "Line_Type": "MR",
                           "Quantity": 1, "Quantity_Unit": "Month", "Rate": amount, "Amount": amount,
                           "Currency": "USD", "Notes": None, "Reported_FH": 300.0, "Reported_FC": 120.0}]}
    monkeypatch.setattr(extract, "extract_invoice_lines", fake)


def _hist(api):
    back, _ = read_workbook(api.get("/db/export", headers=as_("A")).content)
    return back["Historic_Utilization"]


@pytest.mark.parametrize("amount", [1000.0, 1234.0])
def test_upload_reads_allocates_and_approve(api, monkeypatch, amount):
    _db_with_lease(api)
    _fake_reader(monkeypatch, amount)
    hist0 = _hist(api)
    up = _upload_doc(api, "A", kind="Invoice")
    did = up["doc_id"]
    assert up["stored"] and up["status"] == "pending_approval" and up["invoice_no"] == "INV-7"
    ln = up["lines"][0]
    assert (ln["Lease_ID"], ln["Event_ID"], ln["Allocation"]) == ("TL1", "6Y", "allocated")
    assert ln["allocation_confidence"] >= 0.7 and ln["unallocated"] is False
    assert up["reconciliation"] is not None
    # nothing reaches the calculations before approval
    assert api.get("/db/status", headers=as_("A")).json()["counts"].get("MR_Ledger") is None
    kinds = [n["kind"] for n in api.get("/notifications", headers=as_("A")).json()]
    assert "invoice_pending_approval" in kinds

    pv = api.get(f"/documents/{did}/approval-preview", headers=as_("A"))
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    assert pv["applied"] is False and len(pv["ledger"]) == 1
    lg = pv["ledger"][0]
    assert (lg["lease_id"], lg["event_id"], lg["type"], lg["amount"], lg["currency"]) == \
        ("TL1", "6Y", "Accrual", amount, "USD") and lg["date"] == "2026-03-01" and lg["reference"]
    assert pv["balances"] == [{"lease_id": "TL1", "event_id": "6Y", "unit_id": None, "before": 0.0,
                               "after": amount, "change": amount, "currency": "USD"}]
    assert isinstance(pv["flagged"], int)
    assert {c["sheet"] for c in pv["changes"]} == {"Invoice_Lines", "MR_Ledger"}     # never utilisation
    assert api.get("/db/status", headers=as_("A")).json()["counts"].get("MR_Ledger") is None  # preview applies nothing

    if pv["flagged"]:
        r = api.post(f"/documents/{did}/approve", json={"post_to_ledger": True}, headers=as_("A"))
        assert r.status_code == 422 and r.json()["detail"]["flagged"] == pv["flagged"]
    r = api.post(f"/documents/{did}/approve", json={"post_to_ledger": True, "acknowledge_differences": True},
                 headers=as_("A"))
    assert r.status_code == 200, r.text
    res = r.json()
    has_diff = bool(res["differences"])
    assert res["status"] == ("approved_with_difference" if has_diff else "approved")
    if amount == 1234.0:
        assert has_diff
    assert api.get("/db/status", headers=as_("A")).json()["counts"]["MR_Ledger"] == 1
    lines = api.get(f"/documents/{did}/lines", headers=as_("A")).json()["lines"]
    assert all(x["Approved"] is True for x in lines)
    assert {"Calculated_Amount", "Calculated_Rate", "Calculated_Quantity", "Our_FH", "Our_FC",
            "allocation_confidence", "unallocated"} <= set(lines[0])
    assert lines[0]["Our_FH"] == 250.0 and lines[0]["Reported_FH"] == 300.0     # compare only
    rec = api.get("/reconciliation", headers=as_("A")).json()
    assert rec and all(r["doc_id"] == did and r["doc_status"] == res["status"] for r in rec if r.get("doc_id"))
    pd.testing.assert_frame_equal(_hist(api), hist0)          # utilisation NEVER changed
    doc = next(x for x in api.get("/documents", headers=as_("A")).json() if x["doc_id"] == did)
    assert doc["status"] == res["status"] and doc["approved_by"] == USERS["A"][0] and doc["approved_at"]
    notes = {n["kind"]: n for n in api.get("/notifications", headers=as_("A")).json()}
    assert "invoice_pending_approval" not in notes
    assert ("invoice_difference" in notes) == has_diff
    # approved invoices are frozen
    assert api.post(f"/documents/{did}/approve", json={}, headers=as_("A")).status_code == 409
    assert api.post(f"/documents/{did}/reject", json={"reason": "late"}, headers=as_("A")).status_code == 409
    assert api.post(f"/documents/{did}/lines", json={"lines": []}, headers=as_("A")).status_code == 409
    if has_diff:   # never auto-cleared: dismiss only by the user
        nid = notes["invoice_difference"]["id"]
        assert api.post(f"/notifications/{nid}/dismiss", headers=as_("A")).status_code == 200
        assert all(n["id"] != nid for n in api.get("/notifications", headers=as_("A")).json())
        assert any(n["id"] == nid for n in api.get("/notifications?include_dismissed=true", headers=as_("A")).json())


def test_unallocated_blocks_approval_and_reject(api, monkeypatch):
    _db_with_lease(api)
    from fleet_erp.store import extract
    monkeypatch.setattr(extract, "extract_invoice_lines", lambda *a, **k: {
        "model": "fake", "invoice_no": "INV-9", "invoice_date": None, "issuer": "Unknown Lessor",
        "currency": "USD", "warnings": [], "saved": False,
        "lines": [{"Invoice_No": "INV-9", "Line_No": 1, "Unit_ID": "NOT-A-TAIL", "Year": 2026, "Month": 3,
                   "Line_Type": "MR", "Amount": 10, "Currency": "USD"}]})
    up = _upload_doc(api, "A")
    assert up["lines"][0]["Allocation"] == "unallocated" and up["lines"][0]["Lease_ID"] is None
    did = up["doc_id"]
    assert api.get(f"/documents/{did}/approval-preview", headers=as_("A")).json()["unallocated"]
    r = api.post(f"/documents/{did}/approve", json={}, headers=as_("A"))
    assert r.status_code == 422 and r.json()["detail"]["unallocated"]
    assert api.post(f"/documents/{did}/reject", json={}, headers=as_("A")).status_code == 400
    r = api.post(f"/documents/{did}/reject", json={"reason": "not our aircraft"}, headers=as_("A"))
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    doc = next(x for x in api.get("/documents", headers=as_("A")).json() if x["doc_id"] == did)
    assert doc["status"] == "rejected" and doc["reject_reason"] == "not our aircraft"
    assert api.get(f"/documents/{did}/file", headers=as_("A")).status_code == 200      # file kept
    assert api.get("/db/status", headers=as_("A")).json()["counts"].get("MR_Ledger") is None
    assert all(n["kind"] != "invoice_pending_approval" for n in api.get("/notifications", headers=as_("A")).json())


def test_session_mode_invoice_read_and_reconcile(api, monkeypatch):
    r = api.post("/data/upload", files={"file": ("db.xlsx", sample_bytes(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200
    _fake_reader(monkeypatch, 1000.0)
    up = _upload_doc(api, "A")
    assert up["stored"] is False and up["status"] == "read" and up["lines"] and up["reconciliation"] is not None
    assert api.post(f"/documents/{up['doc_id']}/approve", json={}, headers=as_("A")).status_code == 409
    assert api.post(f"/documents/{up['doc_id']}/reject", json={"reason": "x"}, headers=as_("A")).json()["stored"] is False


def test_notifications_computed_merge_and_dedupe(api, monkeypatch):
    monkeypatch.setattr(main.fin_notify, "build_notifications", lambda *a, **k: [
        {"kind": "redelivery_due", "severity": "warning", "lease_id": "TL1", "asset_id": "DEMO-02",
         "due_date": "2027-12-31", "title": "Redelivery", "message": "soon"},
        {"kind": "escalation_due", "severity": "info", "lease_id": "TL1", "asset_id": "DEMO-02",
         "due_date": "2027-01-01", "title": "Escalation", "message": "soon"}])
    # session mode: computed only, read state in memory
    api.post("/data/upload", files={"file": ("db.xlsx", sample_bytes(), XLSX)}, headers=as_("A"))
    ns = api.get("/notifications", headers=as_("A")).json()
    assert len(ns) == 2 and all(n["stored"] is False for n in ns)
    nid = ns[0]["id"]
    assert api.post(f"/notifications/{nid}/read", headers=as_("A")).json()["read_at"]
    assert api.post("/notifications/nope/read", headers=as_("A")).status_code == 404
    # database mode: marking a computed one stores it; stored + computed deduped (the invoice reminders
    # of the lease — test_invoice_control_api — left aside here)
    def lease_kinds(ns):
        return [n for n in ns if n["kind"] not in ("invoice_not_received", "month_close_due")]
    _db_with_lease(api)
    ns = lease_kinds(api.get("/notifications", headers=as_("A")).json())
    assert len(ns) == 2
    r = api.post(f"/notifications/{ns[0]['id']}/dismiss", headers=as_("A"))
    assert r.status_code == 200 and r.json()["dismissed_at"]
    ns2 = lease_kinds(api.get("/notifications?include_dismissed=true", headers=as_("A")).json())
    assert len(ns2) == 2 and sum(1 for n in ns2 if n["stored"]) == 1
    assert len(lease_kinds(api.get("/notifications", headers=as_("A")).json())) == 1
    assert api.get("/notifications", headers=as_("B")).json() == []


# ───────────────────────── one write path, generic Data editor (§2.1) ─────────────────────────
_KEYVAL = {"Year": 2025, "Month": 6, "Line_No": 1, "Period_No": 1, "Ratio": 1.5, "Derate": 10,
           "Event_Date": "2025-06-01", "Effective_From": "2025-06-01", "As_Of_Date": "2025-06-30",
           "Date": "2025-06-30", "Type": "Accrual"}


def test_db_sheets_registry_and_empty_sheet_columns(api):
    from fleet_erp.store import schema
    sheets = api.get("/db/sheets", headers=as_("A")).json()
    assert [s["name"] for s in sheets] == [sp.name for sp in schema.SHEETS]
    assert all({"name", "group", "keys"} <= set(s) for s in sheets)
    _create_db(api, "A", to_xlsx({"Fleet": pd.DataFrame({"Tail": ["T1"]})}))
    t = api.get("/db/table/Lease_Events", headers=as_("A")).json()     # no rows yet
    assert t["rows"] == [] and t["key"] == ["Lease_ID", "Event_ID", "Unit_ID", "Period_No"]
    assert "Escalation_Frequency" in t["columns"] and "Method" in t["columns"]
    assert "Annual" in t["enums"]["Escalation_Frequency"] and "FLAT" in t["enums"]["Method"]
    for sheet in ("Lease_Periods", "Rate_History"):
        assert "Escalation_Frequency" in api.get(f"/db/table/{sheet}", headers=as_("A")).json()["columns"]
    assert api.get("/db/table/MR_Ledger", headers=as_("A")).json()["enums"]["Type"][0] == "Accrual"


def test_crud_every_sheet_then_export(api):
    from fleet_erp.store import schema
    _create_db(api, "A", to_xlsx({"Fleet": pd.DataFrame({"Tail": ["T1"]})}))
    for sp in schema.SHEETS:
        if sp.by_position:
            r = api.post(f"/db/table/{sp.name}/row?reload=false", json={"row": {"A": "x", "B": 2}},
                         headers=as_("A"))
            assert r.status_code == 200, (sp.name, r.text)
            k = r.json()["rows"][0]["_key"]
            assert k == {"_Row": "0"}                      # server-assigned position
            r = api.put(f"/db/table/{sp.name}/row?reload=false", json={"key": k, "row": {"B": 3}},
                        headers=as_("A"))
            assert r.status_code == 200, (sp.name, r.text)
            continue
        row = {k: _KEYVAL.get(k, f"{sp.name[:6]}-K") for k in sp.keys}
        extra = next(c for c in schema.columns(sp.name) + ["Notes"] if c not in sp.keys)
        row[extra] = "first"
        r = api.post(f"/db/table/{sp.name}/row?reload=false", json={"row": row}, headers=as_("A"))
        assert r.status_code == 200, (sp.name, r.text)
        key = r.json()["rows"][0]["_key"]
        r = api.put(f"/db/table/{sp.name}/row?reload=false", json={"key": key, "row": {extra: "second"}},
                    headers=as_("A"))
        assert r.status_code == 200, (sp.name, r.text)
        got = api.get(f"/db/table/{sp.name}", headers=as_("A")).json()
        assert got["total"] >= 1 and any(x["_key"] == key and str(x[extra]) == "second" for x in got["rows"]), sp.name
    back, _ = read_workbook(api.get("/db/export", headers=as_("A")).content)
    assert set(back) == {sp.name for sp in schema.SHEETS}
    assert len(back["Unit_Status"]) == 1 and len(back["Historic_Utilization"]) == 1


def test_app_edit_then_excel_upload_conflicts(api):
    _create_db(api, "A", to_xlsx({"Fleet": pd.DataFrame({"Tail": ["T1"], "Operator": ["Op"]})}))
    r = api.post("/db/table/Fleet/row?reload=false", json={"row": {"Tail": "T2", "Operator": "App Op"}},
                 headers=as_("A"))
    assert r.status_code == 200
    back, _ = read_workbook(api.get("/db/export", headers=as_("A")).content)
    assert list(back["Fleet"]["Tail"]) == ["T1", "T2"]                # in-app row is in the export
    up = to_xlsx({"Fleet": pd.DataFrame({"Tail": ["T2"], "Operator": ["Excel Op"]})})
    p = _preview(api, up).json()
    assert [(c["sheet"], c["key"], c["field"], c["file_value"], c["db_value"]) for c in p["conflicts"]] == \
        [("Fleet", "T2", "Operator", "Excel Op", "App Op")]
    assert any(x["code"] == "X01" and x["key"] == "T2" for x in p["report"])
    # audit keeps the old value of an in-app edit
    api.put("/db/table/Fleet/row?reload=false", json={"key": {"Tail": "T1"}, "row": {"Operator": "New"}},
            headers=as_("A"))
    log = api.get("/db/audit", headers=as_("A")).json()
    assert '"old": {"Operator": "Op"}' in log[-1]["detail"]


# ───────── /db/start: create the database from inside the app ─────────
def test_start_empty_then_add_first_aircraft(api):
    c = api
    assert c.get("/db/status", headers=as_("A")).json()["has_database"] is False
    r = c.post("/db/start", headers=as_("A"))
    assert r.status_code == 200, r.text
    assert r.json()["has_database"] is True and r.json()["from_session"] is False
    assert c.get("/db/status", headers=as_("A")).json()["has_database"] is True
    t = c.get("/db/table/Fleet", headers=as_("A")).json()
    assert t["rows"] == [] and "Tail" in t["columns"]
    cfg = c.get("/db/table/Config", headers=as_("A")).json()["rows"]
    assert [x["Setting"] for x in cfg] == ["As_Of_Date"] and cfg[0]["Value"]
    r = c.post("/db/table/Fleet/row", json={"row": {"Tail": "TS-NEW", "Aircraft_Family": "A320ceo"}},
               headers=as_("A"))
    assert r.status_code == 200, r.text
    assert [x["Tail"] for x in c.get("/db/table/Fleet", headers=as_("A")).json()["rows"]] == ["TS-NEW"]
    assert c.get("/snapshot", headers=as_("A")).json()["date"]     # Fleet page needs a date
    # user B is untouched: still no database, cannot see A's aircraft
    assert c.get("/db/status", headers=as_("B")).json()["has_database"] is False
    assert c.get("/db/table/Fleet", headers=as_("B")).status_code in (404, 409)
    # a second start is a no-op
    assert c.post("/db/start", headers=as_("A")).json()["created"] is False


def test_start_saves_the_session_workbook(api):
    c = api
    r = c.post("/data/upload", files={"file": ("db.xlsx", sample_bytes(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200, r.text
    r = c.post("/db/start", headers=as_("A"))
    assert r.status_code == 200, r.text
    assert r.json()["from_session"] is True
    rows = c.get("/db/table/Fleet", headers=as_("A")).json()["rows"]
    assert len(rows) > 0


# ───────── /db/rate-table: paste a whole table + the lease event that uses it ─────────
PR_2025 = [(0.5, 409.72), (1.0, 277.42), (1.25, 242.53), (1.5, 229.65), (2.0, 209.43),
           (2.5, 194.77), (3.0, 189.21), (3.5, 189.21), (4.0, 189.21), (4.5, 189.21)]


def test_rate_table_wizard_save_and_replace(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    r = c.post("/db/table/Leases/row", json={"row": {"Lease_ID": "L1", "Asset_Kind": "AIRCRAFT",
               "Asset_ID": "SX-DVS", "Leased_Owned": "Leased", "Delivery_Date": "2020-01-01",
               "Redelivery_Date": "2030-12-31", "Currency": "USD"}}, headers=as_("A"))
    assert r.status_code == 200, r.text
    link = {"sheet": "Lease_Events", "row": {"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR",
            "Method": "RATIO_CURVE", "Basis": "FH", "Rate_Start_Date": "2025-01-01",
            "Escalation_Pct": 3.5, "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual"}}
    body = {"table_id": "SX-DVS-PRSV-2025", "rows": [{"Ratio": a, "Rate": b} for a, b in PR_2025], "link": link}
    r = c.post("/db/rate-table", json=body, headers=as_("A"))
    assert r.status_code == 200, r.text
    rows = c.get("/db/table/Rate_Tables", headers=as_("A")).json()["rows"]
    assert len(rows) == 10 and {x["Rate_Table_ID"] for x in rows} == {"SX-DVS-PRSV-2025"}
    le = c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"]
    assert len(le) == 1 and le[0]["Rate_Table_ID"] == "SX-DVS-PRSV-2025" and le[0]["Method"] == "RATIO_CURVE"
    # updating the table replaces its rows (no leftovers), the lease event is not duplicated
    body["rows"] = [{"Ratio": 1.0, "Rate": 280}, {"Ratio": 2.0, "Rate": 210}]
    assert c.post("/db/rate-table", json=body, headers=as_("A")).status_code == 200
    rows = c.get("/db/table/Rate_Tables", headers=as_("A")).json()["rows"]
    assert sorted((x["Ratio"], x["Rate"]) for x in rows) == [(1.0, 280), (2.0, 210)]
    assert len(c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"]) == 1
    # a revised table from a later date goes to Rate_History
    r = c.post("/db/rate-table", json={"table_id": "SX-DVS-PRSV-2027", "rows": [{"Ratio": 1.0, "Rate": 300}],
               "link": {"sheet": "Rate_History", "row": {"Lease_ID": "L1", "Event_ID": "PRSV",
                        "Effective_From": "2027-01-01", "Reason": "Amendment", "Source": "Letter"}}},
               headers=as_("A"))
    assert r.status_code == 200, r.text
    rh = c.get("/db/table/Rate_History", headers=as_("A")).json()["rows"]
    assert rh[0]["Rate_Table_ID"] == "SX-DVS-PRSV-2027"
    # user B sees none of it
    assert c.post("/db/rate-table", json={"table_id": "X", "rows": []}, headers=as_("B")).status_code in (400, 409)


def test_rate_table_years_and_lease_from_asset(api):
    """Wizard: lease created from the aircraft (MSN as Lease_ID), 2025 + 2026 tables in one go."""
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    body = {
        "lease": {"Lease_ID": "3714", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS", "Leased_Owned": "Leased", "Currency": "USD"},
        "tables": [{"table_id": "3714-PRSV-2025", "rows": [{"Ratio": a, "Rate": b} for a, b in PR_2025]},
                   {"table_id": "3714-PRSV-2026", "rows": [{"Ratio": a, "Rate": round(b * 1.035, 2)} for a, b in PR_2025]}],
        "links": [{"sheet": "Lease_Events", "row": {"Lease_ID": "3714", "Event_ID": "PRSV", "Payment_Type": "MR",
                   "Method": "RATIO_CURVE", "Basis": "FH", "Rate_Table_ID": "3714-PRSV-2025", "Rate_Start_Date": "2025-01-01",
                   "Escalation_Pct": 3.5, "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual",
                   "Params": '{"ratio_lookup": "interpolate", "escalation_schedule": {"2028": 4.0}}'}},
                  {"sheet": "Rate_History", "row": {"Lease_ID": "3714", "Event_ID": "PRSV", "Effective_From": "2026-01-01",
                   "Rate_Table_ID": "3714-PRSV-2026", "Reason": "Contract", "Source": "Letter"}}]}
    r = c.post("/db/rate-table", json=body, headers=as_("A"))
    assert r.status_code == 200, r.text
    assert [x["Lease_ID"] for x in c.get("/db/table/Leases", headers=as_("A")).json()["rows"]] == ["3714"]
    assert len(c.get("/db/table/Rate_Tables", headers=as_("A")).json()["rows"]) == 20
    assert len(c.get("/db/table/Rate_History", headers=as_("A")).json()["rows"]) == 1
    # an existing lease is never overwritten by the wizard
    body["lease"]["Currency"] = "EUR"
    assert c.post("/db/rate-table", json=body, headers=as_("A")).status_code == 200
    assert c.get("/db/table/Leases", headers=as_("A")).json()["rows"][0]["Currency"] == "USD"


def test_rates_by_asset_and_applied_rate(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    body = {"lease": {"Lease_ID": "3714", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS", "Leased_Owned": "Leased", "Currency": "USD"},
            "tables": [{"table_id": "3714-PRSV-2025", "rows": [{"Ratio": a, "Rate": b} for a, b in PR_2025]}],
            "links": [{"sheet": "Lease_Events", "row": {"Lease_ID": "3714", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "RATIO_CURVE",
                       "Basis": "FH", "Rate_Table_ID": "3714-PRSV-2025", "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3.5,
                       "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual", "Adjustment_Method": "ANNUAL_TRUE_UP",
                       "Adjustment_Date": "2026-01-01"}},
                      {"sheet": "Rate_History", "row": {"Lease_ID": "3714", "Event_ID": "PRSV", "Effective_From": "2025-01-01", "Rate": 240,
                       "Reason": "Contract", "Source": "Invoice", "Notes": "Applied rate"}}]}
    assert c.post("/db/rate-table", json=body, headers=as_("A")).status_code == 200
    v = c.get("/db/rates/3714", headers=as_("A")).json()
    card = v["cards"][0]
    assert card["adjustment"]["method"] == "ANNUAL_TRUE_UP"
    r125 = next(r for r in card["rows"] if r["Ratio"] == 1.25)
    assert r125["rates"]["2025"] == 242.53 and r125["rates"]["2026"] == 251.02
    assert card["applied"][0]["rate"] == 240
    # set 2026's applied rate, then change it (key with blank Unit_ID)
    row = {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": None, "Effective_From": "2026-01-01", "Rate": 250.5, "Notes": "Applied rate"}
    assert c.post("/db/table/Rate_History/row", json={"row": row}, headers=as_("A")).status_code == 200
    r = c.put("/db/table/Rate_History/row", json={"key": {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": "", "Effective_From": "2026-01-01"},
              "row": {**row, "Rate": 251}}, headers=as_("A"))
    assert r.status_code == 200, r.text
    ap = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]["applied"]
    assert [(a["effective_from"], a["rate"]) for a in ap] == [("2025-01-01", 240), ("2026-01-01", 251)]
    assert c.get("/db/rates/3714", headers=as_("B")).status_code == 409          # B has no database


def test_update_escalation_year_and_onward(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    r = c.post("/db/rates/3714/escalation", json={"event_id": "PRSV", "year": 2027, "pct": 4.2}, headers=as_("A"))
    assert r.status_code == 200, r.text
    r = c.post("/db/rates/3714/escalation", json={"event_id": "PRSV", "year": 2029, "pct": "3,0", "onward": True}, headers=as_("A"))
    assert r.status_code == 200, r.text
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert card["raw_schedule"] == {"2027": 4.2, "2029+": 3.0}
    saved = [r for r in c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"] if r["Event_ID"] == "PRSV"]
    assert saved and all(json.loads(r["Params"])["escalation_schedule"] == {"2027": 4.2, "2029+": 3.0} for r in saved)
    e = card["escalation_by_year"]
    assert e["2026"] == 3.5 and e["2027"] == 4.2 and e["2028"] == 3.5
    # removing a year
    assert c.post("/db/rates/3714/escalation", json={"event_id": "PRSV", "year": 2027, "pct": None}, headers=as_("A")).status_code == 200
    assert c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]["raw_schedule"] == {"2029+": 3.0}
    assert c.post("/db/rates/3714/escalation", json={"event_id": "NOPE", "year": 2027, "pct": 1}, headers=as_("A")).status_code == 404


def test_single_rate_and_eol_without_table(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    r = c.post("/db/rate-table", json={"tables": [], "lease": {"Lease_ID": "3714", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS"},
               "links": [{"sheet": "Lease_Events", "row": {"Lease_ID": "3714", "Event_ID": "6Y", "Payment_Type": "EOL", "Method": "FLAT",
                          "Basis": "MONTH", "Rate": 4800, "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3, "Delivery_Condition": 30,
                          "EOL_Direction": "MIRROR"}}]}, headers=as_("A"))
    assert r.status_code == 200, r.text
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert card["eol"] == {"delivery_condition": 30, "direction": "MIRROR"}
    assert card["rows"][0]["rates"]["2025"] == 4800
    assert c.get("/db/table/Rate_Tables", headers=as_("A")).json()["rows"] == []
    assert c.post("/db/rate-table", json={"tables": [], "links": []}, headers=as_("A")).status_code == 400


def test_two_sources_database_and_excel(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200          # empty database
    c.post("/db/table/Fleet/row", json={"row": {"Tail": "SX-DB1", "MSN": 1, "Aircraft_Family": "A320ceo", "Asset_Kind": "Aircraft"}},
           headers=as_("A"))
    n_db = len(c.get("/fleet/aircraft", headers=as_("A")).json() or [])
    st = c.get("/db/status", headers=as_("A")).json()
    assert st["source"] == "database" and st["sources"] == {"database": True, "excel": False}
    r = c.post("/data/upload", files={"file": ("TEST.xlsx", sample_bytes(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200 and r.json()["source"] == "excel"
    st = c.get("/db/status", headers=as_("A")).json()
    assert st["source"] == "excel" and st["excel_name"] == "TEST.xlsx" and st["sources"] == {"database": True, "excel": True}
    n_x = len(c.get("/fleet/aircraft", headers=as_("A")).json() or [])
    assert n_x != n_db
    # switch to the database and back — nothing lost
    assert c.post("/data/source", json={"source": "database"}, headers=as_("A")).json()["source"] == "database"
    assert len(c.get("/fleet/aircraft", headers=as_("A")).json() or []) == n_db
    # an edit to the database while viewing it, then while viewing Excel: Excel stays shown
    assert c.post("/data/source", json={"source": "excel"}, headers=as_("A")).json()["source"] == "excel"
    c.post("/db/table/Fleet/row", json={"row": {"Tail": "SX-DB2", "MSN": 2, "Aircraft_Family": "A320ceo", "Asset_Kind": "Aircraft"}},
           headers=as_("A"))
    assert c.get("/db/status", headers=as_("A")).json()["source"] == "excel"
    assert len(c.get("/fleet/aircraft", headers=as_("A")).json() or []) == n_x
    c.post("/data/source", json={"source": "database"}, headers=as_("A"))
    assert len(c.get("/fleet/aircraft", headers=as_("A")).json() or []) == n_db + 1
    # sign-out / reopen forgets the Excel file
    c.post("/data/clear", headers=as_("A"))
    c.post("/db/open", headers=as_("A"))
    st = c.get("/db/status", headers=as_("A")).json()
    assert st["source"] == "database" and st["sources"]["excel"] is False
    assert c.post("/data/source", json={"source": "excel"}, headers=as_("A")).status_code == 409


def test_database_reopens_after_backend_restart(api):
    from api import main
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    c.post("/db/table/Fleet/row", json={"row": {"Tail": "SX-DB1", "MSN": 1, "Aircraft_Family": "A320ceo", "Asset_Kind": "Aircraft"}},
           headers=as_("A"))
    main.SESSIONS.clear()                                  # backend restarted: memory empty
    assert c.get("/snapshot", headers=as_("A")).json()["loaded"] is True
    assert len(c.get("/fleet/aircraft", headers=as_("A")).json()) == 1
    # a user without a database stays empty
    assert c.get("/snapshot", headers=as_("B")).json()["loaded"] is False
    assert c.get("/health").json()["status"] == "ok"


def test_contract_read_then_apply(api, monkeypatch):
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "finance"))
    from test_contract_apply import LEASE
    from fleet_erp.store import contract_extract
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    seen = {}

    def fake(data, ct, fn, hints, amendment):
        seen.update(hints=hints, amendment=amendment, fn=fn)
        return json.loads(json.dumps(LEASE))
    monkeypatch.setattr(contract_extract, "extract_contract", fake)
    r = c.post("/contracts/read", files={"file": ("lease.pdf", b"%PDF-1.4 x", "application/pdf")}, headers=as_("A"))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["lease_id"] == "DVS" and out["proposal"]["events"][0]["Event_ID"] == "PRSV" and seen["amendment"] is False
    dry = c.post("/contracts/apply", json={"proposal": out["proposal"], "doc_id": out["doc_id"], "dry_run": True}, headers=as_("A"))
    assert dry.status_code == 200, dry.text
    assert c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"] == []        # dry run saves nothing
    r = c.post("/contracts/apply", json={"proposal": out["proposal"], "doc_id": out["doc_id"]}, headers=as_("A"))
    assert r.status_code == 200, r.text
    assert "session_error" not in r.json(), r.json().get("session_error")
    card = {x["event_id"]: x for x in c.get("/db/rates/DVS", headers=as_("A")).json()["cards"]}
    assert card["PRSV"]["adjustment"]["method"] == "ANNUAL_TRUE_UP" and card["PRSV"]["applied"][0]["rate"] == 240
    assert card["6Y"]["eol"] == {"delivery_condition": 30, "direction": "MIRROR"}
    assert len(c.get("/fleet/aircraft", headers=as_("A")).json()) == 1
    docs = c.get("/documents", headers=as_("A")).json()
    d = next(x for x in (docs if isinstance(docs, list) else docs.get("documents", [])) if x["doc_id"] == out["doc_id"])
    assert d["lease_id"] == "DVS" and d["kind"] == "Contract"


def test_excel_database_edits_never_touch_saved_database(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    r = c.put("/data/sheets", json=[{"name": "Fleet", "columns": ["Tail"], "rows": [["X"]]}], headers=as_("A"))
    assert r.status_code == 409 and "Lease Manager" in r.json()["detail"]


def test_rate_setting_switch_and_running_rate(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    r = c.post("/db/rates/3714/setting", json={"event_id": "PRSV", "mode": "monthly"}, headers=as_("A"))
    assert r.status_code == 200, r.text
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert card["adjustment"]["method"] in (None, "")
    assert "running" in card                     # computed by the forecast (may be empty without utilisation)
    r = c.post("/db/rates/3714/setting", json={"event_id": "PRSV", "mode": "annual_reconciliation"}, headers=as_("A"))
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert card["adjustment"] == {"method": "ANNUAL_TRUE_UP", "date": "2026-01-01", "mode": "annual"}
    assert c.post("/db/rates/3714/setting", json={"event_id": "X", "mode": "monthly"}, headers=as_("A")).status_code == 404


@needs_test_db
def test_running_rate_on_test_database(api):
    c = api
    _create_db(c, raw=read_test_db())
    assert c.post("/db/load", headers=as_("A")).status_code == 200
    cards = c.get("/db/rates/L-CBP-01", headers=as_("A")).json()["cards"]
    run = [r for x in cards for r in x["running"]]
    assert run and all(r["rate"] is not None and r["month"] <= pd.Timestamp.today().strftime("%Y-%m") for r in run)
    hist = [h for x in cards for h in x["history"]]
    assert hist and all(h["year"] <= pd.Timestamp.today().year and h["min"] <= h["rate"] <= h["max"] for h in hist)


def test_correct_a_rate_in_place(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    r = c.post("/db/rates/3714/event", json={"event_id": "PRSV", "changes": {"Escalation_Pct": 4, "Reimbursable": "Yes"},
                                             "params": {"reimbursement": "lesser_of_cost", "event_cost": 2500000,
                                                        "lessor_contribution": 300000, "lessor_contribution_escalated": False}},
               headers=as_("A"))
    assert r.status_code == 200, r.text
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert card["reimbursement"] == "lesser_of_cost" and card["event_cost"] == 2500000
    assert card["lessor_contribution"] == 300000 and card["lessor_contribution_escalated"] is False
    assert card["esc_raw"]["pct"] == 4 and card["base_rows"]
    c.post("/db/rates/3714/event", json={"event_id": "PRSV", "params": {"running_rate": 251.5, "running_rate_date": "2026-01-01"}}, headers=as_("A"))
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert card["running_rate"] == 251.5 and card["running_rate_date"] == "2026-01-01"
    r = c.post("/db/rates/3714/event", json={"event_id": "PRSV", "params": {"lessor_contribution": None}}, headers=as_("A"))
    assert c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]["lessor_contribution"] is None
    assert c.post("/db/rates/3714/event", json={"event_id": "PRSV", "changes": {"Lease_ID": "x"}},
                  headers=as_("A")).status_code == 400


def test_reserve_balance_and_claims(api, monkeypatch):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    ob = {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": None, "As_Of_Date": "2026-06-30", "Balance": 500000, "Currency": "USD"}
    assert c.post("/db/table/MR_Opening_Balances/row", json={"row": ob}, headers=as_("A")).status_code == 200
    cl = {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": None, "Date": "2026-09-15", "Type": "Claim", "Reference": "CLM-1",
          "Amount": 200000, "Currency": "USD"}
    assert c.post("/db/table/MR_Ledger/row", json={"row": cl}, headers=as_("A")).status_code == 200
    it = c.get("/db/reserves/3714", headers=as_("A")).json()["items"]
    assert it[0]["event_id"] == "PRSV" and it[0]["opening"][0]["balance"] == 500000
    assert it[0]["claims"] == [{"date": "2026-09-15", "amount": 200000, "reference": "CLM-1", "currency": "USD", "notes": None}]
    from fleet_erp.store import extract
    monkeypatch.setattr(extract, "extract_invoice_lines", lambda *a, **k: {
        "invoice_no": "INV-77", "invoice_date": "2026-11-02", "currency": "USD",
        "lines": [{"Event_ID": "PRSV", "Amount": 150000, "Line_Type": "Other", "Notes": "PRSV claim"},
                  {"Event_ID": "PRSV", "Amount": 25000, "Line_Type": "Other", "Notes": "LLP"}]})
    r = c.post("/claims/read", files={"file": ("claim.pdf", b"%PDF-1.4 x", "application/pdf")},
               data={"lease_id": "3714", "event_id": "PRSV"}, headers=as_("A"))
    assert r.status_code == 200, r.text
    s = r.json()["suggestion"]
    assert s["date"] == "2026-11-02" and s["amount"] == 175000 and s["reference"] == "INV-77" and r.json()["doc_id"]


def test_save_chosen_excel_sheets_to_database(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.post("/db/preview-excel", json={"sheets": ["Fleet"]}, headers=as_("A")).status_code == 409   # no Excel shown
    assert c.post("/data/upload", files={"file": ("TEST.xlsx", sample_bytes(), XLSX)}, headers=as_("A")).status_code == 200
    r = c.post("/db/preview-excel", json={"sheets": ["Fleet"]}, headers=as_("A"))
    assert r.status_code == 200, r.text
    r = c.post("/db/save", json={"resolutions": [], "keep_view": True}, headers=as_("A"))
    assert r.status_code == 200, r.text
    assert "session_error" not in r.json()
    fleet = c.get("/db/table/Fleet", headers=as_("A")).json()["rows"]
    assert fleet and c.get("/db/table/Leases", headers=as_("A")).json()["rows"] == []     # only the chosen sheet
    assert c.get("/db/status", headers=as_("A")).json()["source"] == "excel"              # Excel still shown


def test_applied_rate_on_the_date_of_a_new_matrix(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    rev = {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": None, "Effective_From": "2027-01-01", "Rate_Table_ID": "3714-PRSV-2025",
           "Reason": "Contract", "Source": "Letter"}
    assert c.post("/db/table/Rate_History/row", json={"row": rev}, headers=as_("A")).status_code == 200
    r = c.put("/db/table/Rate_History/row", json={"key": {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": "", "Effective_From": "2027-01-01"},
              "row": {**rev, "Rate": 260, "Notes": "Applied rate"}}, headers=as_("A"))
    assert r.status_code == 200, r.text
    card = c.get("/db/rates/3714", headers=as_("A")).json()["cards"][0]
    assert ("2027-01-01", 260) in [(a["effective_from"], a["rate"]) for a in card["applied"]]
    assert any(x["effective_from"] == "2027-01-01" for x in card["revisions"])


@needs_test_db
def test_reserve_balance_as_of_a_date(api):
    c = api
    _create_db(c, raw=read_test_db())
    assert c.post("/db/load", headers=as_("A")).status_code == 200
    now = c.get("/db/reserves/L-CBP-01", headers=as_("A")).json()["items"]
    later = c.get("/db/reserves/L-CBP-01?as_of=2030-12-31", headers=as_("A")).json()["items"]
    inv = c.get("/db/reserves/L-CBP-01?last_invoice=true", headers=as_("A")).json()["items"]
    assert any(b["month"] > pd.Timestamp.today().strftime("%Y-%m") for x in later for b in x["balance_now"])
    assert all(b["tag"] == "actual" for x in inv for b in x["balance_now"])
    assert now is not None
    assert c.get("/db/reserves/L-CBP-01?as_of=nope", headers=as_("A")).status_code == 400


def test_reserves_as_of_bad_date(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    assert c.get("/db/reserves/3714?as_of=nope", headers=as_("A")).status_code == 400
    assert c.get("/db/reserves/3714?as_of=2026-12-31", headers=as_("A")).status_code == 200


def test_special_provision_rent_reduction(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    assert c.post("/db/table/Fleet/row", json={"row": {"Tail": "V99001", "Asset_Kind": "Spare Engine"}}, headers=as_("A")).status_code == 200
    p = {"Lease_ID": "3714", "Provision_ID": "RR1", "Type": "RENT_REDUCTION", "Start_Date": "2023-03-01",
         "Params": json.dumps({"positions": ["LH", "RH"], "basis": "amount", "amount": 31000, "start_rule": "install"})}
    r = c.post("/db/table/Lease_Provisions/row", json={"row": p}, headers=as_("A"))
    assert r.status_code == 200, r.text
    csv = b"ESN;Aircraft;Position;Installation date;Removal date\nV99001;SX-DVS;#1;16/03/2026;10/05/2026\nV1;;1;01/01/2026;\n"
    r = c.post("/db/movements/read", files={"file": ("moves.csv", csv, "text/csv")}, headers=as_("A"))
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["rows"] == [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "#1", "Installed_Date": "2026-03-16",
                            "Removed_Date": "2026-05-10", "Notes": "", "Installed_TSN": None, "Installed_CSN": None,
                            "Removed_TSN": None, "Removed_CSN": None}]
    assert got["issues"] and "no aircraft" in got["issues"][0]
    assert c.post("/db/movements/save", json={"rows": got["rows"]}, headers=as_("A")).status_code == 200
    v = c.get("/db/provisions/3714", headers=as_("A")).json()
    assert v["provisions"][0]["params"]["amount"] == 31000
    assert v["movements"][0]["Unit_ID"] == "V99001"
    red = v["reductions"]
    assert len(red) == 1 and red[0]["start"] == "2026-03-16" and red[0]["end"] == "2026-05-10" and red[0]["per_month"] == 31000
    assert red[0]["to_date"] == pytest.approx(31000 * 16 / 31 + 31000 + 31000 * 10 / 31, abs=0.05)
    assert c.get("/db/provisions/NOPE", headers=as_("A")).status_code == 404


def test_rename_lease_everywhere(api):
    c = api
    test_special_provision_rent_reduction(api)
    r = c.post("/db/leases/3714/rename", json={"new_id": "DVS"}, headers=as_("A"))
    assert r.status_code == 200, r.text
    tbl = lambda s: c.get(f"/db/table/{s}", headers=as_("A")).json()["rows"]
    assert [x["Lease_ID"] for x in tbl("Leases")] == ["DVS"]
    assert {x["Lease_ID"] for x in tbl("Lease_Events")} == {"DVS"}
    assert {x["Lease_ID"] for x in tbl("Rate_History")} == {"DVS"}
    assert {x["Lease_ID"] for x in tbl("Lease_Provisions")} == {"DVS"}
    assert all(x["Rate_Table_ID"].startswith("DVS-") for x in tbl("Rate_Tables"))
    assert all((x.get("Rate_Table_ID") or "DVS-").startswith("DVS-") for x in tbl("Lease_Events"))
    assert c.get("/db/rates/DVS", headers=as_("A")).json()["cards"]
    assert c.get("/db/provisions/DVS", headers=as_("A")).json()["reductions"]
    assert c.post("/db/leases/NOPE/rename", json={"new_id": "X"}, headers=as_("A")).status_code == 404
    assert c.post("/db/leases/DVS/rename", json={"new_id": ""}, headers=as_("A")).status_code == 400


def test_tail_code():
    from fleet_erp.financial.contract_apply import lease_id_of, tail_code
    assert tail_code("SX-DVS") == "DVS" and tail_code("5B-DCA") == "DCA" and tail_code("N123AB") == "3AB"
    assert lease_id_of({"Asset_Kind": "Aircraft", "Registration": "SX-DVS", "MSN": "3714"}) == "DVS"
    assert lease_id_of({"Asset_Kind": "Aircraft", "MSN": "3714"}) == "3714"


def test_assistant_uses_lease_tools_and_page(api, monkeypatch):
    """The assistant panel: page context + conversation reach Claude, lease tools return lease data."""
    import sys
    import types
    from types import SimpleNamespace as NS
    c = api
    test_special_provision_rent_reduction(api)
    seen: list = []

    class FakeMessages:
        def create(self, **kw):
            seen.append(list(kw["messages"]))
            if len(seen) == 1:
                return NS(stop_reason="tool_use", content=[
                    NS(type="tool_use", id="t1", name="lease_provisions", input={"lease_id": "3714"}),
                    NS(type="tool_use", id="t2", name="lease_rates", input={"lease_id": "3714"}),
                    NS(type="tool_use", id="t3", name="leases", input={}),
                    NS(type="tool_use", id="t4", name="cashflow_summary", input={"lease_id": "3714"}),
                    NS(type="tool_use", id="t5", name="notifications", input={})])
            return NS(stop_reason="end_turn", content=[NS(type="text", text="Rent reduction of $31,000 applies.")])

    fake = types.ModuleType("anthropic")
    fake.Anthropic = lambda **kw: NS(messages=FakeMessages())
    hx = types.ModuleType("httpx2")
    hx.Client = lambda **kw: None
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    monkeypatch.setitem(sys.modules, "httpx2", hx)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    r = c.post("/ai/ask", json={"question": "Any savings on this lease?", "page": {"path": "/data-editor", "lease": "3714"},
                                "history": [{"role": "assistant", "text": "Hi"}, {"role": "user", "text": "hello"},
                                            {"role": "assistant", "text": "Hello!"}]}, headers=as_("A"))
    assert r.status_code == 200, r.text
    assert r.json()["answer"] == "Rent reduction of $31,000 applies."
    first = seen[0]
    assert "lease=3714" in first[0]["content"]
    assert [m["role"] for m in first] == ["user", "assistant", "user", "assistant", "user"]
    assert first[-1]["content"] == "Any savings on this lease?"
    results = {x["tool_use_id"]: json.loads(x["content"]) if x["content"].startswith(("{", "[")) else x["content"]
               for x in seen[1][-1]["content"]}
    assert results["t1"]["reductions"][0]["per_month"] == 31000
    assert "error" not in results["t2"]
    assert any(l.get("Lease_ID") == "3714" for l in results["t3"])
    assert isinstance(results["t4"], list) and isinstance(results["t5"], list)


def test_utilisation_upload_template_read_save(api):
    import io as _io
    c = api
    _create_db(c)
    r = c.get("/db/utilisation/template", headers=as_("A"))
    assert r.status_code == 200
    tpl = pd.read_excel(_io.BytesIO(r.content))
    assert list(tpl.columns) == ["Tail / Serial", "From", "To", "FH", "FC", "TSN", "CSN"]
    assert 0 < len(tpl) <= 3 and tpl["FH"].notna().all()
    from api import db_routes as _dbr
    unit = next(u["Unit"] for u in _dbr._util_units(_dbr.Principal(USERS["A"][0], USERS["A"][1])) if u["Kind"] == "Engine")
    # a workbook with another tab first: the utilisation tab is found
    buf = _io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"x": [1]}).to_excel(xw, sheet_name="Notes", index=False)
        pd.DataFrame([{"ESN": unit, "Start": "16/01/2026", "End": "15/02/2026", "FH": 310, "FC": 155,
                       "TSN": 41000, "CSN": 20000}]).to_excel(xw, sheet_name="Util Jan", index=False)
    r = c.post("/db/utilisation/read", files={"file": ("u.xlsx", buf.getvalue(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["sheet"] == "Util Jan" and got["sheets"] == ["Notes", "Util Jan"]
    assert got["rows"] == [{"Unit": unit, "From": "2026-01-16", "To": "2026-02-15",
                            "FH": 310.0, "FC": 155.0, "TSN": 41000.0, "CSN": 20000.0}]
    r = c.post("/db/utilisation/save", json={"rows": got["rows"], "update_status": True}, headers=as_("A"))
    assert r.status_code == 200, r.text
    assert r.json()["months"] == 2
    h = [x for x in c.get("/db/table/Historic_Utilization", headers=as_("A")).json()["rows"] if x["Tail"] == unit]
    by = {(int(x["Year"]), int(x["Month"])): x for x in h}
    assert by[(2026, 1)]["FHs"] == pytest.approx(310 * 16 / 31, abs=0.01) and by[(2026, 2)]["FHs"] == pytest.approx(310 * 15 / 31, abs=0.01)
    assert by[(2026, 1)]["Unit_Kind"] == "ENGINE" and by[(2026, 2)]["CSN"] == 20000
    us = [x for x in c.get("/db/table/Unit_Status", headers=as_("A")).json()["rows"] if x["Unit_ID"] == unit]
    if us:
        assert all(x["CSN"] == 20000 and str(x["TSN_CSN_As_Of"]).startswith("2026-02-15") for x in us)
    assert c.post("/db/utilisation/save", json={"rows": []}, headers=as_("A")).status_code == 400


def test_fleet_manufacture_date_partial_update(api):
    c = api
    _create_db(c)
    f = c.get("/db/table/Fleet", headers=as_("A")).json()["rows"][0]
    tail = f["Tail"]
    r = c.put("/db/table/Fleet/row", json={"key": {"Tail": tail}, "row": {"Tail": tail, "Manufacture_Date": "2014-03-15"}}, headers=as_("A"))
    assert r.status_code == 200, r.text
    g = next(x for x in c.get("/db/table/Fleet", headers=as_("A")).json()["rows"] if x["Tail"] == tail)
    assert str(g["Manufacture_Date"]).startswith("2014-03-15")
    assert g["MSN"] == f["MSN"] and g["Aircraft_Family"] == f["Aircraft_Family"]      # other fields kept


def test_derate_upload_template_read_save(api):
    import io as _io
    c = api
    _create_db(c)
    tpl = pd.read_excel(_io.BytesIO(c.get("/db/derate/template", headers=as_("A")).content))
    assert list(tpl.columns) == ["Tail / Serial", "From", "To", "Average derate %"] and len(tpl) > 0
    fleet = c.get("/db/table/Fleet", headers=as_("A")).json()["rows"]
    ac = next(r for r in fleet if r.get("LHENG_ESN") and r.get("RHENG_ESN"))
    esn = str(tpl.iloc[0]["Tail / Serial"])
    buf = _io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame([{"ESN": esn, "From": "01/01/2026", "To": "31/03/2026", "Average derate": 0.12},
                      {"ESN": ac["Tail"], "From": "01/04/2026", "To": "30/04/2026", "Average derate": 9.5}]).to_excel(xw, sheet_name="D", index=False)
    got = c.post("/db/derate/read", files={"file": ("d.xlsx", buf.getvalue(), XLSX)}, headers=as_("A")).json()
    assert [r["Derate"] for r in got["rows"]] == [12.0, 9.5]
    r = c.post("/db/derate/save", json={"rows": got["rows"]}, headers=as_("A"))
    assert r.status_code == 200, r.text
    d = c.get("/db/table/Derate", headers=as_("A")).json()["rows"]
    got_esn = {(int(x["Year"]), int(x["Month"])): x["Derate_Pct"] for x in d if x["Unit_ID"] == esn}
    assert {got_esn[(2026, m)] for m in (1, 2, 3)} == {12.0}
    for e in (ac["LHENG_ESN"], ac["RHENG_ESN"]):            # the tail → both its engines
        assert any(x["Unit_ID"] == e and int(x["Month"]) == 4 and x["Derate_Pct"] == 9.5 for x in d)


def test_engine_log_drives_rent_reduction_and_clear_tab(api):
    import io as _io
    import datetime as _dt
    c = api
    test_rates_by_asset_and_applied_rate(api)
    assert c.post("/db/table/Fleet/row", json={"row": {"Tail": "V99001", "Asset_Kind": "Spare Engine"}}, headers=as_("A")).status_code == 200
    p = {"Lease_ID": "3714", "Provision_ID": "RR1", "Type": "RENT_REDUCTION", "Start_Date": "2023-03-01",
         "Params": json.dumps({"positions": ["LH", "RH"], "basis": "amount", "amount": 31000, "start_rule": "install"})}
    assert c.post("/db/table/Lease_Provisions/row", json={"row": p}, headers=as_("A")).status_code == 200
    log = pd.DataFrame([
        {"Date": "10/05/2026", "VM": "YA", "Booking": "REMOVAL", "Partno": "X", "SN / BN": "V99001", "TSN": "1200:30", "CSN": 600, "A/C": "DVS", "Position": "LHENG"},
        {"Date": "16/03/2026", "VM": "YE", "Booking": "INSTALLATION", "Partno": "X", "SN / BN": "V99001", "TSN": "1000:00", "CSN": 500, "A/C": "DVS", "Position": "LHENG"},
        {"Date": "01/02/2026", "VM": "YA", "Booking": "REMOVAL", "Partno": "X", "SN / BN": "P1", "TSN": None, "CSN": 10, "A/C": "ZZZ", "Position": "RHENG"},
    ])
    buf = _io.BytesIO()
    log.to_excel(buf, index=False)
    r = c.post("/db/engines/read", files={"file": ("log.xlsx", buf.getvalue(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200, r.text
    got = r.json()
    v = next(m for m in got["movements"] if m["Unit_ID"] == "V99001")
    assert v["Tail"] == "SX-DVS" and v["Installed_Date"] == "2026-03-16" and v["Removed_Date"] == "2026-05-10" and v["Removed_TSN"] == 1200.5
    p1 = next(m for m in got["movements"] if m["Unit_ID"] == "P1")
    assert p1["Notes"].startswith("Installed before 01/02/2026")
    assert {l["unit_id"]: l["status"] for l in got["locations"]} == {"V99001": "Removed", "P1": "Removed"}
    assert c.post("/db/engines/save", json={"movements": got["movements"]}, headers=as_("A")).status_code == 200
    red = c.get("/db/provisions/3714", headers=as_("A")).json()["reductions"]
    assert len(red) == 1 and red[0]["unit_id"] == "V99001" and red[0]["start"] == "2026-03-16" and red[0]["end"] == "2026-05-10"
    assert len(c.get("/db/engines/locations", headers=as_("A")).json()) == 2
    # erase one tab only
    assert c.delete("/db/table/Unit_Movements/rows", headers=as_("A")).status_code == 200
    assert c.get("/db/table/Unit_Movements", headers=as_("A")).json()["rows"] == []
    assert c.get("/db/table/Lease_Provisions", headers=as_("A")).json()["rows"]          # the rest is kept


def test_llp_catalog_gives_limit_and_price():
    import pandas as _pd
    from fleet_erp.technical import engine as te
    class DS:
        def __init__(self, t): self.t = t
        def get(self, n): return self.t.get(n, _pd.DataFrame())
    ds = DS({"LLP_Catalog": _pd.DataFrame([
        {"Engine_Type": "V2527-A5", "LLP_PN": "2A1234", "Description": "Fan disk", "Life_Limit_Cycles": 20000, "Catalog_Price": 412000, "Currency": "USD"},
        {"Engine_Type": "CFM56-5B", "LLP_PN": "2A1234", "Life_Limit_Cycles": 25000, "Catalog_Price": 1},
        {"Engine_Type": "CFM56-5B", "LLP_PN": "338-001", "Life_Limit_Cycles": 30000, "Catalog_Price": 99000}])})
    cat = te.llp_catalog(ds)
    e = te.catalog_entry(cat, "v2527-a5", "2a1234")
    assert e["limit"] == 20000 and e["price"] == 412000 and e["desc"] == "Fan disk"
    assert te.catalog_entry(cat, "OTHER", "338-001")["price"] == 99000      # only one row with that P/N
    assert te.catalog_entry(cat, "OTHER", "2A1234") is None                 # ambiguous across types
    ds2 = DS({"LLP_Catalog": _pd.DataFrame([
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "P1", "Application": "A320neo", "Life_Limit_Cycles": 20000},
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "P1", "Application": "A321neo", "Life_Limit_Cycles": 15000}]),
        "Fleet": _pd.DataFrame([{"Tail": "SX-NAE", "Aircraft_Family": "A321neo", "LHENG_ESN": "P772829"}])})
    c2 = te.llp_catalog(ds2)
    app = te.unit_application(ds2)["P772829"]
    assert te.catalog_entry(c2, "PW1100G-JM", "P1", app)["limit"] == 15000
    assert te.catalog_entry(c2, "PW1100G-JM", "P1", "A320neo")["limit"] == 20000
    assert te.catalog_entry(c2, "PW1100G-JM", "P1", "")["limit"] == 15000     # thrust unknown: the lowest limit
    assert te.catalog_entry(c2, "PW1100G-JM", "P1", "A319neo")["limit"] == 15000


def test_llp_catalog_table_saves(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    row = {"Engine_Type": "V2527-A5", "LLP_PN": "2A1234", "Description": "Fan disk", "Life_Limit_Cycles": 20000, "Catalog_Price": 412000}
    r = c.post("/db/table/LLP_Catalog/row", json={"row": row}, headers=as_("A"))
    assert r.status_code == 200, r.text
    got = c.get("/db/table/LLP_Catalog", headers=as_("A")).json()["rows"]
    assert got[0]["LLP_PN"] == "2A1234" and float(got[0]["Catalog_Price"]) == 412000


def test_llp_catalog_upload(api):
    import io as _io
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.get("/db/llp-catalog/template", headers=as_("A")).status_code == 200
    df = pd.DataFrame([{"Part Number": "2A1234", "Description": "Fan disk", "Life Limit": 20000, "List Price": 412000},
                       {"Part Number": "2A5555", "Description": "HPT disk 1", "Life Limit": 17000, "List Price": 650000}])
    buf = _io.BytesIO()
    df.to_excel(buf, index=False)
    r = c.post("/db/llp-catalog/read?engine_type=V2527-A5", files={"file": ("cat.xlsx", buf.getvalue(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert rows[0] == {"Engine_Type": "V2527-A5", "LLP_PN": "2A1234", "Life_Limit_Cycles": 20000, "Catalog_Price": 412000,
                       "Thrust": "", "Description": "Fan disk", "Currency": "USD"}
    assert c.post("/db/llp-catalog/save", json={"rows": rows}, headers=as_("A")).json()["saved"] == 2
    assert len(c.get("/db/table/LLP_Catalog", headers=as_("A")).json()["rows"]) == 2


def test_llp_life_prorated_across_aircraft():
    import pandas as _pd
    from fleet_erp.technical import engine as te
    class DS:
        def __init__(self, t): self.t = t
        def get(self, n): return self.t.get(n, _pd.DataFrame())
    ds = DS({"LLP_Catalog": _pd.DataFrame([
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "P1", "Application": "A320neo", "Life_Limit_Cycles": 25000},
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "P1", "Application": "A321neo", "Life_Limit_Cycles": 20000}]),
        "Fleet": _pd.DataFrame([{"Tail": "SX-NAA", "Aircraft_Family": "A320neo"}, {"Tail": "SX-NAE", "Aircraft_Family": "A321neo", "LHENG_ESN": "E1"}]),
        "Unit_Movements": _pd.DataFrame([
            {"Unit_ID": "E1", "Tail": "NAA", "Installed_Date": "2020-01-01", "Removed_Date": "2023-01-01", "Installed_CSN": 0, "Removed_CSN": 6000},
            {"Unit_ID": "E1", "Tail": "SX-NAE", "Installed_Date": "2023-02-01", "Removed_Date": None, "Installed_CSN": 6000, "Removed_CSN": None}]),
        "Unit_Status": _pd.DataFrame([{"Unit_ID": "E1", "Event_ID": "PR", "CSN": 10000}])})
    flown = te.cycles_by_application(ds)
    assert flown == {"E1": {"A320NEO": 6000.0, "A321NEO": 4000.0}}
    cat = te.llp_catalog(ds)
    e = te.catalog_entry(cat, "PW1100G-JM", "P1", te.unit_application(ds)["E1"])
    eq, pct = te.prorated_used(cat, e, 10000, flown["E1"])
    assert pct == 44.0 and round(20000 - eq) == 11200           # 6000/25000 + 4000/20000 = 44 %
    eq2, pct2 = te.prorated_used(cat, e, 12000, flown["E1"])     # 2000 cycles of unknown aircraft → lowest limit
    assert pct2 == 54.0


def test_prorate_switch():
    import pandas as _pd
    from fleet_erp.technical import engine as te
    class DS:
        def __init__(self, t): self.t = t
        def get(self, n): return self.t.get(n, _pd.DataFrame())
    assert te.prorate_on(DS({})) is False
    assert te.prorate_on(DS({"Config": _pd.DataFrame([{"Setting": "LLP_Prorate_By_Aircraft", "Value": "Yes"}])})) is True
    assert te.prorate_on(DS({"Config": _pd.DataFrame([{"Setting": "LLP_Prorate_By_Aircraft", "Value": "No"}])})) is False


def test_thrust_map_picks_catalogue_limit():
    import pandas as _pd
    from fleet_erp.technical import engine as te
    class DS:
        def __init__(self, t): self.t = t
        def get(self, n): return self.t.get(n, _pd.DataFrame())
    assert te.norm_thrust("33,000 lbf") == "33K" and te.norm_thrust("27k") == "27K" and te.norm_thrust(24500) == "24.5K"
    ds = DS({"LLP_Catalog": _pd.DataFrame([
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "P1", "Thrust": "27K", "Life_Limit_Cycles": 25000},
        {"Engine_Type": "PW1100G-JM", "LLP_PN": "P1", "Thrust": "33K", "Life_Limit_Cycles": 20000}]),
        "Thrust_Map": _pd.DataFrame([{"Aircraft_Type": "A320neo", "Engine_Type": "PW1100G-JM", "Thrust": "27K"},
                                     {"Aircraft_Type": "A321neo", "Engine_Type": "", "Thrust": "33K"}]),
        "Components": _pd.DataFrame([{"Component_ID": "E1", "Unit_Type": "PW1100G-JM"}]),
        "Fleet": _pd.DataFrame([{"Tail": "SX-NAA", "Aircraft_Family": "A320neo"}, {"Tail": "SX-NAE", "Aircraft_Family": "A321neo", "LHENG_ESN": "E1"}]),
        "Unit_Movements": _pd.DataFrame([
            {"Unit_ID": "E1", "Tail": "NAA", "Installed_Date": "2020-01-01", "Removed_Date": "2023-01-01", "Installed_CSN": 0, "Removed_CSN": 6000},
            {"Unit_ID": "E1", "Tail": "SX-NAE", "Installed_Date": "2023-02-01", "Removed_Date": None, "Installed_CSN": 6000}]),
        "Unit_Status": _pd.DataFrame([{"Unit_ID": "E1", "Event_ID": "PR", "CSN": 10000}])})
    cat = te.llp_catalog(ds)
    app = te.unit_application(ds)["E1"]
    assert app == "33K" and te.catalog_entry(cat, "PW1100G-JM", "P1", app)["limit"] == 20000
    assert te.cycles_by_application(ds) == {"E1": {"27K": 6000.0, "33K": 4000.0}}


def test_thrust_map_upload(api):
    import io as _io
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    buf = _io.BytesIO()
    pd.DataFrame([{"Aircraft type": "A320neo", "Thrust": "27k"}, {"Aircraft type": "A321neo", "Thrust": 33000}]).to_excel(buf, index=False)
    r = c.post("/db/thrust-map/read", files={"file": ("tm.xlsx", buf.getvalue(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert [(x["Aircraft_Type"], x["Thrust"]) for x in rows] == [("A320neo", "27K"), ("A321neo", "33K")]
    assert c.post("/db/thrust-map/save", json={"rows": rows}, headers=as_("A")).json()["saved"] == 2
    assert len(c.get("/db/table/Thrust_Map", headers=as_("A")).json()["rows"]) == 2


def test_delete_one_rate(api):
    c = api
    test_rates_by_asset_and_applied_rate(api)
    before = [r for r in c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"] if r["Lease_ID"] == "3714"]
    assert any(r["Event_ID"] == "PRSV" for r in before)
    assert c.delete("/db/rates/3714/event?event_id=NOPE", headers=as_("A")).status_code == 404
    r = c.delete("/db/rates/3714/event?event_id=PRSV", headers=as_("A"))
    assert r.status_code == 200 and r.json().get("ok", True) is not False, r.text
    after = c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"]
    assert not any(r["Lease_ID"] == "3714" and r["Event_ID"] == "PRSV" for r in after)
    assert not any(r["Lease_ID"] == "3714" and r["Event_ID"] == "PRSV" for r in c.get("/db/table/Rate_History", headers=as_("A")).json()["rows"])


def test_llp_rate_preview_endpoint():
    from fleet_erp.technical import engine as tech
    parts = [{"pn": "PA", "sn": "1", "price": 400000.0, "limit": 20000.0, "currency": "USD"}]
    r = tech.llp_rate(parts, "20")
    assert r["total"] == 25.0 and r["parts"][0]["life"] == 16000.0 and r["parts"][0]["weight"] == 1.0
    assert tech.llp_rate([{"pn": "PB", "sn": "2", "price": None, "limit": 100.0}])["missing"] == ["2"]


def test_llp_registry_upload_and_replace(api):
    import io as _io
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.get("/db/llp-registry/template", headers=as_("A")).status_code == 200
    title = pd.DataFrame([["LLP status sheet — ESN V1", None, None, None, None, None]])
    df = pd.DataFrame([{"ESN": "V1", "Part Number": "DV25-001", "Serial Number": "S1", "Description": "Fan disk", "CSN": 5000, "Life Limit": 20000},
                       {"ESN": "V1", "Part Number": "DV25-002", "Serial Number": "S2", "Description": "Fan shaft", "Cycles Remaining": 12000, "Life Limit": 20000}])
    buf = _io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        title.to_excel(w, index=False, header=False, startrow=0)
        df.to_excel(w, index=False, startrow=2)
    r = c.post("/db/llp-registry/read", files={"file": ("reg.xlsx", buf.getvalue(), XLSX)}, headers=as_("A"))
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert [(x["Unit_ID"], x["LLP_SN"], x["SLSV"], x["ToGo"]) for x in rows] == [("V1", "S1", 5000, 15000), ("V1", "S2", 8000, 12000)]
    assert c.post("/db/llp-registry/save", json={"rows": rows}, headers=as_("A")).json()["saved"] == 2
    # a new list where S2 was replaced by S9: S2 goes
    r2 = c.post("/db/llp-registry/save", json={"rows": [rows[0], {**rows[1], "LLP_SN": "S9", "SLSV": 0}]}, headers=as_("A")).json()
    assert r2["removed"] == 1
    sns = sorted(x["LLP_SN"] for x in c.get("/db/table/LLP_Registry", headers=as_("A")).json()["rows"])
    assert sns == ["S1", "S9"]


def test_llp_catalog_price_years_kept_per_part(api):
    import io as _io, json as _json
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    long = pd.DataFrame([{"Engine_Type": "V2500-A5", "LLP_PN": "DV25-001", "Life_Limit_Cycles": 20000, "Catalog_Price": p, "Price_Year": y}
                         for y, p in ((2025, 500000), (2026, 520000))])
    buf = _io.BytesIO(); long.to_excel(buf, index=False)
    rows = c.post("/db/llp-catalog/read", files={"file": ("c.xlsx", buf.getvalue(), XLSX)}, headers=as_("A")).json()["rows"]
    assert len(rows) == 1 and rows[0]["Price_Year"] == 2026 and _json.loads(rows[0]["Price_History"]) == {"2025": 500000, "2026": 520000}
    c.post("/db/llp-catalog/save", json={"rows": rows}, headers=as_("A"))
    wide = pd.DataFrame([{"Engine_Type": "V2500-A5", "LLP_PN": "DV25-001", "Life_Limit_Cycles": 20000, "Price 2027": 545000}])
    buf = _io.BytesIO(); wide.to_excel(buf, index=False)
    rows = c.post("/db/llp-catalog/read", files={"file": ("c.xlsx", buf.getvalue(), XLSX)}, headers=as_("A")).json()["rows"]
    c.post("/db/llp-catalog/save", json={"rows": rows}, headers=as_("A"))
    saved = c.get("/db/table/LLP_Catalog", headers=as_("A")).json()["rows"]
    assert len(saved) == 1 and _json.loads(saved[0]["Price_History"]) == {"2025": 500000.0, "2026": 520000.0, "2027": 545000.0}
    assert float(saved[0]["Catalog_Price"]) == 545000.0


def test_every_upload_tab_has_a_sample_with_rows_the_reader_accepts(api):
    from api.db_routes import read_llp_catalog, read_llp_registry, read_thrust_map, read_engine_log
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    for path, reader, key in (("/db/llp-catalog/template", read_llp_catalog, "rows"), ("/db/llp-registry/template", read_llp_registry, "rows"),
                              ("/db/thrust-map/template", read_thrust_map, "rows"), ("/db/engines/template", read_engine_log, "movements")):
        r = c.get(path, headers=as_("A"))
        assert r.status_code == 200, path
        got = reader(r.content, "sample.xlsx", {"SX-ABC": "SX-ABC", "SX-ABD": "SX-ABD", "ABC": "SX-ABC", "ABD": "SX-ABD"}) if reader is read_engine_log else reader(r.content, "sample.xlsx")
        assert len(got[key]) >= 2, (path, got)
    for path in ("/db/utilisation/template", "/db/derate/template"):
        df = pd.read_excel(__import__("io").BytesIO(c.get(path, headers=as_("A")).content))
        assert 2 <= len(df) <= 3, path


def test_claim_check_route(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.post("/db/table/Leases/row", json={"row": {"Lease_ID": "L1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS",
                  "Leased_Owned": "Leased", "Delivery_Date": "2020-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD"}},
                  headers=as_("A")).status_code == 200
    assert c.post("/db/table/Lease_Events/row", json={"row": {"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": "V1",
                  "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 100, "Reimbursable": "No",
                  "Reimbursement_Cap": 500}}, headers=as_("A")).status_code == 200
    r = c.get("/db/claims/check", params={"lease_id": "L1", "event_id": "PRSV", "unit_id": "V1", "date": "2027-05-10",
              "amount": 900, "invoice": 800, "currency": "EUR"}, headers=as_("A"))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["max_claimable"] == 500 and j["binding"].startswith("cap")
    assert {"C2", "C3", "C4", "C5", "C7"} <= {w["id"] for w in j["warnings"]} and j["blocking"]
    assert c.get("/db/claims/check", params={"lease_id": "NOPE", "event_id": "PRSV", "date": "2027-05-10"},
                 headers=as_("A")).status_code == 404


def test_rent_steps_keep_history_and_shift_periods(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.post("/db/table/Leases/row", json={"row": {"Lease_ID": "L1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS",
                  "Leased_Owned": "Leased", "Delivery_Date": "2020-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD",
                  "Monthly_Rent": 200000}}, headers=as_("A")).status_code == 200
    r = c.post("/db/leases/L1/rent-steps", json={"date": "2027-03-01", "rent": 180000}, headers=as_("A"))
    assert r.status_code == 200, r.text
    r = c.post("/db/leases/L1/rent-steps", json={"date": "2029-01-01", "rent": 210000, "reason": "Amendment"}, headers=as_("A"))
    assert r.status_code == 200, r.text
    per = sorted(c.get("/db/table/Lease_Periods", headers=as_("A")).json()["rows"], key=lambda x: x["Period_No"])
    assert [(p["Period_No"], str(p["Period_Start"])[:10], str(p["Period_End"])[:10], p["Monthly_Rent"]) for p in per] == [
        (1, "2020-01-01", "2027-02-28", 200000), (2, "2027-03-01", "2028-12-31", 180000), (3, "2029-01-01", "2030-12-31", 210000)]
    # same first day → that period's rent changes, no new period
    assert c.post("/db/leases/L1/rent-steps", json={"date": "2027-03-01", "rent": 185000}, headers=as_("A")).status_code == 200
    per = sorted(c.get("/db/table/Lease_Periods", headers=as_("A")).json()["rows"], key=lambda x: x["Period_No"])
    assert len(per) == 3 and per[1]["Monthly_Rent"] == 185000
    # remove the middle step: period 1 runs on to 2028-12-31
    assert c.delete("/db/leases/L1/rent-steps/2", headers=as_("A")).status_code == 200
    per = sorted(c.get("/db/table/Lease_Periods", headers=as_("A")).json()["rows"], key=lambda x: x["Period_No"])
    assert [(p["Period_No"], str(p["Period_End"])[:10], p["Monthly_Rent"]) for p in per] == [(1, "2028-12-31", 200000), (2, "2030-12-31", 210000)]
    assert c.post("/db/leases/L1/rent-steps", json={"date": "2035-01-01", "rent": 1}, headers=as_("A")).status_code == 400
    assert c.delete("/db/leases/L1/rent-steps/1", headers=as_("A")).status_code == 400



def test_rent_step_keeps_the_fleet_rent_when_the_lease_has_none(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.post("/db/table/Fleet/row", json={"row": {"Tail": "SX-ZZZ", "Monthly_Rent_USD": 200000}}, headers=as_("A")).status_code == 200
    assert c.post("/db/table/Leases/row", json={"row": {"Lease_ID": "L9", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-ZZZ",
                  "Leased_Owned": "Leased", "Delivery_Date": "2008-12-04", "Redelivery_Date": "2031-02-28"}}, headers=as_("A")).status_code == 200
    assert c.post("/db/leases/L9/rent-steps", json={"date": "2027-01-01", "rent": 210000}, headers=as_("A")).status_code == 200
    per = sorted([p for p in c.get("/db/table/Lease_Periods", headers=as_("A")).json()["rows"] if p["Lease_ID"] == "L9"], key=lambda x: x["Period_No"])
    assert [(p["Monthly_Rent"], p["Currency"]) for p in per] == [(200000, "USD"), (210000, "USD")]


def test_period_rates_follow_rent_steps(api):
    c = api
    assert c.post("/db/start", headers=as_("A")).status_code == 200
    assert c.post("/db/table/Leases/row", json={"row": {"Lease_ID": "L1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS",
                  "Leased_Owned": "Leased", "Delivery_Date": "2020-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD",
                  "Monthly_Rent": 200000}}, headers=as_("A")).status_code == 200
    assert c.post("/db/leases/L1/rent-steps", json={"date": "2025-01-01", "rent": 180000}, headers=as_("A")).status_code == 200
    assert c.post("/db/table/Lease_Events/row", json={"row": {"Lease_ID": "L1", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT",
                  "Basis": "MONTH", "Rate": 1000, "Period_No": 2}}, headers=as_("A")).status_code == 200
    assert c.post("/db/leases/L1/rent-steps", json={"date": "2028-01-01", "rent": 190000}, headers=as_("A")).status_code == 200
    pn = sorted(int(r["Period_No"]) for r in c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"] if r["Event_ID"] == "6Y")
    assert pn == [2, 3]                       # the split period's rate also applies to its new part
    assert c.delete("/db/leases/L1/rent-steps/3", headers=as_("A")).status_code == 200
    pn = sorted(int(r["Period_No"]) for r in c.get("/db/table/Lease_Events", headers=as_("A")).json()["rows"] if r["Event_ID"] == "6Y")
    assert pn == [2]                          # joined back: period 2's own rate applies


def test_cashflow_by_asset_in_database_mode(api):
    """GET /finance/cashflows/asset(s) read the opened database exactly as the other finance routes."""
    wb, _ = read_workbook(sample_bytes())
    wb["Leases"] = pd.DataFrame([{"Lease_ID": "TLDB", "Asset_Kind": "AIRCRAFT", "Asset_ID": "DEMO-02",
                                  "Leased_Owned": "Leased", "Delivery_Date": "2026-01-01",
                                  "Redelivery_Date": "2027-12-31", "Monthly_Rent": 50000, "Currency": "USD"}])
    wb["Lease_Events"] = pd.DataFrame([{"Lease_ID": "TLDB", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT",
                                        "Basis": "MONTH", "Rate": 1000}])
    _create_db(api, raw=to_xlsx(wb))
    api.post("/data/clear", headers=as_("A"))
    assert api.post("/db/open", headers=as_("A")).json()["loaded"] is True
    assets = api.get("/finance/cashflows/assets", headers=as_("A")).json()
    assert any(a["id"] == "DEMO-02" and a["lease_ids"] == ["TLDB"] for a in assets)
    body = api.get("/finance/cashflows/asset?asset=DEMO-02&mode=combined&from=2027-01&to=2027-03",
                   headers=as_("A")).json()
    rent = [x for x in body["lines"] if x["line_type"] == "RENT"]
    assert [x["amount"] for x in rent] == [50000.0] * 3 and body["lease_ids"] == ["TLDB"]
    assert {x["rate_label"] for x in body["lines"]} >= {"Rent", "6Y"}
    # user B sees nothing of A's database
    assert api.get("/finance/cashflows/assets", headers=as_("B")).json() == []
