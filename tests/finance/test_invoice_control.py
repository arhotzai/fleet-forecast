"""Invoice Controlling — docs/finance/specs/cashflow_by_asset.md §9 (Example I1, §9.2 wordings, §9.3
threshold, §9.4 explanations, §9.5 status). Pure functions; the routes (sqlite + fake Supabase) are in
tests/store/test_invoice_control_api.py. All names, serials and numbers are fictional; the AI is never
called (the model's answer is written out here)."""
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from fleet_erp.financial import invoice_control as ic
from fleet_erp.financial.engine import flag_difference
from fleet_erp.financial.engine import r2 as fe_r2
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.store import invoices as inv

M = "−"


# ─────────────────────────── fixture of I1 (spec §9) ───────────────────────────

def i1_sheets(**over):
    """Lease L-INV on TS-INV (900111 LH, 900222 RH, APU 7001), status month Nov 2026."""
    hu = [{"Tail": "TS-INV", "Year": 2026, "Month": m, "FHs": 300.0, "FCs": 150} for m in range(1, 12)]
    hu += [{"Tail": "900111", "Year": 2026, "Month": 10, "FHs": 300.0, "FCs": 150},
           {"Tail": "900222", "Year": 2026, "Month": 10, "FHs": 290.0, "FCs": 145},
           {"Tail": "7001", "Year": 2026, "Month": 10, "FHs": 250.0, "FCs": 0}]
    sh = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}],
          "Fleet": [{"Tail": "TS-INV", "Aircraft_Family": "A320X", "MSN": 9301, "LHENG_ESN": "900111",
                     "RHENG_ESN": "900222", "APU_SN": "7001"}],
          "Utilization": [{"Unit_ID": "TS-INV", "Annual_FH": 3600, "Annual_FC": 1800}],
          "Leases": [{"Lease_ID": "L-INV", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-INV", "Leased_Owned": "Leased",
                      "Lessor": "Fictional Lessor One", "Delivery_Date": "2026-01-01",
                      "Redelivery_Date": "2030-12-31", "Currency": "USD", "Monthly_Rent": 300000}],
          "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "CFMX", "Event_ID": "PRSV",
                      "Event_Name": "Performance restoration", "Driver": "FH"},
                     {"Unit_Kind": "ENGINE", "Unit_Type": "CFMX", "Event_ID": "LLP", "Event_Name": "LLP replacement",
                      "Driver": "FC"},
                     {"Unit_Kind": "APU", "Unit_Type": "APUX", "Event_ID": "APU", "Event_Name": "APU shop visit",
                      "Driver": "FH"},
                     {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "6Y", "Event_Name": "6 year check",
                      "Driver": "CALENDAR_MONTHS"}],
          "Lease_Events": [
              {"Lease_ID": "L-INV", "Event_ID": "PRSV", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH",
               "Rate": 100.0, "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 4.0,
               "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual"},
              {"Lease_ID": "L-INV", "Event_ID": "LLP", "Unit_ID": "900111", "Payment_Type": "MR", "Method": "FLAT",
               "Basis": "FC", "Rate": 60.0},
              {"Lease_ID": "L-INV", "Event_ID": "APU", "Unit_ID": "7001", "Payment_Type": "MR", "Method": "FLAT",
               "Basis": "APU_HR", "Rate": 30.0},
              {"Lease_ID": "L-INV", "Event_ID": "6Y", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH",
               "Rate": 12480.0}],
          "Historic_Utilization": hu}
    sh.update(over)
    return sh


LG = {"Lease_ID": "L-INV", "Event_ID": "LG", "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 5000.0,
      "Params": json.dumps({"covers": ["NOSE_LG", "MLG_LH", "MLG_RH"]})}


def _ds(sheets):
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _proj():
    cols = ["Date", "Unit_ID", "Unit_Kind", "Unit_Type", "Tail", "Event_ID", "Event", "TAT_Days", "Return_Date", "Trigger"]
    return SimpleNamespace(events=pd.DataFrame(columns=cols), unit_series=[], dates=[])


def control(sheets=None):
    c = ic.Control(_ds(sheets or i1_sheets()), _proj(), "L-INV")
    assert c.ok
    return c


def _ln(no, desc, lt, amount, label, qty=None, unit=None, rate=None):
    """One extracted line, as the (stubbed) model returns it."""
    return {"Invoice_No": "INV-0001", "Line_No": no, "Lease_ID": None, "Event_ID": None, "Unit_ID": None,
            "Year": 2026, "Month": 10, "Line_Type": lt, "Quantity": qty, "Quantity_Unit": unit, "Rate": rate,
            "Amount": amount, "Currency": "USD", "Notes": None, "Description": desc, "Rate_Label": label}


# the model's answer for INV-0001 (I1): wording → its pick
I1_LINES = [
    _ln(1, "Eng #1 Perf. Restoration 300.0 EFH @ 100.00", "MR", 30000.00, "PRSV · LH 900111", 300.0, "EFH", 100.00),
    _ln(2, "Eng #2 Perf. Restoration 300.0 EFH @ 100.00", "MR", 30000.00, "PRSV · RH 900222", 300.0, "EFH", 100.00),
    _ln(3, "ENGINE LLP RESERVE – ESN 900111 158 CYC @ 60.00", "MR", 9480.00, "LLP · LH 900111", 158, "CYC", 60.00),
    _ln(4, "APU MR 250.0 APU HRS @ 32.50", "MR", 8125.00, "APU · APU 7001", 250.0, "APU HRS", 32.50),
    _ln(5, "Airframe 6 Year Check Reserve", "MR", 12500.00, "6Y"),
    _ln(6, "Basic Rent October 2026", "Rent", 302000.00, "Rent"),
    _ln(7, "Late payment interest", "Other", 412.50, None),
]


