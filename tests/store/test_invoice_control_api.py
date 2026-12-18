"""Invoice Controlling routes (/db/invoice-control/*) on both backends (SQLite and the fake Supabase):
upload → AI read (stubbed: the real API is never called) → rate matching → assign → approve / reject per
line or per invoice → MR_Ledger + per-asset cash flow. Example I1 of cashflow_by_asset.md §9; all data
fictional."""
import importlib.util
import os

import pandas as pd
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from helpers import USERS, XLSX, make_store, to_xlsx
from api import main
from fleet_erp import store as store_mod
from fleet_erp.store import extract
from fleet_erp.store.workbook import read_workbook

_spec = importlib.util.spec_from_file_location(
    "_ic_fixture", os.path.join(os.path.dirname(__file__), "..", "finance", "test_invoice_control.py"))
fx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fx)

PDF = b"%PDF-1.4 fictional invoice"
_N = [0]


def _pdf():
    """A distinct file per upload (an identical file is refused as already uploaded, review P2-8)."""
    _N[0] += 1
    return PDF + b" #%d" % _N[0]


@pytest.fixture(params=["sqlite", "supabase"])
def api(request, monkeypatch):
    from fleet_erp.store import checks
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [])
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)     # never call the real API in tests
    st, fake = make_store(request.param)
    store_mod.set_store(st)

    async def fake_user(req: Request):
        uid, tok = USERS[req.headers.get("x-test-user", "A")]
        main._current_user.set(uid)
        main._current_token.set(tok)

    main.app.dependency_overrides[main.require_user] = fake_user
    for uid, _ in USERS.values():
        main.SESSIONS.pop(uid, None)
    try:
        yield TestClient(main.app)
    finally:
        main.app.dependency_overrides.clear()
        store_mod.set_store(None)
        for uid, _ in USERS.values():
            main.SESSIONS.pop(uid, None)


def as_(who="A"):
    return {"x-test-user": who}


def _db(c):
    wb = {k: pd.DataFrame(v) for k, v in fx.i1_sheets().items()}
    r = c.post("/db/preview", files={"file": ("db.xlsx", to_xlsx(wb), XLSX)}, headers=as_())
    assert r.status_code == 200, r.text
    assert c.post("/db/save", json={"resolutions": []}, headers=as_()).status_code == 200
    assert c.post("/db/load", headers=as_()).status_code == 200


def _reader(monkeypatch, lines, seen=None, invoice_no="INV-0001"):
    def fake(data, ct, name, hints=None, client=None, candidates=None):
        if seen is not None:
            seen.append(candidates)
        return {"model": "fake", "invoice_no": invoice_no, "invoice_date": "2026-11-05",
                "issuer": "Fictional Lessor One", "currency": "USD", "warnings": [], "saved": False,
                "lines": [dict(ln, Invoice_No=invoice_no) for ln in lines]}
    monkeypatch.setattr(extract, "extract_invoice_lines", fake)


def _upload(c, category="maintenance", month="2026-10", who="A"):
    return c.post("/db/invoice-control/L-INV/upload", files={"file": ("inv.pdf", _pdf(), "application/pdf")},
                  data={"category": category, "month": month}, headers=as_(who))


def _grid(c, category="maintenance"):
    r = c.get(f"/db/invoice-control/L-INV?category={category}&from=2026-10&to=2026-10", headers=as_())
    assert r.status_code == 200, r.text
    return r.json()


def _export(c):
    wb, _ = read_workbook(c.get("/db/export", headers=as_()).content)
    return wb


def _decide(c, doc_id, line_nos, decision, reason=None):
    body = {"doc_id": doc_id, "line_nos": line_nos, "decision": decision}
    if reason:
        body["reason"] = reason
    return c.post("/db/invoice-control/L-INV/decide", json=body, headers=as_())


