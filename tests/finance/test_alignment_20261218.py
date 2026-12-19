"""Alignment round 2026-12-18 (docs/finance/ALIGNMENT_ROUND_20261218.md) — backend items #2, #4, #6, #8,
#10, #12. All names, serials and numbers are fictional."""
import json

import pandas as pd
import pytest

from fleet_erp import consistency
from fleet_erp.financial import cashflow_asset as ca
from fleet_erp.financial import engine as fe
from fleet_erp.financial import invoice_control as ic
from fleet_erp.financial import labels as L
from fleet_erp.financial.rates_view import charged_from_lines, rates_view
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.technical import engine as tech
from test_cashflow_by_asset import _upload, client  # noqa: F401  (fixture)


def _ds(sheets):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _run(sheets):
    ds = _ds(sheets)
    proj = tech.run(consistency.apply_derived(ds))
    return ds, proj, fe.run_full(ds, proj)


# ───────────────────────── #8 annual adjustment (worked example) ─────────────────────────
# Matrix T-ADJ (base money of the 2025-01-01 delivery): FH/FC 1.0 → 300.00, 2.0 → 260.00, 3.0 → 240.00;
# escalation 3.5 % every 1 January from 2026. Rate charged from Rate_History: 251.00 / FH from 2026-01-01.
# 2026 flying (Historic_Utilization): Jan–Oct 240 FH / 120 FC, Nov–Dec 200 FH / 100 FC
#   Σ FH = 2,800, Σ FC = 1,400 → ratio 2.00 → table 260.00 × 1.035 (2026 matrix) = 269.10
#   annual adjustment = (269.10 − 251.00) × 2,800 = 50,680.00 (debit), posted January 2027 (year end default)
#   2027 rate charged = 269.10 × 1.035 = 278.5185 (no newer Rate_History row)
_H26 = [(m, 240 if m <= 10 else 200, 120 if m <= 10 else 100) for m in range(1, 13)]
PRSV_ROW = {"Lease_ID": "L-ADJ", "Event_ID": "PRSV", "Unit_ID": "E-901", "Payment_Type": "MR", "Method": "RATIO_CURVE",
            "Basis": "FH", "Rate_Table_ID": "T-ADJ", "Escalation_Pct": 3.5, "Escalation_Date": "2026-01-01",
            "Escalation_Frequency": "Annual", "Adjustment_Method": "ANNUAL_TRUE_UP", "Reimbursable": "Yes"}


