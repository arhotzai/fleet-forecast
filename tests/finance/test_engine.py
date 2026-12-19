"""Finance engine — idle behaviour, analyst worked examples, small end-to-end with the
real technical projection. All data fictional."""
from types import SimpleNamespace

import pandas as pd
import pytest

from fleet_erp.financial import engine as fe
from fleet_erp.financial.loader import load as load_model
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.technical import engine as tech


def _ds(**sheets):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _cfg(as_of, without_util="Yes"):
    # the worked examples accrue calendar (MONTH) MR without utilisation
    return [{"Setting": "As_Of_Date", "Value": as_of}, {"Setting": "MR_Without_Utilisation", "Value": without_util}]


def _lines(df, typ, **flt):
    d = df[df["type"] == typ]
    for k, v in flt.items():
        d = d[d[k] == v]
    return d


def _hist(unit, start, end, fh, fc):
    return [{"Tail": unit, "Year": m.year, "Month": m.month, "FHs": fh, "FCs": fc}
            for m in pd.date_range(start, end, freq="MS")]


def _stub_proj(events=None, series=None, dates=None):
    ev = pd.DataFrame(events or [], columns=["Date", "Unit_ID", "Event_ID", "Trigger"])
    return SimpleNamespace(events=ev, unit_series=series or [], dates=dates or [])


LEASE = dict(Lease_ID="L1", Asset_Kind="ENGINE", Asset_ID="E-1", Lessor="ACME", Leased_Owned="Leased",
             Currency="USD")


# ─────────────────────────── idle ───────────────────────────

def test_idle_without_finance_sheets():
    ds = _ds(Config=_cfg("2026-10-14"))
    res = fe.run_full(ds, None)
    assert not res.active and res.lines.empty and list(res.lines.columns) == fe.LINE_COLUMNS
    assert fe.run(_ds(), None).empty


def test_idle_with_old_placeholder_sheets_and_empty_leases():
    ds = _ds(Config=_cfg("2026-10-14"),
             Financial_Scenarios=[{"Financial_Scenario_ID": "X"}], MR_Rates=[{"Rate": 1}],
             Financial_Rules=[], SV_Cost_Matrix=[], EOL_Terms=[], Financial_Params=[],
             Leases=pd.DataFrame(columns=["Lease_ID", "Asset_ID"]))
    res = fe.run_full(ds, None)
    assert not res.active and res.lines.empty


def test_bad_rows_are_issues_not_errors():
    ds = _ds(Leases=[{"Lease_ID": "L1", "Asset_ID": "E-1", "Delivery_Date": "garbage",
                      "Redelivery_Date": "2027-01-01"}],
             Lease_Events=[{"Lease_ID": "NOPE", "Event_ID": "PRSV", "Method": "FLAT", "Rate": 1}])
    fm = load_model(ds)
    assert not fm.active
    assert len(fm.issues) == 2


# ─────────────────────── MR (mr_accrual_and_claims.md) ───────────────────────

def test_mr_example1_fourteen_months_one_claim():
    ds = _ds(Config=_cfg("2026-12-31"),
             Historic_Utilization=_hist("E-1", "2025-01-01", "2026-12-01", 300, 150),
             Leases=[{**LEASE, "Delivery_Date": "2025-03-16", "Redelivery_Date": "2026-04-20"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT",
                            "Basis": "FH", "Rate": 200, "Rate_Start_Date": "2025-01-01",
                            "Escalation_Pct": 3, "Escalation_Date": "2026-01-01",
                            "Reimbursable": "Yes", "Reimbursement_Cap": 800000}])
    proj = _stub_proj(events=[{"Date": pd.Timestamp("2026-02-28"), "Unit_ID": "E-1",
                               "Event_ID": "PRSV", "Trigger": "LIMIT"}])
    df = fe.run(ds, proj)
    acc = _lines(df, "MR_ACCRUAL")
    assert len(acc) == 14
    assert acc.iloc[0]["amount"] == 30967.74
    assert acc.iloc[0]["units"] == pytest.approx(154.8387, abs=1e-4)
    assert (acc["source"] == "HISTORICAL").all()
    claim = _lines(df, "MR_CLAIM")
    assert len(claim) == 1 and claim.iloc[0]["amount"] == -694567.74
    assert claim.iloc[0]["month"] == pd.Timestamp("2026-02-01")
    bal = _lines(df, "MR_BALANCE")
    assert bal.iloc[-1]["amount"] == 103000.00 and "retained" in bal.iloc[-1]["note"]
    assert acc["amount"].sum() == pytest.approx(797567.74)
    # in-month order: accrual → claim → balance
    feb = df[df["month"] == pd.Timestamp("2026-02-01")]["type"].tolist()
    assert feb == ["MR_ACCRUAL", "MR_CLAIM", "MR_BALANCE"]


