"""Store semantics on both backends: preview / merge / conflicts / resolutions / erase /
export round trip / repository-level isolation."""
import pandas as pd
import pytest

from helpers import make_store, needs_test_db, principal, read_test_db, small_wb
from fleet_erp.store import BadRequest, Conflict, Forbidden, Invalid, NoDatabase
from fleet_erp.store.workbook import read_workbook

BACKENDS = ["sqlite", "supabase"]


@pytest.fixture(params=BACKENDS)
def store(request):
    s, fake = make_store(request.param)
    s.fake = fake
    return s


A, B = principal("A"), principal("B")


def _save(store, ctx, wb, res=None):
    store.preview(ctx, wb)
    return store.save(ctx, res or [])


def test_starts_empty_and_session_mode(store):
    st = store.status(A)
    assert st["has_database"] is False and st["counts"] == {}
    for fn in (store.load_workbook, store.export_excel):
        with pytest.raises(NoDatabase):
            fn(A)
    with pytest.raises(NoDatabase):
        store.erase(A, "ERASE")
    with pytest.raises(NoDatabase):
        store.table_get(A, "Fleet")
    with pytest.raises(Conflict):          # nothing previewed
        store.save(A, [])


def test_first_save_creates_tenant_and_loads_back(store):
    wb = small_wb()
    p = store.preview(A, wb)
    assert p["has_database"] is False and p["conflicts"] == []
    assert {c["sheet"]: c["new"] for c in p["changes"]} == {"Config": 2, "Fleet": 3, "Leases": 1,
                                                          "Historic_Utilization": 2}
    out = store.save(A, [])
    assert out["saved"]["Fleet"] == {"inserted": 3, "updated": 0}
    st = store.status(A)
    assert st["has_database"] and st["as_of_date"] == "2026-10-14"
    assert st["counts"] == {"Config": 2, "Fleet": 3, "Leases": 1, "Historic_Utilization": 2}
    back = store.load_workbook(A)
    for k, df in wb.items():
        pd.testing.assert_frame_equal(back[k], df, check_dtype=False)
    assert [a["action"] for a in store.audit_log(A)] == ["tenant_created", "save"]


def test_merge_new_changed_missing_and_conflicts(store):
    _save(store, A, small_wb())
    f = small_wb()
    fleet = f["Fleet"]
    fleet.loc[fleet["Tail"] == "SX-AAA", "Operator"] = "Other Air"      # changed → conflict
    fleet.loc[fleet["Tail"] == "SX-BBB", "MSN"] = 999                   # changed → conflict
    fleet = fleet[fleet["Tail"] != "SX-CCC"]                            # missing → kept (X02)
    fleet = pd.concat([fleet, pd.DataFrame({"Tail": ["SX-DDD"], "MSN": [104], "Operator": ["Demo Air"]})],
                      ignore_index=True)                                # new
    f = {"Fleet": fleet}
    p = store.preview(A, f)
    ch = {c["sheet"]: c for c in p["changes"]}["Fleet"]
    assert (ch["new"], ch["changed"], ch["unchanged"], ch["db_only"]) == (1, 2, 0, 1)
    assert sorted((c["key"], c["field"]) for c in p["conflicts"]) == [("SX-AAA", "Operator"), ("SX-BBB", "MSN")]
    c0 = next(c for c in p["conflicts"] if c["key"] == "SX-AAA")
    assert c0["file_value"] == "Other Air" and c0["db_value"] == "Demo Air"
    codes = {r["code"] for r in p["report"]}
    assert {"X01", "X02"} <= codes

    with pytest.raises(Conflict) as e:           # unresolved conflicts block
        store.save(A, [{"sheet": "Fleet", "key": "SX-AAA", "choice": "take_file"}])
    assert [u["key"] for u in e.value.extra["unresolved"]] == ["SX-BBB"]

    out = store.save(A, [{"sheet": "Fleet", "key": "SX-AAA", "choice": "file"},          # alias
                         {"sheet": "Fleet", "key": {"Tail": "SX-BBB"}, "choice": "keep_db"}])
    assert out["saved"]["Fleet"] == {"inserted": 1, "updated": 1}
    got = store.load_workbook(A)["Fleet"].set_index("Tail")
    assert got.loc["SX-AAA", "Operator"] == "Other Air"
    assert got.loc["SX-BBB", "MSN"] == 102            # kept database value
    assert "SX-CCC" in got.index                      # missing rows untouched
    assert got.loc["SX-DDD", "MSN"] == 104
    assert list(got.index) == ["SX-AAA", "SX-BBB", "SX-CCC", "SX-DDD"]   # order kept, new appended
    assert store.load_workbook(A)["Config"].shape == (2, 3)               # other sheets untouched


