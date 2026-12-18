"""Cash flow by asset — docs/finance/specs/cashflow_by_asset.md worked examples (§5 T1, §6 G1/G2,
§7 B1, §8 B2) and the §10 consistency test. All names, serials and numbers are fictional."""
import io
import json
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main
from fleet_erp import consistency
from fleet_erp.financial import cashflow_asset as ca
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.technical import engine as tech

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# ─────────────────────────── fixture of T1 (spec §5) ───────────────────────────

PRSV = {"Lease_ID": "L-EXA", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 120.00,
        "Unit_ID": "900111", "Rate_Start_Date": "2026-01-01", "Reimbursable": "Yes",
        "Params": json.dumps({"reimbursement": "lesser_of_cost"})}
LLP = {"Lease_ID": "L-EXA", "Event_ID": "LLP", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FC", "Rate": 85.50,
       "Unit_ID": "900111", "Rate_Start_Date": "2026-01-01", "Reimbursable": "Yes"}
EC_B = {"Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Event_ID": "PRSV", "Cost": 5000000, "Currency": "USD",
        "Cost_Year": 2025, "Escalation_Pct": 4.0, "Active_From_Year": 2025}


def _ob(event, date, bal):
    return {"Lease_ID": "L-EXA", "Event_ID": event, "Unit_ID": "900111", "As_Of_Date": date, "Balance": bal,
            "Currency": "USD"}


def _t1_sheets(**over):
    sh = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}],
          "Fleet": [{"Tail": "TS-EXA", "Aircraft_Family": "A320X", "MSN": 9001, "LHENG_ESN": "900111",
                     "RHENG_ESN": "900222", "APU_SN": "7001"}],
          "Components": [{"Component_ID": "900111", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4"}],
          "Leases": [{"Lease_ID": "L-EXA", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-EXA", "Leased_Owned": "Leased",
                      "Delivery_Date": "2026-01-01", "Redelivery_Date": "2029-12-31", "Currency": "USD",
                      "Monthly_Rent": 300000}],
          "Utilization": [{"Unit_ID": "TS-EXA", "Annual_FH": 3720, "Annual_FC": 1860}],
          "Lease_Events": [PRSV],
          "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Event_ID": "PRSV", "Driver": "FH",
                      "TAT_Days": 60},
                     {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "12Y", "Driver": "CALENDAR_MONTHS",
                      "TAT_Days": 60},
                     {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "6Y", "Driver": "CALENDAR_MONTHS"}],
          "Event_Costs": [EC_B],
          "Unit_Status": [{"Unit_ID": "900111", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 20000.0,
                           "TSN": 45820.0, "CSN": 22915}],
          "MR_Opening_Balances": [_ob("PRSV", "2027-02-28", 1500000.00)]}
    sh.update(over)
    return sh


def _ds(sheets):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _proj(events=()):
    cols = ["Date", "Unit_ID", "Unit_Kind", "Unit_Type", "Tail", "Event_ID", "Event", "TAT_Days", "Return_Date", "Trigger",
            "Est_Cost"]
    ev = pd.DataFrame(list(events), columns=cols)
    return SimpleNamespace(events=ev, unit_series=[], dates=list(pd.date_range("2026-11-30", "2030-12-31", freq="ME")))


PRSV_VISIT = {"Date": pd.Timestamp("2027-03-15"), "Unit_ID": "900111", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4",
              "Tail": "TS-EXA", "Event_ID": "PRSV", "Event": "PRSV", "TAT_Days": 60,
              "Return_Date": pd.Timestamp("2027-05-14"), "Trigger": "LIMIT"}


def _cf(sheets, events=(PRSV_VISIT,), mode="combined", **kw):
    return ca.cashflow_by_asset(_ds(sheets), _proj(events), kw.pop("asset", "TS-EXA"), mode=mode, **kw)


def _l(out, month, typ, label=None):
    return [x for x in out["lines"] if x["month"] == month and x["line_type"] == typ
            and (label is None or x["rate_label"] == label)]


def _one(out, month, typ, label=None):
    got = _l(out, month, typ, label)
    assert len(got) == 1, (month, typ, label, got)
    return got[0]


def _tot(out, month):
    return next(t for t in out["totals"] if t["month"] == month)


# ─────────────────────────── T1: PRSV, 60-day TAT, 15 March 2027 ───────────────────────────

def test_prsv_60_day_tat_from_15_march():
    out = _cf(_t1_sheets())
    lab = "PRSV · LH 900111"
    want = {"2027-03-01": (140.0, 16800.00, 1516800.00, 17), "2027-04-01": (0.0, 0.00, 1516800.00, 30),
            "2027-05-01": (180.0, 21600.00, 1538400.00, 13), "2027-06-01": (310.0, 37200.00, 37200.00, 0)}
    for m, (q, amt, bal, days) in want.items():
        a = _one(out, m, "MR_ACCRUAL", lab)
        assert (a["quantity"], a["rate"], a["amount"], a["in_shop_days"]) == (q, 120.0, amt, days), m
        assert ("in_shop" in a["flags"]) == (days > 0) and a["source"] == "projected"
        if m != "2027-05-01":
            assert a["balance_after"] == bal, m
        assert _one(out, m, "RENT")["amount"] == 300000.00
    cost = _one(out, "2027-03-01", "EVENT_COST")
    assert (cost["amount"], cost["in_shop_days"], cost["rate_label"], cost["source"]) == (5408000.00, 60, lab, "projected")
    assert cost["visit_id"] == "900111|2027-03-15" and cost["quantity"] is None
    claim = _one(out, "2027-05-01", "MR_CLAIM")
    assert (claim["amount"], claim["balance_after"], claim["visit_id"]) == (-1538400.00, 0.00, "900111|2027-03-15")
    assert _one(out, "2027-06-01", "MR_BALANCE", lab)["amount"] == 37200.00
    assert [_tot(out, m)["total"] for m in ("2027-03-01", "2027-04-01", "2027-05-01", "2027-06-01")] == \
        [5724800.00, 300000.00, -1216800.00, 337200.00]
    t = _tot(out, "2027-03-01")
    assert t == {"month": "2027-03-01", "currency": "USD", "rent": 300000.00, "mr": 16800.00, "eol": 0.00,
                 "event_costs": 5408000.00, "claims": 0.00, "closed": 0.00, "own_share": 5408000.00, "total": 5724800.00}
    feb = _one(out, "2027-02-01", "MR_BALANCE", lab)
    assert feb["amount"] == 1500000.00 and "balance_entered" in feb["flags"]
    (v,) = out["visits"]
    assert v == {"visit_id": "900111|2027-03-15", "unit_id": "900111", "serial": "900111", "event_ids": ["PRSV"],
                 "start": "2027-03-15", "tat_days": 60, "return": "2027-05-14", "visit_month": "2027-03-01",
                 "return_month": "2027-05-01", "claim_month": "2027-05-01", "claim_date": "2027-05-14",
                 "cost": 5408000.00,
                 "claim": -1538400.00, "lessor_contribution": 0.00, "own_share": 3869600.00, "currency": "USD",
                 "source": "projected", "flags": []}
    assert out["status_month"] == "2026-11-01" and out["kind"] == "AIRCRAFT" and out["mode"] == "combined"


def test_prsv_60_day_tat_from_15_march_lease_cost():
    lev = {**PRSV, "Params": json.dumps({"reimbursement": "lesser_of_cost", "event_cost": 5200000,
                                         "event_cost_date": "2026-07-01", "event_cost_escalation_pct": 3.0})}
    out = _cf(_t1_sheets(Lease_Events=[lev]))
    assert _one(out, "2027-03-01", "EVENT_COST")["amount"] == 5200000.00
    assert _one(out, "2027-05-01", "MR_CLAIM")["amount"] == -1538400.00
    assert out["visits"][0]["own_share"] == 3661600.00
    assert "lease event cost" in _one(out, "2027-03-01", "EVENT_COST")["note"]


