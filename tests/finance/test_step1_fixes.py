"""Step 1 tester round (2026-12-18) — engine fixes, fictional numbers only.

F1/F16 a closed balance is its own line (Close paid = cash to the airline, Close kept = no cash), never a claim;
a part close leaves the rest with the old unit. F3 a carry is a Transfer pair (no cash). F4 EOL → MR, MIRROR in
the airline's favour: cash to the airline, the reserve starts at 0. F5 EOL → MR on a mid-month date: condition
on the day before, the month split by days. F10 MR → EOL: the MR balance stays until redelivery and is settled
there (offset_against_eol default | retained_by_lessor). F17 an EOL rate whose unit leaves the lease is settled
at removal. F23 one label (a removed unit keeps its position), tag "history"."""
import pandas as pd
import pytest

from fleet_erp.financial import cashflow_asset as ca
from fleet_erp.financial import engine as fe
from fleet_erp.financial import labels as L

from test_plan_20261218 import _at, _eol, _eol_proj, _hist, _rpl


def _transfer(amount, date="2027-03-14"):
    ref = f"CARRY-E1-E2-{date}"
    return [{"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E1", "Date": date, "Type": "Transfer", "Reference": ref,
             "Amount": -amount},
            {"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E2", "Date": date, "Type": "Transfer", "Reference": ref,
             "Amount": amount}]


# ─────────────── F3 carry = Transfer pair ───────────────

def test_f3_carry_is_a_transfer_pair_no_cash():
    df = fe.run(_rpl(ledger=_transfer(450280.00)), None)
    tr = df[df["type"] == "MR_TRANSFER"]
    assert sorted(tr["amount"].tolist()) == [-450280.00, 450280.00] and set(tr["line_type"]) == {"Transfer"}
    # E2 = 450,280.00 + 17,510.00 (15–31 Mar) = 467,790.00, then 499,720.00 in April
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E2")["amount"].tolist() == [467790.00]
    assert _at(df, "MR_BALANCE", "2027-04-01", unit_id="E2")["amount"].tolist() == [499720.00]
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")["amount"].tolist() == [0.00]
    assert _at(df, "MR_CLAIM", "2027-03-01").empty                                      # not a claim
    # MR paid and the reserve stay MR paid − claims ± transfers: E1's March MR is still 14,420.00
    assert _at(df, "MR_ACCRUAL", "2027-03-01", unit_id="E1")["amount"].tolist() == [14420.00]
    # the March balance tag is not "actual" (a transfer is no invoice)
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E2")["tag"].tolist() == ["history"]


def test_f3_later_utilisation_change_keeps_the_arithmetic():
    """February flown 0 FH: E1 holds 31,930.00 less. A fixed opening balance would hide it on E2; the Transfer
    keeps E2 = 450,280.00 moved + its own MR, and E1 = its MR − 450,280.00."""
    ds = _rpl(ledger=_transfer(450280.00))
    h = ds.sheets["Historic_Utilization"]
    h.loc[(h["Year"] == 2027) & (h["Month"] == 2), ["FHs", "FCs"]] = 0
    df = fe.run(ds, None)
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")["amount"].tolist() == [-31930.00]
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E2")["amount"].tolist() == [467790.00]


def test_f3_cash_totals_leave_transfers_out():
    t = ca._totals([{"month": "2027-03-01", "currency": "USD", "line_type": "MR_TRANSFER", "amount": 450280.00},
                    {"month": "2027-03-01", "currency": "USD", "line_type": "MR_TRANSFER", "amount": -450280.00},
                    {"month": "2027-03-01", "currency": "USD", "line_type": "BALANCE_KEPT", "amount": -1000.00},
                    {"month": "2027-03-01", "currency": "USD", "line_type": "BALANCE_CLOSED", "amount": -400000.00},
                    {"month": "2027-03-01", "currency": "USD", "line_type": "MR_ACCRUAL", "amount": 14420.00}])
    assert t == [{"month": "2027-03-01", "currency": "USD", "rent": 0.0, "mr": 14420.00, "eol": 0.0, "event_costs": 0.0,
                  "claims": 0.0, "closed": -400000.00, "own_share": 0.0, "total": -385580.00}]


# ─────────────── F1 / F16 closed balance ───────────────

def _close(kind, amount):
    return [{"Lease_ID": "L-RPL-01", "Event_ID": "PRSV", "Unit_ID": "E1", "Date": "2027-03-14", "Type": kind,
             "Reference": "CLOSE-E1-2027-03-14", "Amount": amount}]


def test_f1_part_close_paid_rest_stays_with_the_old_unit():
    df = fe.run(_rpl(ledger=_close("Close paid", 400000.00)), None)
    cl = _at(df, "BALANCE_CLOSED", "2027-03-01", unit_id="E1")
    assert cl["amount"].tolist() == [-400000.00] and cl["line_type"].tolist() == ["Balance closed"]
    assert _at(df, "MR_CLAIM", "2027-03-01").empty
    # 450,280.00 − 400,000.00 = 50,280.00 stays with E1 (claimable)
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")["amount"].tolist() == [50280.00]


def test_f16_close_kept_by_the_lessor_is_no_cash():
    df = fe.run(_rpl(ledger=_close("Close kept", 450280.00)), None)
    k = _at(df, "BALANCE_KEPT", "2027-03-01", unit_id="E1")
    assert k["amount"].tolist() == [-450280.00] and _at(df, "BALANCE_CLOSED", "2027-03-01").empty
    assert _at(df, "MR_BALANCE", "2027-03-01", unit_id="E1")["amount"].tolist() == [0.00]
    assert "MR_RETAINED" in fe.NON_CASH_TYPES and "BALANCE_KEPT" in fe.NON_CASH_TYPES


