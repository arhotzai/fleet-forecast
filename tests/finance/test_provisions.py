"""Special provision RENT_REDUCTION: spare engine / APU installed on a leased aircraft."""
import json

import pandas as pd
import pytest

from fleet_erp.financial import engine as fe
from fleet_erp.financial import provisions as pv
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.notifications import build_notifications

LEASE = {"Lease_ID": "3714", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS", "Leased_Owned": "Leased",
         "Delivery_Date": "2020-01-01", "Redelivery_Date": "2031-02-28", "Currency": "USD", "Monthly_Rent": 200000}
FLEET = [{"Tail": "SX-DVS", "Asset_Kind": "Aircraft", "LHENG_ESN": "V13090", "RHENG_ESN": "V13100", "APU_SN": "P-4060"},
         {"Tail": "V99001", "Asset_Kind": "Spare Engine"}, {"Tail": "V99002", "Asset_Kind": "Spare Engine"},
         {"Tail": "P-9001", "Asset_Kind": "APU"}]


def _ds(provs, moves, as_of="2026-12-13"):
    sheets = {"Config": [{"Setting": "As_Of_Date", "Value": as_of}], "Leases": [LEASE], "Fleet": FLEET,
              "Lease_Provisions": provs, "Unit_Movements": moves}
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _prov(**p):
    base = {"positions": ["LH", "RH"], "basis": "amount", "amount": 31000, "start_rule": "install"}
    return {"Lease_ID": "3714", "Provision_ID": "RR1", "Type": "RENT_REDUCTION", "Start_Date": "2023-03-01",
            "Params": json.dumps({**base, **p})}


def _red(df, month):
    d = df[(df["type"] == "RENT_REDUCTION") & (df["month"] == pd.Timestamp(month))]
    return d["amount"].sum()


def test_prorated_from_installation_to_removal():
    moves = [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "1", "Installed_Date": "2026-03-16", "Removed_Date": "2026-05-10"}]
    df = fe.run(_ds([_prov()], moves), None)
    assert _red(df, "2026-02-01") == 0
    assert _red(df, "2026-03-01") == pytest.approx(-31000 * 16 / 31, abs=0.01)    # 16–31 March
    assert _red(df, "2026-04-01") == pytest.approx(-31000)
    assert _red(df, "2026-05-01") == pytest.approx(-31000 * 10 / 31, abs=0.01)    # 1–10 May
    assert _red(df, "2026-06-01") == 0
    rent = df[(df["type"] == "RENT") & (df["month"] == pd.Timestamp("2026-04-01"))]["amount"].sum()
    assert rent == pytest.approx(200000)                                         # rent itself unchanged
    assert set(df[df["type"] == "RENT_REDUCTION"]["line_type"]) == {"Rent"}      # nets the rent invoice


def test_days_after_installation_and_provision_start():
    moves = [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "LH", "Installed_Date": "2023-01-20", "Removed_Date": "2023-04-30"},
             {"Unit_ID": "V99002", "Tail": "SX-DVS", "Position": "RH", "Installed_Date": "2024-06-01", "Removed_Date": "2024-06-30"}]
    data = pv.load(_ds([_prov(start_rule="days_after", days=10)], moves))
    segs = pv.segments(data, {"lease_id": "3714", "asset_id": "SX-DVS", "delivery": pd.Timestamp("2020-01-01"),
                              "redelivery": pd.Timestamp("2031-02-28")})
    assert [(s["unit_id"], s["start"].strftime("%Y-%m-%d"), s["end"].strftime("%Y-%m-%d")) for s in segs] == [
        ("V99001", "2023-03-01", "2023-04-30"),          # install + 10 days is before the provision start
        ("V99002", "2024-06-11", "2024-06-30")]          # install + 10 days


def test_positions_spares_and_percent():
    moves = [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "RH", "Installed_Date": "2026-01-01", "Removed_Date": "2026-01-31"},
             {"Unit_ID": "P-9001", "Tail": "SX-DVS", "Position": "APU", "Installed_Date": "2026-01-01", "Removed_Date": "2026-01-31"},
             {"Unit_ID": "V13090", "Tail": "SX-DVS", "Position": "LH", "Installed_Date": "2026-01-01"}]   # the lessor's own engine
    df = fe.run(_ds([_prov(positions=["LH"])], moves), None)
    assert _red(df, "2026-01-01") == 0                                   # only LH covered, spare was on RH
    df = fe.run(_ds([_prov(positions=["RH", "APU"], basis="percent", percent=10)], moves), None)
    assert _red(df, "2026-01-01") == pytest.approx(-2 * 20000)           # 10 % of rent, per spare (RH + APU)
    df = fe.run(_ds([_prov(positions=["RH", "APU"], spares=["P-9001"])], moves), None)
    assert _red(df, "2026-01-01") == pytest.approx(-31000)               # only the chosen spare counts


