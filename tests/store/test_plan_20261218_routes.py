"""Plan 2026-12-18 step 1 — routes: engine / APU replacement (dry run summary, one change, carry / close /
opening balance, all-units rate split), Carry balance to…, balances only on a lease's rates, rent periods
(add / edit / delete with checks), Record_From, payment type by date. Fictional numbers only."""
from api import db_routes
from helpers import principal
from test_db_routes import api, as_  # noqa: F401  (fixture)

A = as_("A")
LID = "L-RPL"


def _months(a, b, fh=310, fc=155):
    import pandas as pd
    return [{"Tail": "SX-RPL", "Year": m.year, "Month": m.month, "FHs": fh, "FCs": fc}
            for m in pd.date_range(a, b, freq="MS")]


def _setup(c, unit_id="E1", events=None, extra=None):
    """SX-RPL: E1 (LH) and E9 (RH) since 1 Jan 2025, 310 FH / 155 FC a month to Jun 2026 (As_Of 30 Jun 2026);
    lease 1 Jan 2025 – 31 Dec 2027; PRSV FLAT 100.00 per FH from 1 Jan 2025, 3 % on 1 Jan 2026."""
    assert c.post("/db/start", headers=A).status_code == 200
    prsv = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": unit_id, "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH",
            "Rate": 100, "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3, "Escalation_Date": "2026-01-01",
            "Reimbursable": "Yes", "Currency": "USD"}
    recs = {"Config": [{"Setting": "As_Of_Date", "Value": "2026-06-30"}],
            "Fleet": [{"Tail": "SX-RPL", "MSN": 9901, "Aircraft_Family": "A320X", "LHENG_ESN": "E1", "RHENG_ESN": "E9"}],
            "Components": [{"Component_ID": "E1", "Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Installed_On_Tail": "SX-RPL", "Position": "LH"},
                           {"Component_ID": "E9", "Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Installed_On_Tail": "SX-RPL", "Position": "RH"}],
            "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Driver": "FH", "Hard_Limit": 20000}],
            "Unit_Movements": [{"Unit_ID": "E1", "Tail": "SX-RPL", "Position": "LH", "Installed_Date": "2025-01-01"},
                               {"Unit_ID": "E9", "Tail": "SX-RPL", "Position": "RH", "Installed_Date": "2025-01-01"}],
            "Historic_Utilization": _months("2025-01-01", "2026-06-01"),
            "Leases": [{"Lease_ID": LID, "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-RPL", "Leased_Owned": "Leased",
                        "Delivery_Date": "2025-01-01", "Redelivery_Date": "2027-12-31", "Currency": "USD",
                        "Monthly_Rent": 250000}],
            "Lease_Events": events if events is not None else [prsv]}
    recs.update(extra or {})
    db_routes.get_store().upsert_records(principal("A"), recs)
    assert c.post("/db/load", headers=A).status_code == 200


def _sheet(c, name):
    return c.get(f"/db/table/{name}", headers=A).json()["rows"]


def _post(c, url, body):
    return c.post(url, json=body, headers=A)


REPLACE = {"position": "LH", "new_unit": "E2", "date": "2026-03-15", "installed_tsn": 12000, "installed_csn": 6000,
           "rate_mode": "same"}


# ───────────────────────── §1 replacement ─────────────────────────