def matched_i1(c=None):
    c = c or control()
    lines = ic.match_lines(I1_LINES, c, "2026-10")
    for ln in lines:
        ln["Doc_ID"] = "D-I1"
    return c, lines


# ─────────────────────────── I1: grid numbers, flags, explanations ───────────────────────────

def test_invoice_control_grid_and_explanations():
    c, lines = matched_i1()
    assert [ln["Rate_Label"] for ln in lines] == ["PRSV · LH 900111", "PRSV · RH 900222", "LLP · LH 900111",
                                                   "APU · APU 7001", "6Y", "Rent", None]
    g = ic.grid(c, "maintenance", lines, {}, "2026-10", "2026-10")
    assert [col["rate_label"] for col in g["columns"]] == ["6Y", "LLP · LH 900111", "PRSV · LH 900111",
                                                           "PRSV · RH 900222", "APU · APU 7001"]
    assert g["columns"][2]["label"] == "PRSV · LH 900111" and g["columns"][2]["position"] == "LH"
    (row,) = g["rows"]
    assert row["month"] == "2026-10-01"
    cells = row["cells"]
    want = {  # label: (estimate, invoiced, difference, flagged)
        "PRSV · LH 900111": (31200.00, 30000.00, -1200.00, True),
        "PRSV · RH 900222": (30160.00, 30000.00, -160.00, True),
        "LLP · LH 900111": (9000.00, 9480.00, 480.00, True),
        "APU · APU 7001": (7500.00, 8125.00, 625.00, True),
        "6Y": (12480.00, 12500.00, 20.00, False)}
    for lab, (est, invd, diff, fl) in want.items():
        x = cells[lab]
        assert (x["estimate"], x["invoiced"], x["difference"], x["flagged"]) == (est, invd, diff, fl), lab
        assert x["status"] == "to_review" and x["doc_ids"] == ["D-I1"] and x["estimate_source"] == "estimate"
    assert cells["PRSV · RH 900222"]["difference_pct"] == -0.53
    e1 = cells["PRSV · LH 900111"]["explanation"]
    assert e1 == {"category": "escalation_not_applied",
                  "text": f"Escalation not applied (rate {M}1,200.00) · invoiced 100.00, rate in force 104.00",
                  "utilisation_part": 0.0, "rate_part": -1200.00, "residual": 0.0,
                  "rate_invoiced": 100.0, "rate_in_force": 104.0}
    e2 = cells["PRSV · RH 900222"]["explanation"]
    assert (e2["category"], e2["rate_part"], e2["utilisation_part"], e2["residual"]) == \
        ("escalation_not_applied", -1200.00, 1040.00, 0.0)
    assert e2["text"] == (f"Escalation not applied (rate {M}1,200.00); utilisation differs (+1,040.00); residual 0.00"
                          " · invoiced 100.00, rate in force 104.00")
    e3 = cells["LLP · LH 900111"]["explanation"]
    assert (e3["category"], e3["utilisation_part"], e3["text"]) == \
        ("utilisation_differs", 480.00, "Utilisation differs (+480.00)")
    e4 = cells["APU · APU 7001"]["explanation"]
    assert (e4["category"], e4["rate_part"], e4["text"]) == ("wrong_rate", 625.00, "Wrong rate (+625.00) · invoiced 32.50, rate in force 30.00")
    assert cells["6Y"]["explanation"] is None
    assert cells["PRSV · LH 900111"]["lines"] == [{"doc_id": "D-I1", "invoice_no": "INV-0001", "line_no": "1",
                                                  "status": "pending", "amount": 30000.00, "doc_type": "invoice",
                                                  "role": "original", "counted": True, "why": None}]
    (tot,) = row["totals"]
    assert tot == {"currency": "USD", "estimate": 90340.00, "invoiced": 90105.00, "difference": -235.00}
    # line 7 is an "other line", listed under the grid
    assert [(o["line_no"], o["reason"], o["description"]) for o in g["other_lines"]] == \
        [("7", "other", "Late payment interest")]

    r = ic.grid(c, "rent", lines, {}, "2026-10", "2026-10")
    assert [col["rate_label"] for col in r["columns"]] == ["Rent"]
    rent = r["rows"][0]["cells"]["Rent"]
    assert (rent["estimate"], rent["invoiced"], rent["difference"], rent["flagged"]) == \
        (300000.00, 302000.00, 2000.00, True)
    assert rent["explanation"]["category"] == "unknown" and rent["explanation"]["text"] == "Unknown"
    assert r["other_lines"] == []