def test_prsv_60_day_tat_from_15_march_back_after_redelivery():
    sh = _t1_sheets()
    sh["Leases"] = [{**sh["Leases"][0], "Redelivery_Date": "2027-04-30"}]
    out = _cf(sh)
    assert _one(out, "2027-03-01", "MR_ACCRUAL")["amount"] == 16800.00
    apr = _one(out, "2027-04-01", "MR_ACCRUAL")
    assert apr["amount"] == 0.00 and _one(out, "2027-04-01", "RENT")["amount"] == 300000.00
    claim = _one(out, "2027-04-01", "MR_CLAIM")
    assert claim["amount"] == -1516800.00 and claim["balance_after"] == 0.00
    assert "claimed_at_redelivery" in claim["flags"]
    assert not [x for x in out["lines"] if x["month"] >= "2027-05-01"]
    v = out["visits"][0]
    assert v["own_share"] == 3891200.00 and v["claim_month"] == "2027-04-01" and "claimed_at_redelivery" in v["flags"]


def test_airframe_visit_grounds_the_engines():
    sh = _t1_sheets(Lease_Events=[PRSV, {"Lease_ID": "L-EXA", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT",
                                         "Basis": "MONTH", "Rate": 10000.00, "Rate_Start_Date": "2026-01-01"}])
    af = {**PRSV_VISIT, "Unit_ID": "TS-EXA", "Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "12Y",
          "Event": "12Y"}
    out = _cf(sh, events=[af])
    prsv = [_one(out, m, "MR_ACCRUAL", "PRSV · LH 900111")["amount"] for m in ("2027-03-01", "2027-04-01", "2027-05-01")]
    assert prsv == [16800.00, 0.00, 21600.00]
    assert not [x for x in out["lines"] if x["line_type"] == "MR_CLAIM"]
    assert [_one(out, m, "MR_ACCRUAL", "6Y")["amount"] for m in ("2027-03-01", "2027-04-01", "2027-05-01")] == [10000.00] * 3
    assert [_one(out, m, "RENT")["amount"] for m in ("2027-03-01", "2027-04-01", "2027-05-01")] == [300000.00] * 3
    # the 12Y has neither a rate nor a cost: skipped quietly, its downtime still counts
    assert {"unit_id": "TS-EXA", "event_id": "12Y", "reason": "no rate or cost"} in out["skipped"]
    assert not out["visits"]


# ─────────────────────────── G1 / G2: Gap in the status month ───────────────────────────

def _g_sheets(tsn=45820.0, csn=22915):
    hu = [{"Tail": "900111", "Year": 2026, "Month": 9, "FHs": 310.0, "FCs": 155, "TSN": 45050.0, "CSN": 22530},
          {"Tail": "900111", "Year": 2026, "Month": 10, "FHs": 310.0, "FCs": 155},
          {"Tail": "900111", "Year": 2026, "Month": 11, "FHs": 300.0, "FCs": 150}]
    return _t1_sheets(Lease_Events=[PRSV, LLP], Historic_Utilization=hu,
                      Unit_Status=[{"Unit_ID": "900111", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 20000.0,
                                    "TSN": tsn, "CSN": csn}],
                      MR_Opening_Balances=[_ob("PRSV", "2026-10-31", 800000.00), _ob("LLP", "2026-10-31", 400000.00)])


def test_positive_gap_one_line_in_status_month():
    out = _cf(_g_sheets(), events=())
    p, l = "PRSV · LH 900111", "LLP · LH 900111"
    a = _one(out, "2026-11-01", "MR_ACCRUAL", p)
    assert (a["quantity"], a["rate"], a["amount"], a["balance_after"], a["source"]) == (300.0, 120.0, 36000.00, 836000.00, "estimate")
    g = _one(out, "2026-11-01", "GAP", p)
    assert (g["quantity"], g["rate"], g["amount"], g["balance_after"], g["source"]) == (160.0, 120.0, 19200.00, 855200.00, "estimate")
    a = _one(out, "2026-11-01", "MR_ACCRUAL", l)
    assert (a["quantity"], a["amount"], a["balance_after"]) == (150.0, 12825.00, 412825.00)
    g = _one(out, "2026-11-01", "GAP", l)
    assert (g["quantity"], g["rate"], g["amount"], g["balance_after"]) == (80.0, 85.5, 6840.00, 419665.00)
    assert _one(out, "2026-12-01", "MR_ACCRUAL", p)["balance_after"] == 892400.00
    dl = _one(out, "2026-12-01", "MR_ACCRUAL", l)
    assert (dl["amount"], dl["balance_after"], dl["source"]) == (13252.50, 432917.50, "projected")
    assert _tot(out, "2026-11-01")["mr"] == 36000.00 + 19200.00 + 12825.00 + 6840.00
    # a Gap is a Combined line only: Performed / Projection have none, Projection opens from history
    perf = _cf(_g_sheets(), events=(), mode="performed")
    assert not [x for x in perf["lines"] if x["line_type"] == "GAP"]
    assert _one(perf, "2026-11-01", "MR_BALANCE", p)["amount"] == 836000.00
    proj = _cf(_g_sheets(), events=(), mode="projection")
    assert not [x for x in proj["lines"] if x["month"] <= "2026-11-01"]
    assert _one(proj, "2026-12-01", "MR_ACCRUAL", p)["balance_after"] == 873200.00   # 836,000 + 37,200, no Gap


def test_negative_gap_flag_only():
    out = _cf(_g_sheets(tsn=45600.0, csn=22835), events=())
    assert not [x for x in out["lines"] if x["line_type"] == "GAP"]
    a = _one(out, "2026-11-01", "MR_ACCRUAL", "PRSV · LH 900111")
    assert "gap_negative" in a["flags"]
    assert "status TSN 45,600.0 is 60.0 FH below 45,660.0 — not credited" in a["note"]
    assert a["balance_after"] == 836000.00
    b = _one(out, "2026-11-01", "MR_ACCRUAL", "LLP · LH 900111")
    assert b["balance_after"] == 412825.00 and "gap_negative" not in b["flags"]


# ─────────────────────────── B1: entered balances reset the running balance ───────────────────────────

def _b_sheets(obs, **over):
    hu = [{"Tail": "TS-EXA", "Year": 2026, "Month": m, "FHs": 310.0, "FCs": 155} for m in range(1, 12)]
    return _t1_sheets(Historic_Utilization=hu, MR_Opening_Balances=obs, **over)


def _bal(out, month, label="PRSV · LH 900111"):
    return _one(out, month, "MR_BALANCE", label)["amount"]


def test_entered_balance_resets_also_after_as_of():
    out = _cf(_b_sheets([_ob("PRSV", "2026-08-31", 1000000.00), _ob("PRSV", "2027-01-31", 1200000.00)]), events=())
    assert _bal(out, "2026-07-01") == 260400.00                                  # 7 × 37,200
    aug = _one(out, "2026-08-01", "MR_BALANCE", "PRSV · LH 900111")
    assert aug["amount"] == 1000000.00 and "balance_entered" in aug["flags"]
    assert aug["note"] == "entered 1,000,000.00 on 31 Aug 2026; our figure 297,600.00; difference 702,400.00"
    assert [_bal(out, m) for m in ("2026-09-01", "2026-10-01", "2026-11-01", "2026-12-01")] == \
        [1037200.00, 1074400.00, 1111600.00, 1148800.00]
    jan = _one(out, "2027-01-01", "MR_BALANCE", "PRSV · LH 900111")
    assert jan["amount"] == 1200000.00 and "our figure 1,186,000.00" in jan["note"] and "difference 14,000.00" in jan["note"]
    assert _bal(out, "2027-02-01") == 1237200.00
    assert "gap_unknown" in _one(out, "2026-11-01", "MR_ACCRUAL")["flags"]       # no TSN in the history rows


def test_entered_balance_mid_month():
    out = _cf(_b_sheets([_ob("PRSV", "2026-08-31", 1000000.00), _ob("PRSV", "2027-02-15", 1250000.00)]), events=())
    assert _bal(out, "2027-01-01") == 1186000.00
    feb = _one(out, "2027-02-01", "MR_ACCRUAL")
    assert feb["amount"] == 37200.00 and feb["balance_after"] == 1267271.43
    assert "balance_entered" in _one(out, "2027-02-01", "MR_BALANCE")["flags"]
    assert _bal(out, "2027-03-01") == 1304471.43


# ─────────────────────────── B2: approved invoice amounts replace the estimate ───────────────────────────

