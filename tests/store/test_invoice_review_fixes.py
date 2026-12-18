"""Regression tests for the Invoice Controlling product review of 18 Dec 2026
(docs/qa/PRODUCT_REVIEW_INVOICES_20261218_0834.md): P1-1 … P1-10 and the P2 additions. The review's FAKE
workbook (lease L-QIC on TS-QIC, MSN 9911, engines QE201 / QE202, APU QA801, fictional lessor); the AI
reader is stubbed — the real API is never called."""
import io
import json

import pandas as pd
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from helpers import USERS, XLSX, make_store, to_xlsx
from api import main
from fleet_erp import store as store_mod
from fleet_erp.financial import accounting_close as ac
from fleet_erp.financial import invoice_control as ic
from fleet_erp.store import extract

def sheets():
    months = [(2025, m) for m in range(7, 13)] + [(2026, m) for m in range(1, 12)]
    hu = [{"Tail": "TS-QIC", "Year": y, "Month": m, "FHs": 310.0, "FCs": 155} for y, m in months]
    # own engine / APU rows Oct 2026 (what the lessor bills)
    hu += [{"Tail": "QE201", "Year": 2026, "Month": 10, "FHs": 305.0, "FCs": 150},
           {"Tail": "QE202", "Year": 2026, "Month": 10, "FHs": 310.0, "FCs": 155},
           {"Tail": "QA801", "Year": 2026, "Month": 10, "FHs": 200.0, "FCs": 0}]
    return {
     "Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}, {"Setting": "Base_Currency", "Value": "USD"},
                {"Setting": "Close_Working_Day", "Value": 4}, {"Setting": "Close_Reminder_Working_Days", "Value": 3}],
     "Accounting_Calendar": [{"Month": "2026-11", "Close_Date": "2026-12-09", "Notes": "QA override"}],
     "Fleet": [{"Tail": "TS-QIC", "Aircraft_Family": "A320X", "MSN": 9911, "Operator": "QA FAKE AIR", "Leased_Owned": "Leased",
                "Delivery_Date": "2025-07-01", "Redelivery_Date": "2029-12-31",
                "LHENG_ESN": "QE201", "RHENG_ESN": "QE202", "APU_SN": "QA801", "Asset_Kind": "Aircraft"}],
     "Components": [{"Component_ID": "QE201", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Installed_On_Tail": "TS-QIC", "Position": "LH"},
                    {"Component_ID": "QE202", "Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Installed_On_Tail": "TS-QIC", "Position": "RH"},
                    {"Component_ID": "QA801", "Unit_Kind": "APU", "Unit_Type": "APS3200", "Installed_On_Tail": "TS-QIC", "Position": "APU"}],
     "Unit_Types": [{"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "LLP_Driver": "NONE"},
                    {"Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "LLP_Driver": "FC", "LLP_Link_To_Event": "PRSV"},
                    {"Unit_Kind": "APU", "Unit_Type": "APS3200", "LLP_Driver": "NONE"}],
     "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Event_ID": "PRSV", "Event_Name": "Performance restoration", "Driver": "FH", "Hard_Limit": 22000, "TAT_Days": 60},
                {"Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Event_ID": "LLP", "Event_Name": "LLP replacement", "Driver": "FC"},
                {"Unit_Kind": "APU", "Unit_Type": "APS3200", "Event_ID": "APU_SV", "Event_Name": "APU shop visit", "Driver": "APUH", "Hard_Limit": 6000, "TAT_Days": 30},
                {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "6Y", "Event_Name": "6 year check", "Driver": "CALENDAR_MONTHS", "Hard_Limit": 72, "TAT_Days": 21}],
     "Utilization": [{"Unit_ID": "TS-QIC", "Unit_Kind": "AIRFRAME", "Annual_FH": 3720, "Annual_FC": 1860},
                     {"Unit_ID": "QE201", "Unit_Kind": "ENGINE", "Annual_FH": 3720, "Annual_FC": 1860},
                     {"Unit_ID": "QE202", "Unit_Kind": "ENGINE", "Annual_FH": 3720, "Annual_FC": 1860},
                     {"Unit_ID": "QA801", "Unit_Kind": "APU", "Annual_FH": 3720, "Annual_FC": 1860, "Annual_APU_Hours": 2400}],
     "Historic_Utilization": hu,
     "Unit_Status": [
       {"Unit_ID": "QE201", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 15000.0, "SLSV_FC": 7500, "TSN": 40000.0, "CSN": 20000, "TSN_CSN_As_Of": "2026-11-30"},
       {"Unit_ID": "QE202", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 2500.0, "SLSV_FC": 1250, "TSN": 30000.0, "CSN": 15000, "TSN_CSN_As_Of": "2026-11-30"},
       {"Unit_ID": "QA801", "Event_ID": "APU_SV", "Driver": "APUH", "SLSV_APUH": 3000.0, "TSN": 20000.0},
       {"Unit_ID": "TS-QIC", "Event_ID": "6Y", "Driver": "CALENDAR_MONTHS", "SLSV_Months": 40.0},
     ],
     "Event_History": [{"Unit_ID": "QE202", "Event_ID": "PRSV", "Event_Date": "2026-03-10", "TSN_At_Event": 27500.0, "CSN_At_Event": 13750,
                        "Workscope": "Performance", "Shop": "Fake Shop", "Cost": 4800000, "Currency": "USD", "Notes": "QA fake"}],
     "Leases": [{"Lease_ID": "L-QIC", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-QIC", "Asset_Type": "A320X", "Lessor": "Fictional Aero Lessor DAC",
                 "Leased_Owned": "Leased", "Delivery_Date": "2025-07-01", "Redelivery_Date": "2029-12-31", "Currency": "USD",
                 "Monthly_Rent": 250000, "Rent_Escalation_Pct": 2, "Rent_Escalation_Date": "2026-07-01", "Escalation_Frequency": "Annual"}],
     "Lease_Events": [
       {"Lease_ID": "L-QIC", "Event_ID": "PRSV", "Unit_ID": None, "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 110.0,
        "Rate_Start_Date": "2025-07-01", "Escalation_Pct": 3, "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual",
        "Reimbursable": "Yes", "Params": json.dumps({"reimbursement": "lesser_of_cost"})},
       {"Lease_ID": "L-QIC", "Event_ID": "LLP", "Unit_ID": "QE201", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FC", "Rate": 60.0,
        "Rate_Start_Date": "2025-07-01", "Reimbursable": "Yes"},
       {"Lease_ID": "L-QIC", "Event_ID": "LLP", "Unit_ID": "QE202", "Payment_Type": "MR", "Method": "FLAT", "Basis": "FC", "Rate": 60.0,
        "Rate_Start_Date": "2025-07-01", "Reimbursable": "Yes"},
       {"Lease_ID": "L-QIC", "Event_ID": "APU_SV", "Unit_ID": "QA801", "Payment_Type": "MR", "Method": "FLAT", "Basis": "APU_HR", "Rate": 25.0,
        "Rate_Start_Date": "2025-07-01", "Reimbursable": "Yes"},
       {"Lease_ID": "L-QIC", "Event_ID": "6Y", "Unit_ID": None, "Payment_Type": "MR", "Method": "FLAT", "Basis": "MONTH", "Rate": 8000.0,
        "Rate_Start_Date": "2025-07-01", "Reimbursable": "Yes", "Reimbursement_Cap": 400000},
     ],
     "Event_Costs": [
       {"Unit_Kind": "ENGINE", "Unit_Type": "CFM56-5B4", "Event_ID": "PRSV", "Cost": 5000000, "Currency": "USD", "Cost_Year": 2025, "Escalation_Pct": 4.0, "Active_From_Year": 2025},
       {"Unit_Kind": "APU", "Unit_Type": "APS3200", "Event_ID": "APU_SV", "Cost": 450000, "Currency": "USD", "Cost_Year": 2026, "Escalation_Pct": 3.0, "Active_From_Year": 2026},
       {"Unit_Kind": "AIRFRAME", "Unit_Type": "A320X", "Event_ID": "6Y", "Cost": 700000, "Currency": "USD", "Cost_Year": 2026, "Escalation_Pct": 3.0, "Active_From_Year": 2026},
     ],
     "MR_Opening_Balances": [
       {"Lease_ID": "L-QIC", "Event_ID": "PRSV", "Unit_ID": "QE202", "As_Of_Date": "2026-02-28", "Balance": 1000000, "Currency": "USD"},
     ],
    }


