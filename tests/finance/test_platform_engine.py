"""Data platform v0.2 — cash-flow worked examples (all data fictional):
lease_periods.md, rate_history.md, opening_balances_and_ledger.md, Escalation_Frequency."""
from types import SimpleNamespace

import pandas as pd
import pytest

from fleet_erp.financial import engine as fe
from fleet_erp.financial.interp import escalate
from fleet_erp.financial.loader import load as load_model
from fleet_erp.ingestion.loader import Dataset


def _ds(**sheets):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _cfg(as_of, without_util="Yes"):
    # the worked examples accrue calendar (MONTH) MR without utilisation
    return [{"Setting": "As_Of_Date", "Value": as_of}, {"Setting": "MR_Without_Utilisation", "Value": without_util}]


def _hist(unit, start, end, fh, fc):
    return [{"Tail": unit, "Year": m.year, "Month": m.month, "FHs": fh, "FCs": fc}
            for m in pd.date_range(start, end, freq="MS")]


def _at(df, typ, month, **flt):
    d = df[(df["type"] == typ) & (df["month"] == pd.Timestamp(month))]
    for k, v in flt.items():
        d = d[d[k] == v]
    return d


def _stub_proj(events=None):
    ev = pd.DataFrame(events or [], columns=["Date", "Unit_ID", "Event_ID", "Trigger"])
    return SimpleNamespace(events=ev, unit_series=[], dates=[])


PIE = {"Lease_ID": "L-PIE-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-PIE", "Leased_Owned": "Leased",
       "Delivery_Date": "2024-10-01", "Redelivery_Date": "2030-10-25", "Currency": "USD"}
PIE_PERIODS = [
    {"Lease_ID": "L-PIE-01", "Period_No": 1, "Period_Start": "2024-10-01", "Period_End": "2027-03-14",
     "Monthly_Rent": 270000, "Rent_Escalation_Pct": 2.5, "Rent_Escalation_Date": "2025-10-01", "Reason": "Original"},
    {"Lease_ID": "L-PIE-01", "Period_No": 2, "Period_Start": "2027-03-15", "Period_End": "2030-10-25",
     "Monthly_Rent": 255000, "Rent_Escalation_Pct": 2.0, "Rent_Escalation_Date": "2028-03-15", "Reason": "Amendment"}]


# ─────────────────────────── lease_periods.md ───────────────────────────

def test_lp_example1_boundary_month_rent():
    df = fe.run(_ds(Config=_cfg("2026-10-14"), Leases=[PIE], Lease_Periods=PIE_PERIODS), None)
    mar = _at(df, "RENT", "2027-03-01").sort_values("period_no")
    assert mar["amount"].tolist() == [128108.47, 139838.71]
    assert mar["period_no"].tolist() == [1, 2]
    assert round(mar["amount"].sum(), 2) == 267947.18
    assert _at(df, "RENT", "2028-03-01")["amount"].tolist() == [255000.00]
    assert _at(df, "RENT", "2028-04-01")["amount"].tolist() == [260100.00]
    assert _at(df, "RENT", "2030-10-01")["amount"].tolist() == [218232.29]
    assert _at(df, "RENT", "2030-11-01").empty


def test_lp_example2_mr_boundary_period_rate_balance_carried():
    ev = {"Lease_ID": "L-PIE-01", "Event_ID": "MLG_RH", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FC",
          "Reimbursable": "Yes"}
    ds = _ds(Config=_cfg("2027-03-31"), Leases=[PIE], Lease_Periods=PIE_PERIODS,
             Historic_Utilization=_hist("TS-PIE", "2027-03-01", "2027-03-01", 300, 155),
             Lease_Events=[{**ev, "Rate": 18.00, "Rate_Start_Date": "2024-10-01", "Escalation_Pct": 2.5,
                            "Escalation_Date": "2025-10-01"},
                           {**ev, "Rate": 20.00, "Rate_Start_Date": "2027-03-15", "Escalation_Pct": 2.0,
                            "Escalation_Date": "2028-03-15", "Period_No": 2}],
             MR_Opening_Balances=[{"Lease_ID": "L-PIE-01", "Event_ID": "MLG_RH", "As_Of_Date": "2027-02-28",
                                   "Balance": 52400.00, "Currency": "USD"}])
    df = fe.run(ds, None)
    acc = _at(df, "MR_ACCRUAL", "2027-03-01").sort_values("period_no")
    assert acc["amount"].tolist() == [1323.79, 1700.00]
    assert acc["units"].round(6).tolist() == [70.0, 85.0]
    assert acc["rate"].iloc[0] == pytest.approx(18.91125)
    bal = _at(df, "MR_BALANCE", "2027-03-01")
    assert bal["amount"].tolist() == [55423.79]
    assert acc["tag"].tolist() == ["history", "history"]


