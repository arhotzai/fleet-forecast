"""Step 1 tester round (2026-12-18) — routes. Fictional numbers only.

Lease L-RPL on SX-RPL (1 Jan 2025 – 31 Dec 2027), PRSV FLAT 100.00 per FH on E1 (LH), 3 % on 1 Jan 2026,
310 FH a month. E1's balance on 14 Mar 2026 = 12 × 31,000.00 + 2 × 31,930.00 + 14,420.00 = 450,280.00."""
import json

from api import db_routes
from helpers import principal
from test_db_routes import api, as_  # noqa: F401  (fixture)
from test_plan_20261218_routes import LID, REPLACE, _post, _setup, _sheet

A = as_("A")
URL = f"/db/leases/{LID}/replace-unit"


def _cf(c):
    return c.get(f"/finance/cashflows?lease_id={LID}", headers=A).json()


def _get(cf, typ, unit, m):
    return [x["amount"] for x in cf if x["type"] == typ and x["unit_id"] == unit and x["month"][:7] == m]


# ─────────────── F1 / F16 close ───────────────

def test_f1_close_defaults_to_the_balance_and_part_close_warns(api):  # noqa: F811
    c = api
    _setup(c)
    d = _post(c, URL, {**REPLACE, "close_balance": {}, "dry_run": True})
    assert d.status_code == 200, d.text
    cb = d.json()["summary"]["close_balance"]
    assert cb == [{"event_id": "PRSV", "amount": 450280.00, "date": "2026-03-14", "kind": "paid", "balance": 450280.00,
                   "stays": 0.00, "text": "Lessor pays airline 450,280.00 on 14 Mar 2026", "warning": None}]
    # part close: only the close row is written; the rest stays with E1
    r = _post(c, URL, {**REPLACE, "close_balance": {"amount": 400000}})
    assert r.status_code == 200, r.text
    t = r.json()["summary"]["texts"]
    assert "E1 PRSV balance closed: Lessor pays airline 400,000.00 on 14 Mar 2026." in t
    assert "400,000.00 is not the full balance of E1 (450,280.00): 50,280.00 stays with E1." in t
    assert _sheet(c, "MR_Opening_Balances") == []
    led = _sheet(c, "MR_Ledger")
    assert [(x["Unit_ID"], x["Type"], x["Amount"]) for x in led] == [("E1", "Close paid", 400000)]
    cf = _cf(c)
    assert _get(cf, "BALANCE_CLOSED", "E1", "2026-03") == [-400000.00] and _get(cf, "MR_CLAIM", "E1", "2026-03") == []
    assert _get(cf, "MR_BALANCE", "E1", "2026-03") == [50280.00]


def test_f16_close_kept_and_refusals(api):  # noqa: F811
    c = api
    _setup(c)
    big = _post(c, URL, {**REPLACE, "close_balance": {"amount": 500000}})
    assert big.status_code == 400
    assert big.json()["detail"] == "Close balance: 500,000.00 is more than E1's PRSV balance on 14 Mar 2026 (450,280.00)."
    bad = _post(c, URL, {**REPLACE, "close_balance": {"kind": "gift"}})
    assert bad.status_code == 400 and bad.json()["detail"].startswith("Close balance: kind must be")
    r = _post(c, URL, {**REPLACE, "close_balance": {"kind": "kept"}})
    assert r.status_code == 200, r.text
    assert "E1 PRSV balance closed: Lessor keeps 450,280.00 on 14 Mar 2026 (no cash)." in r.json()["summary"]["texts"]
    assert _sheet(c, "MR_Ledger")[0]["Type"] == "Close kept"
    cf = _cf(c)
    assert _get(cf, "BALANCE_KEPT", "E1", "2026-03") == [-450280.00] and _get(cf, "BALANCE_CLOSED", "E1", "2026-03") == []


# ─────────────── F2 / F3 carry ───────────────

