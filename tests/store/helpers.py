import io
import os

import pandas as pd
import pytest

from fake_supabase import ANON, FakeSupabase
from fleet_erp.store.base import Principal
from fleet_erp.store.sqlite_store import SQLiteStore
from fleet_erp.store.supabase_store import SupabaseStore

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SAMPLE = os.path.join(ROOT, "assets", "SAMPLE_fleet_database.xlsx")
TEST_DB = os.path.expanduser("~/Desktop/TEST_DATABASE.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

USERS = {"A": ("11111111-1111-1111-1111-111111111111", "tok-A"),
         "B": ("22222222-2222-2222-2222-222222222222", "tok-B")}


def principal(name):
    uid, tok = USERS[name]
    return Principal(uid, tok)


def make_store(kind):
    if kind == "sqlite":
        return SQLiteStore(":memory:"), None
    fake = FakeSupabase()
    for uid, tok in USERS.values():
        fake.add_user(tok, uid)
    return SupabaseStore(url="https://fake.supabase.co", anon_key=ANON, transport=fake.transport()), fake


def small_wb():
    """A tiny workbook: Config + Fleet + Leases + Historic_Utilization."""
    return {
        "Config": pd.DataFrame({"Setting": ["As_Of_Date", "Base_Currency"],
                                "Value": ["2026-10-14", "USD"], "Notes": ["snapshot", None]}),
        "Fleet": pd.DataFrame({"Tail": ["SX-AAA", "SX-BBB", "SX-CCC"],
                               "MSN": [101, 102, 103],
                               "Operator": ["Demo Air"] * 3,
                               "Delivery_Date": pd.to_datetime(["2015-01-01", "2016-02-01", "2017-03-01"]),
                               "Monthly_Rent_USD": [300000.5, None, 250000.0]}),
        "Leases": pd.DataFrame({"Lease_ID": ["L1"], "Asset_Kind": ["AIRCRAFT"], "Asset_ID": ["SX-AAA"],
                                "Monthly_Rent": [300000]}),
        "Historic_Utilization": pd.DataFrame({"Tail": ["SX-AAA", "SX-AAA"], "Month": [1, 2],
                                              "Year": [2025, 2025], "FHs": [300.5, 280.0],
                                              "FCs": [120, 110]}),
    }


def to_xlsx(wb: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as w:
        for name, df in wb.items():
            df.to_excel(w, sheet_name=name, index=False)
    return buf.getvalue()


def sample_bytes() -> bytes:
    with open(SAMPLE, "rb") as fh:
        return fh.read()


needs_test_db = pytest.mark.skipif(not os.path.exists(TEST_DB), reason="~/Desktop/TEST_DATABASE.xlsx not present")


def read_test_db() -> bytes:
    with open(TEST_DB, "rb") as fh:       # read-only use
        return fh.read()
