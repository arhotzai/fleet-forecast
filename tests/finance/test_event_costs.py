"""Event_Costs (docs/finance/CASHFLOW_INVOICE_PLAN.md §1) — all data fictional.

Lookup: the row with the largest Active_From_Year ≤ the visit year; amount = Cost ×
(1 + Escalation_Pct/100)^(year − Cost_Year), Cost_Year blank → Active_From_Year; an exact
Unit_Type row wins over a blank one (= every type of that kind); no active row → None.
Claims: Event_History cost → lease Params event_cost → Event_Costs → none.
"""
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from fleet_erp.financial import engine as fe
from fleet_erp.financial.event_costs import event_cost, lookup
from fleet_erp.ingestion.loader import Dataset


def _ec(kind, typ, ev, cost, cur="USD", cost_year=None, pct=None, active=None, notes=None):
    return {"Unit_Kind": kind, "Unit_Type": typ, "Event_ID": ev, "Cost": cost, "Currency": cur,
            "Cost_Year": cost_year, "Escalation_Pct": pct, "Active_From_Year": active, "Notes": notes}


ROWS = [
    _ec("ENGINE", "V2600", "PRSV", 4500000, cost_year=2024, pct=3.0, active=2024, notes="old estimate"),
    _ec("ENGINE", "V2600", "PRSV", 5000000, cost_year=2026, pct=3.5, active=2026),
    _ec("ENGINE", None, "PRSV", 3800000, "EUR", cost_year=2025, pct=2.0, active=2025, notes="any engine type"),
    _ec("APU", "", "FH", 600000, cost_year=None, pct=4.0, active=2026),          # Cost_Year blank → 2026
    _ec("AIRFRAME", "A321X", "6Y", 1234567.89, cost_year=2025, pct=2.5, active=2025),
]


# ─────────────────────────── lookup ───────────────────────────

def test_history_rows_pick_the_latest_active_row():
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2023) is None                 # nothing active yet
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2024) == (4500000.00, "USD")
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2025) == (4635000.00, "USD")   # 4.5M × 1.03
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2026) == (5000000.00, "USD")   # newer row from 2026
    hit = lookup(ROWS, "ENGINE", "V2600", "PRSV", 2027)
    assert hit["active_from_year"] == 2026 and hit["cost"] == 5000000


def test_escalation_to_the_cent():
    # 5,000,000 × 1.035³ = 5,543,589.375 → 5,543,589.38 (half-up, exact — not float …374999)
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2029) == (5543589.38, "USD")
    # 1,234,567.89 × 1.025⁴ = 1,362,731.95133… → 1,362,731.95
    assert event_cost(ROWS, "AIRFRAME", "A321X", "6Y", 2029) == (1362731.95, "USD")
    # Cost_Year blank → Active_From_Year: 600,000 × 1.04² = 648,960.00
    assert event_cost(ROWS, "APU", "APU131", "FH", 2028) == (648960.00, "USD")


def test_blank_type_applies_to_every_type_and_exact_type_wins():
    # another engine type → the blank-type row: 3.8M × 1.02² = 3,953,520.00 EUR
    assert event_cost(ROWS, "ENGINE", "CFM-X", "PRSV", 2027) == (3953520.00, "EUR")
    # V2600 has its own row → that one, even though the blank-type row is also active
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2027)[1] == "USD"
    # exact rows not active yet (2023 < 2024) but the blank one neither (2025) → None
    assert event_cost(ROWS, "ENGINE", "V2600", "PRSV", 2023) is None
    # case / spacing does not matter; AIRCRAFT is read as AIRFRAME
    assert event_cost(ROWS, " engine ", "v2600", "prsv", 2026) == (5000000.00, "USD")
    assert event_cost(ROWS, "AIRCRAFT", "A321X", "6Y", 2025) == (1234567.89, "USD")


def test_no_active_row_or_no_sheet_gives_none():
    assert event_cost(ROWS, "ENGINE", "V2600", "HSI", 2030) is None                   # unknown event
    assert event_cost(ROWS, "PROPELLER", "", "PRSV", 2030) is None                   # unknown kind
    assert event_cost([], "ENGINE", "V2600", "PRSV", 2030) is None
    assert event_cost(None, "ENGINE", "V2600", "PRSV", 2030) is None
    assert event_cost(Dataset(sheets={}), "ENGINE", "V2600", "PRSV", 2030) is None    # sheet missing
    assert event_cost(Dataset(sheets={"Event_Costs": pd.DataFrame()}), "ENGINE", "V2600", "PRSV", 2030) is None
    assert event_cost([_ec("ENGINE", "V2600", "PRSV", None, active=2020)], "ENGINE", "V2600", "PRSV", 2030) is None


def test_accepts_dataset_workbook_dataframe_and_timestamps():
    df = pd.DataFrame(ROWS)
    want = (5000000.00, "USD")
    assert event_cost(Dataset(sheets={"Event_Costs": df}), "ENGINE", "V2600", "PRSV", 2026) == want
    assert event_cost({"Event_Costs": df}, "ENGINE", "V2600", "PRSV", 2026) == want
    assert event_cost(df, "ENGINE", "V2600", "PRSV", pd.Timestamp("2026-07-01")) == want
    # numbers typed as text (a new Data editor table) read the same
    txt = [_ec("ENGINE", "V2600", "PRSV", "5,000,000", cost_year="2026", pct="3.5", active="2026")]
    assert event_cost(txt, "ENGINE", "V2600", "PRSV", "2029") == (5543589.38, "USD")


# ─────────────────────────── engine: claim cost order ───────────────────────────

