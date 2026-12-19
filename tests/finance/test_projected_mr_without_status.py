"""Projected MR without a current status, month estimates, annual adjustment in the last month of the year,
the next rate after the adjustment, LLP labels. Fixture mirrors a live case with fictional names and numbers:
an A320-type aircraft with two engines, PRSV on a ratio table with an annual adjustment (Adjustment_Date = the
rate's first day, 2026-01-01), rate charged 251.00 entered in Rate_History, actual utilisation entered up to
Nov 2026, status month Dec 2026 with no utilisation, no Unit_Status for any engine event."""
import pandas as pd
import pytest

from fleet_erp.financial import accounting_close as ac
from fleet_erp.financial import cashflow_asset as ca
from fleet_erp.financial import engine as fe
from fleet_erp.financial.rates_view import charged_from_lines, rates_view
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.technical import engine as tech

TAIL, LH, RH, LID = "TS-FIC", "E-701", "E-702", "L-FIC"
FORBIDDEN = ("correction", "computed", "performed", "accrual")
PRSV = {"Lease_ID": LID, "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "RATIO_CURVE", "Basis": "FH",
        "Rate_Table_ID": "T1", "Rate_Start_Date": "2026-01-01", "Escalation_Pct": 3.5, "Escalation_Date": "2027-01-01",
        "Escalation_Frequency": "Annual", "Adjustment_Method": "ANNUAL_TRUE_UP", "Adjustment_Date": "2026-01-01",
        "Reimbursable": "Yes"}
LLP = {"Lease_ID": LID, "Event_ID": "LLP", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FC", "Rate": 90.0,
       "Rate_Start_Date": "2026-01-01", "Reimbursable": "Yes"}
# table: ratio 1.0 → 300.00, 3.0 → 200.00 (2.0 → 250.00)
RT = [{"Rate_Table_ID": "T1", "Ratio": 1.0, "Rate": 300.0}, {"Rate_Table_ID": "T1", "Ratio": 3.0, "Rate": 200.0}]
RH_ROW = {"Lease_ID": LID, "Event_ID": "PRSV", "Effective_From": "2026-01-01", "Rate": 251.0, "Notes": "Applied rate"}


def _sheets(util_row=False, lease_events=None):
    hu = [{"Tail": TAIL, "Year": y, "Month": m, "FHs": 300.0, "FCs": 150.0}
          for y in (2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 11)]
    sh = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-12-15"}],
          "Fleet": [{"Tail": TAIL, "Aircraft_Family": "A320X", "MSN": 9901, "LHENG_ESN": LH, "RHENG_ESN": RH,
                     "Redelivery_Date": "2029-06-30"}],
          "Components": [{"Component_ID": LH, "Unit_Kind": "ENGINE", "Unit_Type": "ENG-X"},
                         {"Component_ID": RH, "Unit_Kind": "ENGINE", "Unit_Type": "ENG-X"}],
          "Leases": [{"Lease_ID": LID, "Asset_Kind": "AIRCRAFT", "Asset_ID": TAIL, "Leased_Owned": "Leased",
                      "Delivery_Date": "2020-01-01", "Redelivery_Date": "2029-06-30", "Currency": "USD",
                      "Monthly_Rent": 300000}],
          "Lease_Events": lease_events or [PRSV],
          "Rate_Tables": RT, "Rate_History": [RH_ROW], "Historic_Utilization": hu,
          "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "ENG-X", "Event_ID": "PRSV", "Driver": "FH",
                      "Interval": 20000, "TAT_Days": 60},
                     {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "6Y", "Driver": "CALENDAR_MONTHS",
                      "Interval": 72},
                     {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "12Y", "Driver": "CALENDAR_MONTHS",
                      "Interval": 144}],
          "Event_Costs": [{"Unit_Kind": "ENGINE", "Unit_Type": "ENG-X", "Event_ID": "PRSV", "Cost": 4000000,
                           "Currency": "USD", "Cost_Year": 2026}],
          "Unit_Status": [{"Unit_ID": None, "Event_ID": None}]}           # no status for any event
    if util_row:
        sh["Utilization"] = [{"Unit_ID": TAIL, "Annual_FH": 3720, "Annual_FC": 1860}]
    return sh


def _ds(sh):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sh.items()})


def _cf(sh, mode="combined"):
    ds = _ds(sh)
    return ca.cashflow_by_asset(ds, tech.run(ds), TAIL, mode=mode)