def test_take_all_file_and_partial_columns(store):
    _save(store, A, small_wb())
    f = {"Fleet": pd.DataFrame({"Tail": ["SX-AAA", "SX-BBB"], "Operator": ["X", "Y"]})}  # fewer columns
    p = store.preview(A, f)
    assert len(p["conflicts"]) == 2
    store.save(A, [{"choice": "take_all_file"}])
    got = store.load_workbook(A)["Fleet"].set_index("Tail")
    assert list(got["Operator"][:2]) == ["X", "Y"]
    assert got.loc["SX-AAA", "MSN"] == 101            # column absent from the file keeps DB value
    # identical re-upload → nothing to resolve
    p = store.preview(A, f)
    assert p["conflicts"] == [] and {c["sheet"]: c["unchanged"] for c in p["changes"]} == {"Fleet": 2}


def test_bad_resolution_rejected(store):
    _save(store, A, small_wb())
    store.preview(A, {"Fleet": pd.DataFrame({"Tail": ["SX-AAA"], "MSN": [5]})})
    with pytest.raises(BadRequest):
        store.save(A, [{"sheet": "Fleet", "key": "SX-AAA", "choice": "maybe"}])
    with pytest.raises(BadRequest):
        store.save(A, [{"sheet": "Nope", "key": "SX-AAA", "choice": "keep_db"}])


def test_duplicate_key_blocks_save(store):
    wb = {"Fleet": pd.DataFrame({"Tail": ["SX-AAA", "SX-AAA"], "MSN": [1, 2]})}
    p = store.preview(A, wb)
    assert p["blocking"] >= 1 and any(r["code"] == "K01" for r in p["report"])
    with pytest.raises(Invalid) as e:
        store.save(A, [])
    assert any(r["code"] == "K01" for r in e.value.extra["report"])
    assert store.status(A)["has_database"] is False


def test_consistency_errors_block_save(store, monkeypatch):
    from fleet_erp.store import checks
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [checks.item(
        "C02", "error", "Event_History", "X", message="TSN_At_Event > TSN")])
    store.preview(A, small_wb())
    with pytest.raises(Invalid):
        store.save(A, [])
    monkeypatch.setattr(checks, "consistency_checks", lambda wb: [checks.item(
        "C01", "warning", "Unit_Status", "X", message="stated ≠ derived")])
    out = store.save(A, [])                         # warnings don't block
    assert out["report"][0]["code"] == "C01"


def test_erase_removes_everything_and_leaves_one_audit_line(store):
    _save(store, A, small_wb())
    store.doc_put(A, b"%PDF-1.4 x", "inv.pdf", "application/pdf", {"kind": "Invoice"})
    with pytest.raises(BadRequest):
        store.erase(A, "erase")
    assert store.has_database(A)
    out = store.erase(A, "ERASE")
    assert out["files_deleted"] == 1
    st = store.status(A)
    assert st["has_database"] is False and st["counts"] == {} and st["documents"] == 0
    log = store.audit_log(A)
    assert len(log) == 1 and log[0]["action"] == "erase" and "tenant erased at" in log[0]["detail"]
    if store.fake is not None:
        assert store.fake.objects == {}
        assert not any(store.fake.tables.get(sp, []) for sp in ("wb_fleet", "documents", "tenant_sheets"))
    # can save again afterwards
    _save(store, A, small_wb())
    assert store.status(A)["counts"]["Fleet"] == 3