def _apu_ds(visit):
    ds = _ds(Config=_cfg("2026-12-31"),
             Leases=[{**LEASE, "Asset_Kind": "APU", "Asset_ID": "A-1",
                      "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "APU", "Payment_Type": "MR", "Method": "FLAT",
                            "Basis": "MONTH", "Rate": 15000, "Reimbursement_Cap": 100000}])
    return ds, _stub_proj(events=[{"Date": pd.Timestamp(visit), "Unit_ID": "A-1",
                                   "Event_ID": "APU", "Trigger": "LIMIT"}])


def test_mr_example2_cap_binding_month_basis():
    df = fe.run(*_apu_ds("2025-08-31"))
    claim = _lines(df, "MR_CLAIM")
    assert claim["amount"].tolist() == [-100000.00]   # Reimbursable blank → Yes
    assert _lines(df, "MR_BALANCE").iloc[-1]["amount"] == 60000.00


def test_mr_example3_visit_outside_lease():
    df = fe.run(*_apu_ds("2026-02-28"))
    assert _lines(df, "MR_CLAIM").empty
    assert _lines(df, "MR_BALANCE").iloc[-1]["amount"] == 180000.00


def test_rent_escalation_and_owned():
    ds = _ds(Config=_cfg("2026-01-31"),
             Leases=[{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2026-03-31",
                      "Monthly_Rent": 10000, "Rent_Escalation_Pct": 5, "Rent_Escalation_Date": "2026-01-01"},
                     {**LEASE, "Lease_ID": "L2", "Leased_Owned": "Owned", "Monthly_Rent": 999,
                      "Delivery_Date": "2025-01-01", "Redelivery_Date": "2026-03-31"}])
    df = fe.run(ds, None)
    rent = _lines(df, "RENT")
    assert set(rent["lease_id"]) == {"L1"} and len(rent) == 15
    assert rent.iloc[0]["amount"] == 10000.00 and rent.iloc[-1]["amount"] == 10500.00
    assert rent.iloc[-1]["source"] == "PROJECTED" and rent.iloc[0]["source"] == "HISTORICAL"


# ─────────────────────── EOL (eol_compensation.md) ───────────────────────

def _eol(used, direction, method="FLAT", hist=(170, 100)):
    dates = list(pd.date_range("2026-06-30", "2028-12-31", freq="ME"))
    i = dates.index(pd.Timestamp("2027-06-30"))
    series = [{"unit_id": "E-1", "tail": "SPARE", "event_id": "PRSV", "driver": "FC",
               "series": [0.0] * i + [float(used)] * (len(dates) - i)}]
    ev = {"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "EOL", "Method": method, "Basis": "FC",
          "Rate_Start_Date": "2022-01-01", "Escalation_Pct": 3, "Escalation_Date": "2023-01-01",
          "Delivery_Condition": 2000, "EOL_Direction": direction}
    sheets = dict(Config=_cfg("2027-06-30"),
                  Historic_Utilization=_hist("E-1", "2026-07-01", "2027-06-01", *hist),
                  Leases=[{**LEASE, "Delivery_Date": "2026-07-01", "Redelivery_Date": "2027-06-30"}])
    if method == "FLAT":
        ev["Rate"] = 90
    else:
        ev["Rate_Table_ID"] = "T"
        sheets["Rate_Tables"] = [{"Rate_Table_ID": "T", "Ratio": 1.0, "Rate": 100},
                                 {"Rate_Table_ID": "T", "Ratio": 2.0, "Rate": 80}]
    sheets["Lease_Events"] = [ev]
    df = fe.run(_ds(**sheets), _stub_proj(series=series, dates=dates))
    return _lines(df, "EOL_COMP")


def test_eol_examples():
    e1 = _eol(5500, "MIRROR")
    assert e1["amount"].tolist() == [365171.33] and e1.iloc[0]["month"] == pd.Timestamp("2027-06-01")
    assert _eol(5500, "ONE_WAY")["amount"].tolist() == [365171.33]
    assert _eol(1200, "MIRROR")["amount"].tolist() == [-83467.73]
    assert _eol(1200, "ONE_WAY")["amount"].tolist() == [0.00]
    assert _eol(5500, "MIRROR", "RATIO_CURVE")["amount"].tolist() == [348941.50]
    assert _eol(5500, "MIRROR", "RATIO_CURVE", hist=(260, 100))["amount"].tolist() == [324596.74]


