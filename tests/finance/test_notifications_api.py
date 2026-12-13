"""Notifications (SCHEMA §7.2) and the new session-mode endpoints: /consistency,
/reconciliation, /notifications, /finance/cashflows filters. The sample .xlsx is only read;
fictional rows are added in memory."""
import io
import os

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import fixtures_bad
from api import main
from fleet_erp.notifications import build_notifications

SAMPLE = os.path.join(main._ROOT, "assets", "SAMPLE_fleet_database.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
UID = "finance-platform-test-user"


def test_build_notifications_kinds():
    wb = fixtures_bad.sheets()
    wb["Lease_Events"] = pd.DataFrame([{"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029",
                                        "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 38,
                                        "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3,
                                        "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Semi-annual"}])
    wb["Documents"] = pd.DataFrame([{"Doc_ID": "DOC-1", "Kind": "Invoice", "Lease_ID": "L-APU-01",
                                     "Status": "pending_approval"}])
    report = [{"code": "C02", "severity": "error", "sheet": "Event_History", "key": "EN20002|PRSV|2024-02-10",
               "message": "x"},
              {"code": "C09", "severity": "warning", "sheet": "Invoice_Lines", "key": "L-APU-01|FH|-|2026-09|MR",
               "message": "amount differs"}]
    out = build_notifications(wb, None, report, "2026-10-14", 120)
    kinds = {n["kind"] for n in out}
    assert {"off_lease_gap", "escalation_due", "redelivery_due", "invoice_pending_approval",
            "invoice_difference", "consistency_error"} <= kinds
    gap = next(n for n in out if n["kind"] == "off_lease_gap")
    assert gap["lease_id"] == "L-GAP-99" and gap["due_date"] == "2025-07-01" and gap["severity"] == "warning"
    esc = [n["due_date"] for n in out if n["kind"] == "escalation_due"]
    assert "2027-01-01" in esc                      # semi-annual MR escalation (Jan / Jul)
    red = next(n for n in out if n["kind"] == "redelivery_due")
    assert red["lease_id"] in ("L-GAP-99", "L-OVL-99") and red["due_date"] == "2026-12-31"
    assert len({n["id"] for n in out}) == len(out)  # stable unique ids
    assert build_notifications({}, None, [], "2026-10-14") == []


@pytest.fixture()
def client():
    async def fake_user():
        main._current_user.set(UID)

    main.app.dependency_overrides[main.require_user] = fake_user
    main.SESSIONS.pop(UID, None)
    try:
        yield TestClient(main.app)
    finally:
        main.app.dependency_overrides.clear()
        main.SESSIONS.pop(UID, None)


def _upload(client, sheets):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
    r = client.post("/data/upload", files={"file": ("db.xlsx", buf.getvalue(), XLSX)})
    assert r.status_code == 200, r.text


def test_endpoints_idle_without_data(client):
    assert client.get("/consistency").json() == []
    assert client.get("/reconciliation").json() == []
    assert client.get("/notifications").json() == []
    assert client.get("/finance/cashflows?from=2026-01&to=2026-12").json() == []


def test_endpoints_with_platform_sheets(client):
    with open(SAMPLE, "rb") as fh:
        sheets = pd.read_excel(fh, sheet_name=None)
    sheets["Config"] = pd.DataFrame([{"Setting": "As_Of_Date", "Value": "2026-10-14"}, {"Setting": "MR_Without_Utilisation", "Value": "Yes"}])
    sheets["Leases"] = pd.DataFrame([{"Lease_ID": "TL1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "DEMO-02",
                                      "Leased_Owned": "Leased", "Delivery_Date": "2026-01-01",
                                      "Redelivery_Date": "2027-12-31", "Currency": "USD"}])
    sheets["Lease_Periods"] = pd.DataFrame([
        {"Lease_ID": "TL1", "Period_No": 1, "Period_Start": "2026-01-01", "Period_End": "2026-12-15",
         "Monthly_Rent": 50000},
        {"Lease_ID": "TL1", "Period_No": 2, "Period_Start": "2026-12-16", "Period_End": "2027-12-31",
         "Monthly_Rent": 46500, "Reason": "Amendment"}])
    sheets["Lease_Events"] = pd.DataFrame([{"Lease_ID": "TL1", "Event_ID": "6Y", "Payment_Type": "MR",
                                            "Method": "FLAT", "Basis": "MONTH", "Rate": 1000}])
    sheets["MR_Opening_Balances"] = pd.DataFrame([{"Lease_ID": "TL1", "Event_ID": "6Y", "As_Of_Date": "2026-06-30",
                                                   "Balance": 20000, "Currency": "USD"}])
    sheets["Invoice_Lines"] = pd.DataFrame([
        {"Doc_ID": "D1", "Line_No": 1, "Lease_ID": "TL1", "Year": 2026, "Month": 9, "Line_Type": "Rent",
         "Quantity": 1, "Rate": 50000, "Amount": 50000, "Currency": "USD"},
        {"Doc_ID": "D1", "Line_No": 2, "Lease_ID": "TL1", "Event_ID": "6Y", "Year": 2026, "Month": 9,
         "Line_Type": "MR", "Quantity": 1, "Rate": 1000, "Amount": 1100, "Currency": "USD"}])
    _upload(client, sheets)

    cf = client.get("/finance/cashflows?lease_id=TL1&from=2026-12&to=2026-12").json()
    rent = [r for r in cf if r["type"] == "RENT"]
    assert [r["period_no"] for r in rent] == [1, 2] and all(r["tag"] == "projected" for r in rent)
    assert {"period_no", "balance_after", "tag", "line_type", "year", "month_no", "quantity", "month"} <= set(cf[0])
    jul = client.get("/finance/cashflows?lease_id=TL1&from=2026-06&to=2026-07").json()
    bal = [r for r in jul if r["type"] == "MR_BALANCE"]
    assert bal[0]["tag"] == "actual" and bal[0]["amount"] == 20000 and bal[-1]["balance_after"] == 21000
    assert client.get("/finance/cashflows?asset_id=NOPE").json() == []
    assert client.get("/finance/cashflows?from=bad").status_code == 400

    rec = client.get("/reconciliation?lease_id=TL1&year=2026&month=9").json()
    byt = {r["line_type"]: r for r in rec}
    assert byt["Rent"]["status"] == "matched" and not byt["Rent"]["flagged"]
    assert byt["MR"]["flagged"] and byt["MR"]["difference"] == 100.0

    rep = client.get("/consistency").json()
    assert isinstance(rep, list) and any(i["code"] == "C09" for i in rep)
    assert all({"code", "severity", "sheet", "key", "field", "file_value", "derived_value", "message"} <= set(i)
               for i in rep)
    notes = client.get("/notifications?today=2026-10-14&days=90").json()
    assert {"invoice_difference", "period_ending"} <= {n["kind"] for n in notes}
    assert len(client.get("/forecast/events").json()) == 73          # projection unchanged
