"""Invoice reconciliation (invoice_reconciliation.md + user decision: flag every difference ≥ 0.01)
and approval effects (MR_Ledger only, never utilisation). All data fictional."""
import pandas as pd
import pytest

from fleet_erp.financial import reconcile as rc

M = pd.Timestamp


def _calc(month, typ, amount, units=None, rate=None, event=None, unit=None, period=1):
    return {"month": M(month), "lease_id": "L-PIE-01", "asset_id": "TS-PIE", "unit_id": unit, "event_id": event,
            "type": typ, "amount": amount, "currency": "USD", "units": units, "rate": rate, "period_no": period,
            "tag": "computed"}


CALC = pd.DataFrame([
    _calc("2026-08-01", "RENT", 276750.00, 1, 276750.00),
    _calc("2026-09-01", "RENT", 276750.00, 1, 276750.00),
    _calc("2026-08-01", "MR_ACCRUAL", 3747.75, 203.13, 18.45, "MLG_RH", "TS-PIE-LG"),
    _calc("2026-09-01", "MR_ACCRUAL", 2928.38, 158.72, 18.45, "MLG_RH", "TS-PIE-LG"),
    _calc("2026-09-01", "MR_BALANCE", 52348.61, event="MLG_RH", unit="TS-PIE-LG"),
    _calc("2027-03-01", "RENT", 128108.47, 14 / 31, 283668.75),
    _calc("2027-03-01", "RENT", 139838.71, 17 / 31, 255000.00, period=2),
])
LEV = pd.DataFrame([{"Lease_ID": "L-PIE-01", "Event_ID": "MLG_RH", "Unit_ID": None},
                    {"Lease_ID": "L-PIE-01", "Event_ID": "MLG_RH", "Unit_ID": None, "Period_No": 2}])
LEASES = pd.DataFrame([{"Lease_ID": "L-PIE-01", "Asset_ID": "TS-PIE", "Currency": "USD"}])


def _inv(rows):
    cols = ["Doc_ID", "Line_No", "Lease_ID", "Event_ID", "Unit_ID", "Year", "Month", "Line_Type", "Quantity",
            "Quantity_Unit", "Rate", "Amount", "Currency", "Approved"]
    return pd.DataFrame([dict(zip(cols, r)) for r in rows])


INVOICES = _inv([
    ("DOC-INV-2609", 1, "L-PIE-01", None, None, 2026, 9, "Rent", 1, "Month", 276750.00, 276750.00, "USD", "Yes"),
    ("DOC-INV-2609", 2, "L-PIE-01", "MLG_RH", None, 2026, 9, "MR", 159, "FC", 18.45, 2933.55, "USD", "Yes"),
    ("DOC-INV-2609", 3, "L-PIE-01", None, None, 2026, 9, "Other", None, None, None, 412.50, "USD", "Yes"),
    ("DOC-INV-2608", 1, "L-PIE-01", "MLG_RH", None, 2026, 8, "MR", 203.13, "FC", 18.91, 3841.19, "USD", "Yes"),
    ("DOC-INV-2608", 2, "L-PIE-01", "6Y", None, 2026, 8, "MR", 1, "Month", 1000.00, 1000.00, "USD", "Yes"),
    ("DOC-INV-2703", 1, "L-PIE-01", None, None, 2027, 3, "Rent", 1, "Month", None, 267947.18, "USD", "No"),
])


def _row(out, y, m, lt, event=""):
    return next(r for r in out["rows"] if r["year"] == y and r["month"] == m and r["line_type"] == lt
                and (r["event_id"] or "") == event and r["status"] != "calculated_only")


def test_examples_every_difference_flagged():
    out = rc.reconcile(INVOICES, CALC, LEV, LEASES)
    rent9 = _row(out, 2026, 9, "Rent")
    assert rent9["difference"] == 0.00 and rent9["result"] == "OK" and not rent9["flagged"]
    mr9 = _row(out, 2026, 9, "MR", "MLG_RH")       # Ex. 1: inside the old band, flagged under the new rule
    assert mr9["calculated_amount"] == 2928.38 and mr9["difference"] == 5.17
    assert mr9["difference_pct"] == pytest.approx(0.1765, abs=1e-4)
    assert mr9["flagged"] and mr9["result"] == "C09" and mr9["status"] == "matched"
    assert mr9["utilisation_part"] == pytest.approx(5.166, abs=1e-3) and mr9["rate_part"] == 0.0
    assert mr9["rounding_residual"] == pytest.approx(0.004, abs=1e-3)
    other = _row(out, 2026, 9, "Other")
    assert other["status"] == "invoice_only" and other["result"] == "UNMATCHED_INVOICE"
    mr8 = _row(out, 2026, 8, "MR", "MLG_RH")       # Ex. 2
    assert mr8["difference"] == 93.44 and mr8["difference_pct"] == pytest.approx(2.4932, abs=1e-3)
    assert mr8["flagged"] and "rate 18.9100" in mr8["message"]
    assert mr8["rate_part"] == pytest.approx(93.4398, abs=1e-4)
    six = _row(out, 2026, 8, "MR", "6Y")
    assert six["result"] == "UNMATCHED_INVOICE" and six["message"] == "event not in Lease_Events"
    rent8 = [r for r in out["rows"] if r["status"] == "calculated_only"]
    assert [(r["year"], r["month"], r["line_type"], r["calculated_amount"]) for r in rent8] == \
        [(2026, 8, "Rent", 276750.00)]
    mar = _row(out, 2027, 3, "Rent")              # Ex. 3: two period slices aggregated
    assert mar["calculated_amount"] == 267947.18 and mar["difference"] == 0.00 and not mar["flagged"]
    assert {f["code"] for f in out["flags"]} == {"C09"} and len(out["flags"]) == 2
    assert all(set(r) >= {"lease_id", "event_id", "unit_id", "year", "month", "line_type", "invoiced_quantity",
                          "invoiced_rate", "invoiced_amount", "calculated_quantity", "calculated_rate",
                          "calculated_amount", "difference", "difference_pct", "currency", "status", "flagged"}
               for r in out["rows"])