# ─────────────────────── ANNUAL_TRUE_UP (adjustment_ANNUAL_TRUE_UP.md) ───────────────────────

TRUEUP_TABLE = [{"Rate_Table_ID": "C", "Ratio": r, "Rate": v} for r, v in ((1.0, 320), (1.5, 280), (2.0, 250))]


def _trueup(h2024, h2025, esc=None):
    ev = {"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "RATIO_CURVE",
          "Basis": "FH", "Rate_Table_ID": "C", "Rate_Start_Date": "2024-01-01",
          "Adjustment_Method": "ANNUAL_TRUE_UP", "Adjustment_Date": "2026-01-01", "Reimbursable": "No"}
    if esc:
        ev.update(Escalation_Pct=2, Escalation_Date="2025-07-01")
    ds = _ds(Config=_cfg("2026-06-30"),
             Historic_Utilization=_hist("E-1", "2024-01-01", "2024-12-01", *h2024)
             + _hist("E-1", "2025-01-01", "2026-06-01", *h2025),
             Rate_Tables=TRUEUP_TABLE,
             Leases=[{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2026-06-30"}],
             Lease_Events=[ev])
    return fe.run(ds, None)


def test_trueup_example1_credit():
    df = _trueup((320, 200), (300, 2000 / 12))
    acc = _lines(df, "MR_ACCRUAL")
    assert (acc[acc["month"].dt.year == 2025]["amount"] == 82200.00).all()
    adj = df[df["type"] == "ANNUAL_ADJUSTMENT"]
    assert len(adj) == 1
    assert adj.iloc[0]["amount"] < 0 and adj.iloc[0]["amount"] == -43200.00
    # posted in the last month of the year (Dec 2025), the adjusted rate applies from Jan 2026
    assert adj.iloc[0]["month"] == pd.Timestamp("2025-12-01")
    # 2026 provisional = 2025 actual (262.00); stub year at the same ratio → no adjustment
    assert acc[acc["month"] == pd.Timestamp("2026-02-01")]["rate"].iloc[0] == pytest.approx(262.0)


def test_trueup_example2_debit_with_escalation():
    df = _trueup((220, 100), (250, 2500 / 12), esc=True)
    adj = df[df["type"] == "ANNUAL_ADJUSTMENT"]
    first = adj[adj["month"] == pd.Timestamp("2025-12-01")]
    assert first.iloc[0]["amount"] > 0 and first.iloc[0]["amount"] == 163620.00


# ─────────────── historical vs projected (historical_vs_projected.md, ex. 1) ───────────────

def test_engine_inherits_tail_history_and_projected_derate():
    derate = [12, 12, 13, 13, 13, 14, 14, 14, 14, 14, 14, 15]
    months = pd.date_range("2025-11-01", "2026-10-01", freq="MS")
    ds = _ds(Config=_cfg("2026-10-31"),
             Fleet=[{"Tail": "T-01", "LHENG_ESN": "E-901"}],
             Utilization=[{"Unit_ID": "E-901", "Annual_FH": 3600, "Annual_FC": 1800}],
             Historic_Utilization=[{"Tail": "T-01", "Year": 2026, "Month": 9, "FHs": 310, "FCs": 160}],
             Derate=[{"Unit_ID": "E-901", "Year": m.year, "Month": m.month, "Derate_Pct": d}
                     for m, d in zip(months, derate)],
             Rate_Tables=[{"Rate_Table_ID": "P", "Ratio": r, "Derate": d, "Rate": v}
                          for r, d, v in ((1.5, 10, 130), (1.5, 15, 120), (2.0, 10, 110), (2.0, 15, 102))],
             Leases=[{**LEASE, "Asset_ID": "E-901", "Delivery_Date": "2026-09-01",
                      "Redelivery_Date": "2027-12-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR",
                            "Method": "RATIO_DERATE_POINTS", "Basis": "FH", "Rate_Table_ID": "P"}])
    proj = _stub_proj(dates=list(pd.date_range("2026-10-31", periods=24, freq="ME")))
    df = fe.run(ds, proj)
    acc = _lines(df, "MR_ACCRUAL").set_index("month")
    sep, nov = acc.loc[pd.Timestamp("2026-09-01")], acc.loc[pd.Timestamp("2026-11-01")]
    assert sep["amount"] == 32829.00 and sep["source"] == "HISTORICAL"
    assert nov["amount"] == 31320.00 and nov["source"] == "PROJECTED" and nov["derate"] == 13.5


# ─────────────── end-to-end with the real technical projection ───────────────

def _e2e_ds():
    return _ds(
        Config=_cfg("2026-01-15"),
        Fleet=[{"Tail": "T-01", "Aircraft_Family": "TESTAC", "Leased_Owned": "Leased",
                "Delivery_Date": "2020-01-01", "Redelivery_Date": "2027-06-30",
                "LHENG_ESN": "E-1", "RHENG_ESN": "E-2"}],
        Components=[{"Component_ID": "E-1", "Unit_Kind": "ENGINE", "Unit_Type": "TESTENG",
                     "Installed_On_Tail": "T-01", "Position": "LHENG"},
                    {"Component_ID": "E-2", "Unit_Kind": "ENGINE", "Unit_Type": "TESTENG",
                     "Installed_On_Tail": "T-01", "Position": "RHENG"}],
        Events=[{"Unit_Kind": "ENGINE", "Unit_Type": "TESTENG", "Event_ID": "PRSV",
                 "Event_Name": "Performance restoration", "Driver": "FC", "Hard_Limit": 3000}],
        Utilization=[{"Unit_ID": u, "Annual_FH": 3600, "Annual_FC": 1800} for u in ("T-01", "E-1", "E-2")],
        Unit_Status=[{"Unit_ID": "E-1", "Event_ID": "PRSV", "Driver": "FC", "SLSV_FC": 2500},
                     {"Unit_ID": "E-2", "Event_ID": "PRSV", "Driver": "FC", "SLSV_FC": 1000}],
        Leases=[{"Lease_ID": "AC1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "T-01", "Leased_Owned": "Leased",
                 "Delivery_Date": "2026-02-01", "Redelivery_Date": "2026-12-31", "Monthly_Rent": 100000}],
        Lease_Events=[
            {"Lease_ID": "AC1", "Event_ID": "PRSV", "Unit_ID": "E-1", "Payment_Type": "MR",
             "Method": "FLAT", "Basis": "FH", "Rate": 200, "Rate_Start_Date": "2026-01-01",
             "Reimbursable": "Yes"},
            {"Lease_ID": "AC1", "Event_ID": "PRSV", "Unit_ID": "E-2", "Payment_Type": "EOL",
             "Method": "FLAT", "Basis": "FC", "Rate": 90, "Rate_Start_Date": "2026-01-01",
             "Delivery_Condition": 500, "EOL_Direction": "MIRROR"}],
    )


def test_end_to_end_accrual_claim_eol():
    ds = _e2e_ds()
    proj = tech.run(ds)
    sv = proj.events[(proj.events["Unit_ID"] == "E-1") & (proj.events["Event_ID"] == "PRSV")]
    assert pd.Timestamp(sv.iloc[0]["Date"]) == pd.Timestamp("2026-05-31")

    res = fe.run_full(ds, proj)
    assert res.active
    df = res.lines
    acc = _lines(df, "MR_ACCRUAL", unit_id="E-1")
    assert len(acc) == 11 and (acc["amount"] == 60000.00).all() and (acc["source"] == "PROJECTED").all()
    claim = _lines(df, "MR_CLAIM")
    assert claim["amount"].tolist() == [-240000.00]
    assert claim.iloc[0]["month"] == pd.Timestamp("2026-05-01")
    assert _lines(df, "MR_BALANCE", unit_id="E-1").iloc[-1]["amount"] == 420000.00
    eol = _lines(df, "EOL_COMP")
    # E-2: 1000 FC at snapshot + 150 FC × 11 months (Feb–Dec) = 2650 used; − 500 → 2150 × 90
    assert eol["amount"].tolist() == [193500.00] and eol.iloc[0]["unit_id"] == "E-2"
    assert len(_lines(df, "RENT")) == 11 and _lines(df, "RENT")["amount"].sum() == 1100000.00


def test_aircraft_lease_without_unit_id_covers_both_engines():
    ds = _e2e_ds()
    ds.sheets["Lease_Events"] = pd.DataFrame([{"Lease_ID": "AC1", "Event_ID": "PRSV", "Payment_Type": "MR",
                                               "Method": "FLAT", "Basis": "FC", "Rate": 10}])
    df = fe.run(ds, tech.run(ds))
    assert set(_lines(df, "MR_ACCRUAL")["unit_id"]) == {"E-1", "E-2"}


def test_reminders():
    fm = load_model(_ds(
        Leases=[{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2027-02-15",
                 "Monthly_Rent": 1, "Rent_Escalation_Pct": 3, "Rent_Escalation_Date": "2026-01-01"}],
        Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Method": "FLAT", "Rate": 1,
                       "Escalation_Pct": 2, "Escalation_Date": "2025-03-01",
                       "Adjustment_Method": "ANNUAL_TRUE_UP", "Adjustment_Date": "2025-12-15"}]))
    r = fe.reminders(fm, "2026-12-01", 90)
    kinds = [(x["date"], x["kind"]) for x in r]
    assert kinds == [("2026-12-15", "ADJUSTMENT"), ("2027-01-01", "RENT_ESCALATION"),
                     ("2027-02-15", "REDELIVERY")]