def _inv(approved="Yes"):
    return [{"Doc_ID": "D-1", "Invoice_No": "INV-0007", "Line_No": 1, "Lease_ID": "L-EXA", "Year": 2026, "Month": 10,
             "Line_Type": "Rent", "Amount": 300000.00, "Currency": "USD", "Approved": approved},
            {"Doc_ID": "D-1", "Invoice_No": "INV-0007", "Line_No": 2, "Lease_ID": "L-EXA", "Event_ID": "PRSV",
             "Unit_ID": "900111", "Year": 2026, "Month": 10, "Line_Type": "MR", "Quantity": 315.0, "Rate": 120.00,
             "Amount": 37800.00, "Currency": "USD", "Approved": approved}]


B1_OBS = [_ob("PRSV", "2026-08-31", 1000000.00), _ob("PRSV", "2027-01-31", 1200000.00)]


def test_approved_invoice_replaces_the_estimate():
    out = _cf(_b_sheets(B1_OBS, Invoice_Lines=_inv()), events=())
    rent = _one(out, "2026-10-01", "RENT")
    assert (rent["amount"], rent["source"], rent["estimate_amount"]) == (300000.00, "invoiced", None)
    mr = _one(out, "2026-10-01", "MR_ACCRUAL")
    assert (mr["quantity"], mr["rate"], mr["amount"], mr["source"], mr["estimate_amount"]) == \
        (310.0, 120.0, 37800.00, "invoiced", 37200.00)
    assert "invoice_difference" in mr["flags"]
    assert [_bal(out, m) for m in ("2026-10-01", "2026-11-01", "2026-12-01", "2027-01-01", "2027-02-01")] == \
        [1075000.00, 1112200.00, 1149400.00, 1200000.00, 1237200.00]
    assert "our figure 1,186,600.00" in _one(out, "2027-01-01", "MR_BALANCE")["note"]
    assert _one(out, "2026-10-01", "MR_ACCRUAL")["note"] == "Approved invoice INV-0007 line 2"
    assert rent["note"] == "Approved invoice INV-0007 line 1"
    assert _one(out, "2026-09-01", "MR_ACCRUAL")["source"] == "estimate"        # other months stay estimates
    # the same row already posted to MR_Ledger by the approval: no double posting
    led = [{"Lease_ID": "L-EXA", "Event_ID": "PRSV", "Unit_ID": "900111", "Date": "2026-10-01", "Type": "Accrual",
            "Reference": "INV-0007/2", "Amount": 37800.00, "Currency": "USD"}]
    out2 = _cf(_b_sheets(B1_OBS, Invoice_Lines=_inv(), MR_Ledger=led), events=())
    assert [x["amount"] for x in _l(out2, "2026-10-01", "MR_ACCRUAL")] == [37800.00]
    assert _bal(out2, "2026-11-01") == 1112200.00
    # rejected → the estimate stays, balances as B1
    rej = _cf(_b_sheets(B1_OBS, Invoice_Lines=_inv("No")), events=())
    mr = _one(rej, "2026-10-01", "MR_ACCRUAL")
    assert (mr["amount"], mr["source"], mr["estimate_amount"]) == (37200.00, "estimate", None)
    assert _one(rej, "2026-10-01", "RENT")["source"] == "estimate"
    assert _bal(rej, "2026-10-01") == 1074400.00


def test_difference_flag_threshold():
    from fleet_erp.financial.engine import flag_difference
    assert not flag_difference(1.00, 0.00) and flag_difference(1.01, 0.00)
    assert not flag_difference(37386.00, 37200.00) and flag_difference(37386.01, 37200.00)   # 0.5 % = 186.00


# ─────────────────────────── filters, inclusion, engine / APU selection ───────────────────────────

def test_window_and_hidden_rates_never_change_amounts():
    full = _cf(_t1_sheets())
    part = _cf(_t1_sheets(), frm="2027-04", to="2027-05", rates="PRSV · LH 900111")
    assert {x["month"] for x in part["lines"]} == {"2027-04-01", "2027-05-01"}
    assert {x["rate_label"] for x in part["lines"]} == {"PRSV · LH 900111"}
    key = lambda x: (x["month"], x["line_type"], x["rate_label"])
    fm = {key(x): (x["amount"], x["balance_after"]) for x in full["lines"]}
    assert all(fm[key(x)] == (x["amount"], x["balance_after"]) for x in part["lines"])
    # month totals cover every rate, also the hidden Rent (review P1-7): the same as without the filter
    assert _tot(part, "2027-05-01") == _tot(full, "2027-05-01") == {
        "month": "2027-05-01", "currency": "USD", "rent": 300000.00, "mr": 21600.00, "eol": 0.00, "event_costs": 0.00,
        "claims": -1538400.00, "closed": 0.00, "own_share": -1538400.00, "total": -1216800.00}
    assert part["hidden_rates"] == ["Rent"] and full["hidden_rates"] == []
    assert [v["visit_id"] for v in part["visits"]] == ["900111|2027-03-15"]       # returns inside the window


