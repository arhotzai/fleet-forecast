"""Other names for a rate on an invoice (alignment 2026-12-18): industry wording, names the user
taught by assigning a line, and two same-wording lines split by line order. Fake data only."""
from test_invoice_control import _ln, control, i1_sheets
from fleet_erp.financial import invoice_control as ic


def _plain(no, desc, amount, qty=None, unit=None):
    ln = _ln(no, desc, "MR", amount, None, qty, unit)
    ln["Rate_Label"] = None
    return ln


def test_wording_key_drops_serials_months_and_positions():
    assert ic.alias_key("Engine Refurbishment #2 ESN V13105 Nov-26") == "engine refurbishment"
    assert ic.alias_key("12 Year Structural") == "12 year structural"
    assert ic.alias_key("12Y check") == "12 year check"


def test_industry_wording_finds_the_event_and_line_order_splits_engines():
    c = control()
    out = ic.match_lines([_plain(1, "Engine Refurbishment", 30000.0, 300.0, "FH"),
                          _plain(2, "Engine Refurbishment", 29000.0, 290.0, "FH"),
                          _plain(3, "APU Refurbishment", 7500.0, 250.0, "APU HRS"),
                          _plain(4, "6 Year Structural", 12480.0, 1, "months")], c, "2026-10")
    assert [x["Event_ID"] for x in out] == ["PRSV", "PRSV", "APU", "6Y"]
    assert out[0]["Rate_Label"].startswith("PRSV · LH") and out[1]["Rate_Label"].startswith("PRSV · RH")
    assert "line order" in out[0]["match"]["note"] and out[0]["Allocation_Confidence"] == 0.6
    assert out[2]["Rate_Label"] and out[3]["Rate_Label"] == "6Y"


def test_taught_wording_wins():
    sh = i1_sheets()
    sh["Config"] = sh["Config"] + [{"Setting": "Invoice_Alias: special engine fund", "Value": "PRSV"}]
    out = ic.match_lines([_plain(1, "Special Engine Fund ESN 900111", 30000.0, 300.0, "FH")], control(sh), "2026-10")
    assert out[0]["Rate_Label"].startswith("PRSV · LH") and "taught" in out[0]["match"]["note"]