def test_table_crud(store):
    _save(store, A, small_wb())
    t = store.table_get(A, "Fleet")
    assert t["key"] == ["Tail"] and t["total"] == 3 and t["rows"][0]["Delivery_Date"] == "2015-01-01"
    store.table_insert(A, "Fleet", {"Tail": "SX-EEE", "MSN": "105", "Delivery_Date": "2020-05-01"})
    with pytest.raises(Conflict):
        store.table_insert(A, "Fleet", {"Tail": "SX-EEE"})
    store.table_update(A, "Fleet", {"Operator": "New Op"}, key={"Tail": "SX-EEE"})
    wb = store.load_workbook(A)["Fleet"].set_index("Tail")
    assert wb.loc["SX-EEE", "MSN"] == 105                              # typed like the column
    assert wb.loc["SX-EEE", "Delivery_Date"] == pd.Timestamp("2020-05-01")
    assert wb.loc["SX-EEE", "Operator"] == "New Op"
    store.table_update(A, "Fleet", {"Tail": "SX-FFF"}, key="SX-EEE")  # key rename
    store.table_delete(A, "Fleet", {"Tail": "SX-FFF"})
    assert store.status(A)["counts"]["Fleet"] == 3
    with pytest.raises(Exception):
        store.table_delete(A, "Fleet", {"Tail": "nope"})
    store.table_insert(A, "Lease_Periods", {"Lease_ID": "L1", "Period_No": 1, "Monthly_Rent": 1})
    assert store.status(A)["counts"]["Lease_Periods"] == 1


def test_repository_isolation(store):
    _save(store, A, small_wb())
    doc = store.doc_put(A, b"%PDF-1.4 secret", "a.pdf", "application/pdf", {"kind": "Contract"})
    tid_a = store.tenant(A)["id"]
    # B sees nothing and has no database
    assert store.tenant(B) is None and store.status(B)["has_database"] is False
    _save(store, B, {"Fleet": pd.DataFrame({"Tail": ["B-1"]})})
    tid_b = store.tenant(B)["id"]
    assert tid_a != tid_b
    assert list(store.load_workbook(B)) == ["Fleet"] and len(store.load_workbook(B)["Fleet"]) == 1
    assert store.doc_list(B) == []
    with pytest.raises(Exception):
        store.doc_get(B, doc["doc_id"])
    # direct access with A's tenant id from B's credentials
    if store.backend == "sqlite":
        for call in (lambda: store._fetch_rows(B, tid_a, "Fleet"),
                     lambda: store._upsert_rows(B, tid_a, "Fleet", [{"key": ("X",), "row_no": 9, "data": {}}]),
                     lambda: store._erase_rows(B, tid_a),
                     lambda: store._file_get(B, doc["file_path"]),
                     lambda: store._doc_get(B, tid_a, doc["doc_id"])):
            with pytest.raises(Forbidden):
                call()
    else:
        assert store._fetch_rows(B, tid_a, "Fleet") == []                 # RLS hides rows
        assert store._doc_get(B, tid_a, doc["doc_id"]) is None
        assert store._file_get(B, doc["file_path"]) is None
        with pytest.raises(Forbidden):
            store._upsert_rows(B, tid_a, "Fleet", [{"key": ("X",), "row_no": 9, "data": {}}])
        with pytest.raises(Forbidden):
            store._file_put(B, f"{tid_a}/invoice/x/evil.pdf", b"x", "application/pdf")
        with pytest.raises(Forbidden):
            store._erase_rows(B, tid_a)
        store._delete_rows(B, tid_a, "Fleet", [("SX-AAA",)])            # silently 0 rows
        store._file_delete(B, [doc["file_path"]])
    # A untouched
    assert len(store.load_workbook(A)["Fleet"]) == 3
    assert store.doc_file(A, doc["doc_id"])[0] == b"%PDF-1.4 secret"
    store.erase(B, "ERASE")
    assert store.has_database(A) and len(store.doc_list(A)) == 1


@needs_test_db
@pytest.mark.parametrize("kind", BACKENDS)
def test_export_reload_round_trip_test_database(kind):
    store, _ = make_store(kind)
    raw = read_test_db()
    wb, ignored = read_workbook(raw)
    store.preview(A, wb, ignored)
    store.save(A, [])
    wb2, ignored2 = read_workbook(store.export_excel(A))
    assert list(wb2) == list(wb) and ignored2 == []
    for name, df in wb.items():
        pd.testing.assert_frame_equal(wb2[name], df.dropna(how="all").reset_index(drop=True),
                                      check_dtype=True, obj=name)
    # re-uploading the export changes nothing
    p = store.preview(A, wb2)
    assert p["conflicts"] == [] and all(c["new"] == 0 and c["changed"] == 0 for c in p["changes"])