LESSOR = "Fictional Aero Lessor DAC"


def L(desc, lt, amount, label=None, y=2026, m=10, qty=None, unit=None, rate=None, ev=None, unit_id=None, ccy=None):
    return {"Description": desc, "Line_Type": lt, "Amount": amount, "Rate_Label": label, "Year": y, "Month": m,
            "Quantity": qty, "Quantity_Unit": unit, "Rate": rate, "Event_ID": ev, "Unit_ID": unit_id,
            "Lease_ID": None, "Notes": None, "Currency": ccy}


DOCS = {
    "INV-QIC-2610": {"invoice_date": "2026-11-03", "asset_ref": "MSN 9911", "category": "maintenance", "lines": [
        L("No. 1 Engine (ESN QE201) Performance Restoration Reserve 305 EFH @ USD 110.00", "MR", 33550.00,
          "PRSV · LH QE201", qty=305, unit="EFH", rate=110.00),
        L("Engine Pos. 2 PR Reserve 310 EFH @ 113.30", "MR", 35123.00, "PRSV · RH QE202", qty=310, unit="EFH",
          rate=113.30),
        L("LLP Reserve Eng #1 150 Cycles @ 60.00", "MR", 9000.00, None, qty=150, unit="Cycles", rate=60.0, ev="LLP"),
        L("LLP Reserve Eng #2 165 Cycles @ 60.00", "MR", 9900.00, "LLP · RH QE202", qty=165, unit="Cycles", rate=60.0),
        L("APU Reserve 210 APU Hrs @ 25.00", "MR", 5250.00, "APU_SV · APU QA801", qty=210, unit="APU Hrs", rate=25.0),
        L("Airframe Heavy Check Reserve (6Y) - monthly", "MR", 8000.00, None, ev="6Y"),
        L("Late payment interest Sep 2026", "Other", 120.00, None)]},
    "RNT-QIC-2610": {"invoice_date": "2026-09-25", "asset_ref": "TS-QIC", "category": "rent", "lines": [
        L("Basic Monthly Rent - October 2026 - MSN 9911", "Rent", 255000.00, "Rent", qty=1, unit="Month",
          rate=255000)]},
    "CN-QIC-0007": {"invoice_date": "2026-11-20", "asset_ref": "MSN 9911", "category": "maintenance",
                    "doc_type": "credit_note", "refers_to_invoice_no": "INV-QIC-2610", "lines": [
        L("Credit: LLP Reserve Eng #2 - 10 cycles over-billed (ref INV-QIC-2610)", "MR", -600.00, "LLP · RH QE202",
          qty=-10, unit="Cycles", rate=60.0, y=None, m=None)]},
    "CLM-QIC-001": {"invoice_date": "2026-06-20", "asset_ref": "ESN QE202", "category": "claims", "lines": [
        L("Reimbursement PRSV ESN QE202 (shop visit Mar-May 2026)", "MR", 1010197.00, "PRSV · RH QE202", m=6)]},
    "CLM-QIC-002": {"invoice_date": "2026-07-01", "asset_ref": "QE202", "category": "claims", "lines": [
        L("Reimbursement PRSV ESN QE202 shop visit 2026", "MR", 5200000.0, "PRSV · RH QE202", m=6)]},
    "RNT-EUR-1": {"invoice_date": "2026-10-01", "asset_ref": "TS-QIC", "category": "rent", "currency": "EUR",
                  "lines": [L("Monthly rent Oct 2026", "Rent", 255000.0, "Rent", ccy="EUR")]},
    "INV-QIC-2611": {"invoice_date": "2026-12-02", "asset_ref": "TS-QIC", "category": "maintenance", "lines": [
        L("Engine Reserves - Nov 2026 (2 x 310 EFH)", "MR", 70246.00, None, m=11, qty=620, unit="EFH", rate=113.30)]},
}