def _get(out, month, typ, label):
    return [x for x in out["lines"] if x["month"] == month and x["line_type"] == typ and x["rate_label"] == label]


# ─────────────── (1) projected MR to redelivery without status ───────────────

@pytest.mark.parametrize("util_row,fh", [(False, 300.0), (True, 310.0)])
def test_projected_mr_runs_to_redelivery_without_status(util_row, fh):
    out = _cf(_sheets(util_row))
    for lab in (f"PRSV · LH {LH}", f"PRSV · RH {RH}"):
        acc = [x for x in out["lines"] if x["line_type"] == "MR_ACCRUAL" and x["rate_label"] == lab
               and x["month"] > "2026-12-01"]
        months = [x["month"] for x in acc]
        assert months[0] == "2027-01-01" and months[-1] == "2029-06-01" and len(months) == 30
        assert all(x["quantity"] == fh and x["amount"] > 0 for x in acc)
        if not util_row:     # no utilisation projection: the average of the last 12 actual months, marked
            assert all("average of the last 12 months of actual utilisation" in x["note"] for x in acc)
    # shop visits / claims stay off without status, and the missing status names the engines
    assert not [x for x in out["lines"] if x["line_type"] in ("MR_CLAIM", "EVENT_COST")]
    assert not out["visits"]
    texts = {m["unit_id"]: m["text"] for m in out["missing_status"]}
    assert texts[LH].startswith(f"ESN {LH}: no current status for PRSV") and texts[RH].startswith(f"ESN {RH}:")
    assert all(not any(w in x["note"].lower() for w in FORBIDDEN) for x in out["lines"])


# ─────────────── (2) annual adjustment of 2026 in the last month of the year ───────────────

def test_annual_adjustment_2026_dated_december_with_the_estimated_month():
    out = _cf(_sheets())
    for lab in (f"PRSV · LH {LH}", f"PRSV · RH {RH}"):
        (a,) = [x for x in out["lines"] if x["line_type"] == "ANNUAL_ADJUSTMENT" and x["rate_label"] == lab
                and x["month"] < "2027-12-01"]
        # Jan–Dec 2026: 11 × 300 FH actual + Dec estimated 300 FH → ratio 2.0 → 250.00 vs 251.00 × 3,600
        assert a["month"] == "2026-12-01" and a["amount"] == -3600.00
        assert "2026-01..2026-12" in a["note"] and "(1 of 12 months projected)" in a["note"]
        assert "credit to the lessee" in a["note"]
        assert not _get(out, "2027-01-01", "ANNUAL_ADJUSTMENT", lab)
    # later years run on the same projected ratio (2.0): adjusted rate = rate charged → no line
    adj_months = sorted({x["month"] for x in out["lines"] if x["line_type"] == "ANNUAL_ADJUSTMENT"})
    assert adj_months == ["2026-12-01"]


def test_annual_adjustment_actual_mode_uses_entered_months_only():
    out = _cf(_sheets(), mode="performed")
    (a,) = [x for x in out["lines"] if x["line_type"] == "ANNUAL_ADJUSTMENT" and x["rate_label"] == f"PRSV · LH {LH}"
            and x["month"] == "2026-12-01"]
    assert a["amount"] == -3300.00 and "months projected" not in a["note"]


def test_adjustment_date_one_year_after_the_rate_start_gives_the_same_year():
    sh = _sheets(lease_events=[{**PRSV, "Adjustment_Date": "2027-01-01"}])
    out = _cf(sh)
    a = [x for x in out["lines"] if x["line_type"] == "ANNUAL_ADJUSTMENT" and x["rate_label"] == f"PRSV · LH {LH}"]
    assert a[0]["month"] == "2026-12-01" and a[0]["amount"] == -3600.00


# ─────────────── (3) the new rate from 1 Jan 2027 ───────────────