def test_f2_part_carry_on_replacement_old_unit_keeps_the_rest(api):  # noqa: F811
    c = api
    _setup(c)
    big = _post(c, URL, {**REPLACE, "carry_balance": True, "carry_amounts": {"PRSV": 500000}})
    assert big.status_code == 400
    assert big.json()["detail"] == "Carry: 500,000.00 is more than E1's PRSV balance on 14 Mar 2026 (450,280.00)."
    r = _post(c, URL, {**REPLACE, "carry_balance": True, "carry_amounts": {"PRSV": 400000}})
    assert r.status_code == 200, r.text
    s = r.json()["summary"]
    assert s["carry"][0]["amount"] == 400000.00 and s["carry"][0]["stays"] == 50280.00
    assert "50,280.00 stays with E1 (claimable)." in s["texts"]
    led = {(x["Unit_ID"], x["Type"], x["Reference"]): x["Amount"] for x in _sheet(c, "MR_Ledger")}
    assert led == {("E1", "Transfer", "CARRY-E1-E2-2026-03-14"): -400000, ("E2", "Transfer", "CARRY-E1-E2-2026-03-14"): 400000}
    cf = _cf(c)
    assert _get(cf, "MR_BALANCE", "E1", "2026-03") == [50280.00]                       # never forced to 0
    assert _get(cf, "MR_BALANCE", "E2", "2026-03") == [417510.00]                      # 400,000.00 + 17,510.00
    assert sorted(x["amount"] for x in cf if x["type"] == "MR_TRANSFER") == [-400000.00, 400000.00]


def test_f2_carry_route_part_amount_and_refusals(api):  # noqa: F811
    c = api
    _setup(c)
    assert _post(c, URL, REPLACE).status_code == 200
    body = {"event_id": "PRSV", "from_unit": "E1", "to_unit": "E2", "date": "2026-04-30"}
    big = _post(c, f"/db/reserves/{LID}/carry", {**body, "amount": 460000})
    assert big.status_code == 400
    assert big.json()["detail"] == "460,000.00 is more than the PRSV balance of E1 on 30 Apr 2026 (450,280.00)."
    early = _post(c, f"/db/reserves/{LID}/carry", {**body, "date": "2026-02-01"})          # before E2 is on the lease
    assert early.status_code == 400 and early.json()["detail"] == (
        "1 Feb 2026 is outside the dates of PRSV · LH E2 on lease L-RPL (14 Mar 2026 to 31 Dec 2027): "
        "the carry cannot be dated there.")
    d = _post(c, f"/db/reserves/{LID}/carry", {**body, "amount": 50000, "dry_run": True}).json()["summary"]
    assert (d["from_balance_before"], d["from_balance_after"], d["to_balance_before"], d["to_balance_after"]) == \
        (450280.00, 400280.00, 49440.00, 99440.00)
    assert _post(c, f"/db/reserves/{LID}/carry", {**body, "amount": 50000}).status_code == 200
    v = c.get(f"/db/reserves/{LID}?as_of=2026-04-30", headers=A).json()
    it = {i["unit_id"]: i for i in v["items"]}
    assert it["E1"]["balance_now"][0]["balance"] == 400280.00 and it["E2"]["balance_now"][0]["balance"] == 99440.00
    assert [x["amount"] for x in it["E1"]["transfers"]] == [-50000]


# ─────────────── F15 claim window, F12 Record from warning ───────────────

def test_f15_claim_outside_the_units_dates_is_refused(api):  # noqa: F811
    c = api
    _setup(c)
    assert _post(c, URL, REPLACE).status_code == 200
    cl = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E2", "Date": "2026-03-01", "Type": "Claim", "Reference": "C-1",
          "Amount": 5}
    r = _post(c, "/db/table/MR_Ledger/row", {"row": cl})
    assert r.status_code == 400 and r.json()["detail"] == (
        "1 Mar 2026 is outside the dates of PRSV · LH E2 on lease L-RPL (15 Mar 2026 to 31 Dec 2027): "
        "the claim cannot be dated there.")
    # E1's balance stays claimable after its rate ended, up to redelivery
    ok = _post(c, "/db/table/MR_Ledger/row", {"row": {**cl, "Unit_ID": "E1", "Date": "2026-05-01"}})
    assert ok.status_code == 200, ok.text
    late = _post(c, "/db/table/MR_Ledger/row", {"row": {**cl, "Unit_ID": "E1", "Date": "2028-01-15", "Reference": "C-2"}})
    assert late.status_code == 400


