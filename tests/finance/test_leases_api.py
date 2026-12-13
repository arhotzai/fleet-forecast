"""Leases tab API: list / upsert / delete contract rows in the session workbook.
The sample .xlsx is only read; everything else happens in memory."""
import io
import os

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main

SAMPLE = os.path.join(main._ROOT, "assets", "SAMPLE_fleet_database.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
UID = "finance-leases-test-user"


@pytest.fixture()
def client():
    async def fake_user():
        main._current_user.set(UID)

    main.app.dependency_overrides[main.require_user] = fake_user
    main.SESSIONS.pop(UID, None)
    try:
        c = TestClient(main.app)
        yield c
    finally:
        main.app.dependency_overrides.clear()
        main.SESSIONS.pop(UID, None)


def _load_sample(client):
    with open(SAMPLE, "rb") as fh:
        r = client.post("/data/upload", files={"file": ("db.xlsx", fh.read(), XLSX)})
    assert r.status_code == 200


LEASE = {"Lease_ID": "TL9", "Asset_Kind": "AIRCRAFT", "Asset_ID": "DEMO-02", "Lessor": "Fictional Lessor",
         "Leased_Owned": "Leased", "Delivery_Date": "2026-01-01", "Redelivery_Date": "2027-12-31",
         "Currency": "USD", "Monthly_Rent": 50000, "Rent_Escalation_Pct": "", "Rent_Escalation_Date": ""}
EVENT = {"Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 1234.5,
         "Rate_Start_Date": "2026-01-01", "Reimbursable": "Yes", "Reimbursement_Cap": "",
         "Params": {"opening_balance": 0}}


def test_no_database_gives_empty_payload(client):
    r = client.get("/finance/leases")
    assert r.status_code == 200
    j = r.json()
    assert j["active"] is False and j["leases"] == [] and j["assets"] == {"AIRCRAFT": [], "ENGINE": [], "APU": []}


def test_create_list_cashflows_delete(client):
    _load_sample(client)
    main._current_user.set(UID)
    proj0 = main.SESSIONS[UID]["proj"]

    j = client.get("/finance/leases").json()
    assert j["active"] is False and j["leases"] == []
    assert "DEMO-02" in j["assets"]["AIRCRAFT"] and "ENG-0001" in j["assets"]["ENGINE"]
    assert "APU-002" in j["assets"]["APU"]
    assert "6Y" in j["eventsByAsset"]["DEMO-02"]
    assert "LLP" in j["eventsByAsset"]["ENG-0001"]

    r = client.put("/finance/leases/TL9", json={"lease": LEASE, "events": [EVENT], "rateTables": {}})
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True and r.json()["active"] is True

    j = client.get("/finance/leases").json()
    assert j["active"] is True and [l["Lease_ID"] for l in j["leases"]] == ["TL9"]
    ev = j["leases"][0]["events"]
    assert len(ev) == 1 and ev[0]["Method"] == "FLAT" and ev[0]["Rate"] == 1234.5
    assert ev[0]["Reimbursement_Cap"] == ""          # blank stays blank (not 0)

    cf = client.get("/finance/cashflows?lease_id=TL9").json()
    acc = [r for r in cf if r["type"] == "MR_ACCRUAL"]
    assert acc and acc[0]["amount"] == 1234.50
    assert any(r["type"] == "RENT" for r in cf)
    # finance-only edit: technical projection object untouched
    assert main.SESSIONS[UID]["proj"] is proj0

    # upsert again replaces this lease's events (no duplicates)
    r = client.put("/finance/leases/TL9", json={"lease": LEASE, "events": [{**EVENT, "Rate": 1000}]})
    assert r.status_code == 200
    j = client.get("/finance/leases").json()
    assert len(j["leases"]) == 1 and len(j["leases"][0]["events"]) == 1
    assert j["leases"][0]["events"][0]["Rate"] == 1000

    # export includes the finance sheets, blanks preserved
    x = client.get("/export/workbook")
    assert x.status_code == 200
    book = pd.read_excel(io.BytesIO(x.content), sheet_name=None)
    assert {"Leases", "Lease_Events", "Rate_Tables", "Derate"} <= set(book)
    assert book["Leases"]["Lease_ID"].tolist() == ["TL9"]
    assert pd.isna(book["Lease_Events"]["Reimbursement_Cap"].iloc[0])

    r = client.delete("/finance/leases/TL9")
    assert r.status_code == 200 and r.json()["active"] is False
    assert client.get("/finance/status").json()["active"] is False
    assert client.get("/finance/cashflows").json() == []
    assert client.delete("/finance/leases/TL9").status_code == 404
    assert main.SESSIONS[UID]["proj"] is proj0


def test_rate_table_lease(client):
    _load_sample(client)
    ev = {"Event_ID": "6Y", "Payment_Type": "MR", "Method": "RATIO_CURVE", "Basis": "FH",
          "Rate_Table_ID": "RT1"}
    r = client.put("/finance/leases/TL9", json={
        "lease": LEASE, "events": [ev],
        "rateTables": {"RT1": [{"Ratio": 1.0, "Rate": 100}, {"Ratio": 2.0, "Rate": 80}]}})
    assert r.status_code == 200, r.text
    j = client.get("/finance/leases").json()
    assert len(j["rateTables"]["RT1"]) == 2
    assert any(x["type"] == "MR_ACCRUAL" for x in client.get("/finance/cashflows").json())


@pytest.mark.parametrize("patch,event", [
    ({}, {**EVENT, "Method": "NOT_A_METHOD"}),
    ({}, {**EVENT, "Adjustment_Method": "FLAT"}),        # a RATE method is not an adjustment
    ({"Asset_ID": ""}, EVENT),
    ({"Delivery_Date": "not a date"}, EVENT),
    ({"Lease_ID": "OTHER"}, EVENT),
])
def test_invalid_input_is_422(client, patch, event):
    _load_sample(client)
    r = client.put("/finance/leases/TL9", json={"lease": {**LEASE, **patch}, "events": [event]})
    assert r.status_code == 422
    assert r.json()["detail"]["errors"]
    assert client.get("/finance/leases").json()["leases"] == []   # nothing written


def test_put_without_database_is_404(client):
    assert client.put("/finance/leases/TL9", json={"lease": LEASE}).status_code == 404


def test_types_and_events_by_type_for_sample(client):
    _load_sample(client)
    j = client.get("/finance/leases").json()
    assert {"A320ceo", "A320neo", "ATR72"} <= set(j["types"]["AIRCRAFT"])
    assert j["types"]["ENGINE"] and j["types"]["APU"]
    assert j["assetTypes"]["DEMO-02"] == "A320neo"
    eng_type = j["assetTypes"]["ENG-0001"]
    assert eng_type in j["types"]["ENGINE"]
    assert "LLP" in j["eventsByType"][eng_type]
    assert "6Y" in j["eventsByType"]["A320neo"]


def test_existing_asset_type_auto_filled(client):
    _load_sample(client)
    r = client.put("/finance/leases/TL9", json={"lease": LEASE, "events": [EVENT]})
    assert r.status_code == 200
    lease = client.get("/finance/leases").json()["leases"][0]
    assert lease["Asset_Type"] == "A320neo"


def test_new_asset_contract_only(client):
    _load_sample(client)
    new = {**LEASE, "Lease_ID": "NEW1", "Asset_Kind": "ENGINE", "Asset_ID": "ESN-NEW-1",
           "Monthly_Rent": 20000}
    events = [{**EVENT, "Event_ID": "PRSV", "Basis": "MONTH", "Rate": 3000},
              {**EVENT, "Event_ID": "PRSV", "Basis": "FH", "Rate": 150},
              {"Event_ID": "PRSV", "Payment_Type": "EOL", "Method": "FLAT", "Basis": "FC", "Rate": 90,
               "Delivery_Condition": 0}]
    r = client.put("/finance/leases/NEW1", json={"lease": new, "events": events})
    assert r.status_code == 422 and "Asset_Type" in str(r.json()["detail"])

    r = client.put("/finance/leases/NEW1", json={"lease": {**new, "Asset_Type": "V2500"}, "events": events})
    assert r.status_code == 200, r.text
    j = client.get("/finance/leases").json()
    assert j["leases"][0]["Asset_Type"] == "V2500" and len(j["leases"][0]["events"]) == 3
    assert "ESN-NEW-1" not in j["assets"]["ENGINE"]            # never enters the fleet/projection
    cf = client.get("/finance/cashflows?lease_id=NEW1").json()
    types = {x["type"] for x in cf}
    # no utilisation → no MR (only rent) unless Config MR_Without_Utilisation = Yes
    assert "RENT" in types and not types & {"MR_ACCRUAL", "MR_CLAIM", "EOL_COMP"}
    assert all(x["units"] <= 1 for x in cf if x["type"] == "MR_ACCRUAL")   # MONTH basis only
    msgs = " ".join(i["message"] for i in client.get("/finance/status").json()["issues"])
    assert "contract-only" in msgs
    assert len(client.get("/forecast/events").json()) == 73     # projection unchanged
