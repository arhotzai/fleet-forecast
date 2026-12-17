"""Event_Costs as a stored table (fictional data): Excel round trip on both backends, the
Data editor registry (columns, pick-lists, numbers), and the later-table rule (reads as empty
until 20261217000100_event_costs.sql has run)."""
import os

import httpx
import pandas as pd
import pytest

from fake_supabase import ANON, FakeSupabase
from helpers import USERS, make_store, principal, to_xlsx
from fleet_erp.financial.event_costs import event_cost
from fleet_erp.ingestion.loader import Dataset
from fleet_erp.store import StoreError, schema
from fleet_erp.store.supabase_store import SupabaseStore
from fleet_erp.store.workbook import read_workbook

A = principal("A")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _wb():
    return {
        "Config": pd.DataFrame({"Setting": ["As_Of_Date"], "Value": ["2026-10-14"]}),
        "Events": pd.DataFrame({"Unit_Kind": ["ENGINE", "ENGINE", "APU"], "Unit_Type": ["V2600", "V2600", "APU131"],
                                "Event_ID": ["PRSV", "FC", "FH"], "Driver": ["FH", "FC", "APUH"],
                                "Hard_Limit": [20000, 15000, 6000]}),
        "Event_Costs": pd.DataFrame({
            "Unit_Kind": ["ENGINE", "ENGINE", "APU"], "Unit_Type": ["V2600", "V2600", None],
            "Event_ID": ["PRSV", "PRSV", "FH"], "Cost": [4500000.0, 5000000.0, 600000.5],
            "Currency": ["USD", "USD", "USD"], "Cost_Year": [2024, 2026, None],
            "Escalation_Pct": [3.0, 3.5, 4.25], "Active_From_Year": [2024, 2026, 2026],
            "Notes": ["old estimate", None, "every APU type"]}),
    }


@pytest.fixture(params=["sqlite", "supabase"])
def store(request, monkeypatch):
    from fleet_erp.store import checks
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [])
    s, _ = make_store(request.param)
    return s


def test_registry_entries():
    sp = schema.spec("Event_Costs")
    assert sp.keys == ("Unit_Kind", "Unit_Type", "Event_ID", "Active_From_Year") and sp.group == "status"
    assert sp.table == "wb_event_costs"
    assert schema.columns("Event_Costs") == ["Unit_Kind", "Unit_Type", "Event_ID", "Cost", "Currency", "Cost_Year",
                                             "Escalation_Pct", "Active_From_Year", "Notes"]
    assert schema.numeric_columns("Event_Costs") == ["Active_From_Year", "Cost", "Cost_Year", "Escalation_Pct"]
    lists = pd.DataFrame({"UnitKind": ["AIRFRAME", "ENGINE", "APU"]})
    en = schema.enums("Event_Costs", lists, _wb()["Events"])
    assert en["Unit_Kind"] == ["AIRFRAME", "ENGINE", "APU"] and en["Event_ID"] == ["PRSV", "FC", "FH"]
    assert "Event_ID" not in schema.enums("Events", lists, _wb()["Events"])     # only Event_Costs gets it
    path = os.path.join(ROOT, schema.LATER_TABLES["Event_Costs"])
    assert os.path.exists(path) and "create table if not exists public.wb_event_costs" in open(path).read()


def test_excel_round_trip(store):
    wb, ignored = read_workbook(to_xlsx(_wb()))
    assert "Event_Costs" in wb and ignored == []
    store.preview(A, wb, ignored)
    store.save(A, [])
    wb2, ignored2 = read_workbook(store.export_excel(A))
    assert list(wb2) == list(wb) and ignored2 == []
    for name, df in wb.items():
        pd.testing.assert_frame_equal(wb2[name], df, check_dtype=True, obj=name)
    p = store.preview(A, wb2)                                     # re-upload: nothing changes
    assert p["conflicts"] == [] and all(c["new"] == 0 and c["changed"] == 0 for c in p["changes"])
    # the loaded database gives the costs to the finance code
    ds = Dataset(sheets=store.load_workbook(A))
    assert event_cost(ds, "ENGINE", "V2600", "PRSV", 2025) == (4635000.00, "USD")
    assert event_cost(ds, "ENGINE", "V2600", "PRSV", 2028) == (5356125.00, "USD")       # 5M × 1.035²
    assert event_cost(ds, "APU", "APU131", "FH", 2027) == (625500.52, "USD")            # 600,000.5 × 1.0425


def test_data_editor_rows(store):
    store.preview(A, _wb())
    store.save(A, [])
    t = store.table_get(A, "Event_Costs")
    assert t["columns"][:9] == schema.columns("Event_Costs") and t["total"] == 3
    assert t["enums"]["Event_ID"] == ["PRSV", "FC", "FH"] and "numeric" in t
    # typed text in numeric columns is stored as numbers
    store.table_insert(A, "Event_Costs", {"Unit_Kind": "ENGINE", "Unit_Type": "V2600", "Event_ID": "FC",
                                          "Cost": "1,250,000.50", "Currency": "USD", "Cost_Year": "2027",
                                          "Escalation_Pct": "2.75", "Active_From_Year": "2027"})
    rows = store.table_get(A, "Event_Costs")["rows"]
    new = next(r for r in rows if r["Event_ID"] == "FC")
    assert new["Cost"] == 1250000.5 and new["Cost_Year"] == 2027 and new["Escalation_Pct"] == 2.75
    assert new["Active_From_Year"] == 2027
    ds = Dataset(sheets=store.load_workbook(A))
    assert event_cost(ds, "ENGINE", "V2600", "FC", 2028) == (1284375.51, "USD")         # 1,250,000.50 × 1.0275 = 1,284,375.51375


class _NoEventCostsTable(FakeSupabase):
    """Supabase before 20261217000100_event_costs.sql has run: wb_event_costs does not exist."""

    def rest(self, req, table, uid):
        if table == "wb_event_costs":
            return httpx.Response(404, json={"code": "PGRST205", "message":
                                             "Could not find the table 'public.wb_event_costs' in the schema cache"})
        return super().rest(req, table, uid)


def _later_store():
    fake = _NoEventCostsTable()
    for uid, tok in USERS.values():
        fake.add_user(tok, uid)
    return SupabaseStore(url="https://fake.supabase.co", anon_key=ANON, transport=fake.transport())


def test_missing_table_reads_as_empty_and_saving_names_the_migration(monkeypatch):
    from fleet_erp.store import checks
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [])
    st = _later_store()
    wb = {k: v for k, v in _wb().items() if k != "Event_Costs"}
    st.preview(A, wb)
    st.save(A, [])
    tid = st.tenant(A)["id"]
    assert st._fetch_rows(A, tid, "Event_Costs") == []                   # reads as empty
    assert set(st.load_workbook(A)) == {"Config", "Events"}               # the rest keeps working
    with pytest.raises(StoreError, match="20261217000100_event_costs.sql"):
        st._upsert_rows(A, tid, "Event_Costs", [{"key": ("ENGINE", "V2600", "PRSV", "2026"), "row_no": 0,
                                                 "data": {"Cost": 1.0}}])