def test_old_rent_on_boundary_month_and_band_setting(monkeypatch):
    inv = _inv([("D", 1, "L-PIE-01", None, None, 2027, 3, "Rent", 1, "Month", None, 283668.75, "USD", None)])
    r = rc.reconcile(inv, CALC, LEV, LEASES)["rows"][0]
    assert r["difference"] == 15721.57 and r["flagged"]
    # the spec's tolerance band is one setting away
    monkeypatch.setattr(rc, "FLAG_MIN_DIFF", None)
    out = rc.reconcile(INVOICES, CALC, LEV, LEASES)
    assert not _row(out, 2026, 9, "MR", "MLG_RH")["flagged"]
    assert _row(out, 2026, 8, "MR", "MLG_RH")["flagged"]


def test_quantity_only_and_sub_cent_differences():
    inv = _inv([("D", 1, "L-PIE-01", "MLG_RH", None, 2026, 9, "MR", 158.72, "FC", 18.45, 2928.38, "USD", None)])
    r = rc.reconcile(inv, CALC, LEV, LEASES)["rows"][0]
    assert not r["flagged"] and r["result"] == "OK"
    inv = _inv([("D", 1, "L-PIE-01", "MLG_RH", None, 2026, 9, "MR", 158.72, "FC", 18.45, 2928.39, "USD", None)])
    assert rc.reconcile(inv, CALC, LEV, LEASES)["rows"][0]["flagged"]          # Δ 0.01


def test_negative_mr_matches_claim_and_duplicate_line():
    calc = pd.concat([CALC, pd.DataFrame([_calc("2026-09-01", "MR_CLAIM", -50000.0, event="MLG_RH",
                                                unit="TS-PIE-LG")])])
    inv = _inv([("D", 1, "L-PIE-01", "MLG_RH", None, 2026, 9, "MR", None, None, None, -50000.0, "USD", None),
                ("D", 1, "L-PIE-01", "MLG_RH", None, 2026, 9, "MR", None, None, None, -50000.0, "USD", None)])
    out = rc.reconcile(inv, calc, LEV, LEASES)
    claim = [r for r in out["rows"] if r["line_type"] == "Claim"]
    assert len(claim) == 1 and claim[0]["result"] == "OK"
    assert [f["code"] for f in out["flags"]] == ["DUP"]


def test_approved_invoice_effects_only_mr_ledger_never_utilisation():
    inv = INVOICES.copy()
    inv["Invoice_No"] = inv["Doc_ID"].str.replace("DOC-", "")
    inv["Reported_FC"] = [None, 159, None, 203.13, None, None]
    changes, ledger = rc.approved_invoice_effects(inv, CALC)
    assert [(g["Event_ID"], g["Date"], g["Type"], g["Amount"]) for g in ledger] == [
        ("MLG_RH", "2026-09-01", "Accrual", 2933.55), ("MLG_RH", "2026-08-01", "Accrual", 3841.19),
        ("6Y", "2026-08-01", "Accrual", 1000.00)]
    assert ledger[0]["Reference"] == "INV-2609/2" and ledger[0]["Unit_ID"] == ""
    ch = {c["event_id"]: c for c in changes}
    assert ch["MLG_RH"]["posted"] == 6774.74 and ch["MLG_RH"]["computed"] == 6676.13
    assert ch["MLG_RH"]["delta"] == 98.61 and ch["MLG_RH"]["months"] == ["2026-08", "2026-09"]
    assert not any("utilisation" in k for k in ch["MLG_RH"])        # no utilisation effect at all
    # approved invoices keep their differences flagged
    out = rc.reconcile(inv, CALC, LEV, LEASES)
    assert _row(out, 2026, 8, "MR", "MLG_RH")["approved"] and _row(out, 2026, 8, "MR", "MLG_RH")["flagged"]
    assert any("approved" in f["message"] for f in out["flags"])


def test_empty_inputs():
    out = rc.reconcile(pd.DataFrame(), pd.DataFrame())
    assert out["rows"] == [] and out["flags"] == []
    assert rc.approved_invoice_effects(pd.DataFrame()) == ([], [])
