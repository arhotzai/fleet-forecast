"""A realistic-sized FICTIONAL fleet database for refresh timing / fast-path tests.

25 aircraft (A320ceo/V2500 and A320neo/PW1100), 2 engines + APU each, 5 years of monthly
Historic_Utilization, Unit_Status, Event_History, LLP_Registry, one lease per aircraft with
~11 Lease_Events (flat + ratio-table rates), Rate_Tables, Rate_History, Lease_Periods,
MR_Opening_Balances and a monthly MR_Ledger. Every id, number and name is invented
(seeded random) — no real fleet data.
"""
from __future__ import annotations

import io
import os

import numpy as np
import pandas as pd

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_SAMPLE = os.path.join(_ROOT, "assets", "SAMPLE_fleet_database.xlsx")   # type definitions only

AS_OF = "2026-10-14"
N_AIRCRAFT = 25
_AF_EVENTS = {"6Y": ("CALENDAR_MONTHS", 72), "12Y": ("CALENDAR_MONTHS", 144), "24MT": ("CALENDAR_MONTHS", 24),
              "48MT": ("CALENDAR_MONTHS", 48), "36MT": ("CALENDAR_MONTHS", 36), "18K": ("FH", 18000),
              "36K": ("FH", 36000), "15K": ("FH", 15000), "24K": ("FH", 24000),
              "NOSE_LG": ("CALENDAR_MONTHS", 120), "MLG_LH": ("CALENDAR_MONTHS", 120),
              "MLG_RH": ("CALENDAR_MONTHS", 120)}
_ENG = {"A320ceo": ("V2500", ["PRSV", "FC"]), "A320neo": ("PW1100", ["FIV", "FC"])}
_LLP_DESC = ["FAN DISK", "LPC BOOSTER SPOOL", "HPC STAGE 1-2 DRUM", "HPC STAGE 3-8 DRUM", "HPC REAR SHAFT",
             "HPT STAGE 1 DISK", "HPT STAGE 2 DISK", "HPT FRONT SHAFT", "LPT STAGE 3 DISK", "LPT STAGE 4 DISK",
             "LPT STAGE 5 DISK", "LPT STAGE 6 DISK", "LPT STAGE 7 DISK", "LPT SHAFT", "FAN SHAFT",
             "HPT REAR SEAL", "HPC CDP SEAL", "LPT STUB SHAFT"]


