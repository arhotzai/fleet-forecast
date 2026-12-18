"""Accounting close and invoice reminders — docs/finance/CASHFLOW_INVOICE_PLAN.md §5.4, §6. Fixed dates;
fictional data (the I1 fixture of test_invoice_control)."""
import importlib.util
import os

import pandas as pd

from fleet_erp.financial import accounting_close as ac
from fleet_erp.financial import engine as fe

_spec = importlib.util.spec_from_file_location("_ic_fx", os.path.join(os.path.dirname(__file__),
                                                                      "test_invoice_control.py"))
fx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fx)


def _cfg(*rows):
    return [{"Setting": "As_Of_Date", "Value": "2026-11-30"}] + [{"Setting": k, "Value": v} for k, v in rows]


def test_close_date_working_day_override_and_weekends():
    ds = fx._ds(fx.i1_sheets())
    assert ac.close_date("2026-11", ds) == pd.Timestamp("2026-12-07")      # Tue 1 … Fri 4, Mon 7 = day 5
    assert ac.close_date("2027-02", ds) == pd.Timestamp("2027-03-05")      # 1 Mar 2027 is a Monday
    assert ac.close_date("2026-08", ds) == pd.Timestamp("2026-09-07")
    ds3 = fx._ds(fx.i1_sheets(Config=_cfg(("Close_Working_Day", 3), ("Close_Reminder_Working_Days", 2))))
    assert ac.close_date("2026-11", ds3) == pd.Timestamp("2026-12-03") and ac.reminder_working_days(ds3) == 2
    dso = fx._ds(fx.i1_sheets(Accounting_Calendar=[{"Month": "2026-11", "Close_Date": "2026-12-10",
                                                     "Notes": "year-end audit"}]))
    assert ac.close_date("2026-11", dso) == pd.Timestamp("2026-12-10")     # the override wins
    assert ac.close_date("2026-10", dso) == pd.Timestamp("2026-11-06")
    assert ac.month_closing_next("2026-12-03", ds) == pd.Timestamp("2026-11-01")
    assert ac.month_closing_next("2026-12-07", ds) == pd.Timestamp("2026-11-01")
    assert ac.month_closing_next("2026-12-08", ds) == pd.Timestamp("2026-12-01")
    assert ac.month_closing_next("2026-12-08", dso) == pd.Timestamp("2026-11-01")
    assert ac.minus_working_days(pd.Timestamp("2026-12-07"), 3) == pd.Timestamp("2026-12-02")


def _oct_lines(states=None):
    """INV-0001 lines on L-INV, Oct 2026 (as matched), with decisions."""
    c, lines = fx.matched_i1()
    states = states or {}
    for ln in lines:
        st = states.get(int(ln["Line_No"]))
        ln["Approved"] = st == "approved"
        if st == "rejected":
            ln["Notes"] = "Rejected: no"
    return lines


def test_invoice_not_received_and_month_close_reminder():
    ds = fx._ds(fx.i1_sheets())
    fin = fe.run_full(ds, fx._proj())
    ns = ac.invoice_notifications(ds, fin.lines, _oct_lines(), today="2026-12-03", days=90)
    nr = [n for n in ns if n["kind"] == "invoice_not_received"]
    # Oct received; control starts with the first invoiced month (Oct: Sep never reminded, review P2-5);
    # rent billed in advance (due 1 Nov, reminded after 5 days); Nov reserves due by working day 10 of
    # Dec (14 Dec); Dec rent still within its grace on 3 Dec (review P2-4)
    assert [n["id"] for n in nr] == ["invoice_not_received:L-INV:rent:2026-11"]
    n = nr[-1]
    assert (n["title"], n["due_date"], n["asset_id"], n["category"], n["month"]) == \
        ("Invoice not received: Rent Nov 2026 · L-INV", "2026-11-01", "TS-INV", "rent", "2026-11-01")
    assert n["message"] == "No rent invoice for Nov 2026 (estimate 300,000.00 USD; due 1 Nov 2026)."
    later_nr = [n["id"] for n in ac.invoice_notifications(ds, fin.lines, _oct_lines(), "2026-12-15")
                if n["kind"] == "invoice_not_received"]
    assert later_nr == ["invoice_not_received:L-INV:maintenance:2026-11", "invoice_not_received:L-INV:rent:2026-11",
                        "invoice_not_received:L-INV:rent:2026-12"]
    (close,) = [n for n in ns if n["kind"] == "month_close_due"]
    assert (close["title"], close["month"], close["close_date"], close["not_received"], close["to_review"]) == \
        ("Month close Nov 2026 on 7 Dec 2026: 2 invoices not received", "2026-11-01", "2026-12-07", 2, 0)
    # before the reminder window (3 working days before 7 Dec = 2 Dec) and after the close: no reminder
    assert not [n for n in ac.invoice_notifications(ds, fin.lines, [], "2026-12-01") if n["kind"] == "month_close_due"]
    later = ac.invoice_notifications(ds, fin.lines, [], "2026-12-08")
    assert not [n for n in later if n["kind"] == "month_close_due"]
    # reserves of a month not ended are never "not received"; rent (billed in advance) is, after its grace
    assert [n["id"] for n in later if n["id"].endswith("2026-12")] == ["invoice_not_received:L-INV:rent:2026-12"]
    # pending lines of the closing month count as "to review"
    nov = [dict(x, Month=11, Doc_ID="D-NOV") for x in _oct_lines()]
    (close,) = [n for n in ac.invoice_notifications(ds, fin.lines, nov, "2026-12-03") if n["kind"] == "month_close_due"]
    assert (close["not_received"], close["to_review"]) == (0, 1)
    assert close["title"] == "Month close Nov 2026 on 7 Dec 2026: 0 invoices not received"
    assert close["message"] == "0 invoices not received; 1 invoice to review."
    assert ac.invoice_notifications(None, None, [], "2026-12-03") == []