def test_new_rate_after_the_adjustment_in_cash_flows_and_rate_card():
    sh = _sheets()
    out = _cf(sh)
    for lab in (f"PRSV · LH {LH}", f"PRSV · RH {RH}"):
        assert _get(out, "2026-11-01", "MR_ACCRUAL", lab)[0]["rate"] == 251.00
        # adjusted rate 2026 (250.00) × 1.035 — not 251.00 carried on
        assert round(_get(out, "2027-01-01", "MR_ACCRUAL", lab)[0]["rate"], 2) == 258.75
    ds = _ds(sh)
    res = fe.run_full(ds, tech.run(ds))
    v = rates_view(LID, sh["Leases"], sh["Lease_Events"], RT, sh["Rate_History"], until_year=2029, fleet=sh["Fleet"],
                   components=sh["Components"], events=sh["Events"])
    (card,) = v["cards"]
    assert card["next_rate"] is None
    charged_from_lines(card, res.lines, today=pd.Timestamp("2026-12-19"))
    nr = card["next_rate"]
    assert nr["from"] == "2027-01-01" and nr["rate"] == 258.75 and nr["year"] == 2026
    assert nr["by_unit"] == {LH: 258.75, RH: 258.75}
    assert nr["basis_text"] == "Next rate from 1 Jan 2027: 258.75 (adjusted rate 2026 escalated 3.5%)"


def test_newer_rate_history_row_wins_for_the_next_rate():
    sh = _sheets()
    sh["Rate_History"] = [RH_ROW, {**RH_ROW, "Effective_From": "2027-01-01", "Rate": 262.0}]
    ds = _ds(sh)
    res = fe.run_full(ds, tech.run(ds))
    card = rates_view(LID, sh["Leases"], sh["Lease_Events"], RT, sh["Rate_History"], until_year=2029)["cards"][0]
    charged_from_lines(card, res.lines, today=pd.Timestamp("2026-12-19"))
    assert card["next_rate"]["rate"] == 262.00 and card["next_rate"]["basis"] == "rate_history"
    assert card["next_rate"]["basis_text"] == "Next rate from 1 Jan 2027: 262.00 (rate entered from 1 Jan 2027)"


# ─────────────── (4) a month with no utilisation entered ───────────────

def test_december_without_utilisation_is_estimated_and_marked():
    lab = f"PRSV · LH {LH}"
    (dec,) = _get(_cf(_sheets()), "2026-12-01", "MR_ACCRUAL", lab)
    assert dec["quantity"] == 300.0 and dec["amount"] == 75300.00 and "estimated" in dec["flags"]
    assert "Estimate · no utilisation entered" in dec["note"] and "average of the last 12 months" in dec["note"]
    (dec,) = _get(_cf(_sheets(util_row=True)), "2026-12-01", "MR_ACCRUAL", lab)   # the projection's assumption
    assert dec["quantity"] == 310.0 and dec["amount"] == 77810.00 and "(projected utilisation)" in dec["note"]
    (dec,) = _get(_cf(_sheets(), mode="performed"), "2026-12-01", "MR_ACCRUAL", lab)      # Actual: 0, no util.
    assert dec["amount"] == 0.00 and dec["quantity"] is None and "no_utilisation" in dec["flags"]
    assert "estimated" not in dec["flags"]


def test_hole_in_the_history_is_not_estimated():
    sh = _sheets()
    sh["Historic_Utilization"] = [r for r in sh["Historic_Utilization"] if (r["Year"], r["Month"]) != (2026, 6)]
    (jun,) = _get(_cf(sh), "2026-06-01", "MR_ACCRUAL", f"PRSV · LH {LH}")
    assert jun["amount"] == 0.00 and "no_utilisation" in jun["flags"]


def test_month_close_uses_the_same_estimate():
    ds = _ds(_sheets())
    out = ac.close_estimates(ds, tech.run(ds), "2026-12", [])
    prsv = [x for x in out["lines"] if x["rate_label"] == f"PRSV · LH {LH}"]
    assert prsv and prsv[0]["estimate"] == 75300.00
    assert "Estimate · no utilisation entered" in prsv[0]["note"]


# ─────────────── (5) LLP labels ───────────────

def test_llp_rates_are_labelled_with_the_engine():
    out = _cf(_sheets(lease_events=[PRSV, {**LLP, "Unit_ID": RH}]))
    labels = {x["rate_label"] for x in out["lines"]}
    assert f"LLP · RH {RH}" in labels and "LLP" not in labels
    # an all-engines LLP row (not in the Events sheet) is charged on the engines, never on the airframe
    out = _cf(_sheets(lease_events=[PRSV, LLP]))
    labels = {x["rate_label"] for x in out["lines"]}
    assert {f"LLP · LH {LH}", f"LLP · RH {RH}"} <= labels and "LLP" not in labels
    assert TAIL not in {m["unit_id"] for m in out["missing_status"]}
    assert any(f"ESN {RH}: no LLP list" in m["text"] for m in out["missing_status"])
