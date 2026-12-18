"""Alignment round 2026-12-18 — routes: #7 delete a rate (one change, trimmed ids, unused tables, dry run),
#6 reserves labels + balances without a rate (orphans) + move, #5 sample files carry every column of their
table, installations upload with TSN / CSN at installation. Fictional numbers only."""
import io

import pandas as pd

from api import db_routes
from fleet_erp.store import schema
from helpers import principal
from test_db_routes import api, as_  # noqa: F401  (fixture)

A = as_("A")


def _row(c, sheet, row):
    r = c.post(f"/db/table/{sheet}/row", json={"row": row}, headers=A)
    assert r.status_code == 200, r.text


def _lease(c):
    assert c.post("/db/start", headers=A).status_code == 200
    _row(c, "Fleet", {"Tail": "SX-TST", "MSN": 9801, "Aircraft_Family": "A320X", "LHENG_ESN": "V81003", "RHENG_ESN": "V81005",
                      "APU_SN": "P81"})
    tab = lambda tid, k: {"table_id": tid, "rows": [{"Ratio": 1.0, "Rate": 300 + k}, {"Ratio": 2.0, "Rate": 260 + k}]}  # noqa: E731
    body = {"lease": {"Lease_ID": "L-T", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-TST", "Leased_Owned": "Leased", "Currency": "USD"},
            "tables": [tab("T-PRSV-A", 0), tab("T-PRSV-B", 5), tab("T-SHARED", 9)],
            "links": [{"sheet": "Lease_Events", "row": {"Lease_ID": "L-T", "Event_ID": "PRSV", "Unit_ID": "V81003 ",
                                                         "Payment_Type": "MR", "Method": "RATIO_CURVE", "Basis": "FH",
                                                         "Rate_Table_ID": "T-PRSV-A", "Period_No": 1}},
                      {"sheet": "Lease_Events", "row": {"Lease_ID": "L-T", "Event_ID": "PRSV", "Unit_ID": "V81003 ",
                                                         "Payment_Type": "MR", "Method": "RATIO_CURVE", "Basis": "FH",
                                                         "Rate_Table_ID": "T-SHARED", "Period_No": 2}},
                      {"sheet": "Lease_Events", "row": {"Lease_ID": "L-T", "Event_ID": "PRSV", "Unit_ID": "V81005",
                                                         "Payment_Type": "MR", "Method": "RATIO_CURVE", "Basis": "FH",
                                                         "Rate_Table_ID": "T-SHARED"}},
                      {"sheet": "Rate_History", "row": {"Lease_ID": "L-T", "Event_ID": "PRSV", "Unit_ID": "V81003 ",
                                                         "Effective_From": "2026-01-01", "Rate_Table_ID": "T-PRSV-B"}},
                      {"sheet": "Rate_History", "row": {"Lease_ID": "L-T", "Event_ID": "PRSV", "Unit_ID": "V81003 ",
                                                         "Effective_From": "2026-06-01", "Rate": 251, "Notes": "Applied rate"}}]}
    r = c.post("/db/rate-table", json=body, headers=A)
    assert r.status_code == 200, r.text


def _sheet(c, name):
    return c.get(f"/db/table/{name}", headers=A).json()["rows"]


# ───────────────────────── #7 delete a rate ─────────────────────────

def test_delete_rate_one_change_trimmed_ids_and_unused_tables(api):  # noqa: F811
    c = api
    _lease(c)
    n_audit = len(c.get("/db/audit", headers=A).json())
    url = "/db/rates/L-T/event?event_id=PRSV&unit_id=V81003&drop_tables=true"
    dry = c.delete(url + "&dry_run=true", headers=A)
    assert dry.status_code == 200, dry.text
    want = {"lease_events": 2, "rate_history": 2, "rate_tables": ["T-PRSV-A", "T-PRSV-B"]}   # T-SHARED stays (V81005)
    assert dry.json()["removed"] == want and dry.json()["dry_run"] is True
    assert len(_sheet(c, "Lease_Events")) == 3                                                # nothing written
    r = c.delete(url, headers=A)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True and r.json()["removed"] == want
    assert [x["Unit_ID"] for x in _sheet(c, "Lease_Events")] == ["V81005"]
    assert _sheet(c, "Rate_History") == []
    assert {x["Rate_Table_ID"] for x in _sheet(c, "Rate_Tables")} == {"T-SHARED"}
    assert len(c.get("/db/audit", headers=A).json()) == n_audit + 1                           # ONE write
    assert c.delete(url, headers=A).status_code == 404
    # the /setting variant, without dropping tables
    r = c.delete("/db/rates/L-T/setting?event_id=PRSV&unit_id=V81005", headers=A)
    assert r.status_code == 200 and r.json()["removed"]["rate_tables"] == []
    assert {x["Rate_Table_ID"] for x in _sheet(c, "Rate_Tables")} == {"T-SHARED"}


def test_rate_setting_and_edit_find_ids_with_spaces(api):  # noqa: F811
    c = api
    _lease(c)
    r = c.post("/db/rates/L-T/setting", json={"event_id": "PRSV", "unit_id": "V81003", "mode": "annual_reconciliation"},
               headers=A)
    assert r.status_code == 200, r.text
    r = c.post("/db/rates/L-T/event", json={"event_id": " PRSV", "unit_id": "V81003", "changes": {"Escalation_Pct": 3.5}},
               headers=A)
    assert r.status_code == 200, r.text


# ───────────────────────── #6 reserves: labels, orphans, move ─────────────────────────

def test_reserves_labels_orphans_and_move(api):  # noqa: F811
    c = api
    _lease(c)
    _row(c, "Lease_Events", {"Lease_ID": "L-T", "Event_ID": "LLP", "Unit_ID": None, "Payment_Type": "MR", "Method": "FLAT",
                             "Basis": "FC", "Rate": 348.73})
    _row(c, "Lease_Events", {"Lease_ID": "L-T", "Event_ID": "LLP", "Unit_ID": "V81003", "Payment_Type": "MR", "Method": "FLAT",
                             "Basis": "FC", "Rate": 348.73})
    _row(c, "MR_Opening_Balances", {"Lease_ID": "L-T", "Event_ID": "LLP", "Unit_ID": "V81005", "As_Of_Date": "2026-10-31",
                                    "Balance": 538439.00, "Currency": "USD"})
    # balances with no rate can no longer be typed in the app (plan §1: 400 with the lease's rates) — they come
    # from an uploaded workbook: written straight to the store here
    orphan_rows = [{"Lease_ID": "L-T", "Event_ID": "PRSV", "Unit_ID": unit, "As_Of_Date": "2026-10-31", "Balance": bal,
                    "Currency": "USD"} for unit, bal in ((None, 2220131.82), ("V81090", 2180057.35))]
    for ob in orphan_rows:
        r = c.post("/db/table/MR_Opening_Balances/row", json={"row": ob}, headers=A)
        assert r.status_code == 400 and "is not a rate of lease L-T" in r.json()["detail"]
    db_routes.get_store().upsert_records(principal("A"), {"MR_Opening_Balances": orphan_rows})
    v = c.get("/db/reserves/L-T", headers=A).json()
    labels = {(i["event_id"], i["unit_id"]): i["label"] for i in v["items"]}
    assert labels[("LLP", None)] == "LLP · RH V81005 (other units)"
    assert labels[("LLP", "V81003")] == "LLP · LH V81003"
    assert labels[("PRSV", "V81005")] == "PRSV · RH V81005"
    # V81005's LLP balance belongs to the all-units row (it covers V81005 now)
    llp_all = next(i for i in v["items"] if i["event_id"] == "LLP" and not i["unit_id"])
    assert [(o["unit_id"], o["balance"]) for o in llp_all["opening"]] == [("V81005", 538439.00)]
    # balances with no matching rate are listed apart, never in items
    orph = {(o["event_id"], o["unit_id"]): o for o in v["orphans"]}
    assert set(orph) == {("PRSV", None), ("PRSV", "V81090")}
    assert orph[("PRSV", "V81090")]["opening"][0]["balance"] == 2180057.35
    assert all(not i["opening"] for i in v["items"] if i["event_id"] == "PRSV")
    # the Rates tab names the same rows the same way
    cards = c.get("/db/rates/L-T", headers=A).json()["cards"]
    assert {(k["event_id"], k["unit_id"]): k["label"] for k in cards}[("LLP", None)] == labels[("LLP", None)]
    # move the orphan to the V81005 PRSV rate
    mv = {"event_id": "PRSV", "unit_id": "V81090", "as_of": "2026-10-31", "to_event_id": "PRSV", "to_unit_id": "V81005"}
    r = c.post("/db/reserves/L-T/orphans/move", json=mv, headers=A)
    assert r.status_code == 200, r.text
    v = c.get("/db/reserves/L-T", headers=A).json()
    assert {(o["event_id"], o["unit_id"]) for o in v["orphans"]} == {("PRSV", None)}
    got = next(i for i in v["items"] if (i["event_id"], i["unit_id"]) == ("PRSV", "V81005"))
    assert got["opening"][0]["balance"] == 2180057.35
    assert c.post("/db/reserves/L-T/orphans/move", json=mv, headers=A).status_code == 404       # already moved
    bad = {**mv, "unit_id": None, "to_unit_id": "NOPE"}
    assert c.post("/db/reserves/L-T/orphans/move", json=bad, headers=A).status_code == 404     # no such rate


# ───────────────────────── #5 sample files ─────────────────────────

SAMPLES = {"/db/llp-registry/template": ("LLP_Registry", set()),
           "/db/llp-catalog/template": ("LLP_Catalog", {"Price_History"}),       # kept by the app, not typed
           "/db/thrust-map/template": ("Thrust_Map", set()),
           "/db/movements/template": ("Unit_Movements", set())}


def test_every_sample_has_every_column_of_its_table(api):  # noqa: F811
    c = api
    assert c.post("/db/start", headers=A).status_code == 200
    for url, (sheet, internal) in SAMPLES.items():
        r = c.get(url, headers=A)
        assert r.status_code == 200, (url, r.text)
        cols = list(pd.read_excel(io.BytesIO(r.content)).columns)
        missing = [x for x in schema.columns(sheet) if x not in cols and x not in internal]
        assert not missing, (url, missing)
    # the LLP sample reads back as it was written (Unit_Kind and Counter included)
    raw = c.get("/db/llp-registry/template", headers=A).content
    rows = db_routes.read_llp_registry(raw, "LLP_registry_sample.xlsx")["rows"]
    assert [(x["Unit_ID"], x["Unit_Kind"], x["Counter"]) for x in rows][-1] == ("A20001", "APU", "FC")


def test_installations_upload_reads_tsn_and_csn_at_installation(api):  # noqa: F811
    c = api
    assert c.post("/db/start", headers=A).status_code == 200
    raw = c.get("/db/movements/template", headers=A).content
    r = c.post("/db/movements/read", files={"file": ("installations_sample.xlsx", raw, "application/octet-stream")}, headers=A)
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert rows[0]["Installed_TSN"] == 35120.0 and rows[0]["Installed_CSN"] == 16020
    assert rows[1]["Removed_TSN"] == 33250.25 and rows[1]["Removed_CSN"] == 15400
    csv = b"ESN;Aircraft;Position;Installation date;Removal date;TSN at installation;CSN at installation\n" \
          b"V99001;SX-DVS;LH;16/03/2026;;41250:30;20110\n"
    got = c.post("/db/movements/read", files={"file": ("m.csv", csv, "text/csv")}, headers=A).json()["rows"]
    assert (got[0]["Installed_Date"], got[0]["Installed_TSN"], got[0]["Installed_CSN"]) == ("2026-03-16", 41250.5, 20110)
    assert c.post("/db/movements/save", json={"rows": got}, headers=A).status_code == 200
    saved = _sheet(c, "Unit_Movements")
    assert (saved[0]["Installed_TSN"], saved[0]["Installed_CSN"]) == (41250.5, 20110)