def test_combined_rate_one_reserve_claimed_by_any_covered_event():
    ds = _ds(Config=_cfg("2024-12-31"),
             Fleet=[{"Tail": "SX-T1", "Aircraft_Family": "A320ceo"}],
             Leases=[{**LEASE, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-T1",
                      "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "LANDING GEAR", "Payment_Type": "MR", "Method": "FLAT",
                            "Basis": "MONTH", "Rate": 10000, "Reimbursable": "Yes",
                            "Params": '{"covers": ["NOSE_LG", "MLG_LH", "MLG_RH"]}'}])
    ev = pd.DataFrame([
        {"Date": pd.Timestamp("2025-06-15"), "Unit_ID": "NLG-1", "Tail": "SX-T1", "Event_ID": "NOSE_LG", "Trigger": "LIMIT"},
        {"Date": pd.Timestamp("2025-10-10"), "Unit_ID": "MLG-L", "Tail": "SX-T1", "Event_ID": "MLG_LH", "Trigger": "LIMIT"},
        {"Date": pd.Timestamp("2025-08-01"), "Unit_ID": "X", "Tail": "SX-OTHER", "Event_ID": "MLG_RH", "Trigger": "LIMIT"},
        {"Date": pd.Timestamp("2025-09-01"), "Unit_ID": "E1", "Tail": "SX-T1", "Event_ID": "PRSV", "Trigger": "LIMIT"}])
    proj = SimpleNamespace(events=ev, unit_series=[], dates=[])
    df = fe.run(ds, proj)
    assert (df["event_id"].dropna().unique() == ["LANDING GEAR"]).all()
    claim = _lines(df, "MR_CLAIM")
    assert list(claim["month"]) == [pd.Timestamp("2025-06-01"), pd.Timestamp("2025-10-01")]
    assert list(claim["amount"]) == [-60000.0, -40000.0]
    assert "NOSE_LG" in claim.iloc[0]["note"] and "MLG_LH" in claim.iloc[1]["note"]


