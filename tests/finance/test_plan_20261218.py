"""Plan 2026-12-18 step 1 — worked examples (docs/finance/unit_replacement_and_payment_type.md). All data
fictional.

§1 engine / APU replacement: a rate ends on the removal date (Rate_End_Date) and the installed unit's copy
is charged from the installation date (Charge_From_Date); balances stay, carry or close.
§2 Record_From: nothing before it; a balance dated on it is the opening balance.
§3 EOL ↔ MR by date; "EOL paid becomes MR reserve"."""
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from fleet_erp.financial import engine as fe
from fleet_erp.financial import invoice_control as ic
from fleet_erp.financial import replacement as R
from fleet_erp.ingestion.loader import Dataset


def _ds(**sheets):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _cfg(as_of, without_util="No"):
    return [{"Setting": "As_Of_Date", "Value": as_of}, {"Setting": "MR_Without_Utilisation", "Value": without_util}]


def _hist(unit, start, end, fh, fc):
    return [{"Tail": unit, "Year": m.year, "Month": m.month, "FHs": fh, "FCs": fc}
            for m in pd.date_range(start, end, freq="MS")]


def _at(df, typ, month, **flt):
    d = df[(df["type"] == typ) & (df["month"] == pd.Timestamp(month))]
    for k, v in flt.items():
        d = d[d[k].astype(str) == str(v)]
    return d


# ─────────────────────────── §1 replacement ───────────────────────────
# L-RPL-01 on TS-RPL (1 Jan 2026 – 31 Dec 2028). PRSV FLAT 100.00 per FH from 1 Jan 2026, 3 % on 1 Jan 2027.
# The aircraft flies 310 FH / 155 FC a month (Jan 2026 – Jun 2027, As_Of 30 Jun 2027). Engine E1 (LH) comes
# off on 14 Mar 2027, E2 goes on 15 Mar 2027 with the same rate.

RPL = {"Lease_ID": "L-RPL-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-RPL", "Leased_Owned": "Leased",
       "Delivery_Date": "2026-01-01", "Redelivery_Date": "2028-12-31", "Currency": "USD"}
PRSV = {"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 100.0,
        "Rate_Start_Date": "2026-01-01", "Escalation_Pct": 3.0, "Escalation_Date": "2027-01-01", "Reimbursable": "Yes"}


def _rpl(balances=None, ledger=None):
    return _ds(Config=_cfg("2027-06-30"), Leases=[RPL],
               Fleet=[{"Tail": "TS-RPL", "Aircraft_Family": "A320X", "LHENG_ESN": "E2", "RHENG_ESN": "E9"}],
               Components=[{"Component_ID": "E1", "Unit_Kind": "ENGINE", "Installed_On_Tail": None, "Position": None},
                           {"Component_ID": "E2", "Unit_Kind": "ENGINE", "Installed_On_Tail": "TS-RPL", "Position": "LH"}],
               Unit_Movements=[{"Unit_ID": "E1", "Tail": "TS-RPL", "Position": "LH", "Installed_Date": "2026-01-01",
                                "Removed_Date": "2027-03-14"},
                               {"Unit_ID": "E2", "Tail": "TS-RPL", "Position": "LH", "Installed_Date": "2027-03-15"}],
               Historic_Utilization=_hist("TS-RPL", "2026-01-01", "2027-06-01", 310, 155),
               Lease_Events=[{**PRSV, "Unit_ID": "E1", "Rate_End_Date": "2027-03-14"},
                             {**PRSV, "Unit_ID": "E2", "Charge_From_Date": "2027-03-15"}],
               MR_Opening_Balances=balances or [], MR_Ledger=ledger or [])


def test_r1_old_rate_ends_new_rate_continues_from_installation():
    df = fe.run(_rpl(), None)
    mar_e1 = _at(df, "MR_ACCRUAL", "2027-03-01", unit_id="E1")
    mar_e2 = _at(df, "MR_ACCRUAL", "2027-03-01", unit_id="E2")
    # 100.00 × 1.03 = 103.00 per FH; E1 14/31 × 310 = 140 FH, E2 17/31 × 310 = 170 FH
    assert mar_e1["rate"].iloc[0] == pytest.approx(103.0) and mar_e1["units"].iloc[0] == pytest.approx(140.0)
    assert mar_e1["amount"].tolist() == [14420.00]
    assert mar_e2["units"].iloc[0] == pytest.approx(170.0) and mar_e2["amount"].tolist() == [17510.00]
    assert _at(df, "MR_ACCRUAL", "2027-04-01", unit_id="E2")["amount"].tolist() == [31930.00]
    assert _at(df, "MR_ACCRUAL", "2027-04-01", unit_id="E1").empty                     # nothing after removal
    assert _at(df, "MR_ACCRUAL", "2027-02-01", unit_id="E2").empty                     # nothing before installation
    # E1: 2026 12 × 31,000.00 + Jan–Feb 2027 2 × 31,930.00 + Mar 14,420.00 = 450,280.00 — it stays with E1
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")["amount"].tolist() == [450280.00]
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E2")["amount"].tolist() == [17510.00]
    assert R.balance_month_end(df, "L-RPL-01", "PRSV", "E1", "2027-03-14") == 450280.00