# ─────────────── F4 / F5 EOL → MR ───────────────

def test_f4_mirror_negative_settlement_is_cash_to_the_airline():
    p = {"type_change_date": "2027-01-01", "type_change_to": "MR", "eol_to_reserve": True}
    ds = _eol("2026-10-31", "EOL", p)
    le = ds.sheets["Lease_Events"]
    le.loc[:, "EOL_Direction"] = "MIRROR"
    le.loc[:, "Delivery_Condition"] = 12000
    df = fe.run(ds, _eol_proj("2026-10-31"))
    eol = _at(df, "EOL_COMP", "2027-01-01")
    # (9,500 − 12,000) × 50.00 = −125,000.00: the lessor pays the airline; nothing goes into the reserve
    assert eol["amount"].tolist() == [-125000.00] and pd.isna(eol["balance_after"].iloc[0])
    assert "paid to the airline" in eol["note"].iloc[0]
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [15500.00]


def test_f5_eol_to_mr_mid_month_splits_the_month_by_days():
    p = {"type_change_date": "2027-01-15", "type_change_to": "MR", "eol_to_reserve": True}
    df = fe.run(_eol("2026-10-31", "EOL", p), _eol_proj("2026-10-31"))
    eol = _at(df, "EOL_COMP", "2027-01-01")
    # condition on 14 Jan 2027: 9,500 + 310 × 14/31 = 9,640 → (9,640 − 2,000) × 50.00 = 382,000.00 (not 390,500.00)
    assert eol["units"].iloc[0] == pytest.approx(7640.0) and eol["amount"].tolist() == [382000.00]
    # MR from 15 Jan: 17/31 × 310 = 170 FH × 50.00 = 8,500.00
    assert _at(df, "MR_ACCRUAL", "2027-01-01")["amount"].tolist() == [8500.00]
    assert _at(df, "MR_BALANCE", "2027-01-01")["amount"].tolist() == [390500.00]


# ─────────────── F10 MR → EOL ───────────────

def _mr_to_eol(extra=None):
    p = {"type_change_date": "2027-01-01", "type_change_to": "EOL", **(extra or {})}
    return fe.run(_eol("2026-12-31", "MR", p, _hist("E7", "2026-10-01", "2026-12-01", 310, 155)), _eol_proj("2026-12-31"))


def test_f10_mr_balance_stays_until_redelivery_and_offsets_the_eol():
    df = _mr_to_eol()
    for m in ("2027-01-01", "2028-06-01", "2029-11-01"):
        assert _at(df, "MR_BALANCE", m)["amount"].tolist() == [46500.00]                   # still claimable
    off = _at(df, "EOL_OFFSET", "2029-12-01")
    assert off["amount"].tolist() == [-46500.00] and off["balance_after"].tolist() == [0.00]
    assert _at(df, "MR_BALANCE", "2029-12-01")["amount"].tolist() == [0.00]
    assert _at(df, "EOL_COMP", "2029-12-01")["amount"].tolist() == [558000.00]
    # end-of-lease cash = 558,000.00 − 46,500.00
    t = ca._totals([{"month": "2029-12-01", "currency": "USD", "line_type": x["type"], "amount": x["amount"]}
                    for _, x in df[df["month"] == pd.Timestamp("2029-12-01")].iterrows()])
    assert t[0]["eol"] == 511500.00


def test_f10_retained_by_lessor_is_a_line_and_no_cash():
    df = _mr_to_eol({"mr_balance_at_eol": "retained_by_lessor"})
    r = _at(df, "MR_RETAINED", "2029-12-01")
    assert r["amount"].tolist() == [46500.00] and _at(df, "EOL_OFFSET", "2029-12-01").empty
    assert _at(df, "MR_BALANCE", "2029-12-01")["amount"].tolist() == [0.00]


# ─────────────── F17 EOL rate of a removed unit ───────────────

def test_f17_eol_rate_ending_before_redelivery_is_settled_at_removal():
    ds = _eol("2026-10-31", "EOL", {})
    ds.sheets["Lease_Events"].loc[:, "Rate_End_Date"] = "2027-01-14"
    df = fe.run(ds, _eol_proj("2026-10-31"))
    eol = df[df["type"] == "EOL_COMP"]
    # condition on 14 Jan 2027 9,640 − 2,000 = 7,640 FH × 50.00 = 382,000.00, in January 2027 (not at redelivery)
    assert eol["month"].tolist() == [pd.Timestamp("2027-01-01")] and eol["amount"].tolist() == [382000.00]
    assert "settled at removal" in eol["note"].iloc[0]


# ─────────────── F23 one label, tag "history" ───────────────

def test_f23_removed_unit_keeps_its_position_in_the_label():
    mv = [{"Unit_ID": "E1", "Tail": "TS-RPL", "Position": "LH", "Installed_Date": "2026-01-01", "Removed_Date": "2027-03-14"}]
    assert L.positions([], [{"Component_ID": "E1", "Position": None}], mv) == {"E1": "LH"}
    out = ca.cashflow_by_asset(_rpl(), None, "TS-RPL", mode="performed")
    labels = {x["rate_label"] for x in out["lines"] if x["unit_id"] == "E1"}
    assert labels == {"PRSV · LH E1"}
    df = fe.run(_rpl(), None)
    assert "computed" not in set(df["tag"].dropna())

