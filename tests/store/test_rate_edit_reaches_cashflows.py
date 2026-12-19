"""A rate edited in the app must show in Cash Flows straight away (user report 2026-12-19: 12Y rate
changed, Cash Flows unchanged). Fictional numbers only."""
from test_db_routes import api, as_  # noqa: F401  (fixture)

A = as_("A")


def _row(c, sheet, row):
    r = c.post(f"/db/table/{sheet}/row", json={"row": row}, headers=A)
    assert r.status_code == 200, r.text


def _setup(c):
    assert c.post("/db/start", headers=A).status_code == 200
    _row(c, "Fleet", {"Tail": "SX-TST", "MSN": 9801, "Aircraft_Family": "A320X", "Delivery_Date": "2025-01-01"})
    body = {"lease": {"Lease_ID": "L-T", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-TST", "Leased_Owned": "Leased",
                      "Currency": "USD", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31"},
            "tables": [],
            "links": [{"sheet": "Lease_Events", "row": {"Lease_ID": "L-T", "Event_ID": "12Y", "Payment_Type": "MR",
                                                         "Method": "FLAT", "Basis": "MONTH", "Rate": 6000,
                                                         "Rate_Start_Date": "2026-01-01", "Escalation_Pct": 3.5,
                                                         "Escalation_Date": "2027-01-01",
                                                         "Escalation_Frequency": "Annual"}}]}
    r = c.post("/db/rate-table", json=body, headers=A)
    assert r.status_code == 200, r.text


def _rates_2026(c):
    r = c.get("/finance/cashflows/asset?asset=SX-TST&kind=AIRCRAFT&mode=combined", headers=A)
    assert r.status_code == 200, r.text
    js = r.json()
    lines = [l for l in js["lines"] if l.get("event_id") == "12Y" and str(l.get("month", "")).startswith("2026")
             and l.get("rate") is not None]
    return sorted({round(float(l["rate"]), 2) for l in lines}), js


def test_rate_edit_by_event_route_reaches_cashflows(api):  # noqa: F811
    c = api
    _setup(c)
    before, js = _rates_2026(c)
    assert before == [6000.0], (before, js.get("issues"), js.get("skipped"))
    r = c.post("/db/rates/L-T/event", json={"event_id": "12Y", "unit_id": "", "changes": {"Rate": 4999}}, headers=A)
    assert r.status_code == 200, r.text
    after, js = _rates_2026(c)
    assert after == [4999.0], (after, js.get("issues"))


def test_rate_edit_by_rate_table_route_reaches_cashflows(api):  # noqa: F811
    c = api
    _setup(c)
    _rates_2026(c)
    rows = c.get("/db/table/Lease_Events", headers=A).json()["rows"]
    ev = next(x for x in rows if x["Event_ID"] == "12Y")
    r = c.post("/db/rate-table", json={"tables": [], "links": [{"sheet": "Lease_Events", "row": {**ev, "Rate": 4999}}]},
               headers=A)
    assert r.status_code == 200, r.text
    after, js = _rates_2026(c)
    assert after == [4999.0], (after, js.get("issues"))
