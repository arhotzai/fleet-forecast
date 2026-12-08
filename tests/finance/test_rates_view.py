"""Rates by asset view: PRSV 2025 matrix + 3.5 % (4.2 % in 2028), applied rates, a revision from 2027."""
from fleet_erp.financial.rates_view import rates_view

LEASES = [{"Lease_ID": "3714", "Asset_ID": "SX-DVS", "Currency": "USD", "Delivery_Date": "2020-01-01"}]
LE = [{"Lease_ID": "3714", "Event_ID": "PRSV", "Unit_ID": None, "Method": "RATIO_CURVE", "Basis": "FH", "Payment_Type": "MR",
       "Rate_Table_ID": "T25", "Rate_Start_Date": "2025-01-01", "Escalation_Pct": 3.5, "Escalation_Date": "2026-01-01",
       "Escalation_Frequency": "Annual", "Adjustment_Method": "ANNUAL_TRUE_UP", "Adjustment_Date": "2026-01-01",
       "Params": '{"escalation_schedule": {"2028": 4.2}}'}]
RT = [{"Rate_Table_ID": "T25", "Ratio": 1.25, "Rate": 242.53}, {"Rate_Table_ID": "T25", "Ratio": 0.5, "Rate": 409.72},
      {"Rate_Table_ID": "T27", "Ratio": 1.25, "Rate": 300.0}]
RH = [{"Lease_ID": "3714", "Event_ID": "PRSV", "Effective_From": "2025-01-01", "Rate": 240.0, "Notes": "Applied rate"},
      {"Lease_ID": "3714", "Event_ID": "PRSV", "Effective_From": "2029-01-01", "Rate_Table_ID": "T27"}]


def test_view():
    v = rates_view("3714", LEASES, LE, RT, RH, until_year=2029)
    c = v["cards"][0]
    assert c["event_id"] == "PRSV" and c["adjustment"]["method"] == "ANNUAL_TRUE_UP"
    assert c["years"] == ["2025", "2026", "2027", "2028", "2029"]
    r125 = next(r for r in c["rows"] if r["Ratio"] == 1.25)
    assert r125["rates"]["2025"] == 242.53
    assert r125["rates"]["2026"] == 251.02                      # +3.5 %
    assert r125["rates"]["2027"] == round(242.53 * 1.035 ** 2, 2)
    assert r125["rates"]["2028"] == round(242.53 * 1.035 ** 2 * 1.042, 2)   # 4.2 % in 2028
    assert r125["rates"]["2029"] == 300.0                       # revised table from 2029, history kept
    assert c["applied"] == [{"effective_from": "2025-01-01", "rate": 240.0, "notes": "Applied rate"}]


def test_schedule_onward_and_single():
    from fleet_erp.financial.interp import escalation_schedule
    s = escalation_schedule({"escalation_schedule": {"2027+": 3.0, "2029": 5.0, "2031+": 2.0}})
    assert s[2027] == 3.0 and s[2028] == 3.0 and s[2029] == 5.0 and s[2030] == 3.0 and s[2031] == 2.0 and s[2050] == 2.0
    assert 2026 not in s


def test_flat_rate_card():
    le = [{**LE[0], "Rate_Table_ID": None, "Method": "FLAT", "Rate": 100.0, "Adjustment_Method": None, "Params": '{"escalation_schedule": {"2027+": 5}}'}]
    c = rates_view("3714", LEASES, le, [], [], until_year=2028)["cards"][0]
    r = c["rows"][0]["rates"]
    assert r["2025"] == 100.0 and r["2026"] == 103.5
    assert abs(r["2027"] - 103.5 * 1.05) < 0.006 and abs(r["2028"] - 103.5 * 1.05 ** 2) < 0.006
    assert c["escalation_by_year"] == {"2025": None, "2026": 3.5, "2027": 5.0, "2028": 5.0}