def test_grid_rows_from_delivery_to_status_month_and_no_invoice_cells():
    c, lines = matched_i1()
    g = ic.grid(c, "rent", [], {})
    assert [x["month"] for x in g["rows"]][:1] == ["2026-01-01"] and g["rows"][-1]["month"] == "2026-11-01"
    # invoice control starts at the status month − 3 when nothing was uploaded (review P2-5): earlier
    # months are never "awaiting invoice"
    assert g["control_from"] == "2026-08-01" and g["rows"][0]["before_control"] is True
    assert g["rows"][0]["cells"]["Rent"]["status"] == "none"
    assert g["rows"][7]["month"] == "2026-08-01" and not g["rows"][7]["before_control"]
    assert g["rows"][7]["cells"]["Rent"] == {
        "estimate": 300000.00, "estimate_source": "estimate", "quantity": 1.0, "quantity_unit": "MONTH",
        "rate": 300000.0, "invoiced": None, "difference": None, "difference_pct": None, "flagged": False,
        "status": "awaiting_invoice", "explanation": None, "doc_ids": [], "lines": [],
        "possible_duplicate": False}
    # rent invoiced in advance extends the rows to that month (projected estimate)
    adv = [dict(_ln(1, "Basic Rent February 2027", "Rent", 300000.00, "Rent"), Year=2027, Month=2, Doc_ID="D-2")]
    g = ic.grid(c, "rent", ic.match_lines(adv, c), {})
    assert g["rows"][-1]["month"] == "2027-02-01"
    feb = g["rows"][-1]["cells"]["Rent"]
    assert (feb["estimate_source"], feb["invoiced"], feb["flagged"]) == ("projected", 300000.00, False)


def test_difference_threshold_boundary():
    assert not flag_difference(1.00, 0.00) and flag_difference(1.01, 0.00)
    c = control()
    for amount, flagged in ((12542.40, False), (12542.41, True)):        # 0.5 % of 12,480.00 = 62.40
        lines = ic.match_lines([_ln(5, "Airframe 6 Year Check Reserve", "MR", amount, "6Y")], c, "2026-10")
        for ln in lines:
            ln["Doc_ID"] = "D-6Y"
        cell = ic.grid(c, "maintenance", lines, {}, "2026-10", "2026-10")["rows"][0]["cells"]["6Y"]
        assert cell["flagged"] is flagged, amount
        assert (cell["explanation"] or {}).get("category") == ("unknown" if flagged else None)


def test_rent_escalation_not_applied():
    sh = i1_sheets()
    sh["Leases"] = [{**sh["Leases"][0], "Rent_Escalation_Pct": 3.0, "Rent_Escalation_Date": "2026-07-01"}]
    c = control(sh)
    assert c.estimate("2026-10", "Rent")["estimate"] == 309000.00
    lines = ic.match_lines([_ln(6, "Basic Rent October 2026", "Rent", 300000.00, "Rent")], c, "2026-10")
    for ln in lines:
        ln["Doc_ID"] = "D-R"
    cell = ic.grid(c, "rent", lines, {}, "2026-10", "2026-10")["rows"][0]["cells"]["Rent"]
    assert cell["flagged"] and cell["explanation"] == {
        "category": "escalation_not_applied", "text": f"Escalation not applied (rate {M}9,000.00)",
        "utilisation_part": None, "rate_part": -9000.00, "residual": 0.0,
        "rate_invoiced": None, "rate_in_force": 309000.0}


def test_estimate_never_uses_invoiced_or_ledger_amounts():
    """An approved line (and its ledger row) never becomes its own estimate."""
    led = [{"Lease_ID": "L-INV", "Event_ID": "PRSV", "Unit_ID": "900111", "Date": "2026-10-01", "Type": "Accrual",
            "Reference": "INV-0001/1", "Amount": 30000.00, "Currency": "USD"}]
    il = [{**I1_LINES[0], "Doc_ID": "D-I1", "Lease_ID": "L-INV", "Event_ID": "PRSV", "Unit_ID": "900111",
           "Approved": True}]
    c = control(i1_sheets(MR_Ledger=led, Invoice_Lines=il))
    assert c.estimate("2026-10", "PRSV · LH 900111")["estimate"] == 31200.00


# ─────────────────────────── §9.2 matching ───────────────────────────

def _match(desc, label, lt="MR", qty=None, unit=None, sheets=None):
    c = control(sheets or i1_sheets(Lease_Events=i1_sheets()["Lease_Events"] + [LG]))
    (ln,) = ic.match_lines([_ln(1, desc, lt, 100.0, label, qty, unit)], c, "2026-10")
    return ln


@pytest.mark.parametrize("desc,model,want", [
    ("Eng #2 Perf. Restoration", "PRSV · RH 900222", "PRSV · RH 900222"),
    ("No. 1 Engine Restoration Reserve – 300.0 EFH", "PRSV · LH 900111", "PRSV · LH 900111"),
    ("ENGINE LLP RESERVE – ESN 900111 (158 CYC)", "LLP · LH 900111", "LLP · LH 900111"),
    ("APU Hourly Reserve 250.0 APU HRS", "APU · APU 7001", "APU · APU 7001"),
    ("Airframe 6 Year Check Reserve", "6Y", "6Y"),
    ("Landing Gear Overhaul Reserve (NLG/MLG)", "LG", "LG"),
])
def test_matching_the_six_wordings(desc, model, want):
    ln = _match(desc, model)
    assert ln["Rate_Label"] == want and ln["Allocation"] == "allocated" and ln["Lease_ID"] == "L-INV"
    assert ln["match"]["confidence"] >= 0.9 and (ln["Year"], ln["Month"]) == (2026, 10)
    c = control(i1_sheets(Lease_Events=i1_sheets()["Lease_Events"] + [LG]))
    col = c.column(want)
    assert (ln["Event_ID"], ln["Unit_ID"]) == (col["event_id"], col["unit_id"])