@pytest.fixture
def api(monkeypatch):
    from fleet_erp.store import checks
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [])
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)     # never call the real API in tests
    st, _fake = make_store("sqlite")
    store_mod.set_store(st)

    async def fake_user(req: Request):
        uid, tok = USERS["A"]
        main._current_user.set(uid)
        main._current_token.set(tok)

    def fake_read(data, ct, name, hints=None, client=None, candidates=None):
        no = name.split("_")[0]
        a = DOCS[no]
        return {"model": "stub", "saved": False, "warnings": [], "lease_id": None, "doc_type": "invoice",
                "refers_to_invoice_no": None, "issuer": LESSOR, "currency": "USD", "invoice_no": no,
                **{k: v for k, v in a.items() if k != "lines"},
                "lines": [dict(ln, Invoice_No=no, Line_No=i + 1, Currency=ln.get("Currency") or a.get("currency", "USD"))
                          for i, ln in enumerate(a["lines"])]}
    monkeypatch.setattr(extract, "extract_invoice_lines", fake_read)
    main.app.dependency_overrides[main.require_user] = fake_user
    main.SESSIONS.pop(USERS["A"][0], None)
    try:
        yield TestClient(main.app)
    finally:
        main.app.dependency_overrides.clear()
        store_mod.set_store(None)
        main.SESSIONS.pop(USERS["A"][0], None)


def db(c, sh=None):
    wb = {k: pd.DataFrame(v) for k, v in (sh or sheets()).items()}
    assert c.post("/db/preview", files={"file": ("qa.xlsx", to_xlsx(wb), XLSX)}).status_code == 200
    assert c.post("/db/save", json={"resolutions": []}).status_code == 200
    assert c.post("/db/load").status_code == 200


def up(c, no, lease=None, month=None, category=None, status=200):
    files = {"file": (f"{no}_fake.pdf", b"%PDF-1.4 fictional " + no.encode(), "application/pdf")}
    data = {k: v for k, v in (("month", month), ("category", category)) if v}
    r = c.post(f"/db/invoice-control/{lease}/upload" if lease else "/db/invoice-control/upload", files=files, data=data)
    assert r.status_code == status, r.text
    return r.json()


