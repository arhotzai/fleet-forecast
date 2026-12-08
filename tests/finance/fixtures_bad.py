"""Part B "bad" fixture of docs/finance/sample_rows.md — each row triggers exactly one check.
All data fictional. Kept separate from TEST_DATABASE.xlsx on purpose."""
import pandas as pd

AS_OF = "2026-10-14"


def _us(uid, **kw):
    return {"Unit_ID": uid, "Event_ID": "PRSV", "Driver": "FH", "TSN": 40000, "CSN": 36500, **kw}


def sheets() -> dict[str, pd.DataFrame]:
    data = {
        "Config": [{"Setting": "As_Of_Date", "Value": AS_OF}],
        "Components": [{"Component_ID": f"EN2000{i}", "Unit_Kind": "ENGINE", "Unit_Type": "V2500",
                        "Installed_On_Tail": None, "Position": "SPARE"} for i in range(1, 5)],
        "Events": [{"Unit_Kind": "ENGINE", "Unit_Type": "V2500", "Event_ID": "PRSV", "Event_Name": "PRSV",
                    "Driver": "FH", "Hard_Limit": 20000}],
        "Unit_Status": [
            _us("EN20001", SLSV_FH=9950),                     # B1 → C01
            _us("EN20002"),                                    # B2 target
            _us("EN20003"),                                    # B4 target
            _us("EN20004"),                                    # B5 → C05 (SLSV_FH blank)
        ],
        "Event_History": [
            {"Unit_ID": "EN20001", "Event_ID": "PRSV", "Event_Date": "2021-03-15", "TSN_At_Event": 30019,
             "CSN_At_Event": 28000},                                                         # B1
            {"Unit_ID": "EN20002", "Event_ID": "PRSV", "Event_Date": "2024-02-10", "TSN_At_Event": 40250,
             "CSN_At_Event": 30000},                                                         # B2 C02
            {"Unit_ID": "EN20001", "Event_ID": "PRSV", "Event_Date": "2026-11-02", "TSN_At_Event": 39990,
             "CSN_At_Event": 36490},                                                         # B3 C03
            {"Unit_ID": "EN20003", "Event_ID": "PRSV", "Event_Date": "2018-04-01", "TSN_At_Event": 21000,
             "CSN_At_Event": 15000},                                                         # B4
            {"Unit_ID": "EN20003", "Event_ID": "PRSV", "Event_Date": "2022-06-01", "TSN_At_Event": 20500,
             "CSN_At_Event": 16200},                                                         # B4 C04
            {"Unit_ID": "EN20004", "Event_ID": "PRSV", "Event_Date": "2023-05-05", "TSN_At_Event": None,
             "CSN_At_Event": 20000},                                                         # B5 C05
        ],
        "Leases": [
            {"Lease_ID": "L-GAP-99", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-GAP", "Asset_Type": "A320ceo",
             "Lessor": "Fictional Lessor One", "Leased_Owned": "Leased", "Delivery_Date": "2025-01-01",
             "Redelivery_Date": "2026-12-31", "Currency": "USD"},
            {"Lease_ID": "L-OVL-99", "Asset_Kind": "AIRCRAFT", "Asset_ID": "TS-OVL", "Asset_Type": "A320ceo",
             "Lessor": "Fictional Lessor One", "Leased_Owned": "Leased", "Delivery_Date": "2025-01-01",
             "Redelivery_Date": "2026-12-31", "Currency": "USD"},
            {"Lease_ID": "L-APU-01", "Asset_Kind": "APU", "Asset_ID": "APU2029", "Asset_Type": "APU",
             "Leased_Owned": "Leased", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31",
             "Currency": "USD", "Monthly_Rent": 18000},
        ],
        "Lease_Periods": [
            {"Lease_ID": "L-GAP-99", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2025-06-30",
             "Monthly_Rent": 200000},                                                        # B6 gap
            {"Lease_ID": "L-GAP-99", "Period_No": 2, "Period_Start": "2025-08-01", "Period_End": "2026-12-31",
             "Monthly_Rent": 190000},
            {"Lease_ID": "L-OVL-99", "Period_No": 1, "Period_Start": "2025-01-01", "Period_End": "2025-06-30",
             "Monthly_Rent": 200000},                                                        # B7 overlap
            {"Lease_ID": "L-OVL-99", "Period_No": 2, "Period_Start": "2025-06-15", "Period_End": "2026-12-31",
             "Monthly_Rent": 190000},
        ],
        "Rate_History": [
            {"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029", "Effective_From": "2031-03-01",
             "Rate": 45.00},                                                                 # B8 C07
        ],
        "Historic_Utilization": [
            {"Tail": "TS-CBP", "Month": 11, "Year": 2026, "FHs": 230.00, "FCs": 150.00},     # B9 C08
            {"Tail": "TS-CBP", "Month": 12, "Year": 2026, "FHs": None, "FCs": None},        # placeholder, no flag
        ],
        "MR_Opening_Balances": [
            {"Lease_ID": "L-APU-01", "Event_ID": "FH", "Unit_ID": "APU2029", "As_Of_Date": "2026-09-30",
             "Balance": 1000, "Currency": "EUR"},                                            # B12 C11
        ],
    }
    return {k: pd.DataFrame(v) for k, v in data.items()}