def test_estimates_for_close():
    ds = fx._ds(fx.i1_sheets())
    lines = _oct_lines({1: "approved", 5: "approved"})
    res = ac.close_estimates(ds, fx._proj(), "2026-10", lines)
    assert (res["month"], res["close_date"]) == ("2026-10-01", "2026-11-06")
    got = {r["rate_label"]: r for r in res["lines"]}
    # 6Y approved; PRSV 900111 approved with a difference = already booked: apart, out of the totals (P1-4)
    assert set(got) == {"Rent", "LLP · LH 900111", "PRSV · RH 900222", "APU · APU 7001"}
    assert set(res["lines"][0]) == set(ac.CLOSE_KEYS)
    (p1,) = res["approved_with_difference"]
    assert (p1["rate_label"], p1["status"], p1["estimate"], p1["invoiced"], p1["difference"], p1["amount_to_book"]) == \
        ("PRSV · LH 900111", "approved_with_difference", 31200.00, 30000.00, -1200.00, 0.0)
    assert res["difference_totals"] == [{"currency": "USD", "direction": "to_pay", "label": "To pay",
                                         "difference": -1200.00}]
    assert res["totals"] == [{"currency": "USD", "direction": "to_pay", "label": "To pay",
                              "estimate": round(sum(r["estimate"] for r in res["lines"]), 2)}]
    p2 = got["PRSV · RH 900222"]
    assert (p2["status"], p2["quantity"], p2["quantity_unit"], p2["rate"], p2["serial"], p2["note"]) == \
        ("to_review", 290.0, "FH", 104.0, "900222", "290.0 FH × 104.00")
    assert (got["Rent"]["category"], got["Rent"]["note"], got["Rent"]["difference"]) == ("rent", "rent schedule", 2000.00)
    nov = ac.close_estimates(ds, fx._proj(), "2026-11", lines)
    assert {r["status"] for r in nov["lines"]} == {"not_received"} and len(nov["lines"]) == 6
    six = next(r for r in nov["lines"] if r["rate_label"] == "6Y")
    assert (six["estimate"], six["note"], six["difference"]) == (12480.00, "monthly rate 12,480.00", None)
    # rent + 6Y + LLP 150 FC × 60.00 + PRSV 2 × 300 FH × 104.00 + APU 300 h × 30.00 (aircraft hours)
    assert nov["totals"] == [{"currency": "USD", "direction": "to_pay", "label": "To pay",
                              "estimate": 300000.00 + 12480.00 + 9000.00 + 62400.00 + 9000.00}]
    csv = ac.export_csv(res)
    assert csv.splitlines()[0] == ("Lease,Asset,Serial,Category,Direction,Line,Quantity,Unit,Rate,Estimate,Currency,"
                                   "Status,Invoiced,Difference,Basis")
    assert "To review" in csv and "Approved with difference" in csv and "Maintenance reserves" in csv
    assert "accrual" not in csv.lower()
    x = pd.read_excel(__import__("io").BytesIO(ac.export_xlsx(nov)), sheet_name=None)
    assert set(x) == {"Estimates for close", "Approved with difference", "Summary"}
    assert set(x["Estimates for close"]["Status"]) == {"Not received"} and "To pay USD" in set(x["Summary"]["Month"])
    assert ac.close_estimates(None, None, "2026-10", [])["lines"] == []


def test_estimates_for_close_include_claims():
    ds = fx._ds(fx.claims_sheets())
    res = ac.close_estimates(ds, fx._proj(), "2026-08", [])
    from fleet_erp.financial import cashflow_asset as ca
    cf = ca.cashflow_by_asset(ds, fx._proj(), "TS-INV", mode="combined")
    (v,) = [x for x in cf["visits"] if x["visit_id"] == "900111|2026-06-10"]
    claim = [r for r in res["lines"] if r["category"] == "claims"]
    assert [(r["rate_label"], r["estimate"], r["status"]) for r in claim] == [("PRSV · LH 900111", abs(v["claim"]),
                                                                               "not_received")]
    assert claim[0]["note"] == "PRSV visit 900111, 10 Jun – 9 Aug 2026"            # no raw ids (P3-5)
    assert claim[0]["direction"] == "to_receive"
    assert [t["direction"] for t in res["totals"]] == ["to_pay", "to_receive"]