def test_lp_example3_implicit_period_from_header():
    cbp = {"Lease_ID": "L-CBP-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-CBP", "Leased_Owned": "Leased",
           "Delivery_Date": "2023-11-01", "Redelivery_Date": "2030-10-25", "Currency": "USD",
           "Monthly_Rent": 285000, "Rent_Escalation_Pct": 2, "Rent_Escalation_Date": "2024-11-01"}
    df = fe.run(_ds(Config=_cfg("2026-10-14"), Leases=[cbp]), None)
    assert _at(df, "RENT", "2026-11-01")["amount"].tolist() == [302444.28]
    assert _at(df, "RENT", "2030-10-01")["amount"].tolist() == [258835.72]
    assert _at(df, "RENT", "2030-11-01").empty and _at(df, "RENT", "2023-10-01").empty
    assert set(df["period_no"]) == {1}
    assert set(df[df["month"] <= "2026-10-01"]["tag"]) == {"history"}
    assert set(df[df["month"] > "2026-10-01"]["tag"]) == {"projected"}


def test_lp_example4_extension():
    apu = {"Lease_ID": "L-APU-01", "Asset_Kind": "APU", "Asset_ID": "APU2029", "Leased_Owned": "Leased",
           "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD"}
    periods = [{"Lease_ID": "L-APU-01", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2028-12-31",
                "Monthly_Rent": 18000, "Rent_Escalation_Pct": 3, "Rent_Escalation_Date": "2026-01-01"},
               {"Lease_ID": "L-APU-01", "Period_No": 2, "Period_Start": "2029-01-01", "Period_End": "2030-12-31",
                "Monthly_Rent": 16500, "Rent_Escalation_Pct": 2, "Rent_Escalation_Date": "2030-01-01",
                "Reason": "Extension"}]
    res = fe.run_full(_ds(Config=_cfg("2026-10-14"), Leases=[apu], Lease_Periods=periods), None)
    df = res.lines
    assert _at(df, "RENT", "2028-12-01")["amount"].tolist() == [19669.09]
    assert _at(df, "RENT", "2029-01-01")["amount"].tolist() == [16500.00]
    assert _at(df, "RENT", "2030-01-01")["amount"].tolist() == [16830.00]
    assert not [m for l, m in res.issues if "C06" in m]


def test_lp_gap_is_off_lease_and_overlap_blocks_lease():
    gap = {"Lease_ID": "L-GAP-99", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-GAP", "Leased_Owned": "Leased",
           "Delivery_Date": "2025-01-01", "Redelivery_Date": "2026-12-31", "Currency": "USD"}
    ovl = {**gap, "Lease_ID": "L-OVL-99", "Asset_ID": "TS-OVL"}
    per = [{"Lease_ID": "L-GAP-99", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2025-06-30",
            "Monthly_Rent": 200000},
           {"Lease_ID": "L-GAP-99", "Period_No": 2, "Period_Start": "2025-08-01", "Period_End": "2026-12-31",
            "Monthly_Rent": 190000},
           {"Lease_ID": "L-OVL-99", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2025-06-30",
            "Monthly_Rent": 200000},
           {"Lease_ID": "L-OVL-99", "Period_No": 2, "Period_Start": "2025-06-15", "Period_End": "2026-12-31",
            "Monthly_Rent": 190000}]
    ev = [{"Lease_ID": "L-GAP-99", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH",
           "Rate": 1000}]
    res = fe.run_full(_ds(Config=_cfg("2026-10-14"), Leases=[gap, ovl], Lease_Periods=per, Lease_Events=ev), None)
    df = res.lines
    assert _at(df, "RENT", "2025-07-01").empty and _at(df, "MR_ACCRUAL", "2025-07-01").empty
    assert _at(df, "RENT", "2025-06-01")["amount"].tolist() == [200000.00]
    assert _at(df, "RENT", "2025-08-01")["amount"].tolist() == [190000.00]
    assert (df["lease_id"] != "L-OVL-99").all()
    assert any(l == "ERROR" and "L-OVL-99" in m for l, m in res.issues)


# ─────────────────────────── Escalation_Frequency (SCHEMA §0.1) ───────────────────────────

def test_escalation_frequency_helper():
    # Annual (blank) unchanged; Semi-annual every 6 months from the first date; Once; None
    assert escalate(100, "2025-01-01", "2026-01-01", 3, "2027-03-01") == pytest.approx(106.09)
    assert escalate(100, "2025-01-01", "2026-01-01", 3, "2027-03-01", "Semi-annual") == pytest.approx(100 * 1.03 ** 3)
    assert escalate(100, "2025-01-01", "2026-01-01", 3, "2027-03-01", "Quarterly") == pytest.approx(100 * 1.03 ** 5)
    assert escalate(100, "2025-01-01", "2026-01-01", 3, "2027-03-01", "Once") == pytest.approx(103.0)
    assert escalate(100, "2025-01-01", "2026-01-01", 3, "2027-03-01", "None") == 100
    assert escalate(100, "2025-01-01", None, 3, "2025-08-01", "Semi-annual") == pytest.approx(103.0)