def test_candidates_given_to_the_model():
    c = control(i1_sheets(Lease_Events=i1_sheets()["Lease_Events"] + [LG]))
    cands = {x["rate_label"]: x for x in c.candidates("2026-10")}
    assert list(cands) == ["Rent", "6Y", "LLP · LH 900111", "PRSV · LH 900111", "PRSV · RH 900222", "APU · APU 7001", "LG"]
    p2 = cands["PRSV · RH 900222"]
    assert {k: p2[k] for k in ("candidate_id", "event_id", "event_name", "unit_id", "serial", "position", "basis",
                               "rate_in_force", "estimate_quantity", "estimate_amount", "currency")} == \
        {"candidate_id": "PRSV · RH 900222", "event_id": "PRSV", "event_name": "Performance restoration",
         "unit_id": "900222", "serial": "900222", "position": "RH", "basis": "FH", "rate_in_force": 104.0,
         "estimate_quantity": 290.0, "estimate_amount": 30160.00, "currency": "USD"}
    assert cands["LG"]["covers"] == ["NOSE_LG", "MLG_LH", "MLG_RH"] and cands["APU · APU 7001"]["basis"] == "APUH"


def test_position_from_unit_movements_in_that_month():
    sh = i1_sheets(Unit_Movements=[{"Unit_ID": "900222", "Tail": "TS-INV", "Position": "#1",
                                    "Installed_Date": "2026-09-01", "Removed_Date": "2026-12-31"}])
    c = control(sh)
    assert c.position("900222", "2026-10") == "LH" and c.position("900222", "2026-06") == "RH"


@pytest.mark.parametrize("desc,model,lt", [
    ("Engine Reserves – Oct 2026", "PRSV · LH 900111", "MR"),                 # two engine candidates, no serial / position
    ("Eng #2 Perf. Restoration", "PRSV · LH 900111", "MR"),                   # position #2 is not 900111's (LH)
    ("ENGINE LLP RESERVE – ESN 900222 (158 CYC)", "LLP · LH 900111", "MR"),   # serial is not the candidate's
    ("APU reserve 250 CYC", "APU · APU 7001", "MR"),                           # unit word FC ≠ APUH basis
    ("Engine reserve ESN 900111 / ESN 900222", "PRSV · LH 900111", "MR"),     # two serials
    ("Something unclear", None, "MR"),                                       # the model left it
    ("Late payment interest", "PRSV · LH 900111", "Other"),                   # type Other, never matched
])
def test_ambiguous_or_failed_check_is_not_assigned(desc, model, lt):
    ln = _match(desc, model, lt)
    assert ln["Rate_Label"] is None and ln["match"]["confidence"] == 0.0
    if lt == "MR":
        assert ln["Allocation"] == "unallocated" and ln["Event_ID"] is None and not inv.is_assigned(ln)
    assert ln["match"]["note"]


def test_text_helpers():
    assert ic.text_positions("Eng #2 Perf. Restoration") == {"RH"}
    assert ic.text_positions("No. 1 Engine Restoration Reserve – 300.0 EFH") == {"LH"}
    assert ic.text_positions("Left engine") == {"LH"} and ic.text_positions("Pos 2") == {"RH"}
    assert ic.text_positions("Invoice #12345 ENGINE LLP 158 CYC") == set()
    assert ic.text_bases("300.0 EFH") == {"FH"} and ic.text_bases("158 CYC") == {"FC"}
    assert ic.text_bases("250.0 APU HRS") == {"APUH"} and ic.text_bases("250 HRS") == {"FH", "APUH"}
    assert ic.text_bases("monthly") == {"MONTH"} and ic.text_bases("Basic Rent October 2026") == set()
    assert ic.text_serials("ENGINE LLP RESERVE – ESN900111", {"900111", "900222"}) == {"900111"}


# ─────────────────────────── §9.5 status ───────────────────────────

def _st(no, state, lt="MR", assigned=True):
    ln = {"Line_No": no, "Line_Type": lt, "Lease_ID": "L" if assigned else None, "Event_ID": "E" if lt == "MR" else None,
          "Allocation": "allocated" if assigned else "unallocated", "Approved": state == "approved",
          "Notes": "Rejected: no" if state == "rejected" else None}
    return ln


def test_status_derivation():
    assert inv.doc_status([_st(1, "pending"), _st(2, "approved")]) == "pending_approval"
    assert inv.doc_status([_st(1, "approved"), _st(2, "approved"), _st(3, "pending", "Other")]) == "approved"
    assert inv.doc_status([_st(1, "approved"), _st(2, "approved")], {"2"}) == "approved_with_difference"
    assert inv.doc_status([_st(1, "approved"), _st(2, "rejected", "Rent")]) == "approved_with_difference"
    assert inv.doc_status([_st(1, "rejected"), _st(2, "rejected")]) == "rejected"
    # an unassigned line still pending does not hold the invoice once the assigned ones are decided
    assert inv.doc_status([_st(1, "approved"), _st(2, "pending", assigned=False)]) == "approved"
    assert inv.doc_status([_st(1, "pending", assigned=False)]) == "pending_approval"
    assert inv.line_state({"Approved": "Yes"}) == "approved" and inv.line_state({"Notes": "Rejected: x"}) == "rejected"