def test_f12_record_from_balances_and_use_as_opening(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/leases/{LID}/record-from"
    d = _post(c, url, {"date": "2026-03-15", "dry_run": True})
    assert d.status_code == 200, d.text
    b = d.json()["balances"]
    assert b == [{"event_id": "PRSV", "unit_id": "E1", "label": "PRSV · LH E1", "date": "2026-03-15", "balance": 450280.00,
                  "entered": False, "text": "PRSV · LH E1: 450,280.00 on 15 Mar 2026 — becomes 0 unless entered"}]
    assert not _sheet(c, "Leases")[0].get("Record_From")                                        # nothing written
    r = _post(c, url, {"date": "2026-03-15", "use_as_opening": True})
    assert r.status_code == 200, r.text
    ob = [(x["Unit_ID"], x["As_Of_Date"][:10], x["Balance"]) for x in _sheet(c, "MR_Opening_Balances")]
    assert ob == [("E1", "2026-03-15", 450280.00)]
    cf = _cf(c)
    assert _get(cf, "MR_BALANCE", "E1", "2026-03") == [467790.00]                              # 450,280.00 + 17,510.00
    # a claim / balance dated before Record from: saved with a warning
    cl = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "Date": "2026-02-10", "Type": "Claim", "Reference": "C-0",
          "Amount": 5}
    w = _post(c, "/db/table/MR_Ledger/row", {"row": cl})
    assert w.status_code == 200 and w.json()["warnings"] == ["Dated before Record from (15 Mar 2026): this claim is not recorded."]
    ob2 = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "As_Of_Date": "2026-01-31", "Balance": 1}
    w = _post(c, "/db/table/MR_Opening_Balances/row", {"row": ob2})
    assert w.json()["warnings"] == ["Dated before Record from (15 Mar 2026): it is used as the opening balance on 15 Mar 2026."]


# ─────────────── F7 move claims, F8 re-key ───────────────

def test_f7_orphan_claims_listed_and_moved_to_a_rate(api):  # noqa: F811
    c = api
    _setup(c)
    db_routes.get_store().upsert_records(principal("A"), {"MR_Ledger": [
        {"Lease_ID": LID, "Event_ID": "OLD", "Unit_ID": "E1", "Date": "2026-02-10", "Type": "Claim", "Reference": "C-9",
         "Amount": 1000}]})
    assert c.post("/db/load", headers=A).status_code == 200
    o = c.get(f"/db/reserves/{LID}", headers=A).json()["orphans"]
    assert [(x["event_id"], x["unit_id"], [y["reference"] for y in x["claims"]]) for x in o] == [("OLD", "E1", ["C-9"])]
    body = {"sheet": "MR_Ledger", "event_id": "OLD", "unit_id": "E1", "date": "2026-02-10", "reference": "C-9",
            "to_event_id": "PRSV", "to_unit_id": "E1"}
    d = _post(c, f"/db/reserves/{LID}/orphans/move", {**body, "dry_run": True})
    assert d.status_code == 200 and d.json()["moved"]["rows"] == 1, d.text
    assert _sheet(c, "MR_Ledger")[0]["Event_ID"] == "OLD"
    assert _post(c, f"/db/reserves/{LID}/orphans/move", body).status_code == 200
    led = _sheet(c, "MR_Ledger")
    assert [(x["Event_ID"], x["Unit_ID"], x["Reference"]) for x in led] == [("PRSV", "E1", "C-9")]
    v = c.get(f"/db/reserves/{LID}", headers=A).json()
    assert v["orphans"] == [] and v["items"][0]["claims"][0]["reference"] == "C-9"
    bad = _post(c, f"/db/reserves/{LID}/orphans/move", {**body, "event_id": "PRSV", "to_event_id": "XX"})
    assert bad.status_code == 400


