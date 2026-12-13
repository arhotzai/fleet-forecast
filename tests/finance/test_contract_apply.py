import io
import json
import zipfile

import pytest

from fleet_erp.financial.contract_apply import build, method_of
from fleet_erp.store.contract_extract import docx_text

ROWS = [{"Ratio": 1.0, "Derate": None, "Derate_To": None, "Rate": 300.0}, {"Ratio": 2.0, "Derate": None, "Derate_To": None, "Rate": 200.0}]


def ev(**k):
    base = {"Event_ID": "PRSV", "Event_Name": "Engine PR", "Unit_Kind": "ENGINE", "Unit_ID": None, "Payment_Type": "MR",
            "Basis": "FH", "Rate_Kind": "table", "Rate": None, "Has_Derate": False, "Ratio_Lookup": "interpolate",
            "Derate_Lookup": "interpolate", "Table": ROWS, "Currency": "USD", "Rate_Start_Date": "2025-01-01",
            "Escalation_Pct": 3.5, "Escalation_Date": "2026-01-01", "Escalation_Frequency": "Annual", "Escalation_Method": "fixed",
            "Rate_Setting": "annual_reconciliation", "Adjustment_Date": None, "Initial_Ratio": 1.4, "Applied_Rate": 240.0,
            "Reimbursable": True, "Reimbursement_Cap": None, "Delivery_Condition": None, "EOL_Direction": None,
            "Source": "Sch. 4 §2", "Confidence": "high"}
    base.update(k)
    return base


LEASE = {"document_type": "lease", "summary": "", "effective_date": None,
         "asset": {"Asset_Kind": "Aircraft", "MSN": "3714", "Registration": "SX-DVS", "Serial": None, "Aircraft_Family": "A320ceo",
                   "Engine_Type": "V2500", "Lessor": "Testairlines", "Lessee": "Op", "Currency": "USD", "Delivery_Date": "2025-01-01",
                   "Redelivery_Date": "2033-01-01", "Monthly_Rent": 250000, "Rent_Escalation_Pct": None, "Rent_Escalation_Date": None,
                   "Rent_Escalation_Frequency": None},
         "units": [{"Unit_ID": "V1", "Unit_Kind": "ENGINE", "Unit_Type": "V2527", "Position": "LH", "TSN": 1, "CSN": 1, "As_Of": None, "Last_SV_Date": None, "Source": None},
                   {"Unit_ID": "V2", "Unit_Kind": "ENGINE", "Unit_Type": "V2527", "Position": "RH", "TSN": 1, "CSN": 1, "As_Of": None, "Last_SV_Date": None, "Source": None},
                   {"Unit_ID": "A1", "Unit_Kind": "APU", "Unit_Type": "131-9A", "Position": None, "TSN": 1, "CSN": 1, "As_Of": None, "Last_SV_Date": None, "Source": None}],
         "events": [ev(), ev(Event_ID="6Y", Unit_Kind="AIRFRAME", Payment_Type="EOL", Basis="MONTH", Rate_Kind="single", Rate=4800.0,
                             Table=[], Rate_Setting="monthly", Applied_Rate=None, Delivery_Condition=30, EOL_Direction="MIRROR")],
         "warnings": []}


def test_lease_builds_asset_lease_events():
    p = build(LEASE, fleet=[], leases=[], lease_events=[])
    assert p["lease_id"] == "DVS" and p["lease"]["Asset_ID"] == "SX-DVS"          # tail code
    sheets = [l["sheet"] for l in p["links"]]
    assert sheets.count("Components") == 3 and "Fleet" in sheets
    fleet = next(l["row"] for l in p["links"] if l["sheet"] == "Fleet")
    assert fleet["LHENG_ESN"] == "V1" and fleet["RHENG_ESN"] == "V2" and fleet["APU_SN"] == "A1" and fleet["MSN"] == 3714
    prsv = next(l["row"] for l in p["links"] if l["sheet"] == "Lease_Events" and l["row"]["Event_ID"] == "PRSV")
    assert prsv["Method"] == "RATIO_CURVE" and prsv["Rate_Table_ID"] == "DVS-PRSV-2025"
    assert prsv["Adjustment_Method"] == "ANNUAL_TRUE_UP" and prsv["Adjustment_Date"] == "2026-01-01"
    assert json.loads(prsv["Params"]) == {"initial_ratio": 1.4}
    eol = next(l["row"] for l in p["links"] if l["sheet"] == "Lease_Events" and l["row"]["Event_ID"] == "6Y")
    assert eol["Method"] == "FLAT" and eol["Rate"] == 4800 and eol["Delivery_Condition"] == 30 and eol["EOL_Direction"] == "MIRROR"
    applied = next(l["row"] for l in p["links"] if l["sheet"] == "Rate_History")
    assert applied["Effective_From"] == "2025-01-01" and applied["Rate"] == 240
    assert p["tables"] == [{"table_id": "DVS-PRSV-2025", "rows": ROWS}]


def test_amendment_keeps_history():
    old = {"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": None, "Method": "RATIO_CURVE", "Escalation_Pct": 3.5, "Params": None,
           "Adjustment_Method": "ANNUAL_TRUE_UP"}
    am = {**LEASE, "document_type": "amendment", "effective_date": "2027-07-01",
          "asset": {**LEASE["asset"], "Redelivery_Date": "2035-01-01"},
          "events": [ev(Escalation_Pct=4.0, Table=[{"Ratio": 1.0, "Derate": None, "Derate_To": None, "Rate": 330.0}])]}
    p = build(am, fleet=[{"Tail": "SX-DVS", "MSN": 3714, "Redelivery_Date": "2033-01-01"}],
              leases=[{"Lease_ID": "3714", "Asset_ID": "SX-DVS", "Redelivery_Date": "2033-01-01"}], lease_events=[old])
    assert p["lease"] is None
    rh = next(l["row"] for l in p["links"] if l["sheet"] == "Rate_History")
    assert rh["Effective_From"] == "2027-07-01" and rh["Rate_Table_ID"] == "3714-PRSV-2027-07" and rh["Reason"] == "Amendment"
    le = next(l["row"] for l in p["links"] if l["sheet"] == "Lease_Events")
    assert json.loads(le["Params"])["escalation_schedule"] == {"2027+": 4.0}
    assert next(l["row"] for l in p["links"] if l["sheet"] == "Leases")["Redelivery_Date"] == "2035-01-01"
    assert next(l["row"] for l in p["links"] if l["sheet"] == "Fleet")["Redelivery_Date"] == "2035-01-01"


def test_methods_and_guards():
    assert method_of(ev(Has_Derate=True, Derate_Lookup="bands")) == "RATIO_DERATE_BANDS"
    assert method_of(ev(Has_Derate=True)) == "RATIO_DERATE_POINTS"
    with pytest.raises(ValueError):
        build({**LEASE, "asset": {**LEASE["asset"], "MSN": None, "Registration": None}}, fleet=[], leases=[], lease_events=[])
    with pytest.raises(ValueError):
        build({**LEASE, "document_type": "amendment"}, fleet=[], leases=[], lease_events=[])


def test_docx_text():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t>PR rate &amp; table</w:t></w:r></w:p>'
                   '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>1.0</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>300</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
    t = docx_text(buf.getvalue())
    assert "PR rate & table" in t and "1.0" in t and "300" in t
