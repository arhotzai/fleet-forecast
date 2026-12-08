"""Rate interpolation + escalation — worked examples from docs/finance/rate_*.md, escalation.md."""
import pandas as pd
import pytest

from fleet_erp.financial.interp import (escalate, escalation_count, interp_1d, rate_derate_bands,
                                        rate_derate_points, rate_ratio_curve)

POINTS = [dict(Ratio=1.5, Derate=10, Rate=130), dict(Ratio=1.5, Derate=15, Rate=120),
          dict(Ratio=2.0, Derate=10, Rate=110), dict(Ratio=2.0, Derate=15, Rate=102)]
CURVE = [dict(Ratio=r, Rate=v) for r, v in ((1.0, 320), (1.5, 280), (2.0, 250), (3.0, 220))]
BANDS = [dict(Ratio=1.5, Derate=0, Derate_To=10, Rate=140), dict(Ratio=2.0, Derate=0, Derate_To=10, Rate=120),
         dict(Ratio=1.5, Derate=10, Derate_To=15, Rate=130), dict(Ratio=2.0, Derate=10, Derate_To=15, Rate=110),
         dict(Ratio=1.5, Derate=15, Derate_To=25, Rate=120), dict(Ratio=2.0, Derate=15, Derate_To=25, Rate=102)]


def test_interp_1d_clamps():
    pts = [(1, 10), (2, 20)]
    assert interp_1d(pts, 1.5) == 15
    assert interp_1d(pts, 0) == 10
    assert interp_1d(pts, 9) == 20
    assert interp_1d([(5, 7)], 100) == 7


@pytest.mark.parametrize("ratio,derate,expected", [
    (1.8, 12, 114.48),   # inside — acceptance test
    (2.4, 8, 110.00),    # clamp both axes
    (1.8, 20, 109.20),   # clamp derate only
    (1.2, 12, 126.00),   # clamp ratio only
])
def test_derate_points(ratio, derate, expected):
    assert rate_derate_points(POINTS, ratio, derate) == pytest.approx(expected, abs=1e-9)
    assert round(rate_derate_points(POINTS, 1.8, 12) * 400, 2) == 45792.00


@pytest.mark.parametrize("fh,fc,expected", [(350, 200, 265.0), (360, 100, 220.0),
                                             (240, 300, 320.0), (300, 150, 250.0)])
def test_ratio_curve(fh, fc, expected):
    assert rate_ratio_curve(CURVE, fh / fc) == pytest.approx(expected)


@pytest.mark.parametrize("ratio,derate,expected", [(1.8, 12, 118.0), (1.2, 30, 120.0),
                                                   (2.0, 10, 110.0), (1.75, -2, 130.0)])
def test_derate_bands(ratio, derate, expected):
    assert rate_derate_bands(BANDS, ratio, derate) == pytest.approx(expected)


def test_derate_bands_gap_nearest_bound():
    t = [dict(Ratio=1.5, Derate=0, Derate_To=10, Rate=100), dict(Ratio=1.5, Derate=20, Derate_To=30, Rate=200)]
    assert rate_derate_bands(t, 1.5, 12) == 100   # nearer to 10
    assert rate_derate_bands(t, 1.5, 18) == 200   # nearer to 20
    assert rate_derate_bands(t, 1.5, 15) == 100   # tie → lower band


@pytest.mark.parametrize("month,rate", [("2024-11-01", 250.0), ("2024-12-01", 250.0),
                                        ("2025-01-01", 257.5), ("2025-02-01", 257.5),
                                        ("2025-12-01", 257.5), ("2026-01-01", 265.225)])
def test_escalation_example1(month, rate):
    assert escalate(250.0, "2024-01-01", "2025-01-01", 3, pd.Timestamp(month)) == pytest.approx(rate)
    assert round(escalate(250.0, "2024-01-01", "2025-01-01", 3, "2026-01-01") * 300, 2) == 79567.50


@pytest.mark.parametrize("month,k", [("2024-06-01", 0), ("2024-07-01", 0), ("2024-08-01", 1),
                                     ("2025-07-01", 1), ("2025-08-01", 2)])
def test_escalation_mid_month(month, k):
    assert escalation_count("2023-07-15", "2024-07-15", month) == k
    assert escalate(100.0, "2023-07-15", "2024-07-15", 4, month) == pytest.approx(100 * 1.04 ** k)


def test_escalation_one_off_and_blank_date():
    assert escalate(90.0, "2022-01-01", "2023-01-01", 3, "2027-06-30") == pytest.approx(104.334667, abs=1e-6)
    # blank escalation date → anniversary of the start date
    assert escalate(100.0, "2024-03-01", None, 10, "2025-03-01") == pytest.approx(110.0)
    assert escalate(100.0, "2024-03-01", None, 0, "2030-03-01") == 100.0
    assert escalate(12000.0, "2025-01-01", "2026-01-01", 3, "2026-05-01") == pytest.approx(12360.0)