def test_f8_rate_unit_change_rekeys_balances_and_ledger(api):  # noqa: F811
    c = api
    _setup(c)
    db_routes.get_store().upsert_records(principal("A"), {
        "MR_Opening_Balances": [{"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "As_Of_Date": "2025-06-30",
                                 "Balance": 1000}],
        "MR_Ledger": [{"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "Date": "2025-09-10", "Type": "Claim",
                       "Reference": "C-1", "Amount": 500}]})
    assert c.post("/db/load", headers=A).status_code == 200
    le = _sheet(c, "Lease_Events")[0]
    key = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "Period_No": le.get("Period_No")}
    row = {k: v for k, v in le.items() if not k.startswith("_")}
    d = c.put("/db/table/Lease_Events/row", json={"key": key, "row": {**row, "Unit_ID": "E9"}, "dry_run": True}, headers=A)
    assert d.status_code == 200, d.text
    rk = d.json()["rekey"]
    assert (rk["balances"], rk["ledger"], rk["text"]) == (1, 1, "PRSV · LH E1 becomes PRSV · RH E9; 1 balance(s) and 1 ledger "
                                                                "row(s) move with it.")
    assert _sheet(c, "Lease_Events")[0]["Unit_ID"] == "E1"                                     # nothing written
    n = len(c.get("/db/audit", headers=A).json())
    r = c.put("/db/table/Lease_Events/row", json={"key": key, "row": {**row, "Unit_ID": "E9"}}, headers=A)
    assert r.status_code == 200, r.text
    assert len(c.get("/db/audit", headers=A).json()) == n + 1                                  # one change
    assert [x["Unit_ID"] for x in _sheet(c, "Lease_Events")] == ["E9"]
    assert [x["Unit_ID"] for x in _sheet(c, "MR_Opening_Balances")] == ["E9"]
    assert [x["Unit_ID"] for x in _sheet(c, "MR_Ledger")] == ["E9"]


# ─────────────── F9 add an asset ───────────────

_CAT = {"Thrust_Map": [{"Aircraft_Type": "A320X", "Engine_Type": "V2500", "Thrust": "27K"}],
        "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Driver": "FH"},
                   {"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "LLP", "Driver": "FC"},
                   {"Unit_Kind": "APU", "Unit_Type": "APU-X", "Event_ID": "APU", "Driver": "APU_HR"}]}


def test_f9_add_aircraft_one_change_with_status(api):  # noqa: F811
    c = api
    _setup(c)
    db_routes.get_store().upsert_records(principal("A"), _CAT)
    body = {"aircraft": {"tail": "SX-NEW", "msn": 7001, "family": "A320X", "delivery": "2026-01-01"},
            "units": [{"position": "LH", "serial": "N1", "tsn": 5000, "csn": 2500,
                       "status": {"tsn": 6000, "csn": 3000, "as_of": "2026-06-30",
                                  "last_sv": {"event": "PRSV", "date": "2024-05-01", "tsn": 2000, "csn": 1000}}},
                      {"position": "RH", "serial": "N2"},
                      {"position": "APU", "serial": "A9", "type": "APU-X"}]}
    d = _post(c, "/db/assets", {**body, "dry_run": True})
    assert d.status_code == 200, d.text
    j = d.json()
    assert j["summary"]["texts"][0] == "Aircraft SX-NEW · A320X: LH N1, RH N2, APU A9."
    assert {x["serial"]: x["type"] for x in j["summary"]["units"]} == {"N1": "V2500", "N2": "V2500", "A9": "APU-X"}
    codes = {(x["code"], x.get("unit")) for x in j["still_needed"]}
    assert {("status", "N2"), ("status", "A9"), ("llps", "N1"), ("lease", None), ("utilisation", None)} <= codes
    assert ("status", "N1") not in codes
    assert not any(r["Tail"] == "SX-NEW" for r in _sheet(c, "Fleet"))
    n = len(c.get("/db/audit", headers=A).json())
    r = _post(c, "/db/assets", body)
    assert r.status_code == 200, r.text
    assert len(c.get("/db/audit", headers=A).json()) == n + 1                                  # ONE change
    f = next(x for x in _sheet(c, "Fleet") if x["Tail"] == "SX-NEW")
    assert (f["LHENG_ESN"], f["RHENG_ESN"], f["APU_SN"], f["Asset_Kind"]) == ("N1", "N2", "A9", "Aircraft")
    comp = {x["Component_ID"]: x for x in _sheet(c, "Components")}
    assert comp["N1"]["Unit_Type"] == "V2500" and comp["N1"]["Installed_On_Tail"] == "SX-NEW" and comp["N1"]["Position"] == "LH"
    mv = {x["Unit_ID"]: x for x in _sheet(c, "Unit_Movements") if x["Tail"] == "SX-NEW"}
    assert mv["N1"]["Installed_Date"][:10] == "2026-01-01" and mv["N1"]["Installed_TSN"] == 5000
    st = {(x["Unit_ID"], x["Event_ID"]): x for x in _sheet(c, "Unit_Status")}
    assert set(st) == {("N1", "PRSV"), ("N1", "LLP")}
    assert st[("N1", "PRSV")]["TSN"] == 6000 and st[("N1", "PRSV")]["Last_SV_Date"][:10] == "2024-05-01"
    assert not st[("N1", "LLP")].get("Last_SV_Date")