def test_semi_annual_rent_and_rate_and_reminders():
    lease = {"Lease_ID": "L-NEW-01", "Asset_Kind": "ENGINE", "Asset_ID": "EN99001", "Asset_Type": "V2500",
             "Leased_Owned": "Leased", "Delivery_Date": "2026-01-01", "Redelivery_Date": "2029-12-31",
             "Currency": "USD", "Monthly_Rent": 95000, "Rent_Escalation_Pct": 3,
             "Rent_Escalation_Date": "2027-01-01", "Escalation_Frequency": "Semi-annual"}
    ev = {"Lease_ID": "L-NEW-01", "Event_ID": "PRSV", "Unit_ID": "EN99001", "Payment_Type": "MR", "Method": "FLAT",
          "Basis": "MONTH", "Rate": 1000, "Rate_Start_Date": "2026-01-01", "Escalation_Pct": 2,
          "Escalation_Date": "2026-04-01", "Escalation_Frequency": "Quarterly"}
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[lease], Lease_Events=[ev])
    df = fe.run(ds, None)
    assert _at(df, "RENT", "2026-12-01")["amount"].tolist() == [95000.00]
    assert _at(df, "RENT", "2027-01-01")["amount"].tolist() == [97850.00]
    assert _at(df, "RENT", "2027-07-01")["amount"].tolist() == [100785.50]
    assert _at(df, "MR_ACCRUAL", "2026-07-01")["amount"].tolist() == [1040.40]   # Apr + Jul
    rem = fe.reminders(load_model(ds), "2026-12-01", 220)
    rent = [r["date"] for r in rem if r["kind"] == "RENT_ESCALATION"]
    rate = [r["date"] for r in rem if r["kind"] == "RATE_ESCALATION"]
    assert rent == ["2027-01-01", "2027-07-01"]
    assert rate == ["2027-01-01", "2027-04-01", "2027-07-01"]


# ─────────────────────────── rate_history.md ───────────────────────────

APU = {"Lease_ID": "L-APU-01", "Asset_Kind": "APU", "Asset_ID": "APU2029", "Leased_Owned": "Leased",
       "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD"}
APU_PERIODS = [{"Lease_ID": "L-APU-01", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2028-12-31",
                "Monthly_Rent": 18000},
               {"Lease_ID": "L-APU-01", "Period_No": 2, "Period_Start": "2029-01-01", "Period_End": "2030-12-31",
                "Monthly_Rent": 16500}]
APU_EV = {"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029", "Payment_Type": "MR", "Method": "FLAT",
          "Basis": "FH", "Rate": 38.00, "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3,
          "Escalation_Date": "2026-01-01", "Reimbursable": "Yes"}
APU_RH = [{"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029", "Effective_From": "2026-01-01",
           "Rate": 39.20, "Basis": "FH", "Currency": "USD", "Reason": "Escalation", "Source": "Invoice"},
          {"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029", "Effective_From": "2026-07-01",
           "Rate": 40.00, "Basis": "FH", "Currency": "USD", "Reason": "Amendment", "Source": "Letter"}]


def test_rh_example1_flat_history_wins_then_escalation_continues():
    hist = _hist("APU2029", "2025-01-01", "2030-12-01", 150, 100)
    hist = [h if (h["Year"], h["Month"]) != (2029, 2) else {**h, "FHs": 120} for h in hist]
    ds = _ds(Config=_cfg("2030-12-31"), Leases=[APU], Lease_Periods=APU_PERIODS, Lease_Events=[APU_EV],
             Rate_History=APU_RH, Historic_Utilization=hist)
    df = fe.run(ds, None)

    def rate(m):
        return _at(df, "MR_ACCRUAL", m)["rate"].iloc[0]
    assert rate("2025-06-01") == pytest.approx(38.00)
    assert rate("2026-03-01") == pytest.approx(39.20)
    assert rate("2026-09-01") == pytest.approx(40.00)
    assert rate("2027-02-01") == pytest.approx(41.20)
    assert _at(df, "MR_ACCRUAL", "2027-02-01")["amount"].tolist() == [6180.00]
    assert rate("2028-02-01") == pytest.approx(42.436)
    feb29 = _at(df, "MR_ACCRUAL", "2029-02-01")
    assert feb29["rate"].iloc[0] == pytest.approx(43.70908) and feb29["amount"].tolist() == [5245.09]
    assert feb29["period_no"].tolist() == [2]