def test_idle_without_finance_sheets():
    c = ic.Control(_ds({"Fleet": [{"Tail": "X"}]}), _proj(), "L-INV")
    assert not c.ok and c.candidates() == []
    g = ic.grid(c, "maintenance", [], {})
    assert g["idle"] is True and g["rows"] == [] and g["columns"] == []
    assert ic.Control(None, None, "L-INV").ok is False


# ─────────────────────────── extraction: candidates in, Rate_Label out (stub client, no API call) ───────────

def test_extraction_gets_the_candidates_and_returns_rate_labels(monkeypatch):
    from fleet_erp.store import extract
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(extract.ExtractionUnavailable) as e:
        extract.extract_invoice_lines(b"%PDF-1.4", "application/pdf", "inv.pdf", candidates=[{"rate_label": "6Y"}])
    assert e.value.status == 503 and "ANTHROPIC_API_KEY" in str(e.value)
    sent = {}

    class _Msgs:
        def create(self, **kw):
            sent.update(kw)
            body = {"invoice_no": "INV-0001", "invoice_date": "2026-11-05", "issuer": "Fictional Lessor One",
                    "currency": "USD", "warnings": [],
                    "lines": [{k: v for k, v in I1_LINES[1].items()}]}
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(body))],
                                   stop_reason="end_turn", model=kw["model"])

    c = control()
    out = extract.extract_invoice_lines(b"%PDF-1.4", "application/pdf", "inv.pdf",
                                        client=SimpleNamespace(messages=_Msgs()), candidates=c.candidates("2026-10"))
    assert sent["model"] == extract.MODEL == "claude-sonnet-5-5"
    props = sent["output_config"]["format"]["schema"]["properties"]["lines"]["items"]["properties"]
    assert {"Description", "Rate_Label"} <= set(props)
    prompt = sent["messages"][0]["content"][1]["text"]
    assert "PRSV · RH 900222" in prompt and '"position":"RH"' in prompt
    (ln,) = out["lines"]
    assert (ln["Rate_Label"], ln["Description"]) == ("PRSV · RH 900222", "Eng #2 Perf. Restoration 300.0 EFH @ 100.00")


# ─────────────────────────── maintenance claims (plan §5.5) ───────────────────────────

def claims_sheets():
    """I1 + a recorded PRSV shop visit of 900111 on 10 Jun 2026 (TAT 60 → claim month Aug 2026)."""
    sh = i1_sheets()
    sh["Lease_Events"][0] = {**sh["Lease_Events"][0], "Reimbursable": "Yes"}
    sh["Events"][0] = {**sh["Events"][0], "TAT_Days": 60}
    sh["Event_History"] = [{"Unit_ID": "900111", "Event_ID": "PRSV", "Event_Date": "2026-06-10", "Cost": 2000000,
                            "Currency": "USD"}]
    return sh


def test_claim_invoice_against_the_computed_claim_of_the_visit():
    from fleet_erp.financial import cashflow_asset as ca
    c = control(claims_sheets())
    # the estimate = the computed claim of that visit in the per-asset cash flow (no ledger, no invoices)
    cf = ca.cashflow_by_asset(_ds(claims_sheets()), _proj(), "TS-INV", mode="combined")
    (v,) = [x for x in cf["visits"] if x["visit_id"] == "900111|2026-06-10"]
    claim = abs(v["claim"])
    assert claim > 0 and v["claim_month"] == "2026-08-01"                   # 10 Jun + 60 days TAT → August
    assert c.claims[("2026-08-01", "PRSV · LH 900111")]["estimate"] == claim
    g0 = ic.grid(c, "claims", [], {})
    (row,) = g0["rows"]
    cell = row["cells"]["PRSV · LH 900111"]
    assert (row["month"], cell["estimate"], cell["status"], cell["visit"]["visit_id"]) == \
        ("2026-08-01", claim, "awaiting_invoice", "900111|2026-06-10")
    # a reimbursement invoice dated September, printed positive (claim + 400.00) → stored as a claim (cash in)
    raw = [dict(_ln(1, "PRSV reimbursement ESN 900111 shop visit June 2026", "MR", claim + 400.00,
                    "PRSV · LH 900111"), Month=9, Doc_ID="D-C")]
    lines = ic.match_lines(ic.as_claims(raw), c)
    assert lines[0]["Amount"] == -(claim + 400.00) and ic.line_category(lines[0]) == "claims"
    for ln in lines:
        ln["Doc_ID"] = "D-C"
    assert ic.cell_key(lines[0], c) == ("claims", "2026-08-01", "PRSV · LH 900111")
    cell = ic.grid(c, "claims", lines, {})["rows"][0]["cells"]["PRSV · LH 900111"]
    assert (cell["invoiced"], cell["difference"], cell["status"]) == (fe_r2(claim + 400.00), 400.00, "to_review")
    assert cell["flagged"] is (400.00 > max(0.005 * claim, 1.00))
    # not in the maintenance tab
    assert ic.grid(c, "maintenance", lines, {}, "2026-08", "2026-09")["rows"][0]["cells"]["PRSV · LH 900111"]["lines"] == []
    # a claim before any visit of that reserve has nowhere to land → other lines, reason no_visit
    early = [dict(lines[0], Month=3, Line_No=2)]
    g = ic.grid(c, "claims", early, {})
    assert [(o["line_no"], o["reason"]) for o in g["other_lines"]] == [("2", "no_visit")]