def decide(c, doc, nos, decision, **kw):
    return c.post("/db/invoice-control/L-QIC/decide", json={"doc_id": doc, "line_nos": nos, "decision": decision, **kw})


def ledger(c):
    return [(r.get("Reference"), r.get("Type"), r.get("Amount")) for r in c.get("/db/table/MR_Ledger").json()["rows"]]


# ── P1-1 claim guard ──
def test_claim_over_the_balance_is_blocked_until_approved_over_limit(api):
    c = api
    db(c)
    cl = up(c, "CLM-QIC-002")
    (cell,) = cl["cells"]
    assert (cell["month"], cell["estimate"], cell["invoiced"]) == ("2026-05-01", 1036256.00, 5200000.00)
    g = cell["claim_check"]
    assert (g["max_claimable"], g["binding"], g["balance_before"]) == (1036256.00, "reserve balance", 1036256.00)
    assert cell["explanation"]["text"] == "Over balance (+4,163,744.00); over cost (+400,000.00)"
    assert cell["explanation"]["category"] == "over_balance"
    (line,) = cl["lines"]
    assert line["needs"] == "approve_over_limit" and line["checks"][0]["id"] == "claim_over_limit"
    msg = ("Claim 5,200,000.00 is over the reserve balance 1,036,256.00 — approve the balance only, or approve "
           "anyway with a reason.")
    assert line["checks"][0]["text"] == msg
    r = decide(c, cl["doc_id"], [1], "approve")
    assert r.status_code == 409 and r.json()["detail"]["message"] == msg
    r = decide(c, cl["doc_id"], "all", "approve")                    # "all" never approves it silently
    assert r.status_code == 409 and r.json()["detail"]["skipped"][0]["line_no"] == "1"
    assert decide(c, cl["doc_id"], [1], "approve_over_limit").status_code == 400        # a reason is required
    assert ledger(c) == []
    r = decide(c, cl["doc_id"], [1], "approve_over_limit", reason="Lessor agreed to pay the full shop cost")
    assert r.status_code == 200, r.text
    assert ledger(c) == [("CLM-QIC-002/1", "Claim", 5200000.0)]
    doc = c.get(f"/db/invoice-control/documents/{cl['doc_id']}").json()
    assert doc["lines"][0]["decision_note"] == "Approved over limit: Lessor agreed to pay the full shop cost"


def test_claim_within_the_limit_needs_no_extra_decision(api):
    c = api
    db(c)
    cl = up(c, "CLM-QIC-001")
    assert cl["lines"][0]["checks"] == [] and cl["lines"][0]["needs"] is None
    # P1-8: the lessor paid the balance at the end of April; our default (return) includes May → why
    assert cl["cells"][0]["explanation"]["text"] == "Balance date differs (−26,059.00)"
    assert decide(c, cl["doc_id"], "all", "approve").status_code == 200


# ── P1-8 claim_balance_at ──
def test_claim_balance_at_induction_matches_the_lessor_and_the_cash_flow():
    sh = sheets()
    sh["Lease_Events"][0]["Params"] = json.dumps({"reimbursement": "lesser_of_cost", "claim_balance_at": "induction"})
    ds = ic._est_dataset({k: pd.DataFrame(v) for k, v in sh.items()})
    ctl = ic.Control(ds, _proj(), "L-QIC")
    assert ctl.claims[("2026-05-01", "PRSV · RH QE202")]["estimate"] == 1010197.00
    b = ctl.claim_basis[("2026-05-01", "PRSV · RH QE202")]
    assert (b["balance_at"], b["balance"], b["balance_return"]) == ("induction", 1010197.00, 1036256.00)
    from fleet_erp.financial import cashflow_asset as ca
    cf = ca.cashflow_by_asset(ds, _proj(), "TS-QIC", mode="combined")
    may = {x["line_type"]: x["amount"] for x in cf["lines"] if x["rate_label"] == "PRSV · RH QE202"
           and x["month"] == "2026-05-01"}
    assert may["MR_CLAIM"] == -1010197.00 and may["MR_BALANCE"] == 26059.00     # May MR stays in the reserve
    # default: the engine as before (balance in the return month)
    ds0 = ic._est_dataset({k: pd.DataFrame(v) for k, v in sheets().items()})
    assert ic.Control(ds0, _proj(), "L-QIC").claims[("2026-05-01", "PRSV · RH QE202")]["estimate"] == 1036256.00


def _proj():
    from types import SimpleNamespace
    cols = ["Date", "Unit_ID", "Unit_Kind", "Unit_Type", "Tail", "Event_ID", "Event", "TAT_Days", "Return_Date", "Trigger"]
    return SimpleNamespace(events=pd.DataFrame(columns=cols), unit_series=[], dates=[])


