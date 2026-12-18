"""Review P1-1: an installed engine / APU without its own Utilization row flies with its aircraft, so
its shop visits are projected (the finance side bills MR on the same flying). Fictional data only."""
import pandas as pd

from fleet_erp.ingestion.loader import Dataset
from fleet_erp.technical import engine as te


def _ds(util_rows):
    sheets = {
        "Config": [{"Setting": "As_Of_Date", "Value": "2026-11-30"}],
        "Fleet": [{"Tail": "TS-INH", "Aircraft_Family": "A320X", "LHENG_ESN": "EN-1", "APU_SN": "AP-1",
                   "Redelivery_Date": "2029-12-31"}],
        "Components": [{"Component_ID": "EN-1", "Unit_Kind": "ENGINE", "Unit_Type": "ENGX"},
                       {"Component_ID": "AP-1", "Unit_Kind": "APU", "Unit_Type": "APUX"}],
        "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "ENGX", "Event_ID": "PRSV", "Driver": "FH", "Hard_Limit": 1000,
                    "TAT_Days": 30},
                   {"Unit_Kind": "APU", "Unit_Type": "APUX", "Event_ID": "APU_SV", "Driver": "APUH",
                    "Hard_Limit": 1000, "TAT_Days": 20}],
        "Unit_Status": [{"Unit_ID": "EN-1", "Event_ID": "PRSV", "Driver": "FH", "SLSV_FH": 700},
                        {"Unit_ID": "AP-1", "Event_ID": "APU_SV", "Driver": "APUH", "SLSV_APUH": 700}],
        "Utilization": util_rows,
    }
    return Dataset(sheets={k: pd.DataFrame(v) for k, v in sheets.items()})


def _due(proj, uid):
    ev = proj.events
    return [pd.Timestamp(d).strftime("%Y-%m-%d") for d in ev.loc[ev["Unit_ID"] == uid, "Date"]] if len(ev) else []


def test_engine_and_apu_without_own_row_fly_with_the_aircraft():
    # aircraft 1,200 FH a year = 100 FH a month; APU 600 h a year = 50 h a month (the aircraft's row)
    proj = te.run(_ds([{"Unit_ID": "TS-INH", "Annual_FH": 1200, "Annual_FC": 600, "Annual_APU_Hours": 600}]))
    # 300 FH to go at 100 FH a month → 3rd projected month; 300 APU h at 50 h → 6th
    assert _due(proj, "EN-1")[:1] == ["2027-02-28"]
    assert _due(proj, "AP-1")[:1] == ["2027-05-31"]


def test_own_row_still_wins():
    proj = te.run(_ds([{"Unit_ID": "TS-INH", "Annual_FH": 1200, "Annual_FC": 600},
                       {"Unit_ID": "EN-1", "Annual_FH": 3600, "Annual_FC": 1800}]))
    assert _due(proj, "EN-1")[:1] == ["2026-12-31"]                # 300 FH a month


def test_no_utilisation_anywhere_projects_no_flying_visit():
    proj = te.run(_ds([]))
    assert _due(proj, "EN-1") == [] and _due(proj, "AP-1") == []