def test_i1_upload_match_approve_reject_and_cash_flow(api, monkeypatch):
    c = api
    _db(c)
    g0 = _grid(c)
    assert set(g0) == {"lease_id", "category", "idle", "asset_id", "currency", "status_month", "control_from", "threshold",
                       "columns", "rows", "other_lines", "documents", "issues"}
    assert g0["idle"] is False and g0["status_month"] == "2026-11-01"
    assert all(x["status"] == "awaiting_invoice" for x in g0["rows"][0]["cells"].values())
    hist0 = _export(c)["Historic_Utilization"]

    seen = []
    _reader(monkeypatch, fx.I1_LINES, seen)
    r = _upload(c)
    assert r.status_code == 200, r.text
    up = r.json()
    assert set(up) == {"doc_id", "status", "category", "month", "file_name", "model", "warnings", "invoice_no",
                       "invoice_date", "lessor", "currency", "total_amount", "lease_id", "asset_id", "doc_type",
                       "refers_to", "needs_lease", "lease_candidates", "lease_reason", "detected", "lines", "cells"}
    assert (up["lease_id"], up["asset_id"], up["needs_lease"]) == ("L-INV", "TS-INV", False)
    assert (up["status"], up["invoice_no"], up["month"]) == ("pending_approval", "INV-0001", "2026-10-01")
    cands = {x["rate_label"]: x for x in seen[0]}
    assert cands["PRSV · RH 900222"]["position"] == "RH" and cands["PRSV · RH 900222"]["serial"] == "900222"
    assert cands["Rent"]["basis"] == "MONTH" and cands["APU · APU 7001"]["basis"] == "APUH"
    lines = up["lines"]
    assert set(lines[0]) == {"doc_id", "invoice_no", "line_no", "status", "amount", "description", "line_type",
                             "month", "quantity", "quantity_unit", "rate", "currency", "rate_label", "event_id",
                             "unit_id", "assigned", "confidence", "match_note", "notes", "cell", "matched",
                             "doc_type", "role", "role_note", "category", "split_from", "decision_note", "checks",
                             "needs"}
    assert [(x["line_no"], x["rate_label"], x["matched"]) for x in lines] == [
        ("1", "PRSV · LH 900111", True), ("2", "PRSV · RH 900222", True), ("3", "LLP · LH 900111", True),
        ("4", "APU · APU 7001", True), ("5", "6Y", True), ("6", "Rent", True), ("7", None, False)]
    assert lines[1]["cell"] == {"category": "maintenance", "month": "2026-10-01", "rate_label": "PRSV · RH 900222"}
    assert lines[1]["confidence"] == 0.95 and lines[6]["cell"] is None
    cells = {x["rate_label"]: x for x in up["cells"]}
    assert (cells["PRSV · RH 900222"]["estimate"], cells["PRSV · RH 900222"]["invoiced"],
            cells["PRSV · RH 900222"]["flagged"]) == (30160.00, 30000.00, True)
    assert cells["Rent"]["difference"] == 2000.00 and cells["6Y"]["flagged"] is False
    # nothing reaches the calculations before a decision
    assert _export(c).get("MR_Ledger") is None or _export(c)["MR_Ledger"].empty

    g = _grid(c)
    row = g["rows"][0]["cells"]
    assert row["APU · APU 7001"]["status"] == "to_review" and row["APU · APU 7001"]["explanation"]["category"] == "wrong_rate"
    assert [o["line_no"] for o in g["other_lines"]] == ["7"]
    assert g["documents"][0]["doc_id"] == up["doc_id"] and g["documents"][0]["status"] == "pending_approval"

    did = up["doc_id"]
    r = _decide(c, did, [1, 2, 3, 4, 5], "approve")
    assert r.status_code == 200, r.text
    res = r.json()
    assert {"doc_id", "decision", "status", "line_nos", "lines", "ledger", "balances", "cells"} <= set(res)
    assert res["status"] == "pending_approval" and res["line_nos"] == ["1", "2", "3", "4", "5"]
    led = [(x["event_id"], x["unit_id"], x["reference"], x["amount"], x["type"], x["date"]) for x in res["ledger"]]
    assert led == [("PRSV", "900111", "INV-0001/1", 30000.00, "Accrual", "2026-10-01"),
                   ("PRSV", "900222", "INV-0001/2", 30000.00, "Accrual", "2026-10-01"),
                   ("LLP", "900111", "INV-0001/3", 9480.00, "Accrual", "2026-10-01"),
                   ("APU", "7001", "INV-0001/4", 8125.00, "Accrual", "2026-10-01"),
                   ("6Y", "TS-INV", "INV-0001/5", 12500.00, "Accrual", "2026-10-01")]
    assert _decide(c, did, [6], "reject").status_code == 400                    # reason required
    r = _decide(c, did, [6], "reject", "Rent amount not agreed")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved_with_difference" and r.json()["ledger"] == []
    assert _decide(c, did, [1], "approve").status_code == 409                   # already approved

    wb = _export(c)
    assert len(wb["MR_Ledger"]) == 5
    il = wb["Invoice_Lines"].set_index("Line_No")
    assert il.loc[6, "Notes"] == "Rejected: Rent amount not agreed" and not bool(il.loc[6, "Approved"])
    assert all(bool(il.loc[n, "Approved"]) for n in (1, 2, 3, 4, 5))
    pd.testing.assert_frame_equal(wb["Historic_Utilization"], hist0)           # utilisation NEVER changed
    doc = next(x for x in c.get("/documents", headers=as_()).json() if x["doc_id"] == did)
    assert doc["status"] == "approved_with_difference" and doc["reject_reason"] == "Rent amount not agreed"

    # the per-asset cash flow shows the approved amounts as invoiced; the rejected rent stays an estimate
    cf = c.get("/finance/cashflows/asset?asset=TS-INV&mode=combined&from=2026-10&to=2026-10", headers=as_()).json()
    mr = {x["rate_label"]: x for x in cf["lines"] if x["line_type"] == "MR_ACCRUAL"}
    want = {"PRSV · LH 900111": (30000.00, 31200.00), "PRSV · RH 900222": (30000.00, 30160.00),
            "LLP · LH 900111": (9480.00, 9000.00), "APU · APU 7001": (8125.00, 7500.00), "6Y": (12500.00, 12480.00)}
    for lab, (amt, est) in want.items():
        assert (mr[lab]["amount"], mr[lab]["source"], mr[lab]["estimate_amount"]) == (amt, "invoiced", est), lab
    rent = next(x for x in cf["lines"] if x["line_type"] == "RENT")
    assert (rent["amount"], rent["source"]) == (300000.00, "estimate")
    assert mr["PRSV · LH 900111"]["quantity"] == 300.0                          # our utilisation stays

    g = _grid(c)["rows"][0]["cells"]
    assert g["PRSV · LH 900111"]["status"] == "approved_with_difference" and g["6Y"]["status"] == "approved"
    assert g["PRSV · LH 900111"]["estimate"] == 31200.00                       # the estimate never becomes invoiced
    rg = _grid(c, "rent")["rows"][0]["cells"]["Rent"]
    assert (rg["status"], rg["invoiced"], rg["lines"][0]["status"]) == ("rejected", 302000.00, "rejected")