CURVE = [{"Rate_Table_ID": "RT-V25-CURVE", "Ratio": r, "Rate": v} for r, v in ((1.2, 125), (1.5, 110), (2.0, 98), (2.5, 92))]
CURVE_B = [{"Rate_Table_ID": "RT-V25-CURVE-B", "Ratio": r, "Rate": v} for r, v in ((1.2, 120), (1.5, 106), (2.0, 95), (2.5, 89))]
FLEET = [{"Tail": "TS-CBP", "LHENG_ESN": "EN10154", "RHENG_ESN": "EN10155"}]
CBP = {"Lease_ID": "L-CBP-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-CBP", "Leased_Owned": "Leased",
       "Delivery_Date": "2023-11-01", "Redelivery_Date": "2030-10-25", "Currency": "USD"}


def test_rh_example2_table_switch():
    hist = (_hist("EN10155", "2026-09-01", "2026-09-01", 275.74, 186.54)
            + _hist("EN10155", "2026-10-01", "2027-12-01", 250, 250 / 2.8))
    ev = {"Lease_ID": "L-CBP-01", "Event_ID": "FC", "Unit_ID": "EN10155", "Payment_Type": "MR",
          "Method": "RATIO_CURVE", "Basis": "FH", "Rate_Table_ID": "RT-V25-CURVE", "Rate_Start_Date": "2023-11-01",
          "Escalation_Pct": 3, "Escalation_Date": "2024-11-01", "Reimbursable": "Yes"}
    rh = [{"Lease_ID": "L-CBP-01", "Event_ID": "FC", "Unit_ID": "EN10155", "Effective_From": "2026-11-01",
           "Rate_Table_ID": "RT-V25-CURVE-B", "Basis": "FH", "Currency": "USD", "Reason": "Amendment"}]
    ds = _ds(Config=_cfg("2027-12-31"), Fleet=FLEET, Leases=[CBP], Lease_Events=[ev], Rate_Tables=CURVE + CURVE_B,
             Rate_History=rh, Historic_Utilization=hist)
    df = fe.run(ds, None)
    sep = _at(df, "MR_ACCRUAL", "2026-09-01")
    assert sep["rate"].iloc[0] == pytest.approx(117.856356, abs=1e-6) and sep["amount"].tolist() == [32497.71]
    mar = _at(df, "MR_ACCRUAL", "2027-03-01")
    assert mar["rate"].iloc[0] == pytest.approx(89.00) and mar["amount"].tolist() == [22250.00]
    dec = _at(df, "MR_ACCRUAL", "2027-12-01")
    assert dec["rate"].iloc[0] == pytest.approx(91.67) and dec["amount"].tolist() == [22917.50]


TRUEUP_TABLE = [{"Rate_Table_ID": "C", "Ratio": r, "Rate": v} for r, v in ((1.0, 320), (1.5, 280), (2.0, 250))]
E1 = {"Lease_ID": "L1", "Asset_Kind": "ENGINE", "Asset_ID": "E-1", "Leased_Owned": "Leased", "Currency": "USD",
      "Delivery_Date": "2025-01-01", "Redelivery_Date": "2026-06-30"}
TRUEUP_EV = {"Lease_ID": "L1", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "RATIO_CURVE", "Basis": "FH",
             "Rate_Table_ID": "C", "Rate_Start_Date": "2024-01-01", "Adjustment_Method": "ANNUAL_TRUE_UP",
             "Adjustment_Date": "2026-01-01", "Reimbursable": "No"}


def test_rh_example3_billed_provisional_and_true_up():
    hist = _hist("E-1", "2024-01-01", "2024-12-01", 320, 200) + _hist("E-1", "2025-01-01", "2026-06-01", 300, 2000 / 12)
    rh = [{"Lease_ID": "L1", "Event_ID": "PRSV", "Effective_From": "2025-01-01", "Rate": 275.00,
           "Reason": "True-up", "Source": "Invoice"}]
    ds = _ds(Config=_cfg("2026-06-30"), Historic_Utilization=hist, Rate_Tables=TRUEUP_TABLE, Leases=[E1],
             Lease_Events=[TRUEUP_EV], Rate_History=rh)
    df = fe.run(ds, None)
    acc = df[df["type"] == "MR_ACCRUAL"]
    y25 = acc[acc["month"].dt.year == 2025]
    assert (y25["amount"] == 82500.00).all() and round(y25["amount"].sum(), 2) == 990000.00
    adj = df[df["type"] == "ANNUAL_ADJUSTMENT"]
    assert adj["type"].tolist() == ["ANNUAL_ADJUSTMENT"] and adj["amount"].tolist() == [-46800.00]
    assert adj["month"].tolist() == [pd.Timestamp("2025-12-01")]          # last month of the year
    # the 275.00 row expired at 2025-12-31 → 2026 provisional = computed 262.00
    assert _at(df, "MR_ACCRUAL", "2026-02-01")["rate"].iloc[0] == pytest.approx(262.0)


