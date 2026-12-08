"""Rate tables: FH/FC from–to bands, per-year escalation schedule (PRSV example)."""
import pandas as pd

from fleet_erp.financial.interp import escalate, escalation_schedule, rate_derate_bands, rate_ratio_curve, step_1d

PR_2025 = [{"Ratio": a, "Rate": b} for a, b in [(0.5, 409.72), (1.0, 277.42), (1.25, 242.53), (1.5, 229.65), (2.0, 209.43)]]
T = pd.Timestamp


def test_ratio_points_vs_bands():
    assert round(rate_ratio_curve(PR_2025, 1.1), 2) == round(277.42 + (242.53 - 277.42) * 0.4, 2)   # interpolated
    assert rate_ratio_curve(PR_2025, 1.1, "bands") == 277.42          # band 1.00–1.25
    assert rate_ratio_curve(PR_2025, 0.3, "bands") == 409.72          # below the first band
    assert rate_ratio_curve(PR_2025, 9.0, "bands") == 209.43          # above the last
    assert step_1d([(1, 10), (2, 20)], 2.0) == 20


def test_derate_bands_with_ratio_bands():
    t = [{"Ratio": 1, "Derate": 0, "Derate_To": 10, "Rate": 300}, {"Ratio": 2, "Derate": 0, "Derate_To": 10, "Rate": 200},
         {"Ratio": 1, "Derate": 10, "Derate_To": 20, "Rate": 260}, {"Ratio": 2, "Derate": 10, "Derate_To": 20, "Rate": 180}]
    assert rate_derate_bands(t, 1.5, 12) == 220                         # ratio interpolated in band 10–20
    assert rate_derate_bands(t, 1.5, 12, "bands") == 260


def test_escalation_flat_reproduces_2026_column():
    assert round(escalate(242.53, T("2025-01-01"), T("2026-01-01"), 3.5, T("2026-01-01"), "Annual"), 2) == 251.02
    assert round(escalate(242.53, T("2025-01-01"), T("2026-01-01"), 3.5, T("2025-12-01"), "Annual"), 2) == 242.53


def test_escalation_schedule_per_year():
    sch = escalation_schedule({"escalation_schedule": {"2027": 4.2, "2028": "2,5"}})
    assert sch == {2027: 4.2} or sch == {2027: 4.2, 2028: 2.5}
    sch = {2027: 4.2}
    r = lambda m: escalate(100.0, T("2025-01-01"), T("2026-01-01"), 3.5, T(m), "Annual", sch)  # noqa: E731
    assert round(r("2026-06-01"), 4) == 103.5                           # 2026: default 3.5 %
    assert round(r("2027-06-01"), 4) == round(103.5 * 1.042, 4)         # 2027: 4.2 %
    assert round(r("2028-06-01"), 4) == round(103.5 * 1.042 * 1.035, 4) # 2028: back to default