def test_replace_same_rate_carry_dry_run_then_one_change(api):  # noqa: F811
    c = api
    _setup(c)
    dry = _post(c, f"/db/leases/{LID}/replace-unit", {**REPLACE, "carry_balance": True, "dry_run": True})
    assert dry.status_code == 200, dry.text
    s = dry.json()["summary"]
    assert (s["position"], s["old_unit"], s["new_unit"], s["removal_date"], s["date"]) == ("LH", "E1", "E2", "2026-03-14", "2026-03-15")
    assert s["rate_mode"] == "same" and s["installed_tsn"] == 12000
    # E1: 2025 12 × 31,000.00 + Jan–Feb 2026 2 × 31,930.00 + 1–14 Mar 14,420.00 = 450,280.00
    assert s["carry"] == [{"event_id": "PRSV", "amount": 450280.00, "balance": 450280.00, "stays": 0.00, "from_unit": "E1",
                           "to_unit": "E2", "date": "2026-03-15", "text": "450,280.00 from E1 → E2 on 15 Mar 2026"}]
    assert s["texts"][0] == "E1 off SX-RPL LH on 14 Mar 2026; E2 on from 15 Mar 2026."
    assert "PRSV · LH E1: rate ends 14 Mar 2026." in s["texts"]
    assert "PRSV · LH E2: same rate as E1 from 15 Mar 2026." in s["texts"]
    assert "Balance carried: 450,280.00 from E1 → E2 on 15 Mar 2026." in s["texts"]
    assert len(_sheet(c, "Lease_Events")) == 1 and _sheet(c, "MR_Ledger") == []                    # nothing written

    n_audit = len(c.get("/db/audit", headers=A).json())
    r = _post(c, f"/db/leases/{LID}/replace-unit", {**REPLACE, "carry_balance": True})
    assert r.status_code == 200, r.text
    assert len(c.get("/db/audit", headers=A).json()) == n_audit + 1                                 # ONE write
    le = {x["Unit_ID"]: x for x in _sheet(c, "Lease_Events")}
    assert le["E1"]["Rate_End_Date"][:10] == "2026-03-14" and le["E2"]["Charge_From_Date"][:10] == "2026-03-15"
    assert le["E2"]["Rate_Start_Date"][:10] == "2025-01-01"                    # same rate: escalation continues
    mv = {(x["Unit_ID"], x["Installed_Date"][:10]): x for x in _sheet(c, "Unit_Movements")}
    assert mv[("E1", "2025-01-01")]["Removed_Date"][:10] == "2026-03-14"
    assert mv[("E2", "2026-03-15")]["Installed_TSN"] == 12000 and not mv[("E2", "2026-03-15")]["Removed_Date"]
    assert _sheet(c, "Fleet")[0]["LHENG_ESN"] == "E2"
    comp = {x["Component_ID"]: x for x in _sheet(c, "Components")}
    assert comp["E2"]["Installed_On_Tail"] == "SX-RPL" and comp["E2"]["Position"] == "LH"
    # a Transfer pair in MR_Ledger (no fixed opening balances)
    assert _sheet(c, "MR_Opening_Balances") == []
    led = {(x["Unit_ID"], x["Date"][:10], x["Type"], x["Reference"]): x["Amount"] for x in _sheet(c, "MR_Ledger")}
    assert led == {("E1", "2026-03-14", "Transfer", "CARRY-E1-E2-2026-03-14"): -450280.00,
                   ("E2", "2026-03-14", "Transfer", "CARRY-E1-E2-2026-03-14"): 450280.00}
    # the forecast: E2 = 450,280.00 + 17,510.00 (15–31 Mar) + 31,930.00 (Apr) = 499,720.00
    v = c.get(f"/db/reserves/{LID}?as_of=2026-04-30", headers=A).json()
    it = {i["unit_id"]: i for i in v["items"]}
    assert it["E1"]["rate_end"] == "2026-03-14" and it["E2"]["charge_from"] == "2026-03-15"
    assert it["E2"]["balance_now"][0]["balance"] == 499720.00
    assert it["E1"]["balance_now"][0]["balance"] == 0.00
    cards = {k["unit_id"]: k for k in c.get(f"/db/rates/{LID}", headers=A).json()["cards"]}
    assert cards["E1"]["rate_end"] == "2026-03-14" and cards["E2"]["charge_from"] == "2026-03-15"