# ── P1-2 currency ──
def test_invoice_in_another_currency_is_flagged_and_needs_a_confirmation(api):
    c = api
    db(c)
    r = up(c, "RNT-EUR-1")
    (cell,) = r["cells"]
    assert cell["flagged"] and cell["difference"] is None and cell["invoiced"] is None
    assert cell["explanation"]["text"] == "Currency differs: invoice in EUR, lease in USD"
    assert cell["invoiced_other_currency"] == [{"currency": "EUR", "amount": 255000.0}]
    assert r["lines"][0]["needs"] == "confirm"
    assert decide(c, r["doc_id"], [1], "approve").status_code == 409
    r2 = decide(c, r["doc_id"], [1], "approve", confirm=True)
    assert r2.status_code == 200 and r2.json()["status"] == "approved_with_difference"
    # the EUR amount never becomes the USD rent of October
    cf = c.get("/finance/cashflows/asset?asset=TS-QIC&mode=combined&from=2026-10&to=2026-10").json()
    rent = [x for x in cf["lines"] if x["line_type"] == "RENT"]
    assert [(x["amount"], x["currency"]) for x in rent] == [(255000.0, "USD")] and rent[0]["source"] != "invoiced"


# ── P1-3 / P1-4 close estimates ──
def test_close_estimates_split_to_pay_and_to_receive(api):
    c = api
    db(c)
    may = c.get("/db/invoice-control/close-estimates?month=2026-05").json()
    tot = {(t["currency"], t["direction"]): t["estimate"] for t in may["totals"]}
    assert tot[("USD", "to_receive")] == 1036256.00
    assert tot[("USD", "to_pay")] == round(sum(x["estimate"] for x in may["lines"] if x["direction"] == "to_pay"), 2)
    assert {t["label"] for t in may["totals"]} == {"To pay", "To receive"}
    claim = next(x for x in may["lines"] if x["category"] == "claims")
    assert claim["note"] == "PRSV visit QE202, 10 Mar – 9 May 2026"
    x = pd.read_excel(io.BytesIO(c.get("/db/invoice-control/close-estimates?month=2026-05&format=xlsx").content),
                      sheet_name=None)
    assert {"To pay USD", "To receive USD"} <= set(x["Summary"]["Month"])


def test_approved_with_difference_is_out_of_the_close_total(api):
    c = api
    db(c)
    mr = up(c, "INV-QIC-2610")
    assert decide(c, mr["doc_id"], [1], "approve").status_code == 200      # 33,550 vs 34,556.50
    oct_ = c.get("/db/invoice-control/close-estimates?month=2026-10").json()
    assert all(x["rate_label"] != "PRSV · LH QE201" for x in oct_["lines"])
    (b,) = [x for x in oct_["approved_with_difference"] if x["rate_label"] == "PRSV · LH QE201"]
    assert (b["estimate"], b["invoiced"], b["difference"], b["amount_to_book"]) == (34556.50, 33550.00, -1006.50, 0.0)
    to_pay = next(t["estimate"] for t in oct_["totals"] if t["direction"] == "to_pay")
    assert to_pay == round(sum(x["estimate"] for x in oct_["lines"] if x["direction"] == "to_pay"), 2)
    assert oct_["difference_totals"] == [{"currency": "USD", "direction": "to_pay", "label": "To pay",
                                          "difference": -1006.50}]


# ── P1-5 lease detection ──
@pytest.mark.parametrize("ref", ["MSN 9911", "ESN QE202", "S/N QA801", "Tail TS-QIC", "Reg. TS-QIC", "MSN: 9911"])
def test_asset_ref_prefixes_find_the_lease(ref):
    ds = ic._est_dataset({k: pd.DataFrame(v) for k, v in sheets().items()})
    r = ic.resolve_lease(ds, {"asset_ref": ref, "lessor": LESSOR}, [], pd.Timestamp("2026-10-01"))
    assert r["lease_id"] == "L-QIC", (ref, r)


def test_credit_note_inherits_the_lease_and_month_of_its_invoice(api):
    c = api
    db(c)
    sh = sheets()
    mr = up(c, "INV-QIC-2610")
    assert mr["lease_id"] == "L-QIC" and not mr["needs_lease"]
    DOCS["CN-QIC-0007"]["asset_ref"] = "Fictional ref 0000"           # nothing on the note says the asset
    try:
        cn = up(c, "CN-QIC-0007")
    finally:
        DOCS["CN-QIC-0007"]["asset_ref"] = "MSN 9911"
    assert (cn["lease_id"], cn["lease_reason"], cn["needs_lease"]) == ("L-QIC", "refers to invoice INV-QIC-2610", False)
    assert cn["lines"][0]["cell"] == {"category": "maintenance", "month": "2026-10-01", "rate_label": "LLP · RH QE202"}
    assert sh  # fixture untouched