# ─────────────────────────── lease found from the invoice (plan §5.1) ───────────────────────────

def _two_leases():
    sh = i1_sheets()
    sh["Leases"] = sh["Leases"] + [
        {"Lease_ID": "L-ENG", "Asset_Kind": "ENGINE", "Asset_ID": "900333", "Leased_Owned": "Leased",
         "Lessor": "Engine Lessor Two", "Delivery_Date": "2026-01-01", "Redelivery_Date": "2028-12-31",
         "Currency": "USD", "Monthly_Rent": 40000},
        {"Lease_ID": "L-OLD", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-INV", "Leased_Owned": "Leased",
         "Lessor": "Fictional Lessor One", "Delivery_Date": "2020-01-01", "Redelivery_Date": "2025-12-31",
         "Currency": "USD", "Monthly_Rent": 250000}]
    return sh


def test_resolve_lease_from_asset_and_month():
    ds = _ds(_two_leases())
    oct_ = [dict(_ln(1, "Basic Rent", "Rent", 1.0, None))]
    r = ic.resolve_lease(ds, {"asset_ref": "TS-INV", "lessor": "Fictional Lessor One Ltd"}, oct_)
    assert r["lease_id"] == "L-INV" and r["reason"] == "asset"             # L-OLD ended before Oct 2026
    r = ic.resolve_lease(ds, {"asset_ref": "9301"}, [dict(oct_[0], Year=2024)])  # MSN, 2024 → the old lease
    assert r["lease_id"] == "L-OLD"
    r = ic.resolve_lease(ds, {}, [dict(_ln(1, "Eng #2 Perf. Restoration ESN 900222", "MR", 1.0, None))])
    assert r["lease_id"] == "L-INV" and "installed" in r["reason"]           # ESN found in the wording
    r = ic.resolve_lease(ds, {"asset_ref": "900333"}, oct_)
    assert r["lease_id"] == "L-ENG"
    # nothing names the asset → the user picks; the lessor narrows the list
    r = ic.resolve_lease(ds, {"lessor": "Engine Lessor Two"}, oct_)
    assert r["lease_id"] is None and [x["lease_id"] for x in r["candidates"]] == ["L-ENG"]
    assert set(r["candidates"][0]) == {"lease_id", "asset", "label"}
    r = ic.resolve_lease(ds, {}, oct_)
    assert r["lease_id"] is None and [x["lease_id"] for x in r["candidates"]] == ["L-ENG", "L-INV"]
    # two leases on the asset in that month → ambiguous
    sh = _two_leases()
    sh["Leases"][2] = {**sh["Leases"][2], "Redelivery_Date": "2026-12-31"}
    r = ic.resolve_lease(_ds(sh), {"asset_ref": "TS-INV"}, oct_)
    assert r["lease_id"] is None and r["reason"] == "several leases fit"
    assert [x["lease_id"] for x in r["candidates"]] == ["L-INV", "L-OLD"]
    assert ic.resolve_lease(ds, {}, oct_, lease_hint="L-ENG")["lease_id"] == "L-ENG"


def test_global_candidates_cover_every_lease():
    cands = ic.global_candidates(_ds(_two_leases()), "2026-10")
    got = {(x["lease_id"], x["rate_label"]) for x in cands}
    assert got == {("L-INV", "Rent"), ("L-INV", "PRSV · LH 900111"), ("L-INV", "PRSV · RH 900222"),
                   ("L-INV", "LLP · LH 900111"), ("L-INV", "APU · APU 7001"), ("L-INV", "6Y"), ("L-ENG", "Rent")}
    # the labels equal the lease's own columns (the post-check runs on those)
    c = control(_two_leases())
    assert {x["rate_label"] for x in cands if x["lease_id"] == "L-INV"} == \
        {col["rate_label"] for col in c.columns} | {"Rent"}


# ─────────────────────────── invoice list and search (plan §5.5) ───────────────────────────

def _list_fixture():
    docs = {"D1": {"doc_id": "D1", "kind": "Invoice", "invoice_no": "INV-0001", "invoice_date": "2026-11-05",
                   "lessor": "Fictional Lessor One", "lease_id": "L-INV", "asset_id": "TS-INV",
                   "status": "pending_approval", "total_amount": 102105.00, "currency": "USD",
                   "notes": "Invoice Controlling (maintenance)", "file_name": "inv1.pdf"},
            "D2": {"doc_id": "D2", "kind": "Invoice", "invoice_no": "CL-0002", "invoice_date": "2026-09-20",
                   "lessor": "Fictional Lessor One", "lease_id": "L-INV", "asset_id": "TS-INV",
                   "status": "approved", "total_amount": -250000.00, "currency": "USD",
                   "notes": "Invoice Controlling (claims)", "file_name": "claim.pdf"},
            "D3": {"doc_id": "D3", "kind": "Contract", "file_name": "lease.pdf"}}
    lines = [dict(x, Doc_ID="D1", Lease_ID="L-INV") for x in I1_LINES[:5]] + \
        [dict(_ln(1, "PRSV reimbursement ESN 900111", "MR", -250000.00, "PRSV · LH 900111"), Doc_ID="D2",
              Lease_ID="L-INV", Event_ID="PRSV", Unit_ID="900111", Month=9, Approved=True)]
    return docs, lines