def test_r2_carry_moves_the_balance_on_the_date():
    ob = [{"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E1", "As_Of_Date": "2027-03-14", "Balance": 0},
          {"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E2", "As_Of_Date": "2027-03-14", "Balance": 450280.00}]
    df = fe.run(_rpl(ob), None)
    # E2's 17,510.00 is charged after the 14th: all of it builds on the carried 450,280.00
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E2")["amount"].tolist() == [467790.00]
    assert _at(df, "MR_BALANCE", "2027-04-01", unit_id="E2")["amount"].tolist() == [499720.00]
    # E1's March MR (all on or before the 14th) is inside the entered 0.00
    assert _at(df, "MR_ACCRUAL", "2027-03-01", unit_id="E1")["amount"].tolist() == [14420.00]
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")["amount"].tolist() == [0.00]


def test_r3_close_pays_the_balance_out_once():
    led = [{"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E1", "Date": "2027-03-14", "Type": "Claim",
            "Reference": "CLOSE-E1-2027-03-14", "Amount": 450280.00}]
    ob = [{"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E1", "As_Of_Date": "2027-03-14", "Balance": 0}]
    df = fe.run(_rpl(ob, led), None)
    cl = _at(df, "MR_CLAIM", "2027-03-01", unit_id="E1")
    assert cl["amount"].tolist() == [-450280.00]                          # one cash line
    bal = _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")
    assert bal["amount"].tolist() == [0.00]
    assert "computed 0.00; difference 0.00" in bal["note"].iloc[0]


def test_r4_unit_back_on_the_lease_continues_its_own_rate_after_the_pause():
    # E1 comes back on 1 May 2027 (its rate reopened, 15 Mar – 30 Apr not charged)
    ds = _rpl()
    le = ds.sheets["Lease_Events"]
    le.loc[le["Unit_ID"] == "E1", "Rate_End_Date"] = None
    le.loc[le["Unit_ID"] == "E1", "Params"] = json.dumps({"paused": [{"from": "2027-03-15", "to": "2027-04-30"}]})
    le.loc[le["Unit_ID"] == "E2", "Rate_End_Date"] = "2027-04-30"
    ds.sheets["Unit_Movements"] = pd.DataFrame([
        {"Unit_ID": "E1", "Tail": "TS-RPL", "Position": "LH", "Installed_Date": "2026-01-01", "Removed_Date": "2027-03-14"},
        {"Unit_ID": "E2", "Tail": "TS-RPL", "Position": "LH", "Installed_Date": "2027-03-15", "Removed_Date": "2027-04-30"},
        {"Unit_ID": "E1", "Tail": "TS-RPL", "Position": "LH", "Installed_Date": "2027-05-01"}])
    df = fe.run(ds, None)
    assert _at(df, "MR_ACCRUAL", "2027-03-01", unit_id="E1")["amount"].tolist() == [14420.00]
    assert _at(df, "MR_ACCRUAL", "2027-04-01", unit_id="E1").empty
    assert _at(df, "MR_ACCRUAL", "2027-05-01", unit_id="E1")["amount"].tolist() == [31930.00]
    assert _at(df, "MR_BALANCE", "2027-05-01", unit_id="E1")["amount"].tolist() == [482210.00]   # 450,280 + 31,930
    assert _at(df, "MR_ACCRUAL", "2027-05-01", unit_id="E2").empty


def test_r5_movement_history_gives_the_flying_of_the_month():
    """E1 is no longer on any aircraft (Components blank): its months before the removal still fly with TS-RPL."""
    df = fe.run(_rpl(), None)
    jan26 = _at(df, "MR_ACCRUAL", "2026-01-01", unit_id="E1")
    assert jan26["units"].iloc[0] == pytest.approx(310.0) and jan26["amount"].tolist() == [31000.00]


# ─────────────────────────── §2 Record_From ───────────────────────────
# L-REC-01 on TS-REC, 1 Oct 2024 – 31 Oct 2030, rent 270,000.00, 2.5 % on 1 Oct 2025 (one implicit period);
# 6Y MONTH 2,000.00 from delivery. Record_From 15 Mar 2026, balance 50,000.00 entered on 15 Mar 2026.

