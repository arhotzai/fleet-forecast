"""APU hours driver: an APU event counts the APU's own running hours."""
import numpy as np
import pandas as pd

from fleet_erp.technical import engine as te


def _run(driver, util_extra, slsv):
    dates = list(pd.date_range("2026-12-01", periods=36, freq="MS"))
    u = te.Utilisation(dates, np.full(36, 250.0), np.full(36, 100.0), np.full(36, util_extra))
    ev = [{"event_id": "OVH", "event_name": "APU OVH", "driver": driver, "hard_limit": 6500.0,
           "soft_years": np.nan, "workscope": "HEAVY"}]
    st = {("APU1", "OVH"): {"driver": None, "fh": np.nan, "fc": np.nan, "months": np.nan, "apuh": slsv,
                            "fc_counter": np.nan, "redeliv_min": np.nan}}
    out: list = []
    te._project_unit("APU1", "APU", "APU", "SX-DVS", "APU", ev, u, st, [], [], None, dates, out, [], [])
    return out


def test_apu_hours_counts_own_hours():
    assert te.is_apuh("APU HOURS") and te.is_apuh("APUH") and te.is_apuh("apu_hr") and not te.is_apuh("FH")
    # 6,000 APU h used, 500 APU h a month → due in the 2nd projected month (not at 250 FH a month)
    ev = _run("APU HOURS", 500.0, 6000.0)
    assert ev and pd.Timestamp(ev[0]["Date"]) == pd.Timestamp("2027-01-01")
    ev = _run("FH", 500.0, 6000.0)       # FH driver starts from SLSV_FH (blank → 0): far later
    assert not ev or pd.Timestamp(ev[0]["Date"]) > pd.Timestamp("2027-06-01")


def test_utilisation_apu_hours_from_ratio_or_own_figure():
    dates = list(pd.date_range("2026-12-01", periods=12, freq="MS"))
    from fleet_erp.ingestion.loader import Dataset
    ds = Dataset(sheets={"Utilization": pd.DataFrame([
        {"Unit_ID": "A", "Annual_FH": 1200, "Annual_FC": 600, "APU_Hours_Per_FH": 0.5},
        {"Unit_ID": "B", "Annual_FH": 1200, "Annual_FC": 600, "Annual_APU_Hours": 2400},
        {"Unit_ID": "C", "Annual_FH": 1200, "Annual_FC": 600}])})
    u = te._build_utilisation(ds, dates, pd.Timestamp("2026-12-01"))
    assert round(u["A"].apuh.sum()) == 600 and round(u["B"].apuh.sum()) == 2400 and round(u["C"].apuh.sum()) == 1200
