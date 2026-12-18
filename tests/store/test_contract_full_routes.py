"""Plan §15 — routes: /contracts/read returns the proposal + the dry run (summary, items, still needed);
/contracts/apply writes the whole lease in ONE change, follows the user's keep / contract choices and offers a
different serial as a replacement. Claude is mocked; fictional data only."""
import copy
import json
import os
import sys

from api import db_routes
from helpers import principal
from test_db_routes import api, as_  # noqa: F401  (fixture)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "finance"))
from test_contract_full import CATALOGUE, LEASE, _existing, _lease_only_prsv  # noqa: E402

A = as_("A")


def _sheet(c, name):
    return c.get(f"/db/table/{name}", headers=A).json()["rows"]


def _read(c, monkeypatch, proposal):
    from fleet_erp.store import contract_extract
    seen = {}

    def fake(data, ct, fn, hints, amendment):
        seen["hints"] = hints
        return copy.deepcopy(proposal)
    monkeypatch.setattr(contract_extract, "extract_contract", fake)
    r = c.post("/contracts/read", files={"file": ("lease.pdf", b"%PDF-1.4 x", "application/pdf")}, headers=A)
    assert r.status_code == 200, r.text
    return r.json(), seen


def test_new_lease_read_dry_run_then_one_write(api, monkeypatch):  # noqa: F811
    c = api
    assert c.post("/db/start", headers=A).status_code == 200
    db_routes.get_store().upsert_records(principal("A"), copy.deepcopy(CATALOGUE))
    out, seen = _read(c, monkeypatch, LEASE)
    assert {"events_catalogue", "thrust_map", "fleet", "leases", "rate_labels"} <= set(seen["hints"])
    pv = out["preview"]
    assert pv["summary"]["text"].startswith("will create lease DVS, aircraft SX-DVS, 2 engines + APU, 3 rates, 2 rate tables")
    assert any(x["code"] == "status" and x.get("unit") == "A1" for x in pv["still_needed"])
    body = {"proposal": out["proposal"], "doc_id": out["doc_id"]}
    dry = c.post("/contracts/apply", json={**body, "dry_run": True}, headers=A)
    assert dry.status_code == 200, dry.text
    assert dry.json()["dry_run"] is True and dry.json()["summary"]["text"] == pv["summary"]["text"]
    assert _sheet(c, "Leases") == [] and _sheet(c, "Lease_Periods") == []              # nothing written
    n = len(c.get("/db/audit", headers=A).json())
    r = c.post("/contracts/apply", json=body, headers=A)
    assert r.status_code == 200, r.text
    assert "session_error" not in r.json(), r.json().get("session_error")
    assert len(c.get("/db/audit", headers=A).json()) == n + 1                           # ONE change
    lease = _sheet(c, "Leases")[0]
    assert lease["Record_From"][:10] == "2025-03-15" and lease["Source_Doc"] == out["doc_id"]
    assert [r["Period_No"] for r in sorted(_sheet(c, "Lease_Periods"), key=lambda r: r["Period_No"])] == [1, 2]
    assert {r["Unit_ID"] for r in _sheet(c, "Unit_Movements")} == {"E1", "E2", "A1"}
    assert {(r["Unit_ID"], r["Event_ID"]) for r in _sheet(c, "Unit_Status")} == {("E1", "PRSV"), ("E1", "LLP"),
                                                                                  ("E2", "PRSV"), ("E2", "LLP")}
    assert {r["Rate_Table_ID"] for r in _sheet(c, "Rate_Tables")} == {"DVS-LLP-2025-27K", "DVS-LLP-2025-33K"}
    assert len(_sheet(c, "MR_Opening_Balances")) == 1
    comp = {r["Component_ID"]: r for r in _sheet(c, "Components")}
    assert comp["E1"]["Unit_Type"] == "V2500" and comp["E1"]["Installed_On_Tail"] == "SX-DVS"
    docs = c.get("/documents", headers=A).json()
    d = next(x for x in (docs if isinstance(docs, list) else docs.get("documents", [])) if x["doc_id"] == out["doc_id"])
    assert d["lease_id"] == "DVS"


def test_existing_aircraft_choices_and_replacement(api, monkeypatch):  # noqa: F811
    c = api
    assert c.post("/db/start", headers=A).status_code == 200
    db_routes.get_store().upsert_records(principal("A"), _existing())
    out, _ = _read(c, monkeypatch, _lease_only_prsv())
    pv = out["preview"]
    assert pv["summary"]["counts"]["lease"] == "update"
    assert [r["id"] for r in pv["replacements"]] == ["replace|SX-DVS|RH"]
    op = next(x for x in pv["diffs"] if x["field"] == "Operator")
    assert (op["today"], op["contract"], op["choice"]) == ("Op Old", "Op One", "keep")
    # bad choice value
    assert c.post("/contracts/apply", json={"proposal": out["proposal"], "choices": {op["id"]: "maybe"}}, headers=A).status_code == 400
    # defaults: nothing of today's is overwritten, E9 stays fitted
    r = c.post("/contracts/apply", json={"proposal": out["proposal"], "doc_id": out["doc_id"]}, headers=A)
    assert r.status_code == 200, r.text
    f = _sheet(c, "Fleet")[0]
    assert f["Operator"] == "Op Old" and f["RHENG_ESN"] == "E9"
    assert not any(m["Unit_ID"] == "E2" for m in _sheet(c, "Unit_Movements"))
    # second pass: the user picks the contract's lessee and the replacement
    out2, _ = _read(c, monkeypatch, _lease_only_prsv())
    r = c.post("/contracts/apply", json={"proposal": out2["proposal"], "doc_id": out2["doc_id"],
                                         "choices": {op["id"]: "contract", "replace|SX-DVS|RH": "contract"}}, headers=A)
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["counts"]["replacements"] == 1
    f = _sheet(c, "Fleet")[0]
    assert f["Operator"] == "Op One" and f["RHENG_ESN"] == "E2"
    mv = {(m["Unit_ID"], m["Installed_Date"][:10]): m for m in _sheet(c, "Unit_Movements")}
    assert mv[("E9", "2025-01-01")]["Removed_Date"][:10] == "2025-03-14" and ("E2", "2025-03-15") in mv
    le = {(x["Event_ID"], x.get("Unit_ID") or ""): x for x in _sheet(c, "Lease_Events")}
    assert le[("PRSV", "E9")]["Rate_End_Date"][:10] == "2025-03-14" and le[("PRSV", "E2")]["Charge_From_Date"][:10] == "2025-03-15"
    assert ("PRSV", "") not in le


def test_read_without_an_asset_still_returns_the_proposal(api, monkeypatch):  # noqa: F811
    c = api
    assert c.post("/db/start", headers=A).status_code == 200
    prop = copy.deepcopy(LEASE)
    prop["asset"].update(MSN=None, Registration=None)
    out, _ = _read(c, monkeypatch, prop)
    assert out["preview"]["summary"] is None
    assert out["preview"]["still_needed"][0]["code"] == "required"
    assert json.dumps(out["proposal"])
