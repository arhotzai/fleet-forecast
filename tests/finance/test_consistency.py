"""Single source of truth + checks (event_history_and_consistency.md, sample_rows.md Part B).
All data fictional."""
import pandas as pd
import pytest

import fixtures_bad
from fleet_erp import consistency as cs
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.technical import engine as tech


def _wb(**sheets):
    return {k: pd.DataFrame(v) for k, v in sheets.items()}


CFG = [{"Setting": "As_Of_Date", "Value": "2026-10-14"}]
COMP = [{"Component_ID": "EN20001", "Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Position": "SPARE"}]
EVENTS = [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Driver": "FH", "Hard_Limit": 20000}]


def test_example1_schema_derivation():
    wb = _wb(Config=CFG, Components=COMP, Events=EVENTS,
             Unit_Status=[{"Unit_ID": "EN20001", "Event_ID": "PRSV", "Driver": "FH", "TSN": 40000, "CSN": 36500}],
             Event_History=[{"Unit_ID": "EN20001", "Event_ID": "PRSV", "Event_Date": "2021-03-15",
                             "TSN_At_Event": 30019, "CSN_At_Event": 28000}])
    us = cs.derive_unit_status(wb)
    r = us.iloc[0]
    assert r["SLSV_FH"] == 9981.00 and r["SLSV_FC"] == 8500.00 and r["SLSV_Months"] == 66.99
    assert r["SLSV_Source"] == "derived"
    assert cs.months_between("2021-03-15", "2026-10-14") == pytest.approx(66.989733, abs=1e-6)
    assert cs.check(wb) == []


def test_example2_latest_wins_legacy_counters_flagged_calendar_months():
    wb = _wb(Config=CFG,
             Unit_Status=[{"Unit_ID": "EN10154", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 1083.13,
                           "SLSV_FC": 911.28, "SLSV_Months": 0, "TSN": 33335.42, "CSN": 24899.85,
                           "Last_SV_Date": "2026-05-25", "TSN_At_LSV": 31541.99, "CSN_At_LSV": 19176.68},
                          {"Unit_ID": "TS-CBP", "Event_ID": "6Y", "Driver": "CALENDAR_MONTHS", "SLSV_FH": 0,
                           "SLSV_FC": 0, "SLSV_Months": 15.57, "TSN": 27350.67, "CSN": 25322.79,
                           "TSN_At_LSV": 0, "CSN_At_LSV": 0}],
             Event_History=[{"Unit_ID": "EN10154", "Event_ID": "PRSV", "Event_Date": "2016-09-12",
                             "TSN_At_Event": 18410.00, "CSN_At_Event": 13560.00},
                            {"Unit_ID": "EN10154", "Event_ID": "PRSV", "Event_Date": "2026-05-25",
                             "TSN_At_Event": 32252.29, "CSN_At_Event": 23988.57},
                            {"Unit_ID": "TS-CBP", "Event_ID": "6Y", "Event_Date": "2025-06-27"}])
    us = cs.derive_unit_status(wb).set_index(["Unit_ID", "Event_ID"])
    assert us.loc[("EN10154", "PRSV"), "SLSV_FH"] == 1083.13
    assert us.loc[("EN10154", "PRSV"), "SLSV_FC"] == 911.28
    assert us.loc[("EN10154", "PRSV"), "SLSV_Months"] == 4.67
    assert us.loc[("TS-CBP", "6Y"), "SLSV_Months"] == 15.57
    rep = cs.check(wb)
    assert sorted((i["code"], i["field"]) for i in rep) == [("C01", "CSN_At_LSV"), ("C01", "TSN_At_LSV")]
    tsn = next(i for i in rep if i["field"] == "TSN_At_LSV")
    assert tsn["file_value"] == 31541.99 and tsn["derived_value"] == 32252.29 and tsn["severity"] == "warning"
    assert set(tsn) >= {"code", "severity", "sheet", "key", "field", "file_value", "derived_value", "message"}


def test_part_b_each_row_one_check():
    rep = cs.check(fixtures_bad.sheets())
    got = sorted((i["code"], i["severity"], i["key"]) for i in rep)
    assert got == sorted([
        ("C01", "warning", "EN20001|PRSV"),                       # B1
        ("C02", "error", "EN20002|PRSV|2024-02-10"),              # B2
        ("C03", "error", "EN20001|PRSV|2026-11-02"),              # B3
        ("C04", "error", "EN20003|PRSV|2022-06-01"),              # B4
        ("C05", "error", "EN20004|PRSV"),                         # B5
        ("C06", "warning", "L-GAP-99|2"),                         # B6
        ("C06", "error", "L-OVL-99|2"),                           # B7
        ("C07", "warning", "L-APU-01|FH|APU2029|2031-03-01"),     # B8
        ("C08", "info", "TS-CBP"),                                # B9
        ("C11", "error", "L-APU-01|FH|APU2029|2026-09-30"),       # B12
    ])
    b1 = next(i for i in rep if i["code"] == "C01")
    assert b1["file_value"] == 9950 and b1["derived_value"] == 9981.0
    # B1: the derived value is what the engine is fed
    us = cs.derive_unit_status(fixtures_bad.sheets()).set_index(["Unit_ID", "Event_ID"])
    assert us.loc[("EN20001", "PRSV"), "SLSV_FH"] == 9981.00


def test_legacy_counters_without_event_history_warn_and_stated_wins():
    wb = _wb(Config=CFG, Unit_Status=[
        {"Unit_ID": "E-1", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 500, "TSN": 10000, "CSN": 8000,
         "Last_SV_Date": "2024-01-01", "TSN_At_LSV": 9000, "CSN_At_LSV": 0},
        {"Unit_ID": "E-2", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 100, "TSN": 10000, "CSN": 8000,
         "Last_SV_Date": "2024-01-01", "TSN_At_LSV": 10500, "CSN_At_LSV": 7000},
        {"Unit_ID": "E-2", "Event_ID": "LPT", "Driver": "FH", "SLSV_FH": 100, "TSN": 10001, "CSN": 8000}])
    rep = cs.check(wb)
    assert ("C01", "warning", "E-1|PRSV", "SLSV_FH") in {(i["code"], i["severity"], i["key"], i["field"]) for i in rep}
    c02 = [i for i in rep if i["code"] == "C02"]
    assert len(c02) == 1 and c02[0]["severity"] == "warning" and c02[0]["key"] == "E-2|PRSV"
    assert [i["key"] for i in rep if i["code"] == "C12"] == ["E-2"]
    assert cs.apply_derived(Dataset(sheets=wb)).sheets is not None
    ds = Dataset(sheets=wb)
    assert cs.apply_derived(ds) is ds              # no Event_History → unchanged object


def test_engine_fed_with_derived_values_only_when_history_exists():
    base = dict(Config=CFG, Components=COMP, Events=EVENTS,
                Utilization=[{"Unit_ID": "EN20001", "Annual_FH": 3000, "Annual_FC": 2000}],
                Unit_Status=[{"Unit_ID": "EN20001", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 9950,
                              "TSN": 40000, "CSN": 36500}])
    ds0 = Dataset(sheets=_wb(**base))
    ds1 = Dataset(sheets=_wb(**base, Event_History=[{"Unit_ID": "EN20001", "Event_ID": "PRSV",
                                                     "Event_Date": "2021-03-15", "TSN_At_Event": 30019,
                                                     "CSN_At_Event": 28000}]))
    p0 = tech.run(cs.apply_derived(ds0))
    p1 = tech.run(cs.apply_derived(ds1))
    s0 = next(s for s in p0.unit_series if s["unit_id"] == "EN20001" and s["event_id"] == "PRSV")
    s1 = next(s for s in p1.unit_series if s["unit_id"] == "EN20001" and s["event_id"] == "PRSV")
    assert s0["series"][0] == pytest.approx(9950) and s1["series"][0] == pytest.approx(9981)


def test_x01_x02_compare_workbooks():
    db = _wb(Rate_History=[{"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029",
                            "Effective_From": "2026-07-01", "Rate": 40.00, "Reason": "Amendment"}],
             Event_History=[{"Unit_ID": "EN10154", "Event_ID": "PRSV", "Event_Date": "2016-09-12",
                             "TSN_At_Event": 18410.0},
                            {"Unit_ID": "EN10154", "Event_ID": "PRSV", "Event_Date": "2026-05-25",
                             "TSN_At_Event": 32252.29}],
             Leases=[{"Lease_ID": "L-APU-01"}])
    file = _wb(Rate_History=[{"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029",
                              "Effective_From": pd.Timestamp("2026-07-01"), "Rate": 40.50, "Reason": "Amendment "}],
               Event_History=[{"Unit_ID": "EN10154", "Event_ID": "PRSV", "Event_Date": "2026-05-25",
                               "TSN_At_Event": 32252.290000001}])
    items = cs.compare_workbooks(file, db)
    x01 = [i for i in items if i["code"] == "X01"]
    assert len(x01) == 1 and x01[0]["field"] == "Rate" and x01[0]["file_value"] == 40.5 and x01[0]["db_value"] == 40.0
    assert x01[0]["key"] == "L-APU-01|FH|APU2029|2026-07-01" and x01[0]["severity"] == "conflict"
    x02 = [i for i in items if i["code"] == "X02"]
    assert {(i["sheet"], i["key"]) for i in x02} == {("Event_History", "EN10154|PRSV|2016-09-12"), ("Leases", "")}
    counts = cs.change_counts(file, db)
    assert counts["Rate_History"] == {"new": 0, "changed": 1, "unchanged": 0, "db_only": 0}
    assert counts["Event_History"] == {"new": 0, "changed": 0, "unchanged": 1, "db_only": 1}


def test_check_never_raises_on_empty_or_odd_input():
    assert cs.check({}) == [] and cs.check(None) == []
    assert cs.compare_workbooks({}, {}) == []
    assert isinstance(cs.check(_wb(Event_History=[{"Unit_ID": "X"}])), list)