def test_assign_and_approve_whole_invoice(api, monkeypatch):
    c = api
    _db(c)
    _reader(monkeypatch, [fx._ln(1, "Engine Reserves – Oct 2026", "MR", 30160.00, "PRSV · LH 900111"),
                          fx._ln(2, "Basic Rent October 2026", "Rent", 300000.00, "Rent")], invoice_no="INV-0002")
    up = _upload(c, "rent").json()
    did = up["doc_id"]
    assert [(x["line_no"], x["rate_label"], x["assigned"]) for x in up["lines"]] == [("1", None, False),
                                                                                     ("2", "Rent", True)]
    assert "ambiguous" in up["lines"][0]["match_note"]
    assert [x["rate_label"] for x in up["cells"]] == ["Rent"]
    r = _decide(c, did, [1], "approve")
    assert r.status_code == 422                                                 # assign it first
    # per invoice: approves every pending ASSIGNED line (the unassigned one waits)
    r = _decide(c, did, "all", "approve")
    assert r.status_code == 200, r.text
    assert r.json()["line_nos"] == ["2"] and r.json()["status"] == "approved"
    # assign the unmatched line → the invoice is pending again → approve it
    bad = c.post("/db/invoice-control/L-INV/assign", json={"doc_id": did, "line_no": 1, "rate_label": "NOPE"},
                 headers=as_())
    assert bad.status_code == 400
    r = c.post("/db/invoice-control/L-INV/assign",
               json={"doc_id": did, "line_no": 1, "rate_label": "PRSV · ESN 900222", "month": "2026-10"},
               headers=as_())
    assert r.status_code == 200, r.text
    a = r.json()
    assert set(a) == {"doc_id", "status", "line", "cells", "checks", "needs_confirmation", "learned"}
    assert a["status"] == "pending_approval" and a["line"]["rate_label"] == "PRSV · RH 900222"
    if a["learned"]:                                   # the wording is remembered as another name of PRSV
        cfg = api.get("/db/table/Config", headers=as_()).json()["rows"]
        assert any(str(r.get("Setting", "")).startswith("Invoice_Alias:") and r.get("Value") == "PRSV" for r in cfg)
    assert a["line"]["cell"] == {"category": "maintenance", "month": "2026-10-01", "rate_label": "PRSV · RH 900222"}
    assert (a["cells"][0]["invoiced"], a["cells"][0]["flagged"], a["cells"][0]["status"]) == (30160.00, False, "to_review")
    assert c.post("/db/invoice-control/L-INV/assign", json={"doc_id": did, "line_no": 2, "rate_label": "6Y"},
                  headers=as_()).status_code == 409                           # approved lines are final
    r = _decide(c, did, "all", "approve")
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["line_nos"] == ["1"]
    assert r.json()["ledger"][0]["reference"] == "INV-0002/1" and r.json()["ledger"][0]["unit_id"] == "900222"
    assert _decide(c, did, "all", "approve").status_code == 422                 # nothing pending
    cf = c.get("/finance/cashflows/asset?asset=TS-INV&mode=combined&from=2026-10&to=2026-10", headers=as_()).json()
    rent = next(x for x in cf["lines"] if x["line_type"] == "RENT")
    assert (rent["amount"], rent["source"]) == (300000.00, "invoiced")