def test_rh_rate_only_on_table_event_without_true_up_is_ignored():
    ev = {"Lease_ID": "L-CBP-01", "Event_ID": "FC", "Unit_ID": "EN10155", "Payment_Type": "MR",
          "Method": "RATIO_CURVE", "Basis": "FH", "Rate_Table_ID": "RT-V25-CURVE", "Rate_Start_Date": "2023-11-01",
          "Escalation_Pct": 3, "Escalation_Date": "2024-11-01"}
    rh = [{"Lease_ID": "L-CBP-01", "Event_ID": "FC", "Unit_ID": "EN10155", "Effective_From": "2026-01-01",
           "Rate": 100.00}]
    ds = _ds(Config=_cfg("2026-12-31"), Fleet=FLEET, Leases=[CBP], Lease_Events=[ev], Rate_Tables=CURVE,
             Rate_History=rh,
             Historic_Utilization=_hist("EN10155", "2026-09-01", "2026-09-01", 275.74, 186.54))
    res = fe.run_full(ds, None)
    assert _at(res.lines, "MR_ACCRUAL", "2026-09-01")["amount"].tolist() == [32497.71]
    assert any("needs Rate_Table_ID" in m for _, m in res.issues)


# ─────────────────────────── opening_balances_and_ledger.md ───────────────────────────

CBP_RENTLESS = {**CBP}
MT24 = {"Lease_ID": "L-CBP-01", "Event_ID": "24MT", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH",
        "Rate": 2100, "Rate_Start_Date": "2023-11-01", "Escalation_Pct": 3, "Escalation_Date": "2024-11-01",
        "Reimbursable": "Yes"}
LEDGER = [("2026-06-01", "Accrual", "INV-7006", 2227.89), ("2026-07-01", "Accrual", "INV-7007", 2227.89),
          ("2026-08-01", "Accrual", "INV-7008", 2228.00), ("2026-08-20", "Claim", "CLM-24-001", 40000.00),
          ("2026-09-15", "Reimbursement", "CLM-24-001", 40000.00), ("2026-09-20", "Payment", "PAY-7008", 2228.00),
          ("2026-10-01", "Accrual", "INV-7010", 2227.89)]


def _ledger_rows(rows, event="24MT"):
    return [{"Lease_ID": "L-CBP-01", "Event_ID": event, "Date": d, "Type": t, "Reference": r, "Amount": a,
             "Currency": "USD"} for d, t, r, a in rows]


def test_ob_example1_opening_balance_and_ledger():
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[CBP_RENTLESS], Lease_Events=[MT24],
             MR_Opening_Balances=[{"Lease_ID": "L-CBP-01", "Event_ID": "24MT", "As_Of_Date": "2026-06-30",
                                   "Balance": 61250.00, "Currency": "USD"}],
             MR_Ledger=_ledger_rows(LEDGER))
    res = fe.run_full(ds, None)
    df = res.lines
    bal = {m: _at(df, "MR_BALANCE", m)["amount"].iloc[-1] for m in
           ("2026-06-01", "2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01")}
    assert bal == {"2026-06-01": 61250.00, "2026-07-01": 63477.89, "2026-08-01": 25705.89,
                   "2026-09-01": 27933.78, "2026-10-01": 30161.67, "2026-11-01": 32456.40}
    assert _at(df, "MR_ACCRUAL", "2026-07-01")["tag"].tolist() == ["actual"]
    assert _at(df, "MR_ACCRUAL", "2026-08-01")["amount"].tolist() == [2228.00]
    assert _at(df, "MR_CLAIM", "2026-08-01")["amount"].tolist() == [-40000.00]
    sep = _at(df, "MR_ACCRUAL", "2026-09-01")
    assert sep["amount"].tolist() == [2227.89] and sep["tag"].tolist() == ["history"]
    nov = _at(df, "MR_ACCRUAL", "2026-11-01")
    assert nov["amount"].tolist() == [2294.73] and nov["tag"].tolist() == ["projected"]
    # cashflow_by_asset §7: history is computed from the reserve start; the June ledger accrual is
    # shown (invoiced) but sits inside the entered balance of 30 Jun (month end → nothing added after it)
    jun = _at(df, "MR_ACCRUAL", "2026-06-01")
    assert jun["amount"].tolist() == [2227.89] and jun["balance_after"].tolist() == [61250.00]
    assert _at(df, "MR_ACCRUAL", "2025-06-01")["amount"].tolist() == [2163.00]          # 2100 × 1.03
    assert not any("ledger gap" in m for _, m in res.issues)          # §8: no warning for estimate months
    assert any("on/before the opening" in m for _, m in res.issues)
    # without the ledger (what invoices reconcile against) Jul is computed
    comp = fe.run_full(ds, None, use_ledger=False).lines
    assert _at(comp, "MR_ACCRUAL", "2026-07-01")["tag"].tolist() == ["history"]