REC = {"Lease_ID": "L-REC-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-REC", "Leased_Owned": "Leased",
       "Delivery_Date": "2024-10-01", "Redelivery_Date": "2030-10-31", "Currency": "USD", "Monthly_Rent": 270000,
       "Rent_Escalation_Pct": 2.5, "Rent_Escalation_Date": "2025-10-01", "Record_From": "2026-03-15"}
SIXY = {"Lease_ID": "L-REC-01", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 2000.0,
        "Rate_Start_Date": "2024-10-01", "Reimbursable": "Yes"}


def _rec(**extra):
    sheets = dict(Config=_cfg("2026-06-30", "Yes"), Leases=[REC], Fleet=[{"Tail": "TS-REC"}], Lease_Events=[SIXY],
                  MR_Opening_Balances=[{"Lease_ID": "L-REC-01", "Event_ID": "6Y", "As_Of_Date": "2026-03-15",
                                        "Balance": 50000.00}],
                  MR_Ledger=[{"Lease_ID": "L-REC-01", "Event_ID": "6Y", "Date": "2026-01-01", "Type": "Accrual",
                              "Reference": "INV-OLD", "Amount": 2000.00}])
    sheets.update(extra)
    return _ds(**sheets)


def test_rf1_nothing_before_record_from_and_the_opening_balance_on_it():
    res = fe.run_full(_rec(), None)
    df = res.lines
    assert pd.to_datetime(df["month"]).min() == pd.Timestamp("2026-03-01")
    # rent: k = 1 (1 Oct 2025) → 276,750.00 × 17/31 = 151,766.13; April 276,750.00
    assert _at(df, "RENT", "2026-03-01")["amount"].tolist() == [151766.13]
    assert _at(df, "RENT", "2026-04-01")["amount"].tolist() == [276750.00]
    # MR from the 15th: 2,000.00 × 17/31 = 1,096.77 on top of the 50,000.00 opening balance
    assert _at(df, "MR_ACCRUAL", "2026-03-01")["amount"].tolist() == [1096.77]
    b = _at(df, "MR_BALANCE", "2026-03-01")
    assert b["amount"].tolist() == [51096.77] and "(record start)" in b["note"].iloc[0]
    assert _at(df, "MR_BALANCE", "2026-04-01")["amount"].tolist() == [53096.77]
    assert any("before Record_From" in m for _l, m in res.issues)            # the January ledger row is not recorded


def test_rf2_without_record_from_everything_from_delivery():
    df = fe.run(_rec(Leases=[{**REC, "Record_From": None}]), None)
    assert pd.to_datetime(df["month"]).min() == pd.Timestamp("2024-10-01")


def test_rf3_invoice_checks_start_at_record_from():
    c = ic.Control(_rec(), None, "L-REC-01")
    assert c.ok and c.months()[0] == pd.Timestamp("2026-03-01")


# ─────────────────────────── §3 EOL ↔ MR ───────────────────────────
# L-EOL-01 on TS-EOL (1 Jan 2025 – 31 Dec 2029), engine E7 PRSV, FLAT 50.00 per FH, delivery condition
# 2,000 FH since the last shop visit, ONE_WAY. E7 flies 310 FH / 155 FC a month; its condition (FH since the
# last shop visit) is 9,500 at 31 Dec 2026 and grows 310 a month.

EOL_L = {"Lease_ID": "L-EOL-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-EOL", "Leased_Owned": "Leased",
         "Delivery_Date": "2025-01-01", "Redelivery_Date": "2029-12-31", "Currency": "USD"}


def _eol_rate(ptype, params):
    return {"Lease_ID": "L-EOL-01", "Event_ID": "PRSV", "Unit_ID": "E7", "Payment_Type": ptype, "Method": "FLAT",
            "Basis": "FH", "Rate": 50.0, "Rate_Start_Date": "2025-01-01", "Delivery_Condition": 2000,
            "EOL_Direction": "ONE_WAY", "Reimbursable": "Yes", "Params": json.dumps(params)}


def _eol_proj(as_of):
    dates = list(pd.date_range(as_of, "2030-12-31", freq="ME"))
    base = pd.Timestamp("2026-12-31")
    series = [9500 + 310 * ((d.year - base.year) * 12 + d.month - base.month) for d in dates]
    ev = pd.DataFrame(columns=["Date", "Unit_ID", "Event_ID", "Trigger"])
    return SimpleNamespace(events=ev, dates=dates,
                           unit_series=[{"unit_id": "E7", "event_id": "PRSV", "tail": "TS-EOL", "driver": "FH",
                                         "series": series}])