def test_reject_whole_invoice(api, monkeypatch):
    c = api
    _db(c)
    _reader(monkeypatch, fx.I1_LINES[:2])
    did = _upload(c).json()["doc_id"]
    r = _decide(c, did, "all", "reject", "Wrong lessor")
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["line_nos"] == ["1", "2"]
    wb = _export(c)
    assert wb.get("MR_Ledger") is None or wb["MR_Ledger"].empty
    cell = _grid(c)["rows"][0]["cells"]["PRSV · LH 900111"]
    assert (cell["status"], cell["estimate"]) == ("rejected", 31200.00)
    cf = c.get("/finance/cashflows/asset?asset=TS-INV&mode=combined&from=2026-10&to=2026-10", headers=as_()).json()
    mr = next(x for x in cf["lines"] if x["line_type"] == "MR_ACCRUAL" and x["rate_label"] == "PRSV · LH 900111")
    assert (mr["amount"], mr["source"]) == (31200.00, "estimate")


def test_without_key_503_and_nothing_kept(api):
    c = api
    _db(c)
    r = _upload(c)
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    assert c.get("/documents", headers=as_()).json() == []


def test_errors_session_mode_unknown_lease_and_isolation(api, monkeypatch):
    c = api
    # no data at all: an idle grid, never an error
    g = c.get("/db/invoice-control/L-INV", headers=as_()).json()
    assert g["idle"] is True and g["rows"] == []
    assert _upload(c).status_code == 409                                        # no database
    _db(c)
    assert c.get("/db/invoice-control/L-NONE", headers=as_()).status_code == 404
    assert c.get("/db/invoice-control/L-INV?category=fuel", headers=as_()).status_code == 400
    assert c.get("/db/invoice-control/L-INV?from=2026-13", headers=as_()).status_code == 400
    _reader(monkeypatch, fx.I1_LINES[:1])
    did = _upload(c).json()["doc_id"]
    # user B can neither see A's invoices nor decide them
    assert c.get("/db/invoice-control/L-INV", headers=as_("B")).json()["rows"] == []
    assert _decide(c, did, "all", "approve").status_code == 200
    r = c.post("/db/invoice-control/L-INV/decide", json={"doc_id": did, "line_nos": "all", "decision": "reject",
                                                         "reason": "x"}, headers=as_("B"))
    assert r.status_code in (404, 409)
    assert c.post("/db/invoice-control/L-INV/decide", json={"doc_id": did, "decision": "maybe"},
                  headers=as_()).status_code == 400


# ─────────────────────────── plan §5: upload anywhere, review, find, remind ───────────────────────────

def _reader2(monkeypatch, lines, seen=None, asset_ref="TS-INV", issuer="Fictional Lessor One", category=None,
             invoice_no="INV-0001"):
    def fake(data, ct, name, hints=None, client=None, candidates=None):
        if seen is not None:
            seen.append(candidates)
        return {"model": "fake", "invoice_no": invoice_no, "invoice_date": "2026-11-05", "issuer": issuer,
                "currency": "USD", "asset_ref": asset_ref, "lease_id": None, "category": category,
                "warnings": [], "saved": False, "lines": [dict(ln, Invoice_No=invoice_no) for ln in lines]}
    monkeypatch.setattr(extract, "extract_invoice_lines", fake)


def _upload_any(c, **form):
    return c.post("/db/invoice-control/upload", files={"file": ("inv.pdf", _pdf(), "application/pdf")}, data=form,
                  headers=as_())


def test_global_upload_finds_the_lease_from_the_asset(api, monkeypatch):
    c = api
    _db(c)
    seen = []
    _reader2(monkeypatch, fx.I1_LINES, seen, category="maintenance")
    r = _upload_any(c)
    assert r.status_code == 200, r.text
    up = r.json()
    assert (up["lease_id"], up["asset_id"], up["needs_lease"], up["lease_reason"], up["category"]) == \
        ("L-INV", "TS-INV", False, "asset", "maintenance")
    assert up["detected"] == {"lessor": "Fictional Lessor One", "asset_ref": "TS-INV", "lease_id": None,
                              "category": "maintenance", "doc_type": "invoice", "refers_to_invoice_no": None}
    assert {x["lease_id"] for x in seen[0]} == {"L-INV"} and "PRSV · RH 900222" in {x["rate_label"] for x in seen[0]}
    assert [x["rate_label"] for x in up["lines"]] == ["PRSV · LH 900111", "PRSV · RH 900222", "LLP · LH 900111",
                                                      "APU · APU 7001", "6Y", "Rent", None]
    assert len(up["cells"]) == 6
    doc = next(x for x in c.get("/documents", headers=as_()).json() if x["doc_id"] == up["doc_id"])
    assert (doc["lease_id"], doc["asset_id"]) == ("L-INV", "TS-INV")