# ── P1-6 month input ──
@pytest.mark.parametrize("raw,want", [("2026-10", "2026-10-01"), ("Oct 2026", "2026-10-01"),
                                      ("10/2026", "2026-10-01"), ("Oct-26", "2026-10-01")])
def test_month_input_accepted(api, raw, want):
    c = api
    db(c)
    r = up(c, "RNT-QIC-2610", lease="L-QIC", month=raw, category="rent")
    assert r["month"] == want


@pytest.mark.parametrize("raw", ["26-10", "10/26", "Oct", "2026-13"])
def test_month_input_rejected(api, raw):
    c = api
    db(c)
    r = c.post("/db/invoice-control/L-QIC/upload", files={"file": ("x.pdf", b"%PDF x", "application/pdf")},
               data={"month": raw, "category": "rent"})
    assert r.status_code == 400 and "not a month" in r.json()["detail"] and "YYYY-MM" in r.json()["detail"]
    assert c.get(f"/db/invoice-control/L-QIC?from={raw}").status_code == 400


# ── P1-7 credit note balance sign ──
def test_credit_note_balance_goes_down(api):
    c = api
    db(c)
    mr = up(c, "INV-QIC-2610")
    assert decide(c, mr["doc_id"], [4], "approve").status_code == 200
    cn = up(c, "CN-QIC-0007")
    r = decide(c, cn["doc_id"], "all", "approve")
    assert r.status_code == 200, r.text
    (b,) = r.json()["balances"]
    assert b["change"] == -600.0 and b["after"] == round(b["before"] - 600.0, 2) and b["source"] == "cash flow"
    assert b["before"] > 100000                       # the reserve as the cash flow has it, not opening + ledger
    from fleet_erp.store import invoices as inv
    (s,) = inv.balances([{"Lease_ID": "L", "Event_ID": "LLP", "Unit_ID": "U", "Type": "Accrual", "Amount": -600.0}], {})
    assert (s["before"], s["after"], s["change"]) == (0.0, -600.0, -600.0)


# ── P1-9 notifications ──
def test_one_notice_per_invoice_without_ids(api):
    c = api
    db(c)
    mr = up(c, "INV-QIC-2610")
    assert decide(c, mr["doc_id"], [1, 2], "approve").status_code == 200     # PRSV QE201 flagged, still to review
    ns = c.get("/notifications?today=2026-12-04").json()
    mine = [n for n in ns if n.get("doc_id") == mr["doc_id"]]
    assert [n["kind"] for n in mine] == ["invoice_pending_approval"]
    assert not any(n["kind"] == "invoice_difference" for n in ns)
    import re
    rx = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-|\|")
    assert not [n["title"] for n in ns if rx.search(n["title"] or "")]
    # after the whole invoice is decided: "approved with N differences" replaces the pending notice
    decide(c, mr["doc_id"], [3], "assign")        # no-op (bad decision) to show nothing breaks
    for n_ in (3, 4, 5, 6):
        decide(c, mr["doc_id"], [n_], "approve")
    decide(c, mr["doc_id"], [7], "reject", reason="not owed")
    ns = [n for n in c.get("/notifications?today=2026-12-04").json() if n.get("doc_id") == mr["doc_id"]]
    assert [n["kind"] for n in ns] == ["invoice_difference"] and "approved with" in ns[0]["title"]


# ── P1-10 assignment sanity ──
def test_interest_never_assigned_to_rent_and_implausible_assignment_needs_confirm(api):
    c = api
    db(c)
    mr = up(c, "INV-QIC-2610")
    assert next(x for x in mr["lines"] if x["line_no"] == "7")["category"] == "other"
    r = c.post("/db/invoice-control/L-QIC/assign", json={"doc_id": mr["doc_id"], "line_no": 7, "rate_label": "Rent"})
    assert r.status_code == 422 and "never count as rent" in r.json()["detail"]
    # a reserve line put on Rent: 9,000 against 255,000 and the unit "Cycles" is not per month
    r = c.post("/db/invoice-control/L-QIC/assign", json={"doc_id": mr["doc_id"], "line_no": 3, "rate_label": "Rent"})
    assert r.status_code == 200 and r.json()["needs_confirmation"]
    ids = {x["id"] for x in r.json()["checks"]}
    assert ids == {"implausible_amount", "unit_mismatch"}
    assert "Line is 9,000.00 against an estimate of 255,000.00" in r.json()["checks"][0]["text"]
    assert decide(c, mr["doc_id"], [3], "approve").status_code == 409
    a = decide(c, mr["doc_id"], "all", "approve").json()
    assert "3" not in a["line_nos"] and a["skipped"][0]["line_no"] == "3"
    assert decide(c, mr["doc_id"], [3], "approve", confirm=True).status_code == 200