def test_f9_refuses_a_unit_fitted_elsewhere(api):  # noqa: F811
    c = api
    _setup(c)
    r = _post(c, "/db/assets", {"aircraft": {"tail": "SX-TWO", "delivery": "2026-01-01"},
                                "units": [{"position": "LH", "serial": "E1"}]})
    assert r.status_code == 400 and r.json()["detail"] == (
        "E1 is fitted on SX-RPL (LH) from 1 Jan 2025 — those dates overlap. Enter its removal there first, or pick other dates.")
    # also on a plain installation row save
    row = {"Unit_ID": "E1", "Tail": "SX-TWO", "Position": "RH", "Installed_Date": "2026-02-01"}
    r = _post(c, "/db/table/Unit_Movements/row", {"row": row})
    assert r.status_code == 400 and r.json()["detail"].startswith("E1 is fitted on SX-RPL (LH) from 1 Jan 2025")
    bad = {"Unit_ID": "Z1", "Tail": "SX-TWO", "Position": "RH", "Installed_Date": "2026-02-01", "Removed_Date": "2026-05-01",
           "Installed_TSN": 900, "Removed_TSN": 800}
    r = _post(c, "/db/table/Unit_Movements/row", {"row": bad})
    assert r.status_code == 400 and r.json()["detail"] == "Z1: TSN at removal (800) is below TSN at installation (900)."
    assert _post(c, "/db/assets", {"aircraft": {"tail": "SX-RPL"}}).json()["detail"] == "SX-RPL is already in Fleet."


def test_f9_spare_engine_locations_and_status(api):  # noqa: F811
    c = api
    _setup(c)
    db_routes.get_store().upsert_records(principal("A"), _CAT)
    sp = {"serial": "S1", "type": "V2500", "thrust": "27K", "manufacture_date": "2010-05-01", "owner": "Owner X",
          "location": {"kind": "leased_out", "lessee": "Airline Y", "until": "2027-06-30"},
          "status": {"tsn": 30000, "csn": 15000, "as_of": "2026-06-30", "llp_limiting_remaining": 4200}}
    r = _post(c, "/db/assets", {"spare": sp})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["summary"]["texts"][0] == "Spare engine S1 · V2500, leased out to Airline Y."
    assert {(x["code"], x.get("unit")) for x in j["still_needed"]} == {("lease", "S1"), ("llps", "S1")}
    f = next(x for x in _sheet(c, "Fleet") if x["Tail"] == "S1")
    assert (f["Asset_Kind"], f["Status"], f["Owner"]) == ("Spare Engine", "SPARE", "Owner X")
    comp = next(x for x in _sheet(c, "Components") if x["Component_ID"] == "S1")
    assert (comp["Unit_Kind"], comp["Thrust"], comp["Location"], comp["Lessee"], comp["LLP_Limiting_Remaining"]) == \
        ("ENGINE", "27K", "leased_out", "Airline Y", 4200)
    assert {(x["Unit_ID"], x["Event_ID"]) for x in _sheet(c, "Unit_Status")} == {("S1", "PRSV"), ("S1", "LLP")}
    # installed: the overlap check applies
    sp2 = {"serial": "S2", "kind": "ENGINE", "location": {"kind": "installed", "tail": "SX-RPL", "position": "LH", "since": "2026-02-01"}}
    assert _post(c, "/db/assets", {"spare": sp2}).status_code == 200
    sp3 = {"serial": "E9", "location": {"kind": "ground"}}
    assert _post(c, "/db/assets", {"spare": sp3}).status_code == 200                           # ground: no installation row
    apu = {"serial": "AP1", "kind": "APU", "location": {"kind": "shop", "shop": "Shop Z", "sent": "2026-05-01"},
           "status": {"apu_hours": 12000, "apu_cycles": 9000, "as_of": "2026-06-30"}}
    r = _post(c, "/db/assets", {"spare": apu})
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["texts"][0] == "Spare APU AP1, in the shop at Shop Z."
    comp = next(x for x in _sheet(c, "Components") if x["Component_ID"] == "AP1")
    assert (comp["APU_Hours"], comp["TSN"], comp["Shop"]) == (12000, 12000, "Shop Z")