def test_global_upload_unsure_then_the_user_picks_the_lease(api, monkeypatch):
    c = api
    _db(c)
    _reader2(monkeypatch, fx.I1_LINES[:2], asset_ref=None, issuer="Unknown Lessor")
    up = _upload_any(c, month="2026-10").json()
    assert up["needs_lease"] is True and up["lease_id"] is None and up["cells"] == []
    assert up["lease_reason"] == "asset not identified"
    did = up["doc_id"]
    # nothing in the wording names the asset ("Eng #1 …") → the user picks
    assert [x["lease_id"] for x in up["lease_candidates"]] == ["L-INV"]
    assert all(x["assigned"] is False and x["cell"] is None for x in up["lines"])
    rv = c.get(f"/db/invoice-control/documents/{did}", headers=as_()).json()
    assert rv["needs_lease"] is True and rv["lease_candidates"][0]["lease_id"] == "L-INV"
    r = c.post(f"/db/invoice-control/documents/{did}/lease", json={"lease_id": "L-INV", "category": "maintenance"},
               headers=as_())
    assert r.status_code == 200, r.text
    got = r.json()
    assert (got["lease_id"], got["needs_lease"]) == ("L-INV", False)
    assert [x["rate_label"] for x in got["lines"]] == ["PRSV · LH 900111", "PRSV · RH 900222"]   # the model's picks, checked
    assert c.post(f"/db/invoice-control/documents/{did}/lease", json={"lease_id": "L-NONE"},
                  headers=as_()).status_code == 404
    # review screen + the PDF inline
    rv = c.get(f"/db/invoice-control/documents/{did}", headers=as_()).json()
    assert set(rv) == {"document", "file_url", "lease_id", "asset_id", "category", "needs_lease", "lease_candidates",
                       "lines", "cells"}
    assert (rv["lease_id"], rv["category"], rv["document"]["board_status"]) == ("L-INV", "maintenance", "to_review")
    assert [x["rate_label"] for x in rv["cells"]] == ["PRSV · LH 900111", "PRSV · RH 900222"]
    assert rv["cells"][0]["explanation"]["category"] == "escalation_not_applied"
    f = c.get(rv["file_url"], headers=as_())
    assert f.status_code == 200 and f.content.startswith(PDF) and f.headers["content-disposition"].startswith("inline")
    assert c.get(rv["file_url"], headers=as_("B")).status_code == 404
    # once a line is approved the lease is fixed
    assert _decide(c, did, [1], "approve").status_code == 200
    assert c.post(f"/db/invoice-control/documents/{did}/lease", json={"lease_id": "L-INV"},
                  headers=as_()).status_code == 409


def test_invoice_list_and_search_routes(api, monkeypatch):
    c = api
    _db(c)
    _reader2(monkeypatch, fx.I1_LINES)
    did = _upload_any(c).json()["doc_id"]

    def ids(q=""):
        r = c.get("/db/invoice-control/invoices" + q, headers=as_())
        assert r.status_code == 200, r.text
        return [x["doc_id"] for x in r.json()["invoices"]]
    body = c.get("/db/invoice-control/invoices", headers=as_()).json()
    assert set(body) == {"invoices", "total", "filters"} and body["total"] == 1
    assert set(body["invoices"][0]) == {"doc_id", "invoice_no", "invoice_date", "lessor", "lease_ids", "assets",
                                        "categories", "month_from", "month_to", "status", "board_status",
                                        "total_amount", "currency", "lines", "file_name", "uploaded_at", "stored",
                                        "doc_type", "doc_type_label", "refers_to"}
    assert ids("?category=maintenance&asset=TS-INV&text=prsv&from=2026-10&to=2026-10&status=to_review") == [did]
    assert ids("?category=rent") == [did] and ids("?category=claims") == []
    assert ids("?status=approved") == [] and ids("?min_amount=500000") == [] and ids("?lessor=fictional") == [did]
    assert c.get("/db/invoice-control/invoices?category=fuel", headers=as_()).status_code == 400
    assert c.get("/db/invoice-control/invoices?from=2026-13", headers=as_()).status_code == 400
    assert c.get("/db/invoice-control/invoices", headers=as_("B")).json()["invoices"] == []
    # free text → filters: 503 without the AI key; the stubbed answer is validated
    r = c.post("/db/invoice-control/search/parse", json={"text": "PRSV claims for TS-INV first half of 2026"},
               headers=as_())
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    monkeypatch.setattr(extract, "parse_invoice_search", lambda text, ctxt=None, today=None, client=None: {
        "filters": {"category": "claims", "asset": "TS-INV", "from": "2026-01", "to": "2026-06", "text": "PRSV",
                    "status": "nonsense"}, "model": "fake"})
    r = c.post("/db/invoice-control/search/parse", json={"text": "PRSV claims for TS-INV first half of 2026"},
               headers=as_())
    assert r.status_code == 200
    assert r.json()["filters"] == {"category": "claims", "lease_id": None, "asset": "TS-INV", "lessor": None,
                                   "from": "2026-01", "to": "2026-06", "status": None, "min_amount": None,
                                   "max_amount": None, "invoice_no": None, "text": "PRSV"}
    assert c.post("/db/invoice-control/search/parse", json={}, headers=as_()).status_code == 400