ECX = {"Lease_ID": "L-ECX-01", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-ECX", "Leased_Owned": "Leased",
       "Delivery_Date": "2023-11-01", "Redelivery_Date": "2030-10-25", "Currency": "USD"}
MT48 = {"Lease_ID": "L-ECX-01", "Event_ID": "48MT", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH",
        "Rate": 3400, "Rate_Start_Date": "2023-11-01", "Escalation_Pct": 3, "Escalation_Date": "2024-11-01",
        "Reimbursable": "Yes"}
EC_48MT = [_ec("AIRFRAME", "A320X", "48MT", 90000, cost_year=2024, pct=2.0, active=2024, notes="history"),
           _ec("AIRFRAME", "A320X", "48MT", 100000, cost_year=2026, pct=2.5, active=2026)]


def _run(params, event_costs=EC_48MT, as_of="2026-10-14", history=None, visit="2027-01-20", ob_date="2026-09-30"):
    ev = {**MT48, "Params": json.dumps(params)}
    events = [] if history else [{"Date": pd.Timestamp(visit), "Unit_ID": "TS-ECX", "Event_ID": "48MT"}]
    proj = SimpleNamespace(events=pd.DataFrame(events, columns=["Date", "Unit_ID", "Event_ID", "Trigger"]),
                           unit_series=[], dates=[])
    sheets = {"Config": [{"Setting": "As_Of_Date", "Value": as_of}, {"Setting": "MR_Without_Utilisation", "Value": "Yes"}],
              "Fleet": [{"Tail": "TS-ECX", "Aircraft_Family": "A320X", "Asset_Kind": "Aircraft"}],
              "Events": [{"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "48MT", "Driver": "CALENDAR_MONTHS",
                          "Hard_Limit": 48}],
              "Leases": [ECX], "Lease_Events": [ev],
              "MR_Opening_Balances": [{"Lease_ID": "L-ECX-01", "Event_ID": "48MT", "As_Of_Date": ob_date,
                                       "Balance": 140000.00, "Currency": "USD"}]}
    if event_costs is not None:
        sheets["Event_Costs"] = event_costs
    if history:
        sheets["Event_History"] = history
    res = fe.run_full(Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()}), proj)
    return res.lines, res.issues


def _at(df, typ, month):
    return df[(df["type"] == typ) & (df["month"] == pd.Timestamp(month))]


def test_claim_uses_event_costs_when_nothing_else_is_set():
    df, _ = _run({"reimbursement": "lesser_of_cost"})
    claim = _at(df, "MR_CLAIM", "2027-01-01")
    # 100,000 × 1.025^(2027 − 2026) = 102,500.00 (the 2024 row is history)
    assert claim["amount"].tolist() == [-102500.00]
    assert "lesser of event cost (Event_Costs) 102500.00" in claim["note"].iloc[0]
    bal_before = round(claim["balance_after"].iloc[0] + 102500.00, 2)
    assert bal_before > 102500.00                                                      # the rest stays
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].iloc[0] == pytest.approx(bal_before - 102500.00, abs=0.01)


def test_lease_event_cost_wins_over_event_costs():
    df, _ = _run({"reimbursement": "lesser_of_cost", "event_cost": 80000, "event_cost_escalation_pct": 0})
    claim = _at(df, "MR_CLAIM", "2027-01-01")
    assert claim["amount"].tolist() == [-80000.00] and "estimated event cost" in claim["note"].iloc[0]


def test_event_history_cost_wins_over_event_costs():
    hist = [{"Unit_ID": "TS-ECX", "Event_ID": "48MT", "Event_Date": "2026-08-10", "Cost": 95000.00, "Currency": "USD"}]
    df, _ = _run({"reimbursement": "lesser_of_cost"}, history=hist, ob_date="2026-06-30")
    claim = _at(df, "MR_CLAIM", "2026-08-01")
    assert claim["amount"].tolist() == [-95000.00] and "actual cost (Event_History)" in claim["note"].iloc[0]


def test_history_visit_without_cost_uses_event_costs():
    hist = [{"Unit_ID": "TS-ECX", "Event_ID": "48MT", "Event_Date": "2026-08-10"}]
    df, _ = _run({"reimbursement": "lesser_of_cost"}, history=hist, ob_date="2026-06-30")
    claim = _at(df, "MR_CLAIM", "2026-08-01")
    # visit in 2026 → the 2026 row, no escalation yet: 100,000.00
    assert claim["amount"].tolist() == [-100000.00] and "event cost (Event_Costs)" in claim["note"].iloc[0]


def test_no_event_costs_keeps_the_old_behaviour():
    df, issues = _run({"reimbursement": "lesser_of_cost"}, event_costs=None)
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [0.00]              # full balance used
    assert any("no event cost is known" in m for _, m in issues)
    df2, _ = _run({"reimbursement": "lesser_of_cost"}, event_costs=[])                   # empty sheet: same
    pd.testing.assert_frame_equal(df.reset_index(drop=True), df2.reset_index(drop=True))
    # full reimbursement: Event_Costs does not change the claim
    full_with, _ = _run({})
    full_without, _ = _run({}, event_costs=None)
    pd.testing.assert_frame_equal(full_with.reset_index(drop=True), full_without.reset_index(drop=True))


def test_event_costs_in_another_currency_is_flagged():
    rows = [_ec("AIRFRAME", "A320X", "48MT", 100000, "EUR", cost_year=2026, pct=0, active=2026)]
    df, issues = _run({"reimbursement": "lesser_of_cost"}, event_costs=rows)
    assert _at(df, "MR_CLAIM", "2027-01-01")["amount"].tolist() == [-100000.00]
    assert any("Event_Costs cost in EUR" in m and "no conversion made" in m for _, m in issues)