def test_ob_example2_cap_binding_in_projection():
    mt48 = {**MT24, "Event_ID": "48MT", "Rate": 3400, "Reimbursement_Cap": 150000}
    proj = _stub_proj([{"Date": pd.Timestamp("2027-01-20"), "Unit_ID": "TS-CBP", "Event_ID": "48MT"}])
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[CBP], Lease_Events=[mt48],
             MR_Opening_Balances=[{"Lease_ID": "L-CBP-01", "Event_ID": "48MT", "As_Of_Date": "2026-09-30",
                                   "Balance": 140000.00, "Currency": "USD"}])
    df = fe.run(ds, proj)
    assert _at(df, "MR_ACCRUAL", "2026-10-01")["amount"].tolist() == [3607.06]
    assert _at(df, "MR_BALANCE", "2026-10-01")["amount"].tolist() == [143607.06]
    assert _at(df, "MR_BALANCE", "2026-12-01")["amount"].tolist() == [151037.60]
    claim = _at(df, "MR_CLAIM", "2027-01-01")
    assert claim["amount"].tolist() == [-150000.00] and "4752.87" in claim["note"].iloc[0]
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [0.00]
    assert _at(df, "MR_ACCRUAL", "2027-02-01")["amount"].tolist() == [3715.27]


def test_ob_example3_mid_month_opening_balance():
    hist = _hist("APU2029", "2026-10-01", "2026-10-01", 124, 100)
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[APU], Lease_Periods=APU_PERIODS, Lease_Events=[APU_EV],
             Rate_History=APU_RH, Historic_Utilization=hist,
             MR_Opening_Balances=[{"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029",
                                   "As_Of_Date": "2026-10-14", "Balance": 41870.00, "Currency": "USD"}])
    df = fe.run(ds, None)
    oct_ = _at(df, "MR_ACCRUAL", "2026-10-01")
    # cashflow_by_asset §7 (mid-month entered balance): the October accrual keeps its full cash
    # (124 FH × 40.00), only the 17/31 after the 14th builds on the entered 41,870.00
    assert oct_["units"].iloc[0] == pytest.approx(124.0) and oct_["amount"].tolist() == [4960.00]
    assert oct_["balance_after"].tolist() == [44590.00]
    assert _at(df, "MR_BALANCE", "2026-10-01")["amount"].tolist() == [44590.00]


def test_c10_ledger_claim_exceeds_balance_and_c11_excluded():
    rows = LEDGER + [("2026-07-10", "Claim", "CLM-X", 90000.00)]
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[CBP], Lease_Events=[MT24],
             MR_Opening_Balances=[{"Lease_ID": "L-CBP-01", "Event_ID": "24MT", "As_Of_Date": "2026-06-30",
                                   "Balance": 61250.00, "Currency": "USD"},
                                  {"Lease_ID": "L-CBP-01", "Event_ID": "24MT", "As_Of_Date": "2026-05-31",
                                   "Balance": 99999.00, "Currency": "EUR"}],
             MR_Ledger=_ledger_rows(rows))
    res = fe.run_full(ds, None)
    c10 = [f for f in res.flags if f["code"] == "C10"]
    assert c10 and "CLM-X" in c10[0]["key"] and c10[0]["severity"] == "warning"
    assert _at(res.lines, "MR_BALANCE", "2026-07-01")["amount"].iloc[-1] == pytest.approx(63477.89 - 90000.00)
    assert _at(res.lines, "MR_BALANCE", "2026-06-01")["amount"].tolist() == [61250.00]   # EUR row excluded


def test_history_claim_from_event_history_unless_ledger():
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[CBP], Lease_Events=[MT24],
             Event_History=[{"Unit_ID": "TS-CBP", "Event_ID": "24MT", "Event_Date": "2025-03-10"}])
    df = fe.run(ds, None)
    claim = _at(df, "MR_CLAIM", "2025-03-01")
    assert len(claim) == 1 and claim["amount"].iloc[0] < 0
    assert _at(df, "MR_BALANCE", "2025-03-01")["amount"].tolist() == [0.00]


# ───────── reimbursement basis + lessor contribution (mr_accrual_and_claims.md) ─────────

def _cbp_run(params, cap=None):
    import json as _j
    ev = {**MT24, "Event_ID": "48MT", "Rate": 3400, "Reimbursement_Cap": cap, "Params": _j.dumps(params)}
    proj = _stub_proj([{"Date": pd.Timestamp("2027-01-20"), "Unit_ID": "TS-CBP", "Event_ID": "48MT"}])
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[CBP], Lease_Events=[ev],
             MR_Opening_Balances=[{"Lease_ID": "L-CBP-01", "Event_ID": "48MT", "As_Of_Date": "2026-09-30",
                                   "Balance": 140000.00, "Currency": "USD"}])
    res = fe.run_full(ds, proj)
    return res.lines, res.issues