def test_close_estimates_and_reminders(api, monkeypatch):
    c = api
    _db(c)
    r = c.get("/db/invoice-control/close-estimates?today=2026-12-03", headers=as_())
    assert r.status_code == 200, r.text
    res = r.json()
    assert (res["month"], res["close_date"]) == ("2026-11-01", "2026-12-07")
    assert len(res["lines"]) == 6 and {x["status"] for x in res["lines"]} == {"not_received"}
    csv = c.get("/db/invoice-control/close-estimates?month=2026-11&format=csv", headers=as_())
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
    assert csv.text.splitlines()[0].startswith("Lease,Asset,Serial,Category,Direction,Line") and "Not received" in csv.text
    x = c.get("/db/invoice-control/close-estimates?month=2026-11&format=xlsx", headers=as_())
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert c.get("/db/invoice-control/close-estimates?format=pdf", headers=as_()).status_code == 400
    # the bell (database mode)
    ns = c.get("/notifications?today=2026-12-03", headers=as_()).json()
    kinds = {n["kind"] for n in ns}
    assert {"invoice_not_received", "month_close_due"} <= kinds
    close = next(n for n in ns if n["kind"] == "month_close_due")
    assert (close["month"], close["close_date"], close["not_received"], close["to_review"]) == \
        ("2026-11-01", "2026-12-07", 2, 0)                     # L-INV rent + maintenance reserves
    nr = next(n for n in ns if n["id"] == "invoice_not_received:L-INV:rent:2026-11")
    assert nr["category"] == "rent" and nr["stored"] is False
    assert c.post(f"/notifications/{nr['id']}/dismiss", headers=as_()).status_code == 200
    ns = c.get("/notifications?today=2026-12-03", headers=as_()).json()
    assert all(n["id"] != nr["id"] for n in ns)
    # an invoice arrives for Nov rent → no longer "not received"; it is "to review"
    _reader2(monkeypatch, [dict(fx._ln(6, "Basic Rent November 2026", "Rent", 300000.00, "Rent"), Month=11)],
             invoice_no="INV-0003")
    assert _upload_any(c).status_code == 200
    ns = c.get("/notifications?today=2026-12-03&include_dismissed=true", headers=as_()).json()
    assert not any(n["id"] == "invoice_not_received:L-INV:rent:2026-11" and not n.get("stored") for n in ns)
    assert any(n["kind"] == "invoice_pending_approval" for n in ns)


def test_reminders_in_session_mode(api):
    c = api
    wb = {k: pd.DataFrame(v) for k, v in fx.i1_sheets().items()}
    assert c.post("/data/upload", files={"file": ("db.xlsx", to_xlsx(wb), XLSX)}, headers=as_()).status_code == 200
    ns = c.get("/notifications?today=2026-12-03", headers=as_()).json()
    ids = {n["id"] for n in ns}
    assert {"invoice_not_received:L-INV:rent:2026-11", "month_close_due:2026-11"} <= ids
    assert c.get("/db/invoice-control/close-estimates?today=2026-12-03", headers=as_()).json()["month"] == "2026-11-01"


def test_claims_upload_approve_posts_a_claim(api, monkeypatch):
    c = api
    wb = {k: pd.DataFrame(v) for k, v in fx.claims_sheets().items()}
    r = c.post("/db/preview", files={"file": ("db.xlsx", to_xlsx(wb), XLSX)}, headers=as_())
    assert r.status_code == 200
    assert c.post("/db/save", json={"resolutions": []}, headers=as_()).status_code == 200
    assert c.post("/db/load", headers=as_()).status_code == 200
    # the reference: the computed claim of the visit in the per-asset cash flow (before any invoice)
    cf = c.get("/finance/cashflows/asset?asset=TS-INV&mode=combined", headers=as_()).json()
    (v,) = [x for x in cf["visits"] if x["visit_id"] == "900111|2026-06-10"]
    claim = abs(v["claim"])
    assert claim > 0
    _reader(monkeypatch, [dict(fx._ln(1, "PRSV reimbursement ESN 900111 shop visit June 2026", "MR", 250000.00,
                                      "PRSV · LH 900111"), Month=9)], invoice_no="CL-0001")
    up = _upload(c, "claims", "2026-09").json()
    (cell,) = up["cells"]
    assert (cell["category"], cell["month"], cell["estimate"], cell["invoiced"], cell["status"]) == \
        ("claims", "2026-08-01", claim, 250000.00, "to_review")
    assert cell["difference"] == round(250000.00 - claim, 2)
    assert up["lines"][0]["amount"] == -250000.00
    g = c.get("/db/invoice-control/L-INV?category=claims", headers=as_()).json()
    assert g["rows"][0]["cells"]["PRSV · LH 900111"]["visit"]["visit_id"] == "900111|2026-06-10"
    # 250,000 is over the reserve balance the claim draws on: the claim guard (review P1-1) stops a plain approve
    assert cell["claim_check"]["binding"] == "reserve balance" and cell["claim_check"]["over_limit"]
    assert cell["explanation"]["category"] == "over_balance"
    assert _decide(c, up["doc_id"], "all", "approve").status_code == 409
    r = c.post("/db/invoice-control/L-INV/decide", json={"doc_id": up["doc_id"], "line_nos": "all",
                                                         "decision": "approve_over_limit",
                                                         "reason": "lessor confirmed in writing"}, headers=as_())
    assert r.status_code == 200 and r.json()["status"] == ("approved_with_difference" if cell["flagged"] else "approved")
    (led,) = r.json()["ledger"]
    assert (led["type"], led["amount"], led["event_id"], led["unit_id"], led["reference"]) == \
        ("Claim", 250000.00, "PRSV", "900111", "CL-0001/1")