def test_invoice_list_filters():
    from fleet_erp.store.extract import validate_search
    docs, lines = _list_fixture()
    ds = _ds(i1_sheets())

    def ids(**f):
        return [r["doc_id"] for r in ic.invoice_list(docs, lines, ds, validate_search(f))]
    assert ids() == ["D1", "D2"]                                     # newest first, contracts left out
    row = ic.invoice_list(docs, lines, ds, validate_search({}))[0]
    assert (row["categories"], row["month_from"], row["month_to"], row["board_status"], row["assets"]) == \
        (["maintenance"], "2026-10-01", "2026-10-01", "to_review", ["TS-INV"])
    assert ids(category="claims") == ["D2"] and ids(category="maintenance") == ["D1"]
    assert ids(asset="TS-INV") == ["D1", "D2"] and ids(asset="900111") == ["D1", "D2"] and ids(asset="X") == []
    assert ids(text="PRSV reimbursement") == ["D2"] and ids(text="llp") == ["D1"]
    assert ids(**{"from": "2026-01", "to": "2026-09"}) == ["D2"]
    assert ids(status="to_review") == ["D1"] and ids(status="approved") == ["D2"]
    assert ids(min_amount=200000) == ["D2"] and ids(max_amount=200000) == ["D1"]
    assert ids(invoice_no="cl-") == ["D2"] and ids(lessor="lessor one") == ["D1", "D2"]
    assert ids(lease_id="L-OTHER") == []
    assert [r["doc_type"] for r in ic.invoice_list(docs, lines, ds, validate_search({}))] == ["invoice", "invoice"]


def test_search_text_to_filters_stub_client(monkeypatch):
    from fleet_erp.store import extract
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(extract.ExtractionUnavailable):
        extract.parse_invoice_search("PRSV claims for TS-INV first half of 2026")
    sent = {}

    class _Msgs:
        def create(self, **kw):
            sent.update(kw)
            body = {"category": "claims", "lease_id": None, "asset": "TS-INV", "lessor": None, "from": "2026-01",
                    "to": "2026-6", "status": "bogus", "min_amount": None, "max_amount": None, "invoice_no": None,
                    "text": "PRSV"}
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(body))],
                                   stop_reason="end_turn", model=kw["model"])
    out = extract.parse_invoice_search("PRSV claims for TS-INV first half of 2026", {"leases": []}, "2026-12-17",
                                       client=SimpleNamespace(messages=_Msgs()))
    assert out["filters"] == {"category": "claims", "lease_id": None, "asset": "TS-INV", "lessor": None,
                              "from": "2026-01", "to": "2026-06", "status": None, "min_amount": None,
                              "max_amount": None, "invoice_no": None, "text": "PRSV"}
    assert sent["model"] == "claude-sonnet-5-5"
    assert set(sent["output_config"]["format"]["schema"]["properties"]) == set(extract.SEARCH_KEYS)
    assert extract.validate_search({"category": "Maintenance reserves", "drop": "x", "min_amount": "12.5"}) == \
        {**{k: None for k in extract.SEARCH_KEYS}, "category": "maintenance", "min_amount": 12.5}


# ─────────────────────────── several documents for one item and period (plan §8) ───────────────────────────

def _prsv1(doc, no, amount, doc_type="invoice", refers_to=None, **kw):
    c, lines = matched_i1()
    ln = dict(lines[0], Doc_ID=doc, Invoice_No=no, Amount=amount, **kw)
    return ic.tag_lines([ln], "maintenance", doc_type, refers_to)[0]


def _cell1(lines):
    c, _ = matched_i1()
    return ic.grid(c, "maintenance", lines, {}, "2026-10", "2026-10")["rows"][0]["cells"]["PRSV · LH 900111"]


def test_credit_and_debit_notes_net_against_the_invoice():
    a = _prsv1("D1", "INV-0001", 30000.00)
    cn = _prsv1("D2", "CN-0001", 1200.00, "credit_note", "INV-0001")      # printed positive → stored negative
    assert cn["Amount"] == -1200.00 and cn["Doc_Type"] == "credit_note" and cn["Refers_To"] == "INV-0001"
    cell = _cell1([a, cn])
    assert (cell["invoiced"], cell["difference"], cell["flagged"], cell["possible_duplicate"]) == \
        (28800.00, -2400.00, True, False)
    assert cell["parts"] == {"invoices": 30000.00, "debit_notes": 0.0, "credit_notes": -1200.00, "not_counted": 0.0}
    assert [(x["role"], x["counted"]) for x in cell["lines"]] == [("original", True), ("credit_note", True)]
    dn = _prsv1("D3", "DN-0001", 1200.00, "debit_note")
    cell = _cell1([a, cn, dn])
    assert (cell["invoiced"], cell["flagged"], cell["parts"]["debit_notes"]) == (30000.00, True, 1200.00)
    # a claim: an invoice is money back (negative), its credit note reduces it (positive)
    cl = ic.tag_lines([dict(a, Amount=5000.00)], "claims", "invoice")[0]
    cc = ic.tag_lines([dict(a, Amount=500.00)], "claims", "credit_note")[0]
    assert (cl["Amount"], cc["Amount"], ic.line_category(cc)) == (-5000.00, 500.00, "claims")