def test_lesser_of_event_cost_keeps_the_rest_in_the_reserve():
    df, _ = _cbp_run({"reimbursement": "lesser_of_cost", "event_cost": 100000, "event_cost_escalation_pct": 0})
    claim = _at(df, "MR_CLAIM", "2027-01-01")
    assert claim["amount"].tolist() == [-100000.00] and "lesser of estimated event cost" in claim["note"].iloc[0]
    bal_before = round(-claim["amount"].iloc[0] + claim["balance_after"].iloc[0], 2)
    assert claim["balance_after"].iloc[0] == pytest.approx(bal_before - 100000, abs=0.01) and claim["balance_after"].iloc[0] > 50000
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].iloc[0] == pytest.approx(claim["balance_after"].iloc[0])


def test_full_reimbursement_unchanged_and_lesser_without_cost_warns():
    df, _ = _cbp_run({})
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [0.00]
    df, issues = _cbp_run({"reimbursement": "lesser_of_cost"})
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [0.00]
    assert any("no event cost is known" in m for _, m in issues)


def test_lessor_contribution_fixed_and_escalated():
    df, _ = _cbp_run({"reimbursement": "lesser_of_cost", "event_cost": 100000, "event_cost_escalation_pct": 0,
                      "lessor_contribution": 30000, "lessor_contribution_escalated": False})
    assert _at(df, "LESSOR_CONTRIBUTION", "2027-01-01")["amount"].tolist() == [-30000.00]
    assert _at(df, "MR_CLAIM", "2027-01-01")["amount"].tolist() == [-70000.00]          # reserve pays the rest of the cost
    df, _ = _cbp_run({"lessor_contribution": 30000})                                       # escalated like the rate
    lc = _at(df, "LESSOR_CONTRIBUTION", "2027-01-01")["amount"].iloc[0]
    f = fe._factor({"rate_start": pd.Timestamp(MT24.get("Rate_Start_Date") or CBP["Delivery_Date"]), "esc_date": None,
                    "esc_pct": float(MT24.get("Escalation_Pct") or 0), "esc_freq": MT24.get("Escalation_Frequency"), "params": {}},
                   {"delivery": pd.Timestamp(CBP["Delivery_Date"])}, pd.Timestamp("2027-01-01"))
    assert lc == pytest.approx(-30000 * f, abs=0.01)
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [0.00]              # full reimbursement


def test_mr_only_from_rate_start_and_with_utilisation():
    ev = {**MT24, "Rate_Start_Date": "2026-01-01"}
    hist = _hist("TS-CBP", "2026-03-01", "2026-05-01", 300, 150)
    df = fe.run(_ds(Config=_cfg("2026-10-14", without_util="No"), Leases=[CBP], Lease_Events=[ev], Historic_Utilization=hist), None)
    acc = df[df["type"] == "MR_ACCRUAL"]
    months = sorted(acc["month"].dt.strftime("%Y-%m").unique())
    # up to the status month: not from delivery, not without utilisation
    assert [m for m in months if m <= "2026-10"] == ["2026-03", "2026-04", "2026-05"]
    # after it MR runs to redelivery on the average of the last 12 months of actual utilisation (no projection)
    later = acc[acc["month"] > pd.Timestamp("2026-10-01")]
    assert not later.empty and (later["units"] > 0).all()                  # per-month rate: a month each
    assert all("average of the last 12 months" in n for n in later["note"])


def test_entered_claim_reduces_the_balance_and_replaces_the_computed_one():
    ev = {**MT24, "Event_ID": "48MT", "Rate": 3400}
    proj = _stub_proj([{"Date": pd.Timestamp("2027-01-20"), "Unit_ID": "TS-CBP", "Event_ID": "48MT"}])
    ob = [{"Lease_ID": "L-CBP-01", "Event_ID": "48MT", "As_Of_Date": "2026-09-30", "Balance": 140000.00, "Currency": "USD"}]
    led = [{"Lease_ID": "L-CBP-01", "Event_ID": "48MT", "Date": "2027-01-10", "Type": "Claim", "Reference": "C1", "Amount": 90000, "Currency": "USD"}]
    res = fe.run_full(_ds(Config=_cfg("2026-10-14"), Leases=[CBP], Lease_Events=[ev], MR_Opening_Balances=ob, MR_Ledger=led), proj)
    df = res.lines
    claims = _at(df, "MR_CLAIM", "2027-01-01")
    assert claims["amount"].tolist() == [-90000.00]                       # entered claim only, no computed one
    bal = _at(df, "MR_BALANCE", "2027-01-01")["amount"].iloc[0]
    assert bal > 60000                                                     # the rest stays in the reserve
    assert not any("ledger gap" in m for _, m in res.issues)