# ── P2-1 reopen ──
def test_reopen_reverses_the_postings_and_the_cash_flow_estimate_returns(api):
    c = api
    db(c)
    mr = up(c, "INV-QIC-2610")
    assert decide(c, mr["doc_id"], [1], "approve").status_code == 200
    assert decide(c, mr["doc_id"], [1], "reopen").status_code == 400                 # reason required
    r = decide(c, mr["doc_id"], [1], "reopen", reason="approved on the wrong rate")
    assert r.status_code == 200 and r.json()["status"] == "pending_approval"
    assert ledger(c) == [("INV-QIC-2610/1", "Accrual", 33550.0), ("INV-QIC-2610/1 reopened", "Accrual", -33550.0)]
    cf = c.get("/finance/cashflows/asset?asset=TS-QIC&mode=combined&from=2026-10&to=2026-10").json()
    acc = [x for x in cf["lines"] if x["rate_label"] == "PRSV · LH QE201" and x["line_type"] == "MR_ACCRUAL"]
    assert [(x["amount"], x["source"]) for x in acc] == [(34556.50, "estimate")]
    assert decide(c, mr["doc_id"], [1], "approve").status_code == 200                 # approved again
    assert ledger(c)[-1] == ("INV-QIC-2610/1 (2)", "Accrual", 33550.0)
    cf = c.get("/finance/cashflows/asset?asset=TS-QIC&mode=combined&from=2026-10&to=2026-10").json()
    acc = [x for x in cf["lines"] if x["rate_label"] == "PRSV · LH QE201" and x["line_type"] == "MR_ACCRUAL"]
    assert sum(x["amount"] for x in acc) == 33550.0
    assert decide(c, mr["doc_id"], [2], "reopen", reason="x").status_code == 409     # not approved


# ── P2-2 split ──
def test_split_a_combined_line_across_rates(api):
    c = api
    db(c)
    nv = up(c, "INV-QIC-2611")
    body = {"doc_id": nv["doc_id"], "line_no": 1, "parts": [{"rate_label": "PRSV · LH QE201", "amount": 35123.00,
                                                             "quantity": 310}, {"rate_label": "PRSV · RH QE202",
                                                                                "amount": 35000.00}]}
    r = c.post("/db/invoice-control/L-QIC/split", json=body)
    assert r.status_code == 400 and "add up to 70,123.00" in r.json()["detail"]
    body["parts"][1]["amount"] = 35123.00
    r = c.post("/db/invoice-control/L-QIC/split", json=body)
    assert r.status_code == 200, r.text
    assert [(x["line_no"], x["rate_label"], x["amount"], x["split_from"]) for x in r.json()["lines"]] == \
        [("1-1", "PRSV · LH QE201", 35123.0, "1"), ("1-2", "PRSV · RH QE202", 35123.0, "1")]
    assert decide(c, nv["doc_id"], ["1-1"], "approve").status_code == 200


# ── P2-3 position words ──
def test_fallback_uses_position_words():
    ds = ic._est_dataset({k: pd.DataFrame(v) for k, v in sheets().items()})
    ctl = ic.Control(ds, _proj(), "L-QIC")
    (ln,) = ic.match_lines([L("LLP Reserve Eng #1 150 Cycles @ 60.00", "MR", 9000.0, ev="LLP")], ctl, "2026-10")
    assert (ln["Rate_Label"], ln["match"]["note"]) == ("LLP · LH QE201", "position LH")
    (ln,) = ic.match_lines([L("LLP reserves both engines", "MR", 18600.0, ev="LLP")], ctl, "2026-10")
    assert ln["Rate_Label"] is None and ln["match"]["note"] == "2 LLP rates fit (LH, RH) — pick one"