# ─────────────── F6 / F11 / F24 rent periods ───────────────

def test_f6_delete_joins_previous_next_or_leaves_a_gap(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/leases/{LID}/periods"
    assert c.put(f"{url}/1", json={"end": "2025-12-31"}, headers=A).status_code == 200
    assert _post(c, url, {"start": "2026-01-01", "end": "2026-12-31", "rent": 255000}).status_code == 200
    r = _post(c, url, {"start": "2027-01-01", "end": "2027-12-31", "rent": 260000})
    assert r.status_code == 200 and r.json()["gaps"] == [] and r.json()["warnings"] == []
    none = c.delete(f"{url}/2?dry_run=true&join=none", headers=A).json()
    assert none["gaps"] == [{"from": "2026-01-01", "to": "2026-12-31", "text": "No rent from 1 Jan 2026 to 31 Dec 2026"}]
    nxt = c.delete(f"{url}/2?dry_run=true&join=next", headers=A).json()
    assert nxt["join"] == "next" and nxt["gaps"] == []
    assert c.delete(f"{url}/1?join=previous", headers=A).json()["detail"] == "Period 1 has no period before it: join next or none."
    r = c.delete(f"{url}/2?join=next", headers=A)
    assert r.status_code == 200, r.text
    per = sorted(_sheet(c, "Lease_Periods"), key=lambda x: int(x["Period_No"]))
    assert [(x["Period_Start"][:10], x["Period_End"][:10], x["Monthly_Rent"]) for x in per] == \
        [("2025-01-01", "2025-12-31", 250000), ("2026-01-01", "2027-12-31", 260000)]
    # an edit that leaves a gap says so
    e = c.put(f"{url}/1", json={"end": "2025-10-31"}, headers=A).json()
    assert e["warnings"] == ["No rent from 1 Nov 2025 to 31 Dec 2025"]


def test_f11_extension_after_redelivery_moves_redelivery_in_one_change(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/leases/{LID}/periods"
    n = len(c.get("/db/audit", headers=A).json())
    r = _post(c, url, {"start": "2028-01-01", "end": "2028-12-31", "rent": 240000, "reason": "Extension",
                       "move_redelivery": True})
    assert r.status_code == 200, r.text
    assert r.json()["redelivery"] == {"from": "2027-12-31", "to": "2028-12-31", "fleet_updated": True}
    assert len(c.get("/db/audit", headers=A).json()) == n + 1
    assert _sheet(c, "Leases")[0]["Redelivery_Date"][:10] == "2028-12-31"
    assert _sheet(c, "Fleet")[0]["Redelivery_Date"][:10] == "2028-12-31"
    per = sorted(_sheet(c, "Lease_Periods"), key=lambda x: int(x["Period_No"]))
    assert [(x["Period_End"][:10], x["Currency"]) for x in per] == [("2027-12-31", "USD"), ("2028-12-31", "USD")]


def test_f24_escalation_date_inside_the_period_and_removal_counters(api):  # noqa: F811
    c = api
    _setup(c)
    url = f"/db/leases/{LID}/periods"
    assert c.put(f"{url}/1", json={"end": "2026-12-31"}, headers=A).status_code == 200
    r = _post(c, url, {"start": "2027-01-01", "end": "2027-12-31", "rent": 1, "esc_pct": 2, "esc_date": "2028-01-01"})
    assert r.status_code == 400 and r.json()["detail"] == \
        "The escalation date (1 Jan 2028) must be inside the period (1 Jan 2027 to 31 Dec 2027)."
    db_routes.get_store().upsert_records(principal("A"), {"Unit_Movements": [
        {"Unit_ID": "E1", "Tail": "SX-RPL", "Position": "LH", "Installed_Date": "2025-01-01", "Installed_TSN": 10000,
         "Installed_CSN": 5000}]})
    assert c.post("/db/load", headers=A).status_code == 200
    r = _post(c, URL, {**REPLACE, "removed_tsn": 9000})
    assert r.status_code == 400 and r.json()["detail"] == "TSN at removal (9,000) is below TSN at installation (10,000)."


# ─────────────── F17 EOL rate replacement, F21 no installation row ───────────────

def test_f17_eol_rate_replacement_texts_and_delivery_condition(api):  # noqa: F811
    c = api
    eol = {"Lease_ID": LID, "Event_ID": "PRSV", "Unit_ID": "E1", "Payment_Type": "EOL", "Method": "FLAT", "Basis": "FH",
           "Rate": 50, "Rate_Start_Date": "2025-01-01", "Delivery_Condition": 2000, "EOL_Direction": "ONE_WAY",
           "Currency": "USD"}
    _setup(c, events=[eol])
    r = _post(c, URL, {**REPLACE, "delivery_condition": 3500})
    assert r.status_code == 200, r.text
    s = r.json()["summary"]
    assert "PRSV · LH E1: EOL of E1 settled at removal on 14 Mar 2026." in s["texts"]
    assert "PRSV · LH E2: EOL continues on E2 from 15 Mar 2026 (delivery condition 3,500)." in s["texts"]
    assert s["balances_stay"] == []
    le = {x["Unit_ID"]: x for x in _sheet(c, "Lease_Events")}
    assert le["E2"]["Delivery_Condition"] == 3500 and le["E1"]["Delivery_Condition"] == 2000


def test_f21_replacement_without_installation_row_writes_the_removal(api):  # noqa: F811
    c = api
    _setup(c, extra={"Unit_Movements": [{"Unit_ID": "E9", "Tail": "SX-RPL", "Position": "RH", "Installed_Date": "2025-01-01"}]})
    r = _post(c, URL, REPLACE)
    assert r.status_code == 200, r.text
    mv = {(x["Unit_ID"], x["Installed_Date"][:10]): x for x in _sheet(c, "Unit_Movements")}
    assert mv[("E1", "2025-01-01")]["Removed_Date"][:10] == "2026-03-14"
    assert "not known" in mv[("E1", "2025-01-01")]["Notes"]
    assert ("E2", "2026-03-15") in mv
    assert json.dumps(r.json()["summary"]["texts"])


def test_f10_payment_type_route_mr_balance_at_eol(api):  # noqa: F811
    c = api
    _setup(c)
    assert _post(c, f"/db/rates/{LID}/event", {"event_id": "PRSV", "unit_id": "E1",
                                               "changes": {"Delivery_Condition": 2000}}).status_code == 200
    url = f"/db/rates/{LID}/payment-type"
    body = {"event_id": "PRSV", "unit_id": "E1", "change_date": "2026-07-01", "to": "EOL"}
    r = _post(c, url, body)
    assert r.status_code == 200 and r.json()["mr_balance_at_eol"] == "offset_against_eol", r.text
    assert _post(c, url, {**body, "mr_balance_at_eol": "x"}).status_code == 400
    r = _post(c, url, {**body, "mr_balance_at_eol": "retained_by_lessor"})
    assert r.json()["mr_balance_at_eol"] == "retained_by_lessor"
    assert json.loads(_sheet(c, "Lease_Events")[0]["Params"])["mr_balance_at_eol"] == "retained_by_lessor"
