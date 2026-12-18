"""Structured output accepts at most 16 optional (union-typed) parameters per schema. Both schemas
sent to Claude must stay under it, and the contract answer must come back with its own types."""
from fleet_erp.store import contract_extract as ce
from fleet_erp.store import extract as ie


def _unions(s):
    if isinstance(s, dict):
        return (1 if isinstance(s.get("type"), list) or "anyOf" in s else 0) + sum(_unions(v) for v in s.values())
    if isinstance(s, list):
        return sum(_unions(v) for v in s)
    return 0


def test_contract_schema_sent_to_the_api_is_under_the_limit():
    assert _unions(ce.API_SCHEMA) <= 16


def test_invoice_schema_sent_to_the_api_is_under_the_limit():
    schemas = [v for k, v in vars(ie).items() if k.isupper() and isinstance(v, dict) and v.get("type") == "object"]
    assert schemas and all(_unions(s) <= 16 for s in schemas)


def test_contract_answer_is_turned_back_into_numbers_booleans_and_none():
    out = ce._decode({"asset": {"Monthly_Rent": "245,000.00", "MSN": "", "Rent_Escalation_Frequency": ""},
                      "events": [{"Rate": "251", "Reimbursable": "yes", "Escalation_Pct": "3.5%",
                                  "Table": [{"Ratio": "1.5", "Derate": "", "Derate_To": "", "Rate": "189.21"}]}]},
                     ce.SCHEMA)
    assert out["asset"] == {"Monthly_Rent": 245000.0, "MSN": None, "Rent_Escalation_Frequency": None}
    ev = out["events"][0]
    assert (ev["Rate"], ev["Reimbursable"], ev["Escalation_Pct"]) == (251.0, True, 3.5)
    assert ev["Table"][0] == {"Ratio": 1.5, "Derate": None, "Derate_To": None, "Rate": 189.21}