# ── P2-4 / P2-5 due dates, control start ──
def test_due_dates_and_control_from():
    sh = sheets()
    sh["Config"].append({"Setting": "Control_From", "Value": "2026-10"})
    sh["Leases"][0]["Params"] = json.dumps({"rent_grace_days": 2})
    ds = ic._est_dataset({k: pd.DataFrame(v) for k, v in sh.items()})
    from fleet_erp.financial import engine as fe
    fin = fe.run_full(ds, _proj())
    ids = lambda t: sorted(n["id"] for n in ac.invoice_notifications(ds, fin.lines, [], t)  # noqa: E731
                           if n["kind"] == "invoice_not_received")
    assert ids("2026-12-04") == ["invoice_not_received:L-QIC:maintenance:2026-10",
                                 "invoice_not_received:L-QIC:rent:2026-10", "invoice_not_received:L-QIC:rent:2026-11",
                                 "invoice_not_received:L-QIC:rent:2026-12"]     # Dec rent: 1 Dec + 2 days grace
    assert "invoice_not_received:L-QIC:rent:2026-12" not in ids("2026-12-03")
    # reserves Nov due by working day 10 of Dec 2026 = 14 Dec
    assert "invoice_not_received:L-QIC:maintenance:2026-11" not in ids("2026-12-14")
    assert "invoice_not_received:L-QIC:maintenance:2026-11" in ids("2026-12-15")
    assert ac.due_dates("2026-11", "maintenance", ac.due_rules(ds))[0] == pd.Timestamp("2026-12-14")
    # claims are sent by the airline
    sh2 = sheets()
    sh2["Config"].append({"Setting": "Control_From", "Value": "2026-01"})
    ds2 = ic._est_dataset({k: pd.DataFrame(v) for k, v in sh2.items()})
    ns = ac.invoice_notifications(ds2, fe.run_full(ds2, _proj()).lines, [], "2026-06-10")
    (cl,) = [n for n in ns if n.get("category") == "claims"]
    assert cl["title"] == "Claim not sent: Maintenance claims May 2026 · L-QIC" and cl["reason"] == "claim_not_sent"
    # default start: the status month − 3 (Nov 2026 → Aug 2026) when no invoice was uploaded
    assert ic.control_from(ic._est_dataset({k: pd.DataFrame(v) for k, v in sheets().items()}), []) == \
        pd.Timestamp("2026-08-01")


def test_grid_before_control_is_never_awaiting(api):
    c = api
    db(c)
    g = c.get("/db/invoice-control/L-QIC?category=rent").json()
    assert g["control_from"] == "2026-08-01"
    rows = {r["month"]: r for r in g["rows"]}
    assert rows["2026-07-01"]["before_control"] and rows["2026-07-01"]["cells"]["Rent"]["status"] == "none"
    assert rows["2026-08-01"]["cells"]["Rent"]["status"] == "awaiting_invoice"


# ── P2-8 same file twice ──
def test_identical_file_is_409_with_the_existing_doc(api):
    c = api
    db(c)
    first = up(c, "RNT-QIC-2610")
    r = up(c, "RNT-QIC-2610", status=409)
    assert r["detail"]["doc_id"] == first["doc_id"] and r["detail"]["message"].startswith("Already uploaded on ")


# ── P2-9 manual entry, P2-13 inbox ──
def test_manual_entry_and_inbox(api):
    c = api
    db(c)
    body = {"header": {"invoice_no": "RNT-QIC-2611", "invoice_date": "2026-10-25", "lessor": LESSOR,
                       "currency": "USD", "asset_ref": "MSN 9911", "category": "rent", "month": "Nov 2026"},
            "lines": [{"description": "Basic rent November 2026", "line_type": "Rent", "amount": 255000.0}]}
    r = c.post("/db/invoice-control/documents/manual", json=body)
    assert r.status_code == 200, r.text
    m = r.json()
    assert (m["lease_id"], m["entered_by_hand"], m["lines"][0]["rate_label"]) == ("L-QIC", True, "Rent")
    assert m["cells"][0]["status"] == "to_review" and m["cells"][0]["difference"] == 0.0
    assert c.post("/db/invoice-control/documents/manual", json={"header": {}, "lines": []}).status_code == 400
    # an invoice the lease of which cannot be found waits in the inbox and on the bell
    body2 = {"header": {"invoice_no": "X-1", "asset_ref": "unknown", "lessor": "Other Fictional Lessor"},
             "lines": [{"description": "Something", "amount": 10.0, "month": "2026-10"}]}
    r2 = c.post("/db/invoice-control/documents/manual", json=body2).json()
    assert r2["needs_lease"]
    ib = c.get("/db/invoice-control/inbox").json()
    assert [x["doc_id"] for x in ib["invoices"]] == [r2["doc_id"]]
    ns = c.get("/notifications?today=2026-12-04").json()
    assert any(n["id"] == "invoice_waiting_for_lease" and n["title"] == "Invoices waiting for a lease (1)" for n in ns)


# ── P2-10 month override, FIX_QUEUE awaiting_invoice filter ──
def test_month_only_assign_and_awaiting_filter(api):
    c = api
    db(c)
    rent = up(c, "RNT-QIC-2610")
    r = c.post("/db/invoice-control/L-QIC/assign", json={"doc_id": rent["doc_id"], "line_no": 1, "month": "Nov 2026"})
    assert r.status_code == 200 and r.json()["line"]["cell"]["month"] == "2026-11-01"
    r = c.get("/db/invoice-control/invoices?status=awaiting_invoice")
    assert r.status_code == 400 and "board cell status" in r.json()["detail"]
    assert c.get("/documents?status=awaiting_invoice").status_code == 400
