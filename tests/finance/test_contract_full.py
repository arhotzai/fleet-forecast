"""Plan §15 — a whole lease from a contract (contract_apply.plan_contract): every row for one change, dry-run
summary, today vs contract items, replacements, amendments by effective date, still needed. Fictional data."""
import copy
import json

from fleet_erp.financial.contract_apply import plan_contract

TODAY = "2026-12-18"
T27 = [{"Ratio": 1.0, "Derate": None, "Derate_To": None, "Rate": 300.0}, {"Ratio": 2.0, "Derate": None, "Derate_To": None, "Rate": 200.0}]
T33 = [{"Ratio": 1.0, "Derate": None, "Derate_To": None, "Rate": 330.0}, {"Ratio": 2.0, "Derate": None, "Derate_To": None, "Rate": 220.0}]


def ev(**k):
    base = {"Event_ID": "PRSV", "Event_Name": "Engine PR", "Unit_Kind": "ENGINE", "Unit_ID": None, "Payment_Type": "MR",
            "Basis": "FH", "Rate_Kind": "single", "Rate": 100.0, "Has_Derate": False, "Ratio_Lookup": "interpolate",
            "Derate_Lookup": "interpolate", "Table": [], "Currency": "USD", "Rate_Start_Date": "2025-01-01",
            "Escalation_Pct": 3.0, "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual", "Escalation_Method": None,
            "Rate_Setting": "monthly", "Adjustment_Date": None, "Initial_Ratio": None, "Applied_Rate": None,
            "Reimbursable": True, "Reimbursement_Cap": None, "Delivery_Condition": None, "EOL_Direction": None,
            "Thrust": None, "Type_Change_Date": None, "Type_Change_To": None, "EOL_To_Reserve": None,
            "Source": "Sch. 4", "Confidence": "high"}
    base.update(k)
    return base


def unit(uid, kind="ENGINE", pos=None, **k):
    base = {"Unit_ID": uid, "Unit_Kind": kind, "Unit_Type": None, "Position": pos, "TSN": None, "CSN": None, "As_Of": None,
            "Last_SV_Date": None, "Last_SV_Event": None, "Installed_Date": None, "Source": "Annex 1", "Confidence": "high"}
    base.update(k)
    return base


LEASE = {
    "document_type": "lease", "summary": "", "effective_date": None,
    "asset": {"Asset_Kind": "Aircraft", "MSN": "3714", "Registration": "SX-DVS", "Serial": None, "Aircraft_Family": "A320X",
              "Engine_Type": None, "Lessor": "Lessor One", "Lessee": "Op One", "Currency": "USD", "Delivery_Date": "2025-01-01",
              "Redelivery_Date": "2030-12-31", "Monthly_Rent": 250000.0, "Rent_Escalation_Pct": None, "Rent_Escalation_Date": None,
              "Rent_Escalation_Frequency": None, "Record_From": "2025-03-15", "Source": "Art. 1", "Confidence": "high"},
    "units": [unit("E1", pos="LH", TSN=1000, CSN=500, As_Of="2025-03-15", Installed_Date="2025-03-15"),
              unit("E2", pos="RH", TSN=2000, CSN=900, As_Of="2025-03-15", Installed_Date="2025-03-15"),
              unit("A1", "APU", "APU", Unit_Type="APU-X")],
    "events": [ev(),
               ev(Event_ID="LLP", Rate_Kind="table", Rate=None, Table=T27, Thrust="27K"),
               ev(Event_ID="LLP", Rate_Kind="table", Rate=None, Table=T33, Thrust="33K"),
               ev(Event_ID="6Y", Unit_Kind="AIRFRAME", Payment_Type="EOL", Basis="MONTH", Rate=4000.0, Delivery_Condition=24,
                  EOL_Direction="ONE_WAY", Type_Change_Date="2027-01-01", Type_Change_To="MR", EOL_To_Reserve=True)],
    "rent_periods": [{"Period_Start": "2025-01-01", "Period_End": "2027-12-31", "Monthly_Rent": 250000.0, "Currency": "USD",
                      "Rent_Escalation_Pct": 2.0, "Rent_Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual",
                      "Reason": "Original", "Source": "Art. 5", "Confidence": "high"},
                     {"Period_Start": "2028-01-01", "Period_End": "2030-12-31", "Monthly_Rent": 240000.0, "Currency": "USD",
                      "Rent_Escalation_Pct": None, "Rent_Escalation_Date": None, "Escalation_Frequency": None,
                      "Reason": None, "Source": "Art. 5.2", "Confidence": "high"}],
    "opening_balances": [{"Event_ID": "PRSV", "Unit_ID": None, "As_Of_Date": None, "Balance": 50000.0, "Currency": "USD",
                          "Source": "Art. 9", "Confidence": "high"}],
    "warnings": []}

