"""Plan §15 — Claude knows the app: the static description + method registry go in the (cached) system prompt,
the user's own data in compact hints under the size cap; the new fields come back typed. Mocked client only."""
import json
from types import SimpleNamespace

from fleet_erp.financial.base import methods
from fleet_erp.store import contract_extract as ce


class _Stream:
    def __init__(self, sink, req, answer):
        sink.append(req)
        self.answer = answer

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.answer))],
                               stop_reason="end_turn", model="fake-model")


class FakeClient:
    def __init__(self, answer):
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=lambda **req: _Stream(self.calls, req, answer)))


def _answer():
    """An API-shaped answer (optional values as strings) with the new fields."""
    return {"document_type": "lease", "summary": "Lease", "effective_date": "",
            "asset": {"Asset_Kind": "Aircraft", "MSN": "3714", "Registration": "SX-DVS", "Record_From": "2025-03-15",
                      "Monthly_Rent": "250,000", "Source": "Art. 1", "Confidence": "high"},
            "units": [{"Unit_ID": "E1", "Unit_Kind": "ENGINE", "TSN": "1,000", "CSN": "500", "As_Of": "2025-03-15",
                       "Installed_Date": "2025-03-15", "Last_SV_Event": "", "Source": "Annex 1", "Confidence": "medium"}],
            "events": [{"Event_ID": "LLP", "Rate_Kind": "table", "Thrust": "27K", "Type_Change_Date": "2027-01-01",
                        "Type_Change_To": "MR", "EOL_To_Reserve": "yes", "Table": [], "Confidence": "low"}],
            "rent_periods": [{"Period_Start": "2028-01-01", "Period_End": "2030-12-31", "Monthly_Rent": "240000",
                              "Rent_Escalation_Pct": "", "Reason": "Extension", "Source": "Art. 5", "Confidence": "high"}],
            "opening_balances": [{"Event_ID": "PRSV", "Unit_ID": "", "As_Of_Date": "2025-03-15", "Balance": "50,000.00",
                                  "Currency": "USD", "Source": "Art. 9", "Confidence": "high"}],
            "warnings": []}


def test_request_carries_app_description_registry_and_hints(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    fake = FakeClient(_answer())
    rows = {"Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Event_Name": "PR"}],
            "Thrust_Map": [{"Aircraft_Type": "A320X", "Engine_Type": "V2500", "Thrust": "27K"}],
            "Fleet": [{"Tail": "SX-AAA", "MSN": 1.0, "LHENG_ESN": "E7"}],
            "Leases": [{"Lease_ID": "AAA", "Asset_ID": "SX-AAA"}],
            "Lease_Periods": [{"Lease_ID": "AAA", "Period_No": 1}],
            "Lease_Events": [{"Lease_ID": "AAA", "Event_ID": "PRSV", "Unit_ID": None}]}
    hints = ce.contract_hints(rows, "")
    out = ce.extract_contract(b"%PDF-1.4 x", "application/pdf", "lease.pdf", hints, client=fake)
    req = fake.calls[0]
    system = req["system"]
    assert isinstance(system, list) and system[0]["cache_control"] == {"type": "ephemeral"}
    text = system[0]["text"]
    for m in methods():                                     # generated from the registry
        assert m["id"] in text and m["label"] in text
    for sheet in ("Lease_Periods", "Record_From", "Charge_From_Date", "type_change_to", "eol_to_reserve",
                  "thrust_tables", "Rate_History", "MR_Opening_Balances", "Unit_Movements"):
        assert sheet in text
    prompt = req["messages"][0]["content"][1]["text"]
    sent = json.loads(prompt.split("\n", 3)[-1])
    assert sent["events_catalogue"][0]["Event_ID"] == "PRSV" and sent["thrust_map"][0]["Thrust"] == "27K"
    assert sent["fleet"][0] == {"Tail": "SX-AAA", "MSN": "1", "LHENG_ESN": "E7"}
    assert sent["leases"][0]["periods"] == 1 and sent["rate_labels"] == ["AAA PRSV"]
    # the answer comes back typed
    assert out["asset"]["Record_From"] == "2025-03-15" and out["asset"]["Monthly_Rent"] == 250000.0
    assert out["units"][0]["TSN"] == 1000.0 and out["units"][0]["Last_SV_Event"] is None
    e = out["events"][0]
    assert (e["Thrust"], e["Type_Change_Date"], e["Type_Change_To"], e["EOL_To_Reserve"]) == ("27K", "2027-01-01", "MR", True)
    assert out["rent_periods"][0]["Monthly_Rent"] == 240000.0 and out["rent_periods"][0]["Rent_Escalation_Pct"] is None
    assert out["opening_balances"][0]["Balance"] == 50000.0 and out["model"] == "fake-model"


def test_hints_fit_the_cap_and_stay_valid_json():
    rows = {"Fleet": [{"Tail": f"SX-{i:04d}", "MSN": i, "Aircraft_Family": "A320X", "LHENG_ESN": f"E{i}a",
                       "RHENG_ESN": f"E{i}b", "APU_SN": f"A{i}"} for i in range(3000)],
            "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV"}]}
    s = ce.fit_hints(ce.contract_hints(rows), cap=ce.HINTS_CAP)
    assert len(s) <= ce.HINTS_CAP
    h = json.loads(s)
    assert 0 < len(h["fleet"]) < 3000 and h["events_catalogue"]           # the long list is shortened, the rest kept


def test_every_proposal_value_keeps_source_and_confidence():
    for part in ("asset",):
        assert {"Source", "Confidence"} <= set(ce.SCHEMA["properties"][part]["properties"])
    for part in ("units", "events", "rent_periods", "opening_balances"):
        assert {"Source", "Confidence"} <= set(ce.SCHEMA["properties"][part]["items"]["properties"])