def test_rate_in_its_own_currency():
    ds = _ds(Config=_cfg("2024-12-31"),
             Leases=[{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-03-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT",
                            "Basis": "MONTH", "Rate": 1000, "Currency": "eur"}])
    df = fe.run(ds, _stub_proj())
    acc = _lines(df, "MR_ACCRUAL")
    assert len(acc) == 3 and set(acc["currency"]) == {"EUR"}


def test_unit_rate_replaces_the_all_engines_rate_for_that_engine():
    ds = _ds(Config=_cfg("2024-12-31"),
             Fleet=[{"Tail": "SX-T1", "Aircraft_Family": "A320ceo", "LHENG_ESN": "E1", "RHENG_ESN": "E2"}],
             Leases=[{**LEASE, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-T1",
                      "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-03-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 100},
                           {"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": "E1", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 300}])
    proj = SimpleNamespace(events=pd.DataFrame(columns=["Date", "Unit_ID", "Event_ID", "Trigger"]), dates=[],
                           unit_series=[{"tail": "SX-T1", "unit_id": "E1", "event_id": "PRSV"}, {"tail": "SX-T1", "unit_id": "E2", "event_id": "PRSV"}])
    acc = _lines(fe.run(ds, proj), "MR_ACCRUAL")
    by = acc.groupby("unit_id")["amount"].sum().to_dict()
    assert by == {"E1": 900.0, "E2": 300.0}


def _llp_ds(params, rate=None, method="FLAT"):
    return _ds(Config=_cfg("2024-12-31"),
               Leases=[{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31"}],
               LLP_Registry=[{"Unit_ID": "E-1", "LLP_PN": "PA", "LLP_SN": "1", "SLSV": 0},
                             {"Unit_ID": "E-1", "LLP_PN": "PB", "LLP_SN": "2", "SLSV": 0}],
               LLP_Catalog=[{"Engine_Type": "X", "LLP_PN": "PA", "Life_Limit_Cycles": 20000, "Catalog_Price": 400000, "Currency": "USD"},
                            {"Engine_Type": "X", "LLP_PN": "PB", "Life_Limit_Cycles": 10000, "Catalog_Price": 100000, "Currency": "USD"}],
               Lease_Events=[{"Lease_ID": "L1", "Event_ID": "LLP", "Payment_Type": "MR", "Method": method, "Basis": "MONTH",
                              "Rate": rate, "Reimbursable": "Yes", "Params": params}])


def _llp_proj(cost=100000):
    ev = pd.DataFrame([{"Date": pd.Timestamp("2025-06-15"), "Unit_ID": "E-1", "Tail": "SPARE", "Event_ID": "LLP_1",
                        "Event": "LLP Disk A (1)", "Trigger": "LLP_REPLACEMENT", "Est_Cost": cost}])
    return SimpleNamespace(events=ev, unit_series=[], dates=[])


def test_llp_rate_from_catalogue_with_stub_life():
    df = fe.run(_llp_ds('{"llp_source": "catalog", "stub_pct": 20}'), _llp_proj())
    acc = _lines(df, "MR_ACCRUAL")
    assert set(acc["rate"].round(4)) == {37.5}          # 400k/(20k×0.8) + 100k/(10k×0.8)


def test_llp_per_llp_reserve_claims_only_that_parts_share():
    df = fe.run(_llp_ds('{"llp_reserve": "per_llp"}', rate=10000), _llp_proj())
    claim = _lines(df, "MR_CLAIM")
    assert len(claim) == 1 and claim.iloc[0]["month"] == pd.Timestamp("2025-06-01")
    assert claim.iloc[0]["amount"] == pytest.approx(-40000.0)       # 2/3 of the 60k collected by June
    assert "Disk A" in claim.iloc[0]["note"]


def test_llp_pooled_reserve_claims_the_cost_from_the_whole_balance():
    df = fe.run(_llp_ds('{"llp_reserve": "pooled"}', rate=10000), _llp_proj(cost=50000))
    claim = _lines(df, "MR_CLAIM")
    assert list(claim["amount"]) == [-50000.0]
    bal = _lines(df, "MR_BALANCE")
    assert bal[bal["month"] == pd.Timestamp("2025-06-01")].iloc[-1]["amount"] == 10000.0


def test_llp_catalogue_rate_uses_start_year_price_and_follows_catalogue_years():
    ds = _llp_ds('{"llp_source": "catalog"}')
    ds.sheets["LLP_Catalog"] = pd.DataFrame([
        {"Engine_Type": "X", "LLP_PN": "PA", "Life_Limit_Cycles": 20000, "Catalog_Price": 440000, "Price_Year": 2026,
         "Price_History": '{"2024": 380000, "2025": 400000, "2026": 440000}', "Currency": "USD"},
        {"Engine_Type": "X", "LLP_PN": "PB", "Life_Limit_Cycles": 10000, "Catalog_Price": 110000, "Price_Year": 2026,
         "Price_History": '{"2025": 100000, "2026": 110000}', "Currency": "USD"}])
    ds.sheets["Leases"] = pd.DataFrame([{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2027-12-31"}])
    ds.sheets["Lease_Events"]["Rate_Start_Date"] = "2025-01-01"
    ds.sheets["Lease_Events"]["Escalation_Pct"] = 5
    ds.sheets["Lease_Events"]["Escalation_Frequency"] = "Annual"
    acc = _lines(fe.run(ds, _llp_proj()), "MR_ACCRUAL")
    by = acc.groupby(acc["month"].dt.year)["rate"].first().round(4).to_dict()
    assert by[2025] == 30.0          # 400k/20k + 100k/10k  (2025 prices)
    assert by[2026] == 33.0          # 440k/20k + 110k/10k  (catalogue 2026)
    assert by[2027] == round(33.0 * 1.05, 4)   # no 2027 catalogue price → Escalation %


def test_tat_claim_falls_when_the_unit_is_back():
    ev = _llp_proj().events.copy()
    ev["Return_Date"] = pd.Timestamp("2025-08-05")              # 2025-06-15 + 51 days TAT
    df = fe.run(_llp_ds('{"llp_reserve": "pooled"}', rate=10000), SimpleNamespace(events=ev, unit_series=[], dates=[]))
    claim = _lines(df, "MR_CLAIM")
    assert list(claim["month"]) == [pd.Timestamp("2025-08-01")]
    assert list(claim["amount"]) == [-80000.0]                  # 8 months collected by August, cost 100k


def test_tat_days_blank_means_none():
    assert tech._tat({"tat": None}) == 0 and tech._tat({"tat": float("nan")}) == 0
    assert tech._tat({"tat": 45.0}) == 45 and tech._tat({"tat": -3}) == 0


@pytest.mark.parametrize("freq", ["Annual", "Semi-annual", "Quarterly", "None"])
def test_llp_catalogue_escalation_steps_once_a_year_whatever_the_frequency(freq):
    ds = _llp_ds('{"llp_source": "catalog"}')
    ds.sheets["LLP_Catalog"] = pd.DataFrame([
        {"Engine_Type": "X", "LLP_PN": "PA", "Life_Limit_Cycles": 20000, "Catalog_Price": 422000, "Price_Year": 2026,
         "Price_History": '{"2025": 400000, "2026": 422000}', "Currency": "USD"},
        {"Engine_Type": "X", "LLP_PN": "PB", "Life_Limit_Cycles": 10000, "Catalog_Price": 100000, "Price_Year": 2025, "Currency": "USD"}])
    ds.sheets["Leases"] = pd.DataFrame([{**LEASE, "Delivery_Date": "2025-04-24", "Redelivery_Date": "2026-12-31"}])
    ev = ds.sheets["Lease_Events"]
    ev["Rate_Start_Date"], ev["Escalation_Pct"], ev["Escalation_Frequency"], ev["Escalation_Date"] = "2025-04-24", 3, freq, "2025-10-24"
    acc = _lines(fe.run(ds, _llp_proj()), "MR_ACCRUAL")
    by = acc.groupby(acc["month"].dt.to_period("M"))["rate"].first().round(4)
    assert by[pd.Period("2025-12")] == 30.0          # 400k/20k + 100k/10k
    assert by[pd.Period("2026-01")] == 31.1          # 2026 catalogue: 422k/20k + 100k/10k, from 1 January
    assert by[pd.Period("2026-12")] == 31.1


def test_no_flight_mr_while_the_unit_is_in_the_shop():
    ds = _ds(Config=_cfg("2024-12-31", without_util="No"),
             Fleet=[{"Tail": "SX-T1", "Aircraft_Family": "A320ceo", "LHENG_ESN": "E1"}],
             Utilization=[{"Unit_ID": "E1", "Annual_FH": 3650, "Annual_FC": 1825}],
             Leases=[{**LEASE, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-T1", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-06-30"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": "E1", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 100}])
    dates = list(pd.date_range("2024-12-31", periods=8, freq="ME"))
    ev = pd.DataFrame([{"Date": pd.Timestamp("2025-02-28"), "Unit_ID": "E1", "Unit_Kind": "ENGINE", "Tail": "SX-T1",
                        "Event_ID": "PRSV", "Trigger": "LIMIT", "TAT_Days": 32, "Return_Date": pd.Timestamp("2025-04-01")}])
    df = fe.run(ds, SimpleNamespace(events=ev, unit_series=[{"tail": "SX-T1", "unit_id": "E1", "event_id": "PRSV"}], dates=dates))
    acc = _lines(df, "MR_ACCRUAL").set_index("month")["units"]
    assert acc[pd.Timestamp("2025-03-01")] == 0.0                     # all of March in the shop
    assert acc[pd.Timestamp("2025-04-01")] > 0


def test_visit_started_in_the_lease_and_finished_after_redelivery_is_claimed():
    ds = _ds(Config=_cfg("2024-12-31", without_util="No"),
             Fleet=[{"Tail": "SX-T1", "Aircraft_Family": "A320ceo", "LHENG_ESN": "E1"}],
             Utilization=[{"Unit_ID": "E1", "Annual_FH": 3650, "Annual_FC": 1825}],
             Leases=[{**LEASE, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-T1", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": "E1", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 100, "Reimbursable": "Yes"}])
    dates = list(pd.date_range("2024-12-31", periods=18, freq="ME"))
    ev = pd.DataFrame([{"Date": pd.Timestamp("2025-11-30"), "Unit_ID": "E1", "Unit_Kind": "ENGINE", "Tail": "SX-T1", "Event_ID": "PRSV",
                        "Trigger": "LIMIT", "TAT_Days": 45, "Return_Date": pd.Timestamp("2026-01-14")}])
    df = fe.run(ds, SimpleNamespace(events=ev, unit_series=[{"tail": "SX-T1", "unit_id": "E1", "event_id": "PRSV"}], dates=dates))
    claim = _lines(df, "MR_CLAIM")
    assert list(claim["month"]) == [pd.Timestamp("2025-12-01")] and claim.iloc[0]["amount"] < -300000


def test_rent_steps_from_lease_periods():
    ds = _ds(Config=_cfg("2024-12-31"),
             Leases=[{**LEASE, "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31", "Monthly_Rent": 200000}],
             Lease_Periods=[{"Lease_ID": "L1", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2025-05-31", "Monthly_Rent": 200000, "Currency": "USD"},
                            {"Lease_ID": "L1", "Period_No": 2, "Period_Start": "2025-06-01", "Period_End": "2025-12-31", "Monthly_Rent": 180000, "Currency": "USD"}])
    rent = _lines(fe.run(ds, None), "RENT").set_index("month")["amount"]
    assert rent[pd.Timestamp("2025-05-01")] == 200000 and rent[pd.Timestamp("2025-06-01")] == 180000 and len(rent) == 12


def test_rate_card_year_shows_the_rate_from_its_escalation_date():
    from fleet_erp.financial.rates_view import rates_view
    v = rates_view("L1", [{"Lease_ID": "L1", "Delivery_Date": "2026-07-01", "Currency": "USD"}],
                   [{"Lease_ID": "L1", "Event_ID": "LG", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 6000,
                     "Rate_Start_Date": "2026-07-01", "Escalation_Pct": 3.5, "Escalation_Frequency": "Annual"}], [], [], until_year=2028)
    c = v["cards"][0] if isinstance(v, dict) and "cards" in v else v
    rates = c["rows"][0]["rates"]
    assert rates["2026"] == 6000 and rates["2027"] == 6210 and rates["2028"] == 6427.35
    assert c["rate_from"]["2027"] == "2027-07-01" and c["rate_from"]["2026"] == "2026-01-01"


def test_blank_lease_rent_uses_the_fleet_record():
    ds = _ds(Config=_cfg("2024-12-31"), Fleet=[{"Tail": "SX-T1", "Monthly_Rent_USD": 200000}],
             Leases=[{**LEASE, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-T1", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31",
                      "Monthly_Rent": None, "Currency": None}])
    rent = _lines(fe.run(ds, None), "RENT")
    assert len(rent) == 12 and set(rent["amount"]) == {200000} and set(rent["currency"]) == {"USD"}


def test_all_engines_rate_without_projection_uses_installed_engines_minus_own_rate():
    ds = _ds(Config=_cfg("2024-12-31", without_util="No"),
             Fleet=[{"Tail": "SX-T1", "Aircraft_Family": "A320ceo", "LHENG_ESN": "E1", "RHENG_ESN": "E2"}],
             Events=[{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV"}],
             Utilization=[{"Unit_ID": "E1", "Annual_FH": 1200, "Annual_FC": 600}, {"Unit_ID": "E2", "Annual_FH": 1200, "Annual_FC": 600}],
             Leases=[{**LEASE, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-T1", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2025-12-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 100},
                           {"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": "E1", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 120}])
    dates = list(pd.date_range("2024-12-31", periods=14, freq="ME"))
    df = fe.run(ds, SimpleNamespace(events=pd.DataFrame(), unit_series=[], dates=dates))
    acc = _lines(df, "MR_ACCRUAL")
    assert set(acc["unit_id"].astype(str)) == {"E1", "E2"}           # never the airframe
    assert set(acc[acc["unit_id"] == "E2"]["rate"]) == {100} and set(acc[acc["unit_id"] == "E1"]["rate"]) == {120}


def test_amended_rate_escalates_with_the_contract_from_its_date():
    ds = _ds(Config=_cfg("2026-06-30"),
             Leases=[{**LEASE, "Delivery_Date": "2026-07-01", "Redelivery_Date": "2029-12-31"}],
             Lease_Events=[{"Lease_ID": "L1", "Event_ID": "12Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 6000,
                            "Rate_Start_Date": "2026-07-01", "Escalation_Pct": 3.5, "Escalation_Frequency": "Annual"}],
             Rate_History=[{"Lease_ID": "L1", "Event_ID": "12Y", "Effective_From": "2027-03-01", "Rate": 6500, "Reason": "Amendment"}])
    acc = _lines(fe.run(ds, None), "MR_ACCRUAL").set_index("month")["amount"]
    assert acc[pd.Timestamp("2027-02-01")] == 6000 and acc[pd.Timestamp("2027-03-01")] == 6500
    assert acc[pd.Timestamp("2027-07-01")] == 6727.5 and acc[pd.Timestamp("2028-07-01")] == 6962.96