def test_engine_shows_its_own_rates_and_missing_status_is_named():
    sh = _t1_sheets(Lease_Events=[PRSV, {**PRSV, "Unit_ID": "900222"}],
                    Components=[{"Component_ID": "900111", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4"},
                                {"Component_ID": "900222", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4"}])
    eng = _cf(sh, asset="900111", kind="ENGINE")
    assert eng["kind"] == "ENGINE" and {x["rate_label"] for x in eng["lines"]} == {"PRSV · LH 900111"}
    air = _cf(sh)
    assert {"Rent", "PRSV · LH 900111", "PRSV · RH 900222"} <= {x["rate_label"] for x in air["lines"]}
    assert air["missing_status"] == [{"unit_id": "900222", "serial": "900222", "unit_kind": "ENGINE",
                                      "event_ids": ["PRSV"],
                                      "text": "ESN 900222: no current status for PRSV — shop visits not projected.",
                                      "details": [{"event_ids": ["PRSV"], "reason": "no_status",
                                                   "text": "ESN 900222: no current status for PRSV — shop visits "
                                                           "not projected."}]}]
    assert _cf(sh, mode="performed")["missing_status"] == []
    # accrual still computed for the engine without status
    assert _one(air, "2027-03-01", "MR_ACCRUAL", "PRSV · RH 900222")["amount"] == 37200.00
    assert ca.cashflow_by_asset(_ds(sh), _proj(), "NOPE")["lines"] == []


def test_performed_mode_uses_recorded_visits_claimed_at_their_return():
    hu = [{"Tail": "TS-EXA", "Year": 2026, "Month": m, "FHs": 310.0, "FCs": 155} for m in range(1, 12)]
    eh = [{"Unit_ID": "900111", "Event_ID": "PRSV", "Event_Date": "2026-06-20", "Cost": 1000000.00, "Currency": "USD"}]
    out = _cf(_t1_sheets(Historic_Utilization=hu, Event_History=eh, MR_Opening_Balances=[]), events=(), mode="performed")
    cost = _one(out, "2026-06-01", "EVENT_COST")
    assert (cost["amount"], cost["source"], cost["in_shop_days"]) == (1000000.00, "actual_visit", 60)
    claim = _one(out, "2026-08-01", "MR_CLAIM")                   # 20 Jun + 60 days = 19 Aug (§13a)
    # the engine flies with TS-EXA (inherited history): its shop days are off (review P1-3)
    # Jun 19/30 × 310 = 196.333 FH × 120 = 23,560.00; Jul 0; Aug 13/31 × 310 = 130 FH = 15,600.00
    jun, jul, aug = (_one(out, f"2026-{m}-01", "MR_ACCRUAL") for m in ("06", "07", "08"))
    assert (round(jun["quantity"], 3), jun["amount"], jun["in_shop_days"]) == (196.333, 23560.00, 11)
    assert (jul["quantity"], jul["amount"], jul["in_shop_days"]) == (0.0, 0.00, 31)
    assert (aug["quantity"], aug["amount"], aug["in_shop_days"]) == (130.0, 15600.00, 18)
    assert _one(out, "2026-05-01", "MR_ACCRUAL")["amount"] == 37200.00
    assert claim["amount"] == -(5 * 37200.00 + 23560.00 + 15600.00) == -225160.00 and claim["source"] == "actual_visit"
    assert not _l(out, "2026-06-01", "MR_CLAIM")
    v = out["visits"][0]
    assert (v["source"], v["return"], v["own_share"]) == ("actual_visit", "2026-08-19", 1000000.00 - 225160.00)
    assert {x["month"] for x in out["lines"]} <= {f"2026-{m:02d}-01" for m in range(1, 12)}


def test_idle_without_finance_sheets():
    sh = {k: v for k, v in _t1_sheets().items() if k not in ("Leases", "Lease_Events", "Event_Costs",
                                                            "MR_Opening_Balances")}
    out = ca.cashflow_by_asset(_ds(sh), _proj([PRSV_VISIT]), "TS-EXA")
    assert out["lines"] == [] and out["visits"] == [] and out["totals"] == []
    assert ca.list_assets(_ds(sh), _proj()) == []


def test_owned_asset_with_event_costs_shows_cost_only():
    sh = {k: v for k, v in _t1_sheets().items() if k not in ("Leases", "Lease_Events", "MR_Opening_Balances")}
    out = ca.cashflow_by_asset(_ds(sh), _proj([PRSV_VISIT]), "TS-EXA")
    (c,) = out["lines"]
    assert (c["line_type"], c["amount"], c["lease_id"], c["month"]) == ("EVENT_COST", 5408000.00, None, "2027-03-01")
    assert out["visits"][0]["own_share"] == 5408000.00


def test_export_xlsx_and_csv():
    out = _cf(_t1_sheets(), frm="2027-02", to="2027-06")
    raw = ca.export_xlsx(out)
    book = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None)
    assert list(book) == ["Cash flow", "Visits", "End of lease", "Lines"]
    grid = book["Cash flow"]
    assert "PRSV · LH 900111" in set(grid.iloc[1].dropna()) and "Rent" in set(grid.iloc[1].dropna())
    lines = pd.read_excel(io.BytesIO(raw), sheet_name="Lines")
    assert len(lines) == len(out["lines"]) and list(lines.columns) == [ca.LINE_HEADERS[k] for k in ca.LINE_KEYS]
    csv_txt = ca.export_csv(out)
    assert csv_txt.splitlines()[0] == ",".join(ca.LINE_KEYS) and len(csv_txt.splitlines()) == len(out["lines"]) + 1


# ─────────────────────────── §10: visits equal the technical projection ───────────────────────────

def _con_sheets():
    """One aircraft (2 engines, APU, nose gear) whose status puts every kind of visit within 6 years."""
    ev = [("AIRFRAME", "A320X", "6Y", "CALENDAR_MONTHS", 72, 20), ("AIRFRAME", "A320X", "12Y", "CALENDAR_MONTHS", 144, 45),
          ("AIRFRAME", "A320X", "C4", "CALENDAR_MONTHS", 48, 30), ("AIRFRAME", "A320X", "CORR", "CALENDAR_MONTHS", 96, 90),
          ("ENGINE", "CFMX", "PRSV", "FH", 20000, 60), ("APU", "APUX", "APU_SV", "FH", 8000, 40),
          ("LANDING_GEAR", "A320X LG", "LG_OH", "CALENDAR_MONTHS", 120, 30)]
    return {
        "Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}, {"Setting": "Base_Currency", "Value": "USD"}],
        "Fleet": [{"Tail": "TS-CON", "Aircraft_Family": "A320X", "MSN": 9101, "LHENG_ESN": "E-L", "RHENG_ESN": "E-R",
                   "APU_SN": "A-1", "Delivery_Date": "2026-01-01", "Redelivery_Date": "2031-06-30"}],
        "Components": [{"Component_ID": "E-L", "Unit_Kind": "ENGINE", "Unit_Type": "CFMX", "Position": "LHENG"},
                       {"Component_ID": "E-R", "Unit_Kind": "ENGINE", "Unit_Type": "CFMX", "Position": "RHENG"},
                       {"Component_ID": "A-1", "Unit_Kind": "APU", "Unit_Type": "APUX", "Position": "APU"},
                       {"Component_ID": "LG-N", "Unit_Kind": "LANDING_GEAR", "Unit_Type": "A320X LG",
                        "Installed_On_Tail": "TS-CON", "Position": "NLG"}],
        "Events": [{"Unit_Kind": k, "Unit_Type": t, "Event_ID": e, "Driver": d, "Hard_Limit": h, "TAT_Days": tat}
                   for k, t, e, d, h, tat in ev],
        "Event_Links": [{"Unit_Type": "A320X", "Source_Event": "C4", "Target_Event": "CORR", "Link_Type": "HARD"}],
        "Unit_Types": [{"Unit_Kind": "ENGINE", "Unit_Type": "CFMX", "LLP_Link_To_Event": "PRSV"}],
        "LLP_Registry": [{"Unit_ID": "E-L", "Unit_Kind": "ENGINE", "LLP_PN": "P-FAN", "LLP_SN": "D1",
                          "Description": "Fan disk", "Limit_Cycles": 20000, "SLSV": 18500}],
        "Utilization": [{"Unit_ID": u, "Annual_FH": fh, "Annual_FC": fc} for u, fh, fc in
                        (("TS-CON", 3600, 1800), ("E-L", 3600, 1800), ("E-R", 3600, 1800), ("A-1", 3000, 1500))],
        "Unit_Status": [{"Unit_ID": "TS-CON", "Event_ID": "6Y", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 60},
                        {"Unit_ID": "TS-CON", "Event_ID": "12Y", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 90},
                        {"Unit_ID": "TS-CON", "Event_ID": "C4", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 40},
                        {"Unit_ID": "TS-CON", "Event_ID": "CORR", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 10},
                        {"Unit_ID": "E-L", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 15000},
                        {"Unit_ID": "E-R", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 12000},
                        {"Unit_ID": "A-1", "Event_ID": "APU_SV", "Driver": "FH", "SLSV_FH": 6000},
                        {"Unit_ID": "LG-N", "Event_ID": "LG_OH", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 100}],
        "Leases": [{"Lease_ID": "L-CON", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-CON", "Leased_Owned": "Leased",
                    "Delivery_Date": "2026-01-01", "Redelivery_Date": "2031-06-30", "Currency": "USD",
                    "Monthly_Rent": 250000}],
        "Lease_Events": [
            {"Lease_ID": "L-CON", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 100,
             "Reimbursable": "Yes"},
            {"Lease_ID": "L-CON", "Event_ID": "LLP", "Unit_ID": "E-L", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FC",
             "Rate": 50, "Reimbursable": "Yes"},
            {"Lease_ID": "L-CON", "Event_ID": "APU_SV", "Unit_ID": "A-1", "Payment_Type": "MR", "Method": "FLAT",
             "Basis": "APU_HR", "Rate": 30, "Reimbursable": "Yes"},
            {"Lease_ID": "L-CON", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 8000,
             "Reimbursable": "Yes"},
            {"Lease_ID": "L-CON", "Event_ID": "12Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 5000,
             "Reimbursable": "Yes"}],
        "Event_Costs": [{"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "C4", "Cost": 100000, "Cost_Year": 2026},
                        {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "CORR", "Cost": 300000, "Cost_Year": 2026},
                        {"Unit_Kind": "LANDING_GEAR", "Unit_Type": "A320X LG", "Event_ID": "LG_OH", "Cost": 400000,
                         "Cost_Year": 2026, "Escalation_Pct": 3}],
    }


def _assert_visits_equal_projection(ds, proj, asset, units, lease, api_events=None):
    ev = proj.events
    ev = ev[ev["Unit_ID"].astype(str).isin(units)]
    if lease is not None:
        ev = ev[(ev["Date"] >= lease[0]) & (ev["Date"] <= lease[1])]
    outs = {}
    for mode in ("projection", "combined"):
        cf = ca.cashflow_by_asset(ds, proj, asset, mode=mode)
        got = {(v["unit_id"], e, v["start"]) for v in cf["visits"] if v["source"] == "projected" for e in v["event_ids"]}
        want = {(str(r["Unit_ID"]), str(r["Event_ID"]), pd.Timestamp(r["Date"]).strftime("%Y-%m-%d"))
                for _, r in ev.iterrows()
                if not missing_status_for(cf, str(r["Unit_ID"]), str(r["Event_ID"]))
                and not skipped_for(cf, str(r["Unit_ID"]), str(r["Event_ID"]))}
        assert got == want, f"{mode}: only cash flow {sorted(got - want)}; only projection {sorted(want - got)}"
        rd = lease[1] if lease is not None else None
        for v in cf["visits"]:
            rows = ev[(ev["Unit_ID"].astype(str) == v["unit_id"]) & (ev["Date"].dt.strftime("%Y-%m-%d") == v["start"])]
            tat = int(pd.to_numeric(rows["TAT_Days"]).max())
            assert v["tat_days"] == tat, v
            ret = pd.Timestamp(v["start"]) + pd.Timedelta(days=tat)
            for x in cf["lines"]:
                if x["visit_id"] == v["visit_id"] and x["line_type"] == "EVENT_COST":
                    assert x["month"] == v["visit_month"] == pd.Timestamp(v["start"]).strftime("%Y-%m-01")
                if x["visit_id"] == v["visit_id"] and x["line_type"] == "MR_CLAIM":
                    want_m = ret.replace(day=1)
                    if rd is not None and pd.Timestamp(v["start"]).replace(day=1) <= rd.replace(day=1) < want_m:
                        want_m = rd.replace(day=1)
                    assert x["month"] == want_m.strftime("%Y-%m-%d"), (v, x)
        # in-shop days per month = merged days of the projection's intervals (own + tail airframe)
        for x in cf["lines"]:
            if x["line_type"] != "MR_ACCRUAL" or x["month"] <= "2026-11-01" or x["in_shop_days"] is None:
                continue
            u = x["unit_id"]
            iv = [(pd.Timestamp(r["Date"]), pd.Timestamp(r["Date"]) + pd.Timedelta(days=int(r["TAT_Days"])))
                  for _, r in proj.events.iterrows()
                  if int(r["TAT_Days"] or 0) > 0 and (str(r["Unit_ID"]) == u
                                                     or (r["Unit_Kind"] == "AIRFRAME" and str(r["Tail"]) == asset))]
            m0 = pd.Timestamp(x["month"])
            m1 = m0 + pd.offsets.MonthBegin(1)
            assert x["in_shop_days"] == round(tech.off_union(m0, m1, iv) * (m1 - m0).days), x
        outs[mode] = sorted((v["visit_id"], tuple(v["event_ids"]), v["tat_days"]) for v in cf["visits"]
                            if v["source"] == "projected")
    assert outs["projection"] == outs["combined"]
    if api_events is not None:
        name = {(str(r["Unit_ID"]), str(r["Event"]), pd.Timestamp(r["Date"]).strftime("%Y-%m-%d")):
                str(r["Event_ID"]) for _, r in proj.events.iterrows()}
        from_api = {(e["unit"], name.get((e["unit"], e["event"], e["dueDate"])), e["dueDate"]) for e in api_events}
        assert {g for g in got} <= from_api
    return outs["combined"]


def missing_status_for(cf, u, e):
    e = "LLP" if e.upper().startswith("LLP_") else e
    return any(m["unit_id"] == u and e in m["event_ids"] for m in cf["missing_status"])


def skipped_for(cf, u, e):
    e = "LLP" if e.upper().startswith("LLP_") else e
    return any(s["unit_id"] == u and s["event_id"] in (e, None) for s in cf["skipped"])


def test_visit_dates_equal_the_technical_projection():
    ds = _ds(_con_sheets())
    proj = tech.run(consistency.apply_derived(ds))
    got = _assert_visits_equal_projection(ds, proj, "TS-CON", {"TS-CON", "E-L", "E-R", "A-1", "LG-N"},
                                          (pd.Timestamp("2026-01-01"), pd.Timestamp("2031-06-30")))
    kinds = {vid.split("|")[0] for vid, _e, _t in got}
    assert kinds == {"TS-CON", "E-L", "E-R", "A-1", "LG-N"}                    # every kind of visit is there
    evs = {e for _v, es, _t in got for e in es}
    assert {"6Y", "12Y", "C4", "CORR", "PRSV", "APU_SV", "LG_OH", "LLP_D1"} <= evs
    pair = [t for _v, es, t in got if set(es) >= {"C4", "CORR"}]
    assert pair and pair[0] == 90                                             # HARD pair: one downtime, longest TAT
    cf = ca.cashflow_by_asset(ds, proj, "TS-CON")
    late = [v for v in cf["visits"] if "claimed_at_redelivery" in v["flags"]]
    assert late and late[0]["claim_month"] == "2031-06-01"                    # back after redelivery

    # the same through the API (the Events page's /forecast/events, same session)
    async def fake_user():
        main._current_user.set("cf-asset-consistency")
    main.app.dependency_overrides[main.require_user] = fake_user
    main.SESSIONS.pop("cf-asset-consistency", None)
    try:
        c = TestClient(main.app)
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            for name, rows in _con_sheets().items():
                pd.DataFrame(rows).to_excel(xw, sheet_name=name, index=False)
        assert c.post("/data/upload", files={"file": ("con.xlsx", buf.getvalue(), XLSX)}).status_code == 200
        api_ev = c.get("/forecast/events").json()
        r = c.get("/finance/cashflows/asset?asset=TS-CON&mode=projection")
        assert r.status_code == 200
        body = r.json()
        sess_proj = main.SESSIONS["cf-asset-consistency"]["proj"]
        api_got = {(v["unit_id"], e, v["start"]) for v in body["visits"] for e in v["event_ids"]}
        name = {(str(x["Unit_ID"]), str(x["Event"]), pd.Timestamp(x["Date"]).strftime("%Y-%m-%d")): str(x["Event_ID"])
                for _, x in sess_proj.events.iterrows()}
        from_api = {(e["unit"], name.get((e["unit"], e["event"], e["dueDate"])), e["dueDate"]) for e in api_ev}
        assert api_got and api_got <= from_api
        want = {(u, e, d) for (u, e, d) in from_api if u in {"TS-CON", "E-L", "E-R", "A-1", "LG-N"}
                and d <= "2031-06-30" and d >= "2026-01-01"}
        assert api_got == want, (sorted(api_got - want), sorted(want - api_got))
    finally:
        main.app.dependency_overrides.clear()
        main.SESSIONS.pop("cf-asset-consistency", None)


def test_visit_dates_equal_the_projection_on_the_sample_workbook():
    import os
    path = os.path.join(main._ROOT, "assets", "SAMPLE_fleet_database.xlsx")
    sheets = pd.read_excel(path, sheet_name=None)
    sheets["Leases"] = pd.DataFrame([{"Lease_ID": "TL2", "Asset_Kind": "AIRCRAFT", "Asset_ID": "DEMO-02",
                                      "Leased_Owned": "Leased", "Delivery_Date": "2020-01-27",
                                      "Redelivery_Date": "2032-01-31", "Monthly_Rent": 50000, "Currency": "USD"}])
    events = sorted({str(e) for e in sheets["Events"]["Event_ID"].dropna()})
    sheets["Lease_Events"] = pd.DataFrame([{"Lease_ID": "TL2", "Event_ID": e, "Payment_Type": "MR", "Method": "FLAT",
                                            "Basis": "MONTH", "Rate": 1000, "Reimbursable": "Yes"} for e in events]
                                          + [{"Lease_ID": "TL2", "Event_ID": "LLP", "Payment_Type": "MR", "Method": "FLAT",
                                              "Basis": "MONTH", "Rate": 500, "Reimbursable": "Yes"}])
    ds = Dataset(sheets=sheets)
    proj = tech.run(consistency.apply_derived(ds))
    fl = sheets["Fleet"].set_index("Tail").loc["DEMO-02"]
    comp = sheets["Components"]
    units = {"DEMO-02", str(fl["LHENG_ESN"]), str(fl["RHENG_ESN"]), str(fl["APU_SN"])} | \
        {str(c) for c in comp.loc[comp["Installed_On_Tail"].astype(str) == "DEMO-02", "Component_ID"]}
    got = _assert_visits_equal_projection(ds, proj, "DEMO-02", units,
                                          (pd.Timestamp("2020-01-27"), pd.Timestamp("2032-01-31")))
    assert got                                                                 # the sample projects visits


# ─────────────────────────── API (session) ───────────────────────────

@pytest.fixture()
def client():
    async def fake_user():
        main._current_user.set("cf-asset-user")

    main.app.dependency_overrides[main.require_user] = fake_user
    main.SESSIONS.pop("cf-asset-user", None)
    try:
        yield TestClient(main.app)
    finally:
        main.app.dependency_overrides.clear()
        main.SESSIONS.pop("cf-asset-user", None)


def _upload(c, sheets):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(xw, sheet_name=name, index=False)
    assert c.post("/data/upload", files={"file": ("db.xlsx", buf.getvalue(), XLSX)}).status_code == 200


def test_api_asset_routes(client):
    c = client
    assert c.get("/finance/cashflows/assets").json() == []
    assert c.get("/finance/cashflows/asset?asset=X").json()["lines"] == []
    _upload(c, _con_sheets())
    assets = c.get("/finance/cashflows/assets").json()
    ids = {(a["kind"], a["id"]) for a in assets}
    assert {("AIRCRAFT", "TS-CON"), ("ENGINE", "E-L"), ("ENGINE", "E-R"), ("APU", "A-1")} <= ids
    a = next(a for a in assets if a["id"] == "TS-CON")
    assert set(a) == {"kind", "id", "label", "lease_ids", "first_month", "last_month", "has_status"}
    assert a["lease_ids"] == ["L-CON"] and a["label"] == "TS-CON (A320X)" and a["has_status"] is True
    assert a["first_month"] == "2026-01-01" and a["last_month"] >= "2031-06-01"
    e = next(a for a in assets if a["id"] == "E-L")
    assert e["label"] == "ESN E-L (CFMX)" and e["lease_ids"] == ["L-CON"]

    r = c.get("/finance/cashflows/asset?asset=TS-CON&kind=AIRCRAFT&mode=combined&from=2027-01&to=2027-12")
    body = r.json()
    assert set(body) == {"asset", "kind", "mode", "status_month", "last_utilisation_month", "lease_ids", "rates",
                         "hidden_rates", "lines", "visits", "totals", "utilisation", "end_of_lease", "missing_status",
                         "skipped", "issues"}
    assert set(body["lines"][0]) == set(ca.LINE_KEYS)
    assert all("2027-01-01" <= x["month"] <= "2027-12-01" for x in body["lines"])
    assert {"month", "currency", "rent", "mr", "eol", "event_costs", "claims", "closed", "own_share", "total"} == set(body["totals"][0])
    eng = c.get("/finance/cashflows/asset?asset=E-L&kind=ENGINE").json()
    assert {x["rate_label"] for x in eng["lines"]} <= {"PRSV · LH E-L", "LLP · LH E-L"}
    assert c.get("/finance/cashflows/asset?asset=TS-CON&mode=bad").status_code == 400
    assert c.get("/finance/cashflows/asset?asset=TS-CON&kind=SHIP").status_code == 400
    assert c.get("/finance/cashflows/asset?asset=TS-CON&from=bad").status_code == 400

    x = c.get("/finance/cashflows/asset/export?asset=TS-CON&format=xlsx&from=2027-01&to=2027-06")
    assert x.status_code == 200 and "attachment" in x.headers["content-disposition"]
    assert list(pd.read_excel(io.BytesIO(x.content), sheet_name=None)) == ["Cash flow", "Visits", "End of lease", "Lines"]
    x = c.get("/finance/cashflows/asset/export?asset=TS-CON&format=csv&from=2027-01&to=2027-06")
    assert x.status_code == 200 and x.text.splitlines()[0].startswith("month,asset,lease_id")
    assert c.get("/finance/cashflows/asset/export?asset=TS-CON&format=pdf").status_code == 400
    # the old page keeps working
    old = c.get("/finance/cashflows?lease_id=L-CON&from=2027-01&to=2027-01").json()
    assert old and {"RENT", "MR_ACCRUAL"} <= {r["type"] for r in old}


# ─────────────────────────── product review 2026-12-17 (P1 / P2 / P3) and FIX_QUEUE ───────────────────────────

FORBIDDEN = ("computed", "performed", "accrual")


def _no_forbidden(text):
    low = str(text).lower()
    return not any(w in low for w in FORBIDDEN)


def test_p1_1_units_inherit_the_aircraft_utilisation_and_visits_equal_the_projection():
    """§10 with an engine and the APU without Utilization rows: both engines (technical and finance) fly
    them with TS-CON, so their shop visits are projected and claimed on the same dates."""
    sh = _con_sheets()
    sh["Utilization"] = [r for r in sh["Utilization"] if r["Unit_ID"] not in ("E-R", "A-1")]
    ds = _ds(sh)
    proj = tech.run(consistency.apply_derived(ds))
    assert {"E-R", "A-1"} <= set(proj.events["Unit_ID"].astype(str))        # projected on the aircraft's flying
    got = _assert_visits_equal_projection(ds, proj, "TS-CON", {"TS-CON", "E-L", "E-R", "A-1", "LG-N"},
                                          (pd.Timestamp("2026-01-01"), pd.Timestamp("2031-06-30")))
    assert {vid.split("|")[0] for vid, _e, _t in got} >= {"E-R", "A-1"}
    cf = ca.cashflow_by_asset(ds, proj, "TS-CON")
    assert not missing_status_for(cf, "E-R", "PRSV") and not missing_status_for(cf, "A-1", "APU_SV")
    # MR on the same flying: E-R bills the aircraft's 300 FH in a month without shop days
    er = [x for x in cf["lines"] if x["rate_label"] == "PRSV · RH E-R" and x["line_type"] == "MR_ACCRUAL"
          and x["month"] > "2026-11-01" and not x["in_shop_days"]]
    assert er and all(x["quantity"] == 300.0 for x in er)
    assert [v for v in cf["visits"] if v["unit_id"] == "E-R" and v["claim"] < 0]


def _apu_sheets(**over):
    apu = {"Lease_ID": "L-EXA", "Event_ID": "APU_SV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "APU_HR",
           "Rate": 25.00, "Unit_ID": "7001", "Rate_Start_Date": "2026-01-01", "Reimbursable": "Yes"}
    sh = _t1_sheets(Lease_Events=[PRSV, apu],
                    Components=[{"Component_ID": "900111", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4"},
                                {"Component_ID": "7001", "Unit_Kind": "APU", "Unit_Type": "APS-X"}],
                    Utilization=[{"Unit_ID": "TS-EXA", "Annual_FH": 3720, "Annual_FC": 1860},
                                 {"Unit_ID": "7001", "Annual_FH": 3720, "Annual_FC": 0, "Annual_APU_Hours": 2400}],
                    Historic_Utilization=[{"Tail": "TS-EXA", "Year": 2026, "Month": 9, "FHs": 310.0, "FCs": 155},
                                          {"Tail": "TS-EXA", "Year": 2026, "Month": 10, "FHs": 310.0, "FCs": 155},
                                          {"Tail": "7001", "Year": 2026, "Month": 11, "FHs": 180.0, "FCs": 0}],
                    MR_Opening_Balances=[])
    sh.update(over)
    return sh


def test_p1_2_apu_mr_counts_apu_hours():
    out = _cf(_apu_sheets(), events=())
    lab = "APU_SV · APU 7001"
    # projected: Annual_APU_Hours 2,400 → 200 APU h a month (not the 310 FH of the row)
    dec = _one(out, "2026-12-01", "MR_ACCRUAL", lab)
    assert (dec["quantity"], dec["quantity_unit"], dec["amount"]) == (200.0, "APUH", 5000.00)
    # history inherited from the aircraft: 310 FH × 2,400 / 3,720 APU h per FH = 200 APU h
    assert _one(out, "2026-09-01", "MR_ACCRUAL", lab)["quantity"] == 200.0
    # the APU's own history row = its hours as reported
    assert _one(out, "2026-11-01", "MR_ACCRUAL", lab)["quantity"] == 180.0
    # FC = 0 on a per-APU-hour rate: no per-month ratio note, one INFO issue
    apu = [x for x in out["lines"] if x["rate_label"] == lab and x["line_type"] == "MR_ACCRUAL"]
    assert all("ratio_undefined" not in x["flags"] and "ratio" not in x["note"] for x in apu)
    assert sum("FH/FC ratio is undefined" in m for _lv, m in out["issues"]) == 1
    # the utilisation list carries the APU hours, the aircraft's FH / FC
    u = {x["month"]: x for x in out["utilisation"]}
    assert (u["2026-12-01"]["fh"], u["2026-12-01"]["fc"], u["2026-12-01"]["apu_hours"]) == (310.0, 155.0, 200.0)
    assert u["2026-11-01"]["apu_hours"] == 180.0 and u["2026-11-01"]["fh"] is None   # no aircraft row in Nov
    # the technical projection counts the same hours: SLSV_APUH 5,600 of 6,000 → 400 h = 2 months
    sh = _apu_sheets(Events=_t1_sheets()["Events"] + [{"Unit_Kind": "APU", "Unit_Type": "APS-X", "Event_ID": "APU_SV",
                                                         "Driver": "APUH", "Hard_Limit": 6000, "TAT_Days": 30}],
                     Unit_Status=_t1_sheets()["Unit_Status"] + [{"Unit_ID": "7001", "Event_ID": "APU_SV", "Driver": "APUH",
                                                                 "SLSV_APUH": 5600}])
    proj = tech.run(consistency.apply_derived(_ds(sh)))
    ev = proj.events[proj.events["Unit_ID"].astype(str) == "7001"]
    assert pd.Timestamp(ev["Date"].iloc[0]).strftime("%Y-%m-%d") == "2027-01-31"


def test_p1_3_shop_months_in_history_reduce_inherited_flying_only():
    hu = [{"Tail": "TS-EXA", "Year": 2026, "Month": m, "FHs": 310.0, "FCs": 155} for m in range(1, 12)]
    eh = [{"Unit_ID": "900111", "Event_ID": "PRSV", "Event_Date": "2026-06-20", "Cost": 1000000.00, "Currency": "USD"}]
    own = hu + [{"Tail": "900111", "Year": 2026, "Month": m, "FHs": f, "FCs": f / 2}
                for m, f in ((6, 200.0), (7, 0.0), (8, 140.0))]
    out = _cf(_t1_sheets(Historic_Utilization=own, Event_History=eh, MR_Opening_Balances=[]), events=(), mode="performed")
    # the engine's own rows are taken as reported (no second reduction)
    assert [_one(out, f"2026-0{m}-01", "MR_ACCRUAL")["quantity"] for m in (6, 7, 8)] == [200.0, 0.0, 140.0]
    # inherited rows: reduced by the shop days (see the Performed test: 196.333 / 0 / 130)
    inh = _cf(_t1_sheets(Historic_Utilization=hu, Event_History=eh, MR_Opening_Balances=[]), events=(), mode="performed")
    assert _one(inh, "2026-08-01", "MR_ACCRUAL")["quantity"] == 130.0


def test_p1_4_every_rate_without_a_trigger_is_named():
    lev_x = {**PRSV, "Event_ID": "HSI", "Params": None}
    out = _cf(_t1_sheets(Lease_Events=[PRSV, LLP, lev_x],
                         Unit_Status=_t1_sheets()["Unit_Status"] + [{"Unit_ID": "900111", "Event_ID": "HSI",
                                                                     "Driver": "FH", "SLSV_FH": 100.0}]))
    (m,) = out["missing_status"]
    assert m["unit_id"] == "900111" and m["event_ids"] == ["LLP", "HSI"]
    assert [d["reason"] for d in m["details"]] == ["no_llp_list", "not_in_events"]
    assert m["text"] == ("ESN 900111: no LLP list — LLP replacements not projected. ESN 900111: HSI not in the "
                         "Events sheet for CFM56-5B4 — shop visits not projected.")
    # the reserves still build and are reported as left with the lessor at redelivery
    eol = {a["rate_label"]: a for a in out["end_of_lease"]}
    assert eol["LLP · LH 900111"]["retained_by_lessor"] > 0 and eol["LLP · LH 900111"]["claims_paid"] == 0.00
    assert _cf(_t1_sheets(Lease_Events=[PRSV, LLP]), mode="performed")["missing_status"] == []


def _book(out):
    from openpyxl import load_workbook
    return load_workbook(io.BytesIO(ca.export_xlsx(out)))


def _grid_row(ws, month):
    for r in range(4, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if v is not None and pd.Timestamp(v).strftime("%Y-%m-01") == month:
            return r
    raise AssertionError(month)


def _cols(ws, group):
    """{column header: column} of one merged header group in row 2."""
    start = next(c for c in range(2, ws.max_column + 1) if ws.cell(2, c).value == group)
    out, c = {}, start
    while c <= ws.max_column and (c == start or ws.cell(2, c).value is None):
        out[ws.cell(3, c).value] = c
        c += 1
    return out


def test_p1_6_p1_7_excel_cash_flow_equals_the_screen():
    out = _cf(_t1_sheets())
    wb = _book(out)
    assert wb.sheetnames == ["Cash flow", "Visits", "End of lease", "Lines"]
    ws = wb["Cash flow"]
    assert ws.cell(1, 1).value == "TS-EXA — Actual & projected"
    p = _cols(ws, "PRSV · LH 900111")
    assert list(p) == ["Quantity (FH)", "Rate", "MR paid", "Event cost", "Claim", "Balance", "Source"]
    mar, may = _grid_row(ws, "2027-03-01"), _grid_row(ws, "2027-05-01")
    # MR paid only in the MR column (screen 16,800.00), the visit cost and the claim in their own columns
    assert (ws.cell(mar, p["MR paid"]).value, ws.cell(mar, p["Event cost"]).value) == (16800.00, 5408000.00)
    assert (ws.cell(may, p["MR paid"]).value, ws.cell(may, p["Claim"]).value) == (21600.00, -1538400.00)
    assert ws.cell(mar, p["Source"]).value == "Projected" and ws.cell(mar, p["MR paid"]).number_format == "#,##0.00"
    t = _cols(ws, "Month total USD")
    assert list(t) == ["Rent", "MR paid", "End of lease", "Event costs", "Claims", "Balance closed", "Shop net (cost − claims)", "Total"]
    assert ws.cell(mar, t["Total"]).value == _tot(out, "2027-03-01")["total"] == 5724800.00
    lines = wb["Lines"]
    assert [c.value for c in lines[1]][:4] == ["Month", "Asset", "Lease", "Period"]
    assert lines.max_row == len(out["lines"]) + 1
    types = {lines.cell(r, ca.LINE_KEYS.index("line_type") + 1).value for r in range(2, lines.max_row + 1)}
    assert "MR paid" in types and "MR_ACCRUAL" not in types
    srcs = {lines.cell(r, ca.LINE_KEYS.index("source") + 1).value for r in range(2, lines.max_row + 1)}
    assert srcs <= {"Approved", "Estimate", "Projected", "Recorded visit", "Gap"}
    for sh in wb.worksheets:                                           # never the engine words
        for row in sh.iter_rows(values_only=True):
            assert all(_no_forbidden(v) for v in row if isinstance(v, str)), row
    v = wb["Visits"]
    assert [c.value for c in v[1]][:8] == ["Shop visit", "Serial", "Events", "Start", "TAT days", "Return",
                                          "Claim month", "Claim date"]
    assert v.cell(2, 9).value == 5408000.00 and v.cell(2, 10).value == -1538400.00
    e = wb["End of lease"]
    assert [c.value for c in e[2]][1] == "PRSV · LH 900111" and e.cell(2, 8).value == 1153200.00
    # hidden rate: the month totals stay those of the screen, the file says so
    part = _cf(_t1_sheets(), rates="PRSV · LH 900111")
    ws2 = _book(part)["Cash flow"]
    assert "Hidden rates: Rent" in ws2.cell(1, 4).value
    t2 = _cols(ws2, "Month total USD")
    assert ws2.cell(_grid_row(ws2, "2027-03-01"), t2["Total"]).value == 5724800.00
    assert "Rent" not in [ws2.cell(2, c).value for c in range(2, ws2.max_column + 1)]


def test_p1_8_utilisation_is_the_aircraft_flying():
    af = {**PRSV_VISIT, "Date": pd.Timestamp("2027-08-10"), "Return_Date": pd.Timestamp("2027-08-31"),
          "Unit_ID": "TS-EXA", "Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "12Y", "Event": "12Y",
          "TAT_Days": 21}
    out = _cf(_t1_sheets(), events=(PRSV_VISIT, af))
    u = {x["month"]: x for x in out["utilisation"]}
    assert set(u["2027-03-01"]) == {"month", "fh", "fc", "apu_hours", "in_shop_days_by_unit"}
    # the engine in the shop does not ground the aircraft: 310 FH / 155 FC in March and April
    assert (u["2027-03-01"]["fh"], u["2027-03-01"]["fc"]) == (310.0, 155.0)
    assert (u["2027-04-01"]["fh"], u["2027-04-01"]["fc"]) == (310.0, 155.0)
    assert u["2027-03-01"]["in_shop_days_by_unit"] == {"900111": 17}
    assert u["2027-04-01"]["in_shop_days_by_unit"] == {"900111": 30}
    # an airframe check grounds it: 10 Aug → 31 Aug = 21 of 31 days off → 310 × 10/31 = 100 FH
    assert u["2027-08-01"]["fh"] == 100.0 and u["2027-08-01"]["in_shop_days_by_unit"]["TS-EXA"] == 21
    assert u["2027-08-01"]["in_shop_days_by_unit"]["900111"] == 21               # the engine stays with it
    assert u["2026-01-01"]["fh"] is None                                        # no history reported
    months = [x["month"] for x in out["utilisation"]]
    assert months[0] == "2026-01-01" and months[-1] == "2029-12-01" and len(months) == 48
    win = _cf(_t1_sheets(), frm="2027-03", to="2027-04", rates="PRSV · LH 900111")
    assert [x["month"] for x in win["utilisation"]] == ["2027-03-01", "2027-04-01"]


def test_p2_end_of_lease_position_per_rate():
    out = _cf(_t1_sheets())
    (a,) = out["end_of_lease"]
    # Dec 2026 – Feb 2027 3 × 37,200 + Mar 16,800 + May 21,600 + Jun 2027 – Dec 2029 31 × 37,200
    assert a == {"lease_id": "L-EXA", "rate_label": "PRSV · LH 900111", "unit_id": "900111", "serial": "900111",
                 "event_id": "PRSV", "currency": "USD", "redelivery": "2029-12-31", "mr_paid": 1303200.00,
                 "claims_paid": 1538400.00, "balance_at_redelivery": 1153200.00, "retained_by_lessor": 1153200.00,
                 "eol": None}
    assert _cf(_t1_sheets(), mode="performed")["end_of_lease"] == []            # redelivery after the status month
    assert _cf(_t1_sheets(), frm="2027-01", to="2027-02")["end_of_lease"] == out["end_of_lease"]


def test_p3_period_no_claim_date_words_and_month_totals():
    out = _cf(_t1_sheets())
    assert {x["period_no"] for x in out["lines"]} == {1}
    assert _one(out, "2027-03-01", "EVENT_COST")["period_no"] == 1
    assert out["visits"][0]["claim_date"] == "2027-05-14"
    assert all(_no_forbidden(x["note"]) for x in out["lines"])
    assert all(_no_forbidden(m) for _lv, m in out["issues"])
    assert _one(out, "2027-03-01", "MR_ACCRUAL")["note"] == "Flat rate per FH"
    claim = _one(out, "2027-05-01", "MR_CLAIM")
    assert "5,408,000.00" in claim["note"] and "1,538,400.00" in claim["note"]
    for t in out["totals"]:
        assert t["total"] == round(t["rent"] + t["mr"] + t["eol"] + t["event_costs"] + t["claims"], 2)
        assert t["own_share"] == round(t["event_costs"] + t["claims"], 2)
    # a per-month rate keeps its amount in the shop: no "in_shop" flag on it, the days stay
    sh = _t1_sheets(Lease_Events=[PRSV, {"Lease_ID": "L-EXA", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT",
                                         "Basis": "MONTH", "Rate": 10000.00, "Rate_Start_Date": "2026-01-01"}])
    af = {**PRSV_VISIT, "Unit_ID": "TS-EXA", "Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "12Y",
          "Event": "12Y"}
    six = _one(_cf(sh, events=[af]), "2027-04-01", "MR_ACCRUAL", "6Y")
    assert six["in_shop_days"] == 30 and "in_shop" not in six["flags"] and six["amount"] == 10000.00


def _lg_sheets(lev_params):
    comp = _t1_sheets()["Components"] + [
        {"Component_ID": n, "Unit_Kind": "LANDING_GEAR", "Unit_Type": "A320X LG", "Installed_On_Tail": "TS-EXA",
         "Position": p} for n, p in (("LG-N1", "NLG"), ("LG-M1", "MLG"))]
    ev = _t1_sheets()["Events"] + [{"Unit_Kind": "LANDING_GEAR", "Unit_Type": "A320X LG", "Event_ID": e,
                                    "Driver": "CALENDAR_MONTHS", "TAT_Days": 30} for e in ("NLG_OH", "MLG_OH")]
    st = _t1_sheets()["Unit_Status"] + [{"Unit_ID": u, "Event_ID": e, "Driver": "CALENDAR_MONTHS", "SLSV_Months": 100}
                                        for u, e in (("LG-N1", "NLG_OH"), ("LG-M1", "MLG_OH"))]
    lg = {"Lease_ID": "L-EXA", "Event_ID": "LG", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 5000.00,
          "Rate_Start_Date": "2026-01-01", "Reimbursable": "Yes",
          "Params": json.dumps({"covers": ["NLG_OH", "MLG_OH"], "reimbursement": "lesser_of_cost", **lev_params})}
    ecs = [EC_B, {"Unit_Kind": "LANDING_GEAR", "Unit_Type": "A320X LG", "Event_ID": "NLG_OH", "Cost": 999999,
                  "Currency": "USD", "Cost_Year": 2026}]
    return _t1_sheets(Components=comp, Events=ev, Unit_Status=st, Lease_Events=[PRSV, lg], Event_Costs=ecs)


def _lg_visit(uid, eid, d="2027-06-10", tat=30):
    return {**PRSV_VISIT, "Date": pd.Timestamp(d), "Unit_ID": uid, "Unit_Kind": "LANDING_GEAR", "Unit_Type": "A320X LG",
            "Event_ID": eid, "Event": eid, "TAT_Days": tat, "Return_Date": pd.Timestamp(d) + pd.Timedelta(days=tat)}


def test_fix_queue_combined_rate_event_cost_is_the_claim_cost():
    out = _cf(_lg_sheets({"event_cost": 300000}), events=(_lg_visit("LG-N1", "NLG_OH"), _lg_visit("LG-M1", "MLG_OH")))
    costs = [x for x in out["lines"] if x["line_type"] == "EVENT_COST" and x["rate_label"] == "LG"]
    (c,) = costs                                                     # one cost for the gear set claimed together
    assert (c["amount"], c["month"], c["note"].split(";")[0]) == (300000.00, "2027-06-01", "lease event cost")
    (claim,) = [x for x in out["lines"] if x["line_type"] == "MR_CLAIM" and x["rate_label"] == "LG"]
    # no utilisation reported up to Nov 2026 (0 a month); Dec 2026 – Jul 2027 (the return month)
    # 8 × 5,000.00 = 40,000.00 < 300,000.00 → the whole balance
    assert claim["month"] == "2027-07-01" and claim["amount"] == -40000.00
    assert "300,000.00" in claim["note"]
    assert all("no_event_cost" not in v["flags"] for v in out["visits"])


def test_fix_queue_llp_part_without_catalogue_escalates_like_the_claim():
    llp = {**LLP, "Escalation_Pct": 3.0, "Params": json.dumps({"llp_reserve": "pooled"})}
    reg = [{"Unit_ID": "900111", "Unit_Kind": "ENGINE", "LLP_PN": "P-X1", "LLP_SN": "S1", "Description": "Fan disk",
            "Limit_Cycles": 20000, "SLSV": 1000}]
    v = {**PRSV_VISIT, "Date": pd.Timestamp("2028-03-15"), "Event_ID": "LLP_S1", "Event": "Fan disk",
         "Return_Date": pd.Timestamp("2028-05-14"), "Est_Cost": 100000.00}
    out = _cf(_t1_sheets(Lease_Events=[PRSV, llp], LLP_Registry=reg, MR_Opening_Balances=[_ob("LLP", "2026-06-30", 500000)]),
              events=(v,))
    cost = _one(out, "2028-03-01", "EVENT_COST", "LLP · LH 900111")
    # 100,000.00 × 1.03² (anniversaries 1 Jan 2027 and 1 Jan 2028 after the rate start)
    assert cost["amount"] == 106090.00
    claim = _one(out, "2028-05-01", "MR_CLAIM", "LLP · LH 900111")
    assert claim["amount"] == -106090.00 and "cost 106,090.00" in claim["note"]