# ─────────────────────────── plan §8: credit / debit notes, duplicates, replacements ───────────────────────────

def _reader3(monkeypatch, lines, invoice_no, doc_type="invoice", refers_to=None, category="maintenance"):
    def fake(data, ct, name, hints=None, client=None, candidates=None):
        return {"model": "fake", "invoice_no": invoice_no, "invoice_date": "2026-11-05",
                "issuer": "Fictional Lessor One", "currency": "USD", "asset_ref": "TS-INV", "lease_id": None,
                "category": category, "doc_type": doc_type, "refers_to_invoice_no": refers_to,
                "warnings": [], "saved": False, "lines": [dict(ln, Invoice_No=invoice_no) for ln in lines]}
    monkeypatch.setattr(extract, "extract_invoice_lines", fake)


P1 = fx.I1_LINES[0]                                   # PRSV ESN 900111, Oct 2026, 30,000.00 (estimate 31,200.00)


def _cell_p1(c):
    return _grid(c)["rows"][0]["cells"]["PRSV · LH 900111"]


def _ledger(c):
    led = _export(c)["MR_Ledger"]
    return sorted((r["Type"], float(r["Amount"]), r["Reference"]) for _i, r in led.iterrows()
                  if r["Event_ID"] == "PRSV" and str(r["Unit_ID"]) == "900111")


def test_credit_note_nets_and_posts(api, monkeypatch):
    c = api
    _db(c)
    _reader3(monkeypatch, [P1], "INV-0001")
    d1 = _upload(c).json()["doc_id"]
    assert _decide(c, d1, "all", "approve").status_code == 200
    _reader3(monkeypatch, [dict(P1, Amount=1200.00, Description="Credit PRSV ESN 900111 Oct 2026")], "CN-0001",
             "credit_note", "INV-0001")
    up = _upload(c).json()
    assert (up["doc_type"], up["refers_to"], up["lines"][0]["amount"], up["lines"][0]["role"]) == \
        ("credit_note", "INV-0001", -1200.00, "credit_note")
    cell = _cell_p1(c)
    assert (cell["invoiced"], cell["status"], cell["parts"]["credit_notes"]) == (28800.00, "to_review", -1200.00)
    assert _decide(c, up["doc_id"], "all", "approve").json()["status"] == "approved_with_difference"
    assert _ledger(c) == [("Accrual", -1200.00, "CN-0001/1"), ("Accrual", 30000.00, "INV-0001/1")]
    docs = c.get("/documents?kind=Invoice&doc_type=credit_note", headers=as_()).json()
    assert [(d["doc_id"], d["doc_type"], d["refers_to"]) for d in docs] == [(up["doc_id"], "credit_note", "INV-0001")]


def test_duplicate_decisions(api, monkeypatch):
    c = api
    _db(c)
    _reader3(monkeypatch, [P1], "INV-0001")
    d1 = _upload(c).json()["doc_id"]
    _reader3(monkeypatch, [P1], "INV-0002")
    up = _upload(c).json()
    d2 = up["doc_id"]
    assert (up["lines"][0]["role"], up["lines"][0]["role_note"]) == ("possible_duplicate", "same amount as INV-0001")
    cell = _cell_p1(c)
    assert (cell["invoiced"], cell["possible_duplicate"], cell["parts"]["not_counted"]) == (30000.00, True, 30000.00)
    r = _decide(c, d2, [1], "approve")
    assert r.status_code == 409 and "possible duplicate" in str(r.json()["detail"])
    assert _decide(c, d1, [1], "reject_duplicate").status_code == 422          # not flagged
    r = _decide(c, d2, "all", "approve")                                       # "all" leaves duplicates pending
    assert r.status_code == 422
    r = _decide(c, d2, "all", "reject_duplicate")
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert r.json()["lines"][0]["notes"] == "Rejected: duplicate (same amount as INV-0001)"
    assert _decide(c, d1, "all", "approve").status_code == 200
    assert _ledger(c) == [("Accrual", 30000.00, "INV-0001/1")]
    # a real extra charge for the same item and month: approved as additional → counted and posted
    _reader3(monkeypatch, [dict(P1, Amount=1200.00)], "INV-0003")
    d3 = _upload(c).json()["doc_id"]
    assert _cell_p1(c)["possible_duplicate"] is True
    r = _decide(c, d3, "all", "approve_additional")
    assert r.status_code == 200 and r.json()["lines"][0]["role"] == "additional"
    cell = _cell_p1(c)
    assert (cell["invoiced"], cell["status"], cell["possible_duplicate"]) == (31200.00, "approved", False)
    assert _ledger(c) == [("Accrual", 1200.00, "INV-0003/1"), ("Accrual", 30000.00, "INV-0001/1")]
    assert _decide(c, d3, "all", "keep").status_code == 400