def test_replace_default_balance_stays_then_carry_later(api):  # noqa: F811
    c = api
    _setup(c)
    r = _post(c, f"/db/leases/{LID}/replace-unit", REPLACE)
    assert r.status_code == 200, r.text
    s = r.json()["summary"]
    assert s["balances_stay"] == [{"event_id": "PRSV", "label": "PRSV · LH E1", "unit_id": "E1", "amount": 450280.00}]
    assert "PRSV · LH E1: 450,280.00 stays with E1 (claimable)." in s["texts"] and "E2 starts at 0." in s["texts"]
    assert _sheet(c, "MR_Opening_Balances") == []
    body = {"event_id": "PRSV", "from_unit": "E1", "to_unit": "E2", "date": "2026-04-30"}
    d = _post(c, f"/db/reserves/{LID}/carry", {**body, "dry_run": True})
    assert d.status_code == 200, d.text
    # E2 at 30 Apr: 17,510.00 + 31,930.00 = 49,440.00 → 499,720.00 after the carry
    assert d.json()["summary"] == {"event_id": "PRSV", "from_unit": "E1", "to_unit": "E2", "date": "2026-04-30",
                                   "amount": 450280.00, "from_balance_before": 450280.00, "from_balance_after": 0.00,
                                   "to_balance_before": 49440.00, "to_balance_after": 499720.00,
                                   "reference": "CARRY-E1-E2-2026-04-30",
                                   "text": "450,280.00 from E1 → E2 on 30 Apr 2026"}
    assert _sheet(c, "MR_Ledger") == []
    assert _post(c, f"/db/reserves/{LID}/carry", body).status_code == 200
    led = {(x["Unit_ID"], x["Type"]): x["Amount"] for x in _sheet(c, "MR_Ledger")}
    assert led == {("E1", "Transfer"): -450280.00, ("E2", "Transfer"): 450280.00}
    bad = _post(c, f"/db/reserves/{LID}/carry", {**body, "to_unit": "NOPE"})
    assert bad.status_code == 400 and "NOPE is not a rate of lease L-RPL" in bad.json()["detail"]
    zero = _post(c, f"/db/reserves/{LID}/carry", {**body, "date": "2026-05-31"})
    assert zero.status_code == 400 and zero.json()["detail"] == "Nothing to carry: the PRSV balance of E1 on 31 May 2026 is 0.00."


def test_replace_all_units_rate_new_rate_close_and_opening(api):  # noqa: F811
    c = api
    _setup(c, unit_id=None)
    body = {**REPLACE, "rate_mode": "new",
            "new_rate": {"tables": [], "links": [{"sheet": "Lease_Events", "row": {
                "Payment_Type": "MR", "Method": "FLAT", "Basis": "FH", "Rate": 120, "Escalation_Pct": 0,
                "Reimbursable": "Yes", "Currency": "USD"}}]},
            "close_balance": {"amount": 450280.00, "date": "2026-03-14"},
            "opening_balance": {"amount": 1000, "date": "2026-03-14"}}
    r = _post(c, f"/db/leases/{LID}/replace-unit", body)
    assert r.status_code == 200, r.text
    t = r.json()["summary"]["texts"]
    assert "The all-units PRSV rate is now one rate per unit (E1, E9)." in t
    assert "PRSV · LH E2: new rate 120.00 per FH from 15 Mar 2026." in t
    assert "E1 PRSV balance closed: Lessor pays airline 450,280.00 on 14 Mar 2026." in t
    assert "E2 PRSV starts at 1,000.00 on 14 Mar 2026." in t
    le = {x["Unit_ID"]: x for x in _sheet(c, "Lease_Events")}
    assert set(le) == {"E1", "E2", "E9"}                                   # the all-units row became one per unit
    assert le["E1"]["Rate_End_Date"][:10] == "2026-03-14" and not le["E9"].get("Rate_End_Date")
    assert le["E2"]["Rate"] == 120 and le["E2"]["Rate_Start_Date"][:10] == "2026-03-15"
    led = _sheet(c, "MR_Ledger")
    assert [(x["Unit_ID"], x["Type"], x["Reference"], x["Amount"]) for x in led] == [("E1", "Close paid", "CLOSE-E1-2026-03-14", 450280.00)]
    cf = c.get(f"/finance/cashflows?lease_id={LID}", headers=A).json()
    get = lambda typ, unit, m: [x["amount"] for x in cf if x["type"] == typ and x["unit_id"] == unit and x["month"][:7] == m]  # noqa: E731
    assert get("BALANCE_CLOSED", "E1", "2026-03") == [-450280.00]            # the one cash line (not a claim)
    assert get("MR_CLAIM", "E1", "2026-03") == []
    assert get("MR_BALANCE", "E1", "2026-03") == [0.00]
    assert get("MR_ACCRUAL", "E2", "2026-03") == [20400.00]                  # 120.00 × 170 FH
    assert get("MR_BALANCE", "E2", "2026-03") == [21400.00]                  # 1,000.00 + 20,400.00
    assert get("MR_ACCRUAL", "E9", "2026-03") == [31930.00]                  # RH unchanged