def test_second_invoice_is_a_possible_duplicate_until_decided():
    a = _prsv1("D1", "INV-0001", 30000.00)
    for b, why in [(_prsv1("D2", "INV-0001", 29000.00), "same invoice number as INV-0001"),
                   (_prsv1("D2", "INV-0009", 30000.00), "same amount as INV-0001"),
                   (_prsv1("D2", "INV-0009", 500.00), "same period and lessor as INV-0001")]:
        cell = _cell1([a, b])
        assert (cell["invoiced"], cell["status"], cell["possible_duplicate"]) == (30000.00, "to_review", True)
        assert [(x["role"], x["counted"], x["why"]) for x in cell["lines"]] == \
            [("original", True, None), ("possible_duplicate", False, why)]
        assert cell["parts"]["not_counted"] == b["Amount"]
    # approved as additional → counted; rejected as duplicate → not counted, no longer to review
    a_ok = dict(a, Approved=True)
    cell = _cell1([a_ok, _prsv1("D2", "INV-0009", 500.00, Additional=True, Approved=True)])
    assert (cell["invoiced"], [x["role"] for x in cell["lines"]], cell["possible_duplicate"]) == \
        (30500.00, ["original", "additional"], False)
    cell = _cell1([a_ok, dict(_prsv1("D2", "INV-0009", 30000.00), Notes="Rejected: duplicate")])
    assert (cell["invoiced"], cell["status"], [x["role"] for x in cell["lines"]]) == \
        (30000.00, "approved_with_difference", ["original", "rejected"])


def test_replacing_invoice_counts_instead_of_the_earlier_one():
    a = _prsv1("D1", "INV-0001", 30000.00)
    r = _prsv1("D2", "INV-0001R", 31200.00, refers_to="INV-0001")
    cell = _cell1([a, r])
    assert (cell["invoiced"], cell["difference"], cell["flagged"]) == (31200.00, 0.0, False)
    assert [(x["role"], x["counted"], x["why"]) for x in cell["lines"]] == \
        [("replaced", False, "replaced by INV-0001R"), ("replacement", True, "replaces INV-0001")]
    c, _ = matched_i1()
    roles = ic.line_roles(c, [a, r])
    assert roles[("D2", "1")]["replaced"] == [("D1", "1")]
    # the earlier one rejected → the later one is simply the invoice
    cell = _cell1([dict(a, Notes="Rejected: wrong rate"), _prsv1("D2", "INV-0002", 31200.00)])
    assert [x["role"] for x in cell["lines"]] == ["rejected", "original"] and cell["invoiced"] == 31200.00
    # arrival order follows the documents' upload time, not the list order
    docs = {"D1": {"uploaded_at": "2026-11-06T09:00:00"}, "D2": {"uploaded_at": "2026-11-05T09:00:00"}}
    rl = ic.roles([a, _prsv1("D2", "INV-0009", 30000.00)], docs)
    assert rl == {0: ("possible_duplicate", "same amount as INV-0009"), 1: ("original", None)}


def test_doc_meta_round_trip():
    n = ic.doc_notes("claims", "credit_note", "CL-0001")
    assert n == "Invoice Controlling (claims) · credit_note · refers to CL-0001"
    assert ic.doc_meta({"notes": n}) == {"category": "claims", "doc_type": "credit_note", "refers_to": "CL-0001",
                                         "hash": None, "manual": False, "controlled": True}
    assert ic.doc_meta({"notes": None}) == {"category": None, "doc_type": "invoice", "refers_to": None, "hash": None,
                                            "manual": False, "controlled": False}
    h = ic.doc_notes("rent", file_hash="0123456789abcdef0123456789abcdef", manual=True)
    assert ic.doc_meta({"notes": h})["hash"] == "0123456789abcdef0123456789abcdef" and ic.doc_meta({"notes": h})["manual"]


def test_ledger_rows_for_notes_and_replacements():
    from fleet_erp.store import invoices
    base = {"Doc_ID": "D", "Lease_ID": "L-INV", "Event_ID": "PRSV", "Unit_ID": "900111", "Year": 2026, "Month": 9,
            "Line_Type": "MR", "Currency": "USD"}
    rows = invoices.approval_ledger_rows([
        dict(base, Invoice_No="CN-1", Line_No=1, Amount=-1200.0, Doc_Type="credit_note", Category="maintenance"),
        dict(base, Invoice_No="CL-1", Line_No=1, Amount=-5000.0, Category="claims"),
        dict(base, Invoice_No="CN-2", Line_No=1, Amount=500.0, Doc_Type="credit_note", Category="claims")], {})
    assert sorted((r["Type"], r["Amount"], r["Reference"]) for r in rows) == [
        ("Accrual", -1200.0, "CN-1/1"), ("Adjustment", 500.0, "CN-2/1"), ("Claim", 5000.0, "CL-1/1")]
    back = invoices.reversal_rows(rows, "INV-9")
    assert sorted((r["Type"], r["Amount"], r["Reference"], r["Notes"]) for r in back) == [
        ("Accrual", 1200.0, "CN-1/1 replaced", "replaced by INV-9"),
        ("Adjustment", -500.0, "CN-2/1 replaced", "replaced by INV-9"),
        ("Adjustment", 5000.0, "CL-1/1 replaced", "replaced by INV-9")]