def test_row_with_matrix_and_applied_rate_is_split():
    from fleet_erp.financial.loader import load as _load
    ds = _ds(Config=_cfg("2026-10-14"), Leases=[CBP],
             Rate_Tables=[{"Rate_Table_ID": "T1", "Ratio": 1, "Rate": 100}],
             Rate_History=[{"Lease_ID": "L-CBP-01", "Event_ID": "X", "Effective_From": "2026-01-01", "Rate_Table_ID": "T1",
                            "Rate": 95, "Notes": "Applied rate"}])
    fm = _load(ds)
    rows = [r for r in fm.rate_history if r["event_id"] == "X"]
    assert {(r["rate"], r["rate_table_id"]) for r in rows} == {(None, "T1"), (95.0, "")}


def test_escalation_edited_for_one_year_reaches_the_forecast():
    """A per-year escalation (Params.escalation_schedule, as the Rates tab saves it) changes the
    MR accrual from that year on — the forecast and cash flow use the same row."""
    lease = {"Lease_ID": "L-ESC", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-ESC", "Leased_Owned": "Leased",
             "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD"}
    ev = {"Lease_ID": "L-ESC", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 10000,
          "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3.5, "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual"}

    def rate(params, m):
        ds = _ds(Config=_cfg("2025-01-31"), Leases=[lease], Lease_Events=[{**ev, "Params": params}])
        return _at(fe.run(ds, None), "MR_ACCRUAL", m)["rate"].iloc[0]
    assert rate(None, "2027-06-01") == pytest.approx(10000 * 1.035 ** 2)
    edited = '{"escalation_schedule": {"2027": 5.0}}'
    assert rate(edited, "2026-06-01") == pytest.approx(10350)                    # before: unchanged
    assert rate(edited, "2027-06-01") == pytest.approx(10350 * 1.05)             # that year: 5 %
    assert rate(edited, "2028-06-01") == pytest.approx(10350 * 1.05 * 1.035)     # after: default again


def test_rh_rate_charged_stays_flat_even_when_the_row_also_names_a_table():
    """Annual adjustment: the rate entered (e.g. 251.00 'Applied rate') is charged every month of the
    year, also when the Rate_History row carries a Rate_Table_ID; the table only drives the adjustment."""
    hist = _hist("E-1", "2024-01-01", "2024-12-01", 320, 200) + _hist("E-1", "2025-01-01", "2026-06-01", 300, 2000 / 12)
    rh = [{"Lease_ID": "L1", "Event_ID": "PRSV", "Effective_From": "2025-01-01", "Rate": 275.00,
           "Rate_Table_ID": TRUEUP_EV["Rate_Table_ID"], "Reason": "Contract", "Source": "Invoice"}]
    ds = _ds(Config=_cfg("2026-06-30"), Historic_Utilization=hist, Rate_Tables=TRUEUP_TABLE, Leases=[E1],
             Lease_Events=[TRUEUP_EV], Rate_History=rh)
    df = fe.run(ds, None)
    y25 = df[(df["type"] == "MR_ACCRUAL") & (df["month"].dt.year == 2025)]
    assert (y25["amount"] == 82500.00).all()


@pytest.mark.parametrize("table_id", ["NO-SUCH-TABLE", "C", ""])
def test_rate_charged_flat_when_its_row_names_a_missing_or_existing_table(table_id):
    """Lease 3714 PRSV case: Rate_History 'Applied rate' 251 with a Rate_Table_ID that may not exist —
    the 251.00 is charged every month until the next adjustment date."""
    ev = {**TRUEUP_EV, "Unit_ID": "E-1", "Rate_Start_Date": "2026-01-01", "Adjustment_Date": "2026-01-01"}
    lease = {**E1, "Redelivery_Date": "2028-12-31"}
    rh = [{"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": "E-1", "Effective_From": "2026-01-01", "Rate": 251,
           "Rate_Table_ID": table_id, "Notes": "Applied rate", "Reason": "Contract", "Source": "Invoice"}]
    hist = _hist("E-1", "2025-01-01", "2026-10-01", 250, 140)
    ds = _ds(Config=_cfg("2026-10-31"), Historic_Utilization=hist, Rate_Tables=TRUEUP_TABLE, Leases=[lease],
             Lease_Events=[ev], Rate_History=rh)
    df = fe.run(ds, None)
    acc = df[(df["type"] == "MR_ACCRUAL") & (df["month"].dt.year == 2026)]
    assert set(acc["rate"].round(2)) == {251.0}