def test_open_installation_runs_on_and_notifies():
    moves = [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "LH", "Installed_Date": "2026-11-20"}]
    ds = _ds([_prov()], moves)
    df = fe.run(ds, None)
    assert _red(df, "2027-06-01") == pytest.approx(-31000)               # still on wing → projected
    n = [x for x in build_notifications(ds, df, [], pd.Timestamp("2026-12-13")) if x["kind"] == "rent_reduction"]
    assert len(n) == 1 and n[0]["severity"] == "warning" and "V99001" in n[0]["message"]
    assert "applies since 2026-11-20" in n[0]["title"]
    moves[0]["Removed_Date"] = "2026-11-30"
    assert not [x for x in build_notifications(_ds([_prov()], moves), None, [], pd.Timestamp("2026-12-13"))
                if x["kind"] == "rent_reduction"]                       # over → no reminder


def test_position_names():
    assert [pv.norm_position(x) for x in ("1", "#1", "Left", "LH ENG", "2", "Right engine", "RH", "apu")] == \
        ["LH", "LH", "LH", "LH", "RH", "RH", "RH", "APU"]


def test_settled_at_end_of_lease():
    moves = [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "LH", "Installed_Date": "2026-03-16", "Removed_Date": "2026-05-10"}]
    df = fe.run(_ds([_prov(settlement="end_of_lease")], moves), None)
    assert _red(df, "2026-04-01") == 0                                        # nothing off the monthly invoice
    total = 31000 * 16 / 31 + 31000 + 31000 * 10 / 31
    assert _red(df, "2031-02-01") == pytest.approx(-total, abs=0.02)          # one settlement in the redelivery month
    ds = _ds([_prov(settlement="end_of_lease")], [{**moves[0], "Removed_Date": None, "Installed_Date": "2026-11-20"}])
    n = [x for x in build_notifications(ds, None, [], pd.Timestamp("2026-12-13")) if x["kind"] == "rent_reduction"]
    assert n and "end of lease" in n[0]["message"]


def test_replacement_engine_no_shop_visit_claim():
    from types import SimpleNamespace
    lease = {**LEASE, "Delivery_Date": "2024-01-01"}
    ev = {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": "V13090", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH",
          "Rate": 10000, "Rate_Start_Date": "2024-01-01", "Reimbursable": "Yes"}
    proj = SimpleNamespace(events=pd.DataFrame([{"Date": "2027-06-15", "Unit_ID": "V13090", "Event_ID": "PRSV", "Trigger": "x"}]),
                           unit_series=[], dates=[])

    def run(params):
        sheets = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-12-13"}, {"Setting": "MR_Without_Utilisation", "Value": "Yes"}],
                  "Leases": [lease], "Fleet": FLEET, "Lease_Events": [ev],
                  "Lease_Provisions": [{"Lease_ID": "3714", "Provision_ID": "RR1", "Type": "RENT_REDUCTION", "Start_Date": "2026-01-01",
                                        "Params": json.dumps(params)}], "Unit_Movements": []}
        return fe.run(Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()}), proj)
    base = {"positions": ["LH"], "basis": "amount", "amount": 1000}
    df = run(base)
    assert not df[(df["type"] == "MR_CLAIM") & (df["month"] == pd.Timestamp("2027-06-01"))].empty      # normal: claimed
    df = run({**base, "replacement": {"on": True, "positions": ["LH"]}})
    assert df[(df["type"] == "MR_CLAIM") & (df["unit_id"] == "V13090")].empty                          # replaced: no claim
    bal = df[(df["type"] == "MR_BALANCE") & (df["unit_id"] == "V13090")].set_index("month")["amount"]
    assert bal[pd.Timestamp("2027-07-01")] > bal[pd.Timestamp("2027-05-01")]                          # reserve keeps building


def test_amendment_periods_change_the_amount():
    """Original 01/03/2023–31/03/2026 at 31,000; amendment from 01/04/2026 at 40,000 (open) —
    one spare on wing from 16/03/2026 to 10/05/2026."""
    moves = [{"Unit_ID": "V99001", "Tail": "SX-DVS", "Position": "LH", "Installed_Date": "2026-03-16", "Removed_Date": "2026-05-10"}]
    p = _prov(periods=[{"from": "2026-04-01", "amount": 40000, "note": "Amendment 1"}])
    p["End_Date"] = "2026-03-31"
    df = fe.run(_ds([p], moves), None)
    assert _red(df, "2026-03-01") == pytest.approx(-31000 * 16 / 31, abs=0.01)
    assert _red(df, "2026-04-01") == pytest.approx(-40000)
    assert _red(df, "2026-05-01") == pytest.approx(-40000 * 10 / 31, abs=0.01)
    # an original period without an end stops when the amendment starts
    p2 = _prov(periods=[{"from": "2026-04-15", "amount": 40000}])
    df = fe.run(_ds([p2], moves), None)
    assert _red(df, "2026-04-01") == pytest.approx(-(31000 * 14 / 30 + 40000 * 16 / 30), abs=0.02)
    from fleet_erp.financial import provisions as pv
    data = pv.load(_ds([p], moves))
    assert data["provisions"][0]["end"] is None                       # the amendment is open-ended
    segs = pv.segments(data, {"lease_id": "3714", "asset_id": "SX-DVS", "delivery": pd.Timestamp("2020-01-01"),
                              "redelivery": pd.Timestamp("2031-01-31")})
    assert [(s["period"], s["amount"]) for s in segs] == [("Original", 31000), ("Amendment 1", 40000)]
