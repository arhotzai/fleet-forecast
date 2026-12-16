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


def test_tat_freezes_the_unit_and_moves_the_next_visit():
    dates = list(pd.date_range("2026-12-31", periods=48, freq="ME"))
    u = te.Utilisation(dates, np.full(48, 300.0), np.full(48, 100.0), np.full(48, 300.0))
    def run(tat):
        ev = [{"event_id": "SV", "event_name": "SV", "driver": "FH", "hard_limit": 3000.0, "soft_years": np.nan,
               "workscope": "HEAVY", "tat": tat}]
        st = {("E1", "SV"): {"driver": None, "fh": 2900.0, "fc": np.nan, "months": np.nan, "apuh": np.nan,
                             "fc_counter": np.nan, "redeliv_min": np.nan}}
        out: list = []
        te._project_unit("E1", "V2500", "ENGINE", "SX-DVS", "LHENG", ev, u, st, [], [], None, dates, out, [], [])
        return out
    a, b = run(None), run(92)                 # 92 days ≈ 3 months in the shop
    assert a[0]["TAT_Days"] == 0 and b[0]["TAT_Days"] == 92
    assert pd.Timestamp(b[0]["Return_Date"]) == pd.Timestamp(b[0]["Date"]) + pd.Timedelta(days=92)
    assert (pd.Timestamp(b[1]["Date"]) - pd.Timestamp(a[1]["Date"])).days >= 85     # the next visit about 3 months later


def test_downtime_fraction_by_month():
    dates = list(pd.date_range("2027-01-31", periods=3, freq="ME"))
    f = te.downtime_fraction(dates, "2027-01-31", 29)       # 31 Jan → 28 Feb (exclusive 1 Mar)
    assert round(f[0], 3) == round(1 / 31, 3) and f[1] == 1.0 and f[2] == 0.0


def _st(**kw):
    d = {"driver": None, "fh": np.nan, "fc": np.nan, "months": np.nan, "apuh": np.nan, "fc_counter": np.nan, "redeliv_min": np.nan}
    d.update(kw)
    return d


def test_linked_event_tat_sets_the_downtime():
    dates = list(pd.date_range("2026-12-31", periods=24, freq="ME"))
    u = te.Utilisation(dates, np.full(24, 300.0), np.full(24, 100.0), np.zeros(24))
    ev = [{"event_id": "A", "event_name": "A", "driver": "FH", "hard_limit": 3000.0, "soft_years": np.nan, "workscope": "HEAVY", "tat": 30},
          {"event_id": "B", "event_name": "B", "driver": "FH", "hard_limit": 20000.0, "soft_years": np.nan, "workscope": "HEAVY", "tat": 90}]
    out, ser = [], []
    te._project_unit("E1", "V2500", "ENGINE", "T1", "LHENG", ev, u, {("E1", "A"): _st(fh=2900.0), ("E1", "B"): _st(fh=1000.0)},
                     [], [("A", "B", "HARD")], None, dates, out, [], ser)
    s = ser[0]["series"]
    assert list(np.round(s[1:5], 1)) == [200.0, 200.0, 200.0, 200.0]     # 90 days in the shop: no FH Feb–Apr


def test_calendar_check_counts_from_release():
    dates = list(pd.date_range("2026-12-31", periods=48, freq="ME"))
    u = te.Utilisation(dates, np.full(48, 300.0), np.full(48, 100.0), np.zeros(48))
    ev = [{"event_id": "C", "event_name": "C-check", "driver": "CALENDAR_MONTHS", "hard_limit": 24.0, "soft_years": np.nan, "workscope": "HEAVY", "tat": 61}]
    out: list = []
    te._project_unit("T1", "A320", "AIRFRAME", "T1", "AIRFRAME", ev, u, {("T1", "C"): _st(months=23.0)}, [], [], None, dates, out, [], [])
    assert pd.Timestamp(out[1]["Date"]) >= pd.Timestamp("2029-03-31")      # 24 months after release (Apr 2027), not after Jan 2027


def test_overlapping_downtimes_count_once():
    ms, me = pd.Timestamp("2027-06-01"), pd.Timestamp("2027-07-01")
    iv = [(pd.Timestamp("2027-06-01"), pd.Timestamp("2027-06-16")), (pd.Timestamp("2027-06-10"), pd.Timestamp("2027-06-26"))]
    assert round(te.off_union(ms, me, iv), 4) == round(25 / 30, 4)
