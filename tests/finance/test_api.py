"""API: finance endpoints are idle on the sample workbook and /data/upload still works.
The sample .xlsx is only read; a modified copy is built in memory for the active case."""
import io
import os

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main

SAMPLE = os.path.join(main._ROOT, "assets", "SAMPLE_fleet_database.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture()
def client():
    async def fake_user():
        main._current_user.set("finance-test-user")

    main.app.dependency_overrides[main.require_user] = fake_user
    main.SESSIONS.pop("finance-test-user", None)
    try:
        yield TestClient(main.app)
    finally:
        main.app.dependency_overrides.clear()
        main.SESSIONS.pop("finance-test-user", None)


def _upload(client, raw: bytes):
    return client.post("/data/upload", files={"file": ("db.xlsx", raw, XLSX)})


def test_finance_idle_before_and_after_sample_upload(client):
    assert client.get("/finance/status").json()["active"] is False   # nothing loaded
    with open(SAMPLE, "rb") as fh:
        raw = fh.read()
    r = _upload(client, raw)
    assert r.status_code == 200 and r.json()["loaded"] is True
    st = client.get("/finance/status").json()
    assert st["active"] is False and st["leases"] == []
    assert client.get("/finance/cashflows").json() == []
    assert client.get("/finance/reminders?days=90").json() == []
    ids = {m["id"] for m in client.get("/finance/methods").json()}
    assert {"FLAT", "RATIO_CURVE", "RATIO_DERATE_BANDS", "RATIO_DERATE_POINTS", "ANNUAL_TRUE_UP"} <= ids
    # the rest of the app is unaffected
    assert client.get("/forecast/events").status_code == 200
    assert client.get("/fleet/summary").status_code == 200


def test_finance_active_after_upload_with_leases_and_cache_invalidation(client):
    with open(SAMPLE, "rb") as fh:
        sheets = pd.read_excel(fh, sheet_name=None)
    sheets["Leases"] = pd.DataFrame([{
        "Lease_ID": "TL1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "DEMO-02", "Leased_Owned": "Leased",
        "Delivery_Date": "2026-01-01", "Redelivery_Date": "2027-12-31", "Monthly_Rent": 50000,
        "Rent_Escalation_Pct": 2, "Rent_Escalation_Date": "2027-01-01"}])
    sheets["Lease_Events"] = pd.DataFrame([{
        "Lease_ID": "TL1", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH",
        "Rate": 1000}])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
    assert _upload(client, buf.getvalue()).status_code == 200
    st = client.get("/finance/status").json()
    assert st["active"] is True and st["leases"][0]["lease_id"] == "TL1"
    cf = client.get("/finance/cashflows?lease_id=TL1").json()
    assert any(r["type"] == "RENT" for r in cf) and any(r["type"] == "MR_ACCRUAL" for r in cf)
    assert client.get("/finance/cashflows?lease_id=NOPE").json() == []
    rem = client.get("/finance/reminders?days=400&start=2026-12-01").json()
    assert {"RENT_ESCALATION", "REDELIVERY"} <= {r["kind"] for r in rem}

    # re-upload the plain sample → cache invalidated → idle again
    with open(SAMPLE, "rb") as fh:
        assert _upload(client, fh.read()).status_code == 200
    assert client.get("/finance/status").json()["active"] is False