def build(n_aircraft: int = N_AIRCRAFT, seed: int = 20261219) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    xl = pd.ExcelFile(_SAMPLE)
    ref = {s: pd.read_excel(xl, s) for s in ("Unit_Types", "Events", "Event_Links", "_Lists")}
    as_of = pd.Timestamp(AS_OF)
    fleet, comps, util, status, llps, hist, evh = [], [], [], [], [], [], []
    leases, periods, lev, rtab, rhist, obal, ledger = [], [], [], [], [], [], []
    season = [0.07, 0.05, 0.07, 0.08, 0.09, 0.1, 0.11, 0.11, 0.1, 0.09, 0.07, 0.06]
    for i in range(n_aircraft):
        fam = "A320ceo" if i % 2 == 0 else "A320neo"
        etype, eevs = _ENG[fam]
        tail = f"FX-{i + 1:03d}"
        e1, e2, apu = f"FE{7000 + 2 * i}", f"FE{7001 + 2 * i}", f"FA{5000 + i}"
        deliv = pd.Timestamp(2012 + i % 10, 1 + i % 12, 1)
        redel = pd.Timestamp(2031 + i % 6, 1 + (i * 5) % 12, 1) - pd.Timedelta(days=1)
        afh = float(round(rng.uniform(2600, 3900), 1))
        afc = float(round(afh / rng.uniform(1.4, 2.4), 1))
        fleet.append({"Tail": tail, "Aircraft_Family": fam, "MSN": 7100 + i, "Operator": "Fictional Air",
                      "Owner": "Sample Lessor", "Leased_Owned": "Leased", "Status": "ACTIVE", "Delivery_Date": deliv,
                      "Redelivery_Date": redel, "Extension_Date": None, "LHENG_ESN": e1, "RHENG_ESN": e2,
                      "APU_SN": apu})
        comps += [{"Component_ID": e1, "Unit_Kind": "ENGINE", "Unit_Type": etype, "Installed_On_Tail": tail,
                   "Position": "LHENG"},
                  {"Component_ID": e2, "Unit_Kind": "ENGINE", "Unit_Type": etype, "Installed_On_Tail": tail,
                   "Position": "RHENG"},
                  {"Component_ID": apu, "Unit_Kind": "APU", "Unit_Type": "APU", "Installed_On_Tail": tail,
                   "Position": "APU"}]
        base = {"Annual_Evolution_Pct": 0, "Min_Annual_FH": None, "Max_Annual_FH": None, "AOG_Lead_In_Months": 0}
        mon = dict(zip(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], season))
        util.append({"Unit_ID": tail, "Unit_Kind": "AIRFRAME", "Annual_FH": afh, "Annual_FC": afc,
                     "FH_FC_Ratio": round(afh / afc, 3), **base, **mon})
        for u, k, f in ((e1, "ENGINE", 1.0), (e2, "ENGINE", 1.0), (apu, "APU", 0.62)):
            util.append({"Unit_ID": u, "Unit_Kind": k, "Annual_FH": round(afh * f, 1), "Annual_FC": afc,
                         "FH_FC_Ratio": round(afh / afc, 3), **base})
        tsn, csn = float(round(rng.uniform(30000, 60000), 1)), float(round(rng.uniform(20000, 40000), 1))
        for ev, (drv, lim) in _AF_EVENTS.items():
            used = rng.uniform(0.05, 0.85)
            status.append({"Unit_ID": tail, "Event_ID": ev, "Driver": drv,
                           "SLSV_FH": round(lim * used, 1) if drv == "FH" else None, "SLSV_FC": None,
                           "SLSV_Months": round(lim * used, 1) if drv != "FH" else None,
                           "TSN": tsn, "CSN": csn})
        for u in (e1, e2):
            etsn, ecsn = float(round(rng.uniform(20000, 45000), 1)), float(round(rng.uniform(15000, 30000), 1))
            lsv = (as_of - pd.DateOffset(months=int(rng.integers(6, 60)))).normalize()
            sfh, sfc = float(round(rng.uniform(1000, 11000), 1)), float(round(rng.uniform(800, 7000), 1))
            for ev in eevs:
                status.append({"Unit_ID": u, "Event_ID": ev, "Driver": "FH", "SLSV_FH": sfh, "SLSV_FC": sfc,
                               "SLSV_Months": None, "TSN": etsn, "CSN": ecsn, "Last_SV_Date": lsv,
                               "TSN_At_LSV": round(etsn - sfh, 1), "CSN_At_LSV": round(ecsn - sfc, 1),
                               "WS_Type": "Heavy / LLP"})
            for j, d in enumerate(_LLP_DESC):
                lim = 20000 if j < 6 else 25000
                togo = float(round(rng.uniform(1500, lim - 500), 2))
                llps.append({"Unit_ID": u, "Unit_Kind": "ENGINE", "LLP_PN": f"PN-{etype[:2]}-{j:03d}",
                             "LLP_SN": f"SN-{u}-{j:02d}", "Description": d, "Counter": "C", "Limit_Cycles": lim,
                             "ToGo": togo, "SLSV": round(lim - togo, 2),
                             "Expected_Date": as_of + pd.DateOffset(months=int(togo / (afc / 12)))})
            evh.append({"Unit_ID": u, "Event_ID": eevs[0], "Event_Date": lsv, "TSN_At_Event": round(etsn - sfh, 1),
                        "CSN_At_Event": round(ecsn - sfc, 1), "Workscope": "Core", "Shop": "Sample Engine Shop",
                        "Cost": 4800000, "Currency": "USD", "Notes": None})
        status.append({"Unit_ID": apu, "Event_ID": "FH", "Driver": "FH", "SLSV_FH": round(rng.uniform(500, 6000), 1),
                       "SLSV_FC": None, "SLSV_Months": None, "TSN": round(tsn * 0.6, 1), "CSN": csn})
        for m in range(60):
            d = as_of.replace(day=1) - pd.DateOffset(months=60 - m)
            fh = round(afh * season[d.month - 1] * rng.uniform(0.85, 1.15), 2)
            hist.append({"Tail": tail, "Month": d.month, "Year": d.year, "FHs": fh,
                         "FCs": round(fh / (afh / afc) * rng.uniform(0.9, 1.1), 2)})
        # ── lease ──
        lid = f"L-FX-{i + 1:03d}"
        ls = pd.Timestamp(2022 + i % 3, 1 + i % 12, 1)
        rate_start = ls
        leases.append({"Lease_ID": lid, "Asset_Kind": "AIRCRAFT", "Asset_ID": tail, "Asset_Type": fam,
                       "Lessor": "Sample Lessor", "Leased_Owned": "Leased", "Delivery_Date": ls,
                       "Redelivery_Date": redel, "Currency": "USD", "Monthly_Rent": 250000 + 1000 * i,
                       "Rent_Escalation_Pct": 2.0, "Rent_Escalation_Date": ls + pd.DateOffset(years=1),
                       "Notes": "fictional", "Escalation_Frequency": None})
        mid = ls + pd.DateOffset(years=3)
        periods += [{"Lease_ID": lid, "Period_No": 1, "Period_Start": ls, "Period_End": mid - pd.Timedelta(days=1),
                     "Monthly_Rent": 250000 + 1000 * i, "Currency": "USD", "Rent_Escalation_Pct": 2.0,
                     "Rent_Escalation_Date": ls + pd.DateOffset(years=1), "Reason": "Original"},
                    {"Lease_ID": lid, "Period_No": 2, "Period_Start": mid, "Period_End": redel,
                     "Monthly_Rent": 240000 + 1000 * i, "Currency": "USD", "Rent_Escalation_Pct": 2.0,
                     "Rent_Escalation_Date": mid + pd.DateOffset(years=1), "Reason": "Amendment"}]
        tid = f"RT-{lid}"
        for ratio, r in ((1.2, 130), (1.5, 115), (2.0, 102), (2.5, 95)):
            rtab.append({"Rate_Table_ID": tid, "Ratio": ratio, "Derate": None, "Derate_To": None, "Rate": r + i % 5})
        esc = {"Rate_Start_Date": rate_start, "Escalation_Pct": 3.0, "Escalation_Date": rate_start + pd.DateOffset(years=1),
               "Reimbursable": "Yes"}
        flat = [("24MT", 2100), ("48MT", 3400), ("36MT", 2600), ("6Y", 4800), ("12Y", 6900)]
        for ev, r in flat:
            lev.append({"Lease_ID": lid, "Event_ID": ev, "Unit_ID": None, "Payment_Type": "MR", "Method": "FLAT",
                        "Basis": "MONTH", "Rate": r + 10 * i, **esc})
        lev.append({"Lease_ID": lid, "Event_ID": "MLG_LH", "Unit_ID": None, "Payment_Type": "MR", "Method": "FLAT",
                    "Basis": "FC", "Rate": 18.0, **esc})
        for u in (e1, e2):
            lev.append({"Lease_ID": lid, "Event_ID": eevs[0], "Unit_ID": u, "Payment_Type": "MR",
                        "Method": "RATIO_CURVE", "Basis": "FH", "Rate": None, "Rate_Table_ID": tid, **esc})
            lev.append({"Lease_ID": lid, "Event_ID": "LLP", "Unit_ID": u, "Payment_Type": "MR", "Method": "FLAT",
                        "Basis": "FC", "Rate": 95.0, **esc})
        lev.append({"Lease_ID": lid, "Event_ID": "FH", "Unit_ID": apu, "Payment_Type": "MR", "Method": "FLAT",
                    "Basis": "FH", "Rate": 42.0, **esc})
        rhist += [{"Lease_ID": lid, "Event_ID": "FH", "Unit_ID": apu, "Effective_From": pd.Timestamp(2026, 1, 1),
                   "Rate": 44.5, "Basis": "FH", "Currency": "USD", "Reason": "Escalation", "Source": "Invoice"},
                  {"Lease_ID": lid, "Event_ID": "24MT", "Unit_ID": None, "Effective_From": pd.Timestamp(2026, 4, 1),
                   "Rate": 2400 + 10 * i, "Basis": "MONTH", "Currency": "USD", "Reason": "Amendment",
                   "Source": "Letter"}]
        obal += [{"Lease_ID": lid, "Event_ID": "24MT", "Unit_ID": None, "As_Of_Date": pd.Timestamp(2025, 12, 31),
                  "Balance": 50000 + 100 * i, "Currency": "USD"},
                 {"Lease_ID": lid, "Event_ID": "FH", "Unit_ID": apu, "As_Of_Date": pd.Timestamp(2025, 12, 31),
                  "Balance": 30000 + 50 * i, "Currency": "USD"}]
        for m in range(1, 10):
            for ev, r in (("24MT", 2400 + 10 * i), ("48MT", 3502 + 10 * i)):
                ledger.append({"Lease_ID": lid, "Event_ID": ev, "Unit_ID": None, "Date": pd.Timestamp(2026, m, 1),
                               "Type": "Accrual", "Reference": f"INV-{i:03d}-{m:02d}", "Amount": float(r),
                               "Currency": "USD"})
        ledger.append({"Lease_ID": lid, "Event_ID": "24MT", "Unit_ID": None, "Date": pd.Timestamp(2026, 6, 20),
                       "Type": "Claim", "Reference": f"CLM-{i:03d}", "Amount": 20000.0, "Currency": "USD"})
    cfg = pd.DataFrame({"Setting": ["As_Of_Date", "Projection_End_Mode", "Projection_End_Value", "Base_Currency"],
                        "Value": [AS_OF, "REDELIVERY", None, "USD"]})
    return {"Config": cfg, "Unit_Types": ref["Unit_Types"], "Events": ref["Events"],
            "Event_Links": ref["Event_Links"], "Fleet": pd.DataFrame(fleet), "Components": pd.DataFrame(comps),
            "Utilization": pd.DataFrame(util), "Historic_Utilization": pd.DataFrame(hist),
            "LLP_Registry": pd.DataFrame(llps), "Unit_Status": pd.DataFrame(status),
            "Event_History": pd.DataFrame(evh), "Leases": pd.DataFrame(leases),
            "Lease_Periods": pd.DataFrame(periods), "Lease_Events": pd.DataFrame(lev),
            "Rate_History": pd.DataFrame(rhist), "Rate_Tables": pd.DataFrame(rtab),
            "MR_Opening_Balances": pd.DataFrame(obal), "MR_Ledger": pd.DataFrame(ledger), "_Lists": ref["_Lists"]}


def to_bytes(wb: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter", datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd") as w:
        for name, df in wb.items():
            df.to_excel(w, sheet_name=name, index=False)
    return buf.getvalue()