def test_replace_refuses_with_clear_texts(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/leases/{LID}/replace-unit"
    cases = [({**REPLACE, "new_unit": "E1"}, "E1 is already fitted there."),
             ({**REPLACE, "position": "XX"}, "position must be LH, RH or APU."),
             ({**REPLACE, "date": "2028-02-01"}, "1 Feb 2028 is outside lease L-RPL (1 Jan 2025 to 31 Dec 2027)."),
             ({**REPLACE, "new_unit": "E9"}, "E9 is on SX-RPL (RH) on that date."),
             ({**REPLACE, "rate_mode": "other"}, 'rate_mode must be "same" or "new".'),
             ({**REPLACE, "rate_mode": "new"}, "New rate: fill in the rate form (rate or table, start date, escalation)."),
             ({**REPLACE, "position": "APU"}, "No unit fitted at APU on SX-RPL. Add the installation in Engines & APU first."),
             ({**REPLACE, "carry_balance": True, "opening_balance": {"amount": 5}},
              "Either carry E1's PRSV balance or enter an opening balance, not both.")]
    for body, text in cases:
        r = _post(c, url, body)
        assert r.status_code == 400 and r.json()["detail"] == text, (body, r.text)
    assert _post(c, "/db/leases/NOPE/replace-unit", REPLACE).status_code == 404


def test_unit_back_on_the_lease_takes_its_own_rate_and_balance(api):  # noqa: F811
    c = api
    _setup(c)
    assert _post(c, f"/db/leases/{LID}/replace-unit", REPLACE).status_code == 200
    r = _post(c, f"/db/leases/{LID}/replace-unit", {"position": "LH", "new_unit": "E1", "date": "2026-05-01", "rate_mode": "same"})
    assert r.status_code == 200, r.text
    assert "PRSV · LH E1: its own rate and balance continue from 1 May 2026." in r.json()["summary"]["texts"]
    import json
    le = {x["Unit_ID"]: x for x in _sheet(c, "Lease_Events")}
    assert not le["E1"].get("Rate_End_Date") and le["E2"]["Rate_End_Date"][:10] == "2026-04-30"
    assert json.loads(le["E1"]["Params"])["paused"] == [{"from": "2026-03-15", "to": "2026-04-30"}]
    cf = c.get(f"/finance/cashflows?lease_id={LID}", headers=A).json()
    bal = [x["amount"] for x in cf if x["type"] == "MR_BALANCE" and x["unit_id"] == "E1" and x["month"][:7] == "2026-05"]
    assert bal == [482210.00]                                              # 450,280.00 + 31,930.00


def test_balances_and_claims_only_on_a_rate_of_the_lease(api):  # noqa: F811
    c = api
    _setup(c, unit_id=None)
    ok = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E9", "As_Of_Date": "2026-06-30", "Balance": 1000, "Currency": "USD"}
    assert _post(c, "/db/table/MR_Opening_Balances/row", {"row": ok}).status_code == 200       # covered by the all-units rate
    bad = _post(c, "/db/table/MR_Opening_Balances/row", {"row": {**ok, "Unit_ID": "E77"}})
    assert bad.status_code == 400
    assert bad.json()["detail"] == ("PRSV E77 is not a rate of lease L-RPL. Pick one of its rates: "
                                    "PRSV · LH E1, PRSV · RH E9.")
    cl = {"Lease_ID": LID, "Event_ID": "LLP", "Unit_ID": "E1", "Date": "2026-06-15", "Type": "Claim", "Reference": "C-1", "Amount": 5}
    r = _post(c, "/db/table/MR_Ledger/row", {"row": cl})
    assert r.status_code == 400 and r.json()["detail"].startswith("LLP E1 is not a rate of lease L-RPL.")
    upd = c.put("/db/table/MR_Opening_Balances/row", json={"key": {k: ok[k] for k in ("Lease_ID", "Event_ID", "Unit_ID", "As_Of_Date")},
                                                           "row": {**ok, "Event_ID": "6Y"}}, headers=A)
    assert upd.status_code == 400


# ───────────────────────── §2 rent periods, Record_From ─────────────────────────

def test_rent_periods_add_edit_delete_with_checks(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/leases/{LID}/periods"
    r = _post(c, url, {"start": "2027-01-01", "end": "2027-12-31", "rent": 260000})
    assert r.status_code == 400
    assert r.json()["detail"] == ("Overlaps Period 1 (1 Jan 2025 – 31 Dec 2027). Shorten Period 1 first, "
                                  "or use Rent changes from a date.")
    r = c.put(f"{url}/1", json={"end": "2026-12-31"}, headers=A)
    assert r.status_code == 200, r.text
    r = _post(c, url, {"start": "2028-01-01", "end": "2028-06-30", "rent": 1})
    assert r.status_code == 400 and r.json()["detail"] == ("The period ends after redelivery (31 Dec 2027). For an extension, "
                                                           "send move_redelivery: true — redelivery then moves to 30 Jun 2028.")
    r = _post(c, url, {"start": "2027-01-01", "end": "2027-12-31", "rent": 260000, "esc_pct": 2, "esc_date": "2027-07-01"})
    assert r.status_code == 200 and r.json()["period_no"] == 2, r.text
    per = sorted(_sheet(c, "Lease_Periods"), key=lambda x: int(x["Period_No"]))
    assert [(int(x["Period_No"]), x["Period_Start"][:10], x["Period_End"][:10], x["Monthly_Rent"]) for x in per] == \
        [(1, "2025-01-01", "2026-12-31", 250000), (2, "2027-01-01", "2027-12-31", 260000)]
    # a rate of Period 2 only; Cash Flows follow each month's period
    db_routes.get_store().upsert_records(principal("A"), {"Lease_Events": [{
        "Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "Period_No": 2, "Payment_Type": "MR", "Method": "FLAT",
        "Basis": "FH", "Rate": 150, "Rate_Start_Date": "2027-01-01", "Reimbursable": "Yes"}]})
    assert c.post("/db/load", headers=A).status_code == 200
    cf = c.get(f"/finance/cashflows?lease_id={LID}", headers=A).json()
    rent = {x["month"][:7]: x["amount"] for x in cf if x["type"] == "RENT"}
    assert rent["2026-12"] == 250000.00 and rent["2027-01"] == 260000.00 and rent["2027-08"] == 265200.00
    assert c.put(f"{url}/2", json={"start": "2024-06-01"}, headers=A).json()["detail"] == "Period 2 cannot move past another period."
    assert c.put(f"{url}/2", json={"start": "2026-12-01"}, headers=A).json()["detail"].startswith("Overlaps Period 1")
    assert c.put(f"{url}/2", json={"rent": -5}, headers=A).json()["detail"] == "The rent cannot be negative."
    d = c.delete(f"{url}/2?dry_run=true", headers=A).json()
    assert d["removed"]["period"] == {"period_no": 2, "start": "2027-01-01", "end": "2027-12-31"}
    assert d["removed"]["rates"] == [{"event_id": "PRSV", "unit_id": "E1"}]
    assert len(_sheet(c, "Lease_Periods")) == 2
    assert c.delete(f"{url}/2", headers=A).status_code == 200
    assert len(_sheet(c, "Lease_Periods")) == 1 and len(_sheet(c, "Lease_Events")) == 1
    assert c.delete(f"{url}/1", headers=A).json()["detail"] == "A lease keeps at least one rent period."


def test_record_from_route(api):  # noqa: F811
    c = api
    _setup(c)
    r = _post(c, f"/db/leases/{LID}/record-from", {"date": "2026-03-15"})
    assert r.status_code == 200 and r.json()["text"] == "Recorded from 15 Mar 2026", r.text
    assert _sheet(c, "Leases")[0]["Record_From"][:10] == "2026-03-15"
    cf = c.get(f"/finance/cashflows?lease_id={LID}", headers=A).json()
    assert min(x["month"][:7] for x in cf) == "2026-03"
    rent = {x["month"][:7]: x["amount"] for x in cf if x["type"] == "RENT"}
    assert rent["2026-03"] == 137096.77                                # 250,000.00 × 17/31
    assert c.get(f"/db/reserves/{LID}", headers=A).json()["record_from"] == "2026-03-15"
    bad = _post(c, f"/db/leases/{LID}/record-from", {"date": "2024-01-01"})
    assert bad.status_code == 400 and bad.json()["detail"] == "Record from must be inside the lease (1 Jan 2025 to 31 Dec 2027)."
    assert _post(c, f"/db/leases/{LID}/record-from", {"date": None}).json()["text"] == "Recorded from delivery"


# ───────────────────────── §3 payment type by date ─────────────────────────

def test_payment_type_change_and_eol_to_reserve(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/rates/{LID}/payment-type"
    body = {"event_id": "PRSV", "unit_id": "E1", "change_date": "2026-07-01", "to": "EOL"}
    r = _post(c, url, body)
    assert r.status_code == 400 and r.json()["detail"] == "Enter the delivery condition first (EOL needs it)."
    assert _post(c, url, {**body, "to": "MR"}).json()["detail"] == "This rate is already MR."
    assert _post(c, f"/db/rates/{LID}/event", {"event_id": "PRSV", "unit_id": "E1",
                                               "changes": {"Delivery_Condition": 2000}}).status_code == 200
    r = _post(c, url, {**body, "eol_to_reserve": True})
    assert r.status_code == 200, r.text
    assert r.json()["type_change_text"] == "Changes from 1 Jul 2026 to EOL" and r.json()["eol_to_reserve"] is True
    card = c.get(f"/db/rates/{LID}", headers=A).json()["cards"][0]
    assert card["type_change"] == {"date": "2026-07-01", "to": "EOL"} and card["eol_to_reserve"] is True
    cf = c.get(f"/finance/cashflows?lease_id={LID}", headers=A).json()
    acc = sorted(x["month"][:7] for x in cf if x["type"] == "MR_ACCRUAL")
    assert acc[-1] == "2026-06"                                           # MR stops at the change
    bad = _post(c, url, {**body, "eol_paid_amount": 5})
    assert bad.status_code == 400 and bad.json()["detail"] == "EOL paid: enter both the amount and the date (or neither)."
    r = _post(c, url, {"event_id": "PRSV", "unit_id": "E1", "change_date": None, "eol_to_reserve": False})
    assert r.status_code == 200 and r.json()["type_change"] is None and r.json()["eol_to_reserve"] is False