CATALOGUE = {"Thrust_Map": [{"Aircraft_Type": "A320X", "Engine_Type": "V2500", "Thrust": "27K"},
                            {"Aircraft_Type": "A321X", "Engine_Type": "V2500", "Thrust": "33K"}],
             "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Driver": "FH"},
                        {"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "LLP", "Driver": "FC"},
                        {"Unit_Kind": "APU", "Unit_Type": "APU-X", "Event_ID": "APU", "Driver": "APU_HR"}]}


def _rows(p, sheet):
    return p["upserts"].get(sheet, [])


def _one(p, sheet, **k):
    return next(r for r in _rows(p, sheet) if all(r.get(a) == b for a, b in k.items()))


def test_new_lease_every_row_in_one_plan_and_summary():
    p = plan_contract(copy.deepcopy(LEASE), copy.deepcopy(CATALOGUE), doc_id="DOC-1", today=TODAY)
    assert p["summary"]["text"] == ("will create lease DVS, aircraft SX-DVS, 2 engines + APU, 3 rates, 2 rate tables, "
                                   "2 rent periods, 1 opening balance, 3 installations")
    c = p["summary"]["counts"]
    assert (c["lease"], c["asset"], c["engines"], c["apu"], c["rates"], c["rate_tables"], c["rent_periods"]) == \
        ("create", "create", 2, 1, 3, 2, 2)
    assert p["diffs"] == [] and p["replacements"] == [] and p["deletes"] == {}
    lease = _one(p, "Leases", Lease_ID="DVS")
    assert lease["Record_From"] == "2025-03-15" and lease["Redelivery_Date"] == "2030-12-31"
    per = _rows(p, "Lease_Periods")
    assert [(r["Period_No"], r["Period_Start"], r["Period_End"], r["Monthly_Rent"], r["Reason"]) for r in per] == \
        [(1, "2025-01-01", "2027-12-31", 250000.0, "Original"), (2, "2028-01-01", "2030-12-31", 240000.0, "Extension")]
    # engines typed from the Thrust map (A320X → V2500), APU from the contract
    comp = {r["Component_ID"]: r for r in _rows(p, "Components")}
    assert comp["E1"]["Unit_Type"] == "V2500" and comp["A1"]["Unit_Type"] == "APU-X" and comp["E2"]["Position"] == "RH"
    fleet = _one(p, "Fleet", Tail="SX-DVS")
    assert (fleet["LHENG_ESN"], fleet["RHENG_ESN"], fleet["APU_SN"], fleet["MSN"]) == ("E1", "E2", "A1", 3714)
    # installations: the stated date; TSN / CSN when stated at that date; the APU from Record_From
    mv = {r["Unit_ID"]: r for r in _rows(p, "Unit_Movements")}
    assert (mv["E1"]["Installed_Date"], mv["E1"]["Installed_TSN"], mv["E1"]["Installed_CSN"]) == ("2025-03-15", 1000, 500)
    assert mv["A1"]["Installed_Date"] == "2025-03-15" and mv["A1"]["Installed_TSN"] is None
    # thrust tables: one rate, a table per thrust
    llp = _one(p, "Lease_Events", Event_ID="LLP")
    assert llp["Rate_Table_ID"] == "DVS-LLP-2025-27K"
    assert json.loads(llp["Params"]) == {"thrust_tables": {"27K": "DVS-LLP-2025-27K", "33K": "DVS-LLP-2025-33K"}}
    tables = {r["Rate_Table_ID"] for r in _rows(p, "Rate_Tables")}
    assert tables == {"DVS-LLP-2025-27K", "DVS-LLP-2025-33K"}
    # EOL → MR from a date, EOL paid becomes MR reserve
    six = _one(p, "Lease_Events", Event_ID="6Y")
    assert six["Payment_Type"] == "EOL" and six["Delivery_Condition"] == 24
    assert json.loads(six["Params"]) == {"type_change_date": "2027-01-01", "type_change_to": "MR", "eol_to_reserve": True}
    # opening balance dated on Record_From
    ob = _rows(p, "MR_Opening_Balances")
    assert [(r["Event_ID"], r["Unit_ID"], r["As_Of_Date"], r["Balance"]) for r in ob] == [("PRSV", None, "2025-03-15", 50000.0)]
    # status stated in the contract: never Unit_Status rows (projections start only with the user's status);
    # kept on Components and asked for in "still needed"
    assert _rows(p, "Unit_Status") == []
    assert (comp["E2"]["TSN"], comp["E2"]["CSN"], comp["E2"]["TSN_CSN_As_Of"]) == (2000, 900, "2025-03-15")
    assert any(x["code"] == "status" and x["unit"] == "E2"
               and x["text"] == "Enter current status for E2 (contract states TSN 2,000 / CSN 900 as of 15 Mar 2025)."
               for x in p["still_needed"])
    # every row linked to the document (rate table rows are part of their rate)
    assert all(r.get("Source_Doc") == "DOC-1" for sh, rs in p["upserts"].items() if sh != "Rate_Tables" for r in rs)
    # A1 states no status → still needed
    assert any(x["code"] == "status" and x["unit"] == "A1" for x in p["still_needed"])