def adj_sheets(**over):
    sh = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-12-31"}],
          "Fleet": [{"Tail": "TS-ADJ", "Aircraft_Family": "A320X", "MSN": 9501, "LHENG_ESN": "E-901",
                     "RHENG_ESN": "E-902", "APU_SN": "A-903"}],
          "Components": [{"Component_ID": "E-901", "Unit_Kind": "ENGINE", "Unit_Type": "ENGX"},
                         {"Component_ID": "E-902", "Unit_Kind": "ENGINE", "Unit_Type": "ENGX"}],
          "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "ENGX", "Event_ID": "PRSV", "Driver": "FH",
                      "Hard_Limit": 99999, "TAT_Days": 60},
                     {"Unit_Kind": "ENGINE", "Unit_Type": "ENGX", "Event_ID": "LLP", "Driver": "FC", "Hard_Limit": 99999}],
          "Unit_Status": [{"Unit_ID": u, "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 1000} for u in ("E-901", "E-902")],
          "Utilization": [{"Unit_ID": "TS-ADJ", "Annual_FH": 3000, "Annual_FC": 1000}],
          "Historic_Utilization": [{"Tail": "TS-ADJ", "Year": 2026, "Month": m, "FHs": fh, "FCs": fc} for m, fh, fc in _H26],
          "Leases": [{"Lease_ID": "L-ADJ", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-ADJ", "Leased_Owned": "Leased",
                      "Delivery_Date": "2025-01-01", "Redelivery_Date": "2028-12-31", "Currency": "USD", "Monthly_Rent": 0}],
          "Lease_Events": [PRSV_ROW],
          "Rate_Tables": [{"Rate_Table_ID": "T-ADJ", "Ratio": a, "Rate": b} for a, b in ((1.0, 300), (2.0, 260), (3.0, 240))],
          "Rate_History": [{"Lease_ID": "L-ADJ", "Event_ID": "PRSV", "Unit_ID": "E-901", "Effective_From": "2026-01-01",
                            "Rate": 251, "Reason": "Contract"}]}
    sh.update(over)
    return sh


def _lines(res, uid="E-901", typ=None):
    df = res.lines
    df = df[(df["unit_id"] == uid) & (df["lease_id"] == "L-ADJ")]
    return df if typ is None else df[df["type"] == typ]


def test_annual_adjustment_worked_example():
    _ds_, _p, res = _run(adj_sheets())
    acc = _lines(res, typ="MR_ACCRUAL")
    months = pd.to_datetime(acc["month"])
    # nothing before the first rate charged (Rate_History 2026-01-01; no Rate_Start_Date)
    assert months.min() == pd.Timestamp("2026-01-01")
    y26 = acc[months.dt.year == 2026]
    assert set(y26["rate"].round(2)) == {251.00}                       # the RATE CHARGED, never the table rate
    assert y26["amount"].tolist() == [60240.00] * 10 + [50200.00] * 2  # 251 × FH
    adj = _lines(res, typ="ANNUAL_ADJUSTMENT").sort_values("month")
    a = adj.iloc[0]
    # dated the LAST month of the year (Dec 2026), on Jan–Dec 2026; the adjusted rate applies from Jan 2027
    assert pd.Timestamp(a["month"]) == pd.Timestamp("2026-12-01") and a["amount"] == 50680.00
    assert a["units"] == 2800.0 and round(a["rate"], 2) == 18.10 and a["line_type"] == "Adjustment"
    assert "adjusted rate 269.10 vs rate charged 251.00" in a["note"] and "debit" in a["note"]
    # the adjustment moves the reserve: Dec 2026 balance = Nov 2026 + Dec accrual + adjustment
    bal = _lines(res, typ="MR_BALANCE").set_index(pd.to_datetime(_lines(res, typ="MR_BALANCE")["month"]))["amount"]
    dec = acc[pd.to_datetime(acc["month"]) == pd.Timestamp("2026-12-01")].iloc[0]
    jan = acc[pd.to_datetime(acc["month"]) == pd.Timestamp("2027-01-01")].iloc[0]
    assert bal[pd.Timestamp("2026-12-01")] == round(bal[pd.Timestamp("2026-11-01")] + dec["amount"] + 50680.00, 2)
    # next year's rate charged = adjusted rate × (1 + 3.5 %)
    assert round(jan["rate"], 4) == 278.5185
    # a projected year is adjusted the same way on projected flying: 2027 = 3,000 FH / 1,000 FC → ratio 3.0 →
    # 240.00 × 1.035² = 257.0940 vs charged 278.5185 → (257.0940 − 278.5185) × 3,000 = −64,273.50 (credit), Dec 2027
    b = adj.iloc[1]
    assert pd.Timestamp(b["month"]) == pd.Timestamp("2027-12-01") and b["amount"] == -64273.50 and b["source"] == "PROJECTED"


def test_annual_adjustment_credit_and_newer_rate_history_wins():
    # charged 280.00 > adjusted 269.10 → credit (269.10 − 280.00) × 2,800 = −30,520.00; a 2027 row 275.00 wins
    rh = [{"Lease_ID": "L-ADJ", "Event_ID": "PRSV", "Unit_ID": "E-901", "Effective_From": "2026-01-01", "Rate": 280},
          {"Lease_ID": "L-ADJ", "Event_ID": "PRSV", "Unit_ID": "E-901", "Effective_From": "2027-01-01", "Rate": 275}]
    _d, _p, res = _run(adj_sheets(Rate_History=rh))
    adj = _lines(res, typ="ANNUAL_ADJUSTMENT")
    assert adj.iloc[0]["amount"] == -30520.00 and "credit" in adj.iloc[0]["note"]
    acc = _lines(res, typ="MR_ACCRUAL")
    assert round(acc[pd.to_datetime(acc["month"]) == pd.Timestamp("2027-03-01")].iloc[0]["rate"], 2) == 275.00


def test_annual_adjustment_on_the_contract_anniversary():
    # Adjustment_Date 2026-07-01 → years Jul–Jun; 2026 H1 has no rate charged (starts 2026-01-01 → first year
    # Jan–Jun 2026: 6 × 240 FH / 6 × 120 FC → ratio 2.0 → (269.10 − 251.00) × 1,440 = 26,064.00 dated June 2026
    # (the last month of that year; the adjusted rate applies from July 2026)
    _d, _p, res = _run(adj_sheets(Lease_Events=[{**PRSV_ROW, "Adjustment_Date": "2026-07-01"}]))
    adj = _lines(res, typ="ANNUAL_ADJUSTMENT")
    first = adj.iloc[0]
    assert pd.Timestamp(first["month"]) == pd.Timestamp("2026-06-01") and first["amount"] == 26064.00


def test_monthly_adjustment_keeps_the_interpolated_rate():
    row = {k: v for k, v in PRSV_ROW.items() if k != "Adjustment_Method"}
    _d, _p, res = _run(adj_sheets(Lease_Events=[row], Rate_History=[]))
    acc = _lines(res, typ="MR_ACCRUAL")
    y26 = acc[pd.to_datetime(acc["month"]).dt.year == 2026]
    assert set(y26["rate"].round(2)) == {269.10}                 # matrix at ratio 2.0, escalated to 2026
    assert _lines(res, typ="ANNUAL_ADJUSTMENT").empty


# ───────────────────────── #12 one rate, one label on every screen ─────────────────────────

def _rows(sheets, name):
    return [dict(r) for r in sheets.get(name, [])]


def test_consistency_rate_charged_and_label_everywhere():
    sheets = adj_sheets()
    ds, proj, res = _run(sheets)
    # Rates (the db route's computation: rates_view + charged_from_lines on the forecast lines)
    view = rates_view("L-ADJ", _rows(sheets, "Leases"), _rows(sheets, "Lease_Events"), _rows(sheets, "Rate_Tables"),
                      _rows(sheets, "Rate_History"), fleet=_rows(sheets, "Fleet"), components=_rows(sheets, "Components"),
                      events=_rows(sheets, "Events"))
    card = view["cards"][0]
    assert card["adjustment"]["mode"] == "annual"
    charged_from_lines(card, res.lines, today="2026-12-15")
    assert card["rate_charged_now"] == 251.00
    assert card["charged_by_year"]["2026"] == 251.00 and card["charged_by_year"]["2027"] == 278.52
    # Cash Flows: rate charged in the current (status) month and the same label
    cf = ca.cashflow_by_asset(ds, proj, "TS-ADJ", mode="combined")
    cur = [x for x in cf["lines"] if x["line_type"] == "MR_ACCRUAL" and x["month"] == "2026-12-01" and x["unit_id"] == "E-901"]
    assert len(cur) == 1 and round(cur[0]["rate"], 2) == card["rate_charged_now"]
    assert cur[0]["rate_label"] == card["label"] == "PRSV · LH E-901"
    # Cash Flows shows the annual adjustment line under its own type
    assert [x["amount"] for x in cf["lines"] if x["line_type"] == "ANNUAL_ADJUSTMENT"][:2] == [50680.00, -64273.50]
    # Reserves: the label rule of db_reserves
    lease = _rows(sheets, "Leases")[0]
    assert L.label_for_row(PRSV_ROW, lease, _rows(sheets, "Lease_Events"), _rows(sheets, "Fleet"),
                           _rows(sheets, "Components"), _rows(sheets, "Events")) == card["label"]
    # Invoice Controlling: the estimate of the current month uses the same rate and label
    c = ic.Control(ds, proj, "L-ADJ")
    cand = next(x for x in c.candidates("2026-12") if x["rate_label"] == card["label"])
    assert round(cand["rate_in_force"], 2) == card["rate_charged_now"]


# ───────────────────────── #6 label rule ─────────────────────────

def test_label_rule_all_units_row_lists_the_units_it_covers_now():
    fleet = [{"Tail": "SX-ABC", "LHENG_ESN": "V1003", "RHENG_ESN": "V1005", "APU_SN": "P77"}]
    lease = {"Lease_ID": "L1", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-ABC"}
    evs = [{"Lease_ID": "L1", "Event_ID": "LLP", "Unit_ID": ""}, {"Lease_ID": "L1", "Event_ID": "LLP", "Unit_ID": "V1003"},
           {"Lease_ID": "L1", "Event_ID": "PRSV", "Unit_ID": None}, {"Lease_ID": "L1", "Event_ID": "APU_SV", "Unit_ID": ""},
           {"Lease_ID": "L1", "Event_ID": "C4", "Unit_ID": ""}]
    lab = lambda r: L.label_for_row(r, lease, evs, fleet, [], [{"Event_ID": "APU_SV", "Unit_Kind": "APU"},   # noqa: E731
                                                               {"Event_ID": "PRSV", "Unit_Kind": "ENGINE"},
                                                               {"Event_ID": "C4", "Unit_Kind": "AIRFRAME"}])
    assert lab(evs[0]) == "LLP · RH V1005 (other units)"
    assert lab(evs[1]) == "LLP · LH V1003"
    assert lab(evs[2]) == "PRSV · LH V1003, RH V1005"
    assert lab(evs[3]) == "APU_SV · APU P77"
    assert lab(evs[4]) == "C4"
    # one reserve of the all-units row (Cash Flows line) = the row's label for that unit
    assert L.rate_label("LLP", None, L.positions(fleet), covered=["V1005"], others=True) == lab(evs[0])
    # stored labels in the earlier wording still resolve to event + serial
    assert L.legacy_key("PRSV ESN 900111") == ("PRSV", "900111")
    assert L.legacy_key("PRSV · ESN 900111") == ("PRSV", "900111")
    assert L.legacy_key("LLP · RH V1005 (other units)") == ("LLP", "V1005")


def test_cash_flow_label_of_an_all_units_row_unit():
    sheets = adj_sheets(Lease_Events=[PRSV_ROW, {**PRSV_ROW, "Event_ID": "LLP", "Unit_ID": "", "Method": "FLAT",
                                                 "Rate": 50, "Basis": "FC", "Rate_Table_ID": None,
                                                 "Adjustment_Method": None},
                                      {**PRSV_ROW, "Event_ID": "LLP", "Unit_ID": "E-901", "Method": "FLAT", "Rate": 50,
                                       "Basis": "FC", "Rate_Table_ID": None, "Adjustment_Method": None}])
    ds, proj, _res = _run(sheets)
    cf = ca.cashflow_by_asset(ds, proj, "TS-ADJ", mode="combined")
    labs = {x["rate_label"] for x in cf["lines"] if x["event_id"] == "LLP"}
    assert labs == {"LLP · LH E-901", "LLP · RH E-902 (other units)"}


# ───────────────────────── #4 rent and rates start ─────────────────────────

def test_rent_from_period_one_start_and_rates_not_tied_to_it():
    per = [{"Lease_ID": "L-ADJ", "Period_No": 1, "Period_Start": "2026-03-01", "Period_End": "2028-12-31",
            "Monthly_Rent": 100000, "Currency": "USD"}]
    flat = {**PRSV_ROW, "Method": "FLAT", "Rate": 100, "Rate_Table_ID": None, "Adjustment_Method": None,
            "Rate_Start_Date": "2026-01-16"}
    _d, _p, res = _run(adj_sheets(Lease_Periods=per, Lease_Events=[flat], Rate_History=[]))
    df = res.lines
    rent = df[df["type"] == "RENT"]
    assert pd.to_datetime(rent["month"]).min() == pd.Timestamp("2026-03-01")       # "Rent charged from"
    acc = _lines(res, typ="MR_ACCRUAL")
    first = acc.sort_values("month").iloc[0]
    # the rate starts on 16 January: 16 of 31 days of January's 240 FH at 100.00
    assert pd.Timestamp(first["month"]) == pd.Timestamp("2026-01-01")
    assert first["amount"] == round(240 * 16 / 31 * 100, 2)
    assert pd.Timestamp(acc.sort_values("month").iloc[1]["month"]) == pd.Timestamp("2026-02-01")   # before rent starts


# ───────────────────────── #2 no status → not projected ─────────────────────────

def _af_sheets(status=None, config=None):
    ev = [("AIRFRAME", "A320X", e, "CALENDAR_MONTHS", h, 10) for e, h in (("24MT", 24), ("36MT", 36), ("48MT", 48))]
    return {"Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}] + (config or []),
            "Fleet": [{"Tail": "TS-NOS", "Aircraft_Family": "A320X", "MSN": 9601, "Redelivery_Date": "2032-12-31"}],
            "Events": [{"Unit_Kind": k, "Unit_Type": t, "Event_ID": e, "Driver": d, "Hard_Limit": h, "TAT_Days": tat}
                       for k, t, e, d, h, tat in ev],
            "Unit_Status": status or [],
            "Utilization": [{"Unit_ID": "TS-NOS", "Annual_FH": 3000, "Annual_FC": 1500}]}


def test_no_status_no_projection_and_listed():
    proj = tech.run(_ds(_af_sheets()))
    assert proj.events.empty
    assert sorted(m["event_id"] for m in proj.missing_status) == ["24MT", "36MT", "48MT"]
    assert all(m["unit_id"] == "TS-NOS" and "not projected" in m["text"] for m in proj.missing_status)
    # one status (Last_SV_Date only counts too) → that check is projected again, the others stay missing
    st = [{"Unit_ID": "TS-NOS", "Event_ID": "24MT", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 20}]
    proj = tech.run(_ds(_af_sheets(st)))
    assert set(proj.events["Event_ID"]) == {"24MT"}
    assert sorted(m["event_id"] for m in proj.missing_status) == ["36MT", "48MT"]
    st = [{"Unit_ID": "TS-NOS", "Event_ID": "36MT", "Last_SV_Date": "2025-06-01"}]
    assert "36MT" not in {m["event_id"] for m in tech.run(_ds(_af_sheets(st))).missing_status}
    # Event_History alone is a status
    sh = _af_sheets()
    sh["Event_History"] = [{"Unit_ID": "TS-NOS", "Event_ID": "48MT", "Event_Date": "2024-05-01"}]
    assert "48MT" not in {m["event_id"] for m in tech.run(consistency.apply_derived(_ds(sh))).missing_status}
    # Config Project_Without_Status = Yes → the earlier rule (projected from zero)
    old = tech.run(_ds(_af_sheets(config=[{"Setting": "Project_Without_Status", "Value": "Yes"}])))
    assert set(old.events["Event_ID"]) >= {"24MT", "36MT", "48MT"} and old.missing_status == []


# ───────────────────────── #10 unit type inference ─────────────────────────

def _type_sheets(thrust=True, components=None):
    sh = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}],
          "Fleet": [{"Tail": "TS-TYP", "Aircraft_Family": "A320ceo", "MSN": 9701, "LHENG_ESN": "V71003", "RHENG_ESN": "V71005"}],
          "Components": components or [{"Component_ID": "V71003", "Unit_Kind": "ENGINE", "Unit_Type": None},
                                       {"Component_ID": "V71005", "Unit_Kind": "ENGINE", "Unit_Type": None}],
          "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Driver": "FH", "Hard_Limit": 20000,
                      "TAT_Days": 60},
                     {"Unit_Kind": "ENGINE", "Unit_Type": "CFM56", "Event_ID": "PRSV", "Driver": "FH", "Hard_Limit": 20000}],
          "Unit_Status": [{"Unit_ID": u, "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 19000} for u in ("V71003", "V71005")],
          "Utilization": [{"Unit_ID": "TS-TYP", "Annual_FH": 3000, "Annual_FC": 1500}],
          "Leases": [{"Lease_ID": "L-TYP", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-TYP", "Leased_Owned": "Leased",
                      "Delivery_Date": "2026-01-01", "Redelivery_Date": "2030-12-31", "Currency": "USD", "Monthly_Rent": 0}],
          "Lease_Events": [{"Lease_ID": "L-TYP", "Event_ID": "PRSV", "Unit_ID": u, "Payment_Type": "MR", "Method": "FLAT",
                            "Basis": "FH", "Rate": 100, "Reimbursable": "Yes"} for u in ("V71003", "V71005")]}
    if thrust:
        sh["Thrust_Map"] = [{"Aircraft_Type": "A320ceo", "Engine_Type": "V2527-A5", "Thrust": "27K"}]
    return sh


def test_unit_type_from_thrust_map():
    ds = _ds(_type_sheets())
    inf = tech.infer_unit_types(ds)
    assert inf["V71003"]["type"] == "V2500" and inf["V71003"]["source"] == "thrust_map"
    proj = tech.run(ds)
    assert set(proj.events["Unit_ID"]) == {"V71003", "V71005"}            # PRSV now projected on both engines
    cf = ca.cashflow_by_asset(ds, proj, "TS-TYP", mode="combined")
    assert not [m for m in cf["missing_status"] if "no engine type" in m["text"]]


def test_unit_type_from_the_aircraft_family_and_clear_text_without_one():
    other = {"Tail": "TS-OTH", "Aircraft_Family": "A320ceo", "MSN": 9702, "LHENG_ESN": "V72001"}
    sh = _type_sheets(thrust=False)
    sh["Fleet"] = sh["Fleet"] + [other]
    sh["Components"] = sh["Components"] + [{"Component_ID": "V72001", "Unit_Kind": "ENGINE", "Unit_Type": "V2500"}]
    inf = tech.infer_unit_types(_ds(sh))
    assert inf["V71003"] == {"type": "V2500", "kind": "ENGINE", "source": "aircraft_family", "family": "A320ceo"}
    # nothing to infer from: the missing-status text says what to set and where
    sh = _type_sheets(thrust=False)
    sh["Thrust_Map"] = [{"Aircraft_Type": "A320ceo", "Engine_Type": "V2500", "Thrust": "27K"},
                        {"Aircraft_Type": "A320ceo", "Engine_Type": "CFM56", "Thrust": "27K"}]   # two types: ambiguous
    ds = _ds(sh)
    proj = tech.run(ds)
    cf = ca.cashflow_by_asset(ds, proj, "TS-TYP", mode="combined")
    txt = " ".join(m["text"] for m in cf["missing_status"])
    assert ("Engine V71003 has no engine type — set Unit_Type in My Database → Fleet → Engines & APUs "
            "(V2500 or CFM56 expected for A320ceo)") in txt


def test_missing_status_route(client):  # noqa: F811
    c = client
    assert c.get("/forecast/missing-status").json() == []
    _upload(c, _af_sheets())
    got = c.get("/forecast/missing-status").json()
    assert sorted(m["event_id"] for m in got) == ["24MT", "36MT", "48MT"]
    assert c.get("/forecast/events").json() == []           # Event Log: nothing projected without status