def _eol(as_of, ptype, params, hist=None):
    return _ds(Config=_cfg(as_of), Leases=[EOL_L], Fleet=[{"Tail": "TS-EOL", "LHENG_ESN": "E7"}],
               Utilization=[{"Unit_ID": "E7", "Annual_FH": 3720, "Annual_FC": 1860}],
               Historic_Utilization=hist or [], Lease_Events=[_eol_rate(ptype, params)])


def test_e1_eol_to_mr_settled_at_the_change_and_added_to_the_reserve():
    p = {"type_change_date": "2027-01-01", "type_change_to": "MR", "eol_to_reserve": True}
    df = fe.run(_eol("2026-10-31", "EOL", p), _eol_proj("2026-10-31"))
    eol = _at(df, "EOL_COMP", "2027-01-01")
    # condition at 31 Dec 2026 9,500 − 2,000 = 7,500 FH × 50.00 = 375,000.00, paid on 1 Jan 2027 into the reserve
    assert eol["amount"].tolist() == [375000.00] and eol["balance_after"].iloc[0] == pytest.approx(375000.00 + 15500.00)
    # MR from 1 Jan 2027: 310 FH × 50.00 = 15,500.00 a month
    assert _at(df, "MR_ACCRUAL", "2027-01-01")["amount"].tolist() == [15500.00]
    assert _at(df, "MR_ACCRUAL", "2026-12-01").empty
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [390500.00]
    assert _at(df, "MR_BALANCE", "2027-02-01")["amount"].tolist() == [406000.00]


def test_e2_eol_to_mr_switch_off_is_a_one_off_cash_item():
    p = {"type_change_date": "2027-01-01", "type_change_to": "MR"}
    df = fe.run(_eol("2026-10-31", "EOL", p), _eol_proj("2026-10-31"))
    eol = _at(df, "EOL_COMP", "2027-01-01")
    assert eol["amount"].tolist() == [375000.00] and pd.isna(eol["balance_after"].iloc[0])
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [15500.00]


def test_e3_eol_paid_entered_goes_to_the_reserve_on_its_date():
    p = {"type_change_date": "2027-01-01", "type_change_to": "MR", "eol_to_reserve": "yes",
         "eol_paid_amount": 375000.00, "eol_paid_date": "2027-01-15"}
    df = fe.run(_eol("2027-03-31", "EOL", p, _hist("E7", "2027-01-01", "2027-03-01", 310, 155)), None)
    eol = _at(df, "EOL_COMP", "2027-01-01")
    assert eol["amount"].tolist() == [375000.00] and eol["tag"].iloc[0] == "actual"
    assert [round(x, 2) for x in (_at(df, "MR_BALANCE", m)["amount"].iloc[0] for m in ("2027-01-01", "2027-02-01", "2027-03-01"))] \
        == [390500.00, 406000.00, 421500.00]


def test_e4_mr_to_eol_compensates_only_the_flying_after_the_change():
    p = {"type_change_date": "2027-01-01", "type_change_to": "EOL"}
    df = fe.run(_eol("2026-12-31", "MR", p, _hist("E7", "2026-10-01", "2026-12-01", 310, 155)), _eol_proj("2026-12-31"))
    assert _at(df, "MR_ACCRUAL", "2026-12-01")["amount"].tolist() == [15500.00]
    assert _at(df, "MR_ACCRUAL", "2027-01-01").empty                                     # MR stops
    assert _at(df, "MR_BALANCE", "2026-12-01")["amount"].tolist() == [46500.00]
    eol = _at(df, "EOL_COMP", "2029-12-01")
    # at return 20,660 FH; 36 months × 310 = 11,160 FH since the change → 11,160 × 50.00 = 558,000.00
    # (the whole condition 18,660 FH would be 933,000.00: the MR paid before the change already covers it)
    assert eol["units"].iloc[0] == pytest.approx(11160.0) and eol["amount"].tolist() == [558000.00]
    assert "since the change" in eol["note"].iloc[0]


def test_e5_invoice_rates_follow_the_payment_type():
    p = {"type_change_date": "2027-01-01", "type_change_to": "MR"}
    ds = _eol("2026-10-31", "EOL", p)
    labels = lambda m: {c["rate_label"] for c in ic.global_candidates(ds, m)}         # noqa: E731
    assert not any(x.startswith("PRSV") for x in labels("2026-12-01"))
    assert any(x.startswith("PRSV") for x in labels("2027-02-01"))
    fm = fe.load_model(ds)
    lev = fm.lease_events[0]
    assert fe.is_mr_rate(lev) and fe.mr_window(lev) == (pd.Timestamp("2027-01-01"), None)
    assert fe.eol_settlement(lev, fm.leases[0]) == ("change", pd.Timestamp("2027-01-01"))