def test_still_needed_list():
    prop = copy.deepcopy(LEASE)
    prop["events"] = [ev(Escalation_Pct=None, Escalation_Method="CPI index"),
                      ev(Event_ID="LLP", Rate_Kind="table", Rate=None, Table=[]),
                      ev(Event_ID="6Y", Payment_Type="EOL", Basis="MONTH", Rate=4000.0, Delivery_Condition=None),
                      ev(Event_ID="LG", Rate_Kind="table", Rate=None, Table=T27, Thrust="30K", Confidence="low", Source="p. 12")]
    prop["opening_balances"] = [{"Event_ID": "APU", "Unit_ID": None, "As_Of_Date": "2025-03-15", "Balance": 10.0,
                                 "Currency": None, "Source": None, "Confidence": "high"}]
    prop["warnings"] = ["Clause 7.3 refers to a schedule that is not attached."]
    p = plan_contract(prop, copy.deepcopy(CATALOGUE), today=TODAY)
    texts = [x["text"] for x in p["still_needed"]]
    assert "PRSV: escalation by CPI index without a % — enter the % per year in Rates." in texts
    assert "LLP: the rate table could not be read — enter it in Rates." in texts
    assert "6Y: delivery condition for the EOL compensation." in texts
    assert "LG: thrust 30K is not in the Thrust map — add it there." in texts
    assert "Check LG (p. 12)." in texts
    assert "Opening balance APU (10.00): the lease has no such rate — add the rate, then the balance." in texts
    assert "Clause 7.3 refers to a schedule that is not attached." in texts
    assert "MR_Opening_Balances" not in p["upserts"]
    for x in p["still_needed"]:
        assert set(x) >= {"code", "text", "tab"}
        assert not any(w in x["text"].lower() for w in ("correction", "computed", "performed", "accrual"))