def test_replacing_invoice_takes_back_the_earlier_one(api, monkeypatch):
    c = api
    _db(c)
    _reader3(monkeypatch, [P1], "INV-0001")
    d1 = _upload(c).json()["doc_id"]
    assert _decide(c, d1, "all", "approve").status_code == 200
    _reader3(monkeypatch, [dict(P1, Amount=31200.00)], "INV-0001R", "invoice", "INV-0001")
    up = _upload(c).json()
    assert (up["lines"][0]["role"], up["lines"][0]["role_note"]) == ("replacement", "replaces INV-0001")
    assert (_cell_p1(c)["invoiced"], _cell_p1(c)["status"]) == (31200.00, "to_review")
    r = _decide(c, up["doc_id"], "all", "approve")
    assert r.status_code == 200 and r.json()["replaced"] == [{"doc_id": d1, "line_no": "1"}]
    cell = _cell_p1(c)
    assert (cell["invoiced"], cell["status"], cell["flagged"]) == (31200.00, "approved", False)
    assert _ledger(c) == [("Accrual", -30000.00, "INV-0001/1 replaced"), ("Accrual", 30000.00, "INV-0001/1"),
                          ("Accrual", 31200.00, "INV-0001R/1")]
    docs = {d["doc_id"]: d for d in c.get("/documents", headers=as_()).json()}
    assert docs[d1]["status"] == "rejected" and docs[up["doc_id"]]["status"] == "approved"
    # the per-asset cash flow shows the replacement only
    cf = c.get("/finance/cashflows/asset?asset=TS-INV&mode=combined&from=2026-10&to=2026-10", headers=as_()).json()
    mr = [x for x in cf["lines"] if x["line_type"] == "MR_ACCRUAL" and x["rate_label"] == "PRSV · LH 900111"]
    assert round(sum(x["amount"] for x in mr), 2) == 31200.00 and {x["source"] for x in mr} == {"invoiced"}


def test_documents_filters(api, monkeypatch):
    c = api
    _db(c)
    r = c.post("/documents", files={"file": ("lease.pdf", PDF, "application/pdf")},
               data={"kind": "Contract", "lease_id": "L-INV"}, headers=as_())
    assert r.status_code == 200, r.text
    contract = r.json()["doc_id"]
    _reader3(monkeypatch, fx.I1_LINES[:5], "INV-0001")
    d1 = _upload(c).json()["doc_id"]
    _reader3(monkeypatch, [dict(fx.I1_LINES[5], Month=11)], "INV-0002", category="rent")
    d2 = _upload(c, "rent", "2026-11").json()["doc_id"]
    _reader3(monkeypatch, [dict(P1, Amount=500.00)], "CN-0003", "credit_note", "INV-0001")
    d3 = _upload(c).json()["doc_id"]
    assert _decide(c, d2, "all", "approve").status_code == 200

    def ids(q=""):
        r = c.get("/documents" + q, headers=as_())
        assert r.status_code == 200, r.text
        return sorted(x["doc_id"] for x in r.json())
    assert ids() == sorted([contract, d1, d2, d3])
    assert ids("?kind=Contract") == [contract] and ids("?kind=invoice") == sorted([d1, d2, d3])
    assert ids("?kind=Invoice&invoice_no=inv-") == sorted([d1, d2]) and ids("?invoice_no=CN") == [d3]
    assert ids("?doc_type=invoice") == sorted([d1, d2]) and ids("?doc_type=credit_note") == [d3]
    assert ids("?category=rent") == [d2] and ids("?category=maintenance") == sorted([d1, d3])
    assert ids("?from=2026-11&to=2026-12") == [d2] and ids("?to=2026-10") == sorted([d1, d3])
    assert ids("?status=approved_with_difference") == [d2] and ids("?status=to_review") == sorted([d1, d3])
    inv = next(x for x in c.get("/documents?kind=Invoice", headers=as_()).json() if x["doc_id"] == d2)
    assert (inv["doc_type"], inv["doc_type_label"], inv["categories"], inv["month_from"], inv["board_status"]) == \
        ("invoice", "Invoice", ["rent"], "2026-11-01", "approved_with_difference")
    for q in ("?kind=Fax", "?doc_type=receipt", "?category=fuel", "?from=2026-13", "?status=lost"):
        assert c.get("/documents" + q, headers=as_()).status_code == 400, q