def _existing():
    return {**copy.deepcopy(CATALOGUE),
            "Fleet": [{"Tail": "SX-DVS", "MSN": 3714, "Aircraft_Family": "A320X", "Operator": "Op Old", "LHENG_ESN": "E1",
                       "RHENG_ESN": "E9", "APU_SN": "A1", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31"}],
            "Components": [{"Component_ID": c, "Unit_Kind": k, "Unit_Type": ty, "Installed_On_Tail": "SX-DVS", "Position": p}
                           for c, k, ty, p in (("E1", "ENGINE", "V2500", "LH"), ("E9", "ENGINE", "V2500", "RH"),
                                               ("A1", "APU", "APU-X", "APU"))],
            "Unit_Movements": [{"Unit_ID": u, "Tail": "SX-DVS", "Position": p, "Installed_Date": "2025-01-01"}
                               for u, p in (("E1", "LH"), ("E9", "RH"), ("A1", "APU"))],
            "Unit_Status": [{"Unit_ID": "E1", "Event_ID": "PRSV", "TSN": 900, "CSN": 450, "TSN_CSN_As_Of": "2025-01-01"},
                            {"Unit_ID": "E1", "Event_ID": "LLP", "TSN": 1500, "CSN": 700, "TSN_CSN_As_Of": "2026-01-01"}],
            "Leases": [{"Lease_ID": "DVS", "Asset_Kind": "AIRCRAFT", "Asset_ID": "SX-DVS", "Delivery_Date": "2025-01-01",
                        "Redelivery_Date": "2030-12-31", "Currency": "USD", "Monthly_Rent": 245000.0}],
            "Lease_Events": [{"Lease_ID": "DVS", "Event_ID": "PRSV", "Unit_ID": None, "Payment_Type": "MR", "Method": "FLAT",
                              "Basis": "FH", "Rate": 100.0, "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3.0,
                              "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual"}]}


def _lease_only_prsv():
    prop = copy.deepcopy(LEASE)
    prop["events"] = [ev()]
    prop["rent_periods"], prop["opening_balances"] = [], []
    return prop


def test_existing_aircraft_today_vs_contract_items():
    p = plan_contract(_lease_only_prsv(), _existing(), today=TODAY)
    d = {(x["sheet"], x["field"]): x for x in p["diffs"]}
    assert d[("Fleet", "Operator")]["today"] == "Op Old" and d[("Fleet", "Operator")]["contract"] == "Op One"
    assert d[("Leases", "Monthly_Rent")]["today"] == 245000.0 and d[("Leases", "Monthly_Rent")]["contract"] == 250000.0
    assert all(x["default"] == "keep" and x["choice"] == "keep" for x in p["diffs"] if x["sheet"] != "Unit_Status")
    assert _one(p, "Fleet", Tail="SX-DVS").get("Operator") is None                     # kept by default
    # contract TSN stated 2025-03-15: existing Unit_Status rows are never changed — information items only
    st = {(x["key"]["Event_ID"], x["field"]): x for x in p["diffs"] if x["sheet"] == "Unit_Status"}
    assert st[("PRSV", "TSN")]["info"] is True and st[("PRSV", "TSN")]["today"] == 900 and st[("PRSV", "TSN")]["contract"] == 1000
    assert all(x["choice"] == "keep" for x in st.values())
    assert _rows(p, "Unit_Status") == []
    # the user picks the contract's values
    ids = {x["id"]: "contract" for x in p["diffs"] if x["field"] in ("Operator", "Monthly_Rent")}
    p2 = plan_contract(_lease_only_prsv(), _existing(), choices=ids, today=TODAY)
    assert _one(p2, "Fleet", Tail="SX-DVS")["Operator"] == "Op One"
    assert _one(p2, "Leases", Lease_ID="DVS")["Monthly_Rent"] == 250000.0
    assert next(x for x in p2["diffs"] if x["field"] == "Operator")["choice"] == "contract"


def test_blank_contract_value_never_blanks_today():
    prop = _lease_only_prsv()
    prop["asset"]["Lessee"] = None
    p = plan_contract(prop, _existing(), today=TODAY)
    f = next((r for r in _rows(p, "Fleet") if r["Tail"] == "SX-DVS"), {})
    assert "Operator" not in f


def test_other_serial_fitted_is_a_replacement_never_silent():
    # contract names E2 on RH, E9 is fitted today
    p = plan_contract(_lease_only_prsv(), _existing(), today=TODAY)
    rep = p["replacements"]
    assert [(r["id"], r["today"], r["contract"], r["date"], r["default"], r["choice"]) for r in rep] == \
        [("replace|SX-DVS|RH", "E9", "E2", "2025-03-15", "keep", "keep")]
    assert rep[0]["texts"][0] == "E9 off SX-DVS RH on 14 Mar 2025; E2 on from 15 Mar 2025."
    assert "RHENG_ESN" not in next((r for r in _rows(p, "Fleet") if r["Tail"] == "SX-DVS"), {})
    assert not any(r["Unit_ID"] == "E2" for r in _rows(p, "Unit_Movements"))
    assert not any(r["Component_ID"] == "E2" for r in _rows(p, "Components"))
    assert not any(r["Unit_ID"] == "E2" for r in _rows(p, "Unit_Status"))
    # picked: the same flow as Replace engine / APU (rate of E9 ends, E2 charged from the installation)
    p2 = plan_contract(_lease_only_prsv(), _existing(), choices={"replace|SX-DVS|RH": "contract"}, today=TODAY)
    mv = {(r["Unit_ID"], r["Installed_Date"]): r for r in _rows(p2, "Unit_Movements")}
    assert mv[("E9", "2025-01-01")]["Removed_Date"] == "2025-03-14" and ("E2", "2025-03-15") in mv
    assert _one(p2, "Fleet", Tail="SX-DVS")["RHENG_ESN"] == "E2"
    le = {r["Unit_ID"]: r for r in _rows(p2, "Lease_Events") if r["Event_ID"] == "PRSV"}
    assert le["E9"]["Rate_End_Date"] == "2025-03-14" and le["E2"]["Charge_From_Date"] == "2025-03-15"
    assert p2["deletes"]["Lease_Events"] == [{"Lease_ID": "DVS", "Event_ID": "PRSV", "Unit_ID": None, "Period_No": None}]
    assert p2["summary"]["counts"]["replacements"] == 1


def test_replacement_without_a_lease_yet_moves_the_units():
    t = _existing()
    t["Leases"], t["Lease_Events"] = [], []
    p = plan_contract(_lease_only_prsv(), t, choices={"replace|SX-DVS|RH": "contract"}, today=TODAY)
    mv = {(r["Unit_ID"], r["Installed_Date"]): r for r in _rows(p, "Unit_Movements")}
    assert mv[("E9", "2025-01-01")]["Removed_Date"] == "2025-03-14" and mv[("E2", "2025-03-15")]["Position"] == "RH"
    assert _one(p, "Fleet", Tail="SX-DVS")["RHENG_ESN"] == "E2"
    assert p["summary"]["text"].startswith("will create lease DVS")


def test_amendment_extension_type_change_and_new_table_from_date():
    t = _existing()
    t["Lease_Events"].append({"Lease_ID": "DVS", "Event_ID": "6Y", "Unit_ID": None, "Payment_Type": "EOL", "Method": "FLAT",
                              "Basis": "MONTH", "Rate": 4000.0, "Delivery_Condition": 24, "EOL_Direction": "ONE_WAY"})
    am = {"document_type": "amendment", "summary": "", "effective_date": "2027-07-01",
          "asset": {**LEASE["asset"], "Redelivery_Date": None, "Record_From": None, "Monthly_Rent": None, "Lessee": None,
                    "Lessor": None, "Delivery_Date": None},
          "units": [], "opening_balances": [],
          "events": [ev(Event_ID="6Y", Payment_Type="EOL", Rate=None, Escalation_Pct=None, Type_Change_Date="2027-07-01",
                        Type_Change_To="MR", EOL_To_Reserve=False),
                     ev(Rate=120.0, Escalation_Pct=None)],
          "rent_periods": [{"Period_Start": "2031-01-01", "Period_End": "2032-12-31", "Monthly_Rent": 230000.0, "Currency": None,
                            "Rent_Escalation_Pct": None, "Rent_Escalation_Date": None, "Escalation_Frequency": None,
                            "Reason": "Extension", "Source": "Amendment 1 §2", "Confidence": "high"}],
          "warnings": []}
    p = plan_contract(am, t, doc_id="DOC-2", today=TODAY)
    per = sorted(_rows(p, "Lease_Periods"), key=lambda r: r["Period_No"])
    assert [(r["Period_No"], r["Period_Start"], r["Period_End"], r["Monthly_Rent"]) for r in per] == \
        [(1, "2025-01-01", "2030-12-31", 245000.0), (2, "2031-01-01", "2032-12-31", 230000.0)]
    assert _one(p, "Leases", Lease_ID="DVS")["Redelivery_Date"] == "2032-12-31"
    assert _one(p, "Fleet", Tail="SX-DVS")["Redelivery_Date"] == "2032-12-31"
    six = _one(p, "Lease_Events", Event_ID="6Y")
    assert json.loads(six["Params"]) == {"type_change_date": "2027-07-01", "type_change_to": "MR", "eol_to_reserve": False}
    rh = _rows(p, "Rate_History")
    assert [(r["Event_ID"], r["Effective_From"], r["Rate"], r["Reason"]) for r in rh] == [("PRSV", "2027-07-01", 120.0, "Amendment")]
    assert p["summary"]["text"] == ("will update lease DVS: 1 rate updated, 2 rent periods, 1 rate from a date, "
                                   "aircraft SX-DVS updated")
    assert all(x["default"] == "contract" for x in p["diffs"])


def test_amendment_rent_change_inside_last_period_splits_it():
    t = _existing()
    t["Lease_Periods"] = [{"Lease_ID": "DVS", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2030-12-31",
                           "Monthly_Rent": 245000.0, "Currency": "USD"}]
    am = {"document_type": "amendment", "effective_date": "2027-01-01", "asset": {"Asset_Kind": "Aircraft", "Registration": "SX-DVS"},
          "units": [], "events": [], "opening_balances": [],
          "rent_periods": [{"Period_Start": "2027-01-01", "Period_End": None, "Monthly_Rent": 200000.0, "Reason": None}]}
    p = plan_contract(am, t, today=TODAY)
    per = sorted(_rows(p, "Lease_Periods"), key=lambda r: r["Period_No"])
    assert [(r["Period_No"], r.get("Period_End"), r.get("Monthly_Rent"), r.get("Reason")) for r in per] == \
        [(1, "2026-12-31", None, None), (2, "2030-12-31", 200000.0, "Amendment")]
