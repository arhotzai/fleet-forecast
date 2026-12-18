"""Components follow the Fleet record and the installations (alignment 2026-12-18). Fake data only."""
from test_db_routes import api, as_, _create_db  # noqa: F401  (fixture reused on sqlite and fake Supabase)


def _comp(api):
    return {r["Component_ID"]: r for r in api.get("/db/table/Components", headers=as_("A")).json()["rows"]}


def test_new_aircraft_adds_its_engines_and_apu(api):
    _create_db(api)
    api.post("/db/table/Thrust_Map/row?reload=false",
             json={"row": {"Aircraft_Type": "ZZ320", "Engine_Type": "V2527-A5"}}, headers=as_("A"))
    r = api.post("/db/table/Fleet/row?reload=false",
                 json={"row": {"Tail": "ZZ-FAK", "Aircraft_Type": "ZZ320", "LHENG_ESN": "QX1001",
                               "RHENG_ESN": "QX1002", "APU_SN": "QA9001"}}, headers=as_("A"))
    assert r.status_code == 200, r.text
    assert set(r.json()["components"]["added"]) >= {"QX1001", "QX1002", "QA9001"}
    c = _comp(api)
    assert c["QX1001"]["Unit_Kind"] == "ENGINE" and c["QX1001"]["Installed_On_Tail"] == "ZZ-FAK"
    assert c["QX1001"]["Position"] == "LH" and c["QX1002"]["Position"] == "RH"
    assert c["QA9001"]["Unit_Kind"] == "APU" and c["QA9001"]["Position"] == "APU"


def test_installation_moves_the_component_and_never_overwrites_a_typed_type(api):
    _create_db(api)
    api.post("/db/table/Fleet/row?reload=false",
             json={"row": {"Tail": "ZZ-FAK", "LHENG_ESN": "QX1001", "RHENG_ESN": "QX1002"}}, headers=as_("A"))
    api.put("/db/table/Components/row?reload=false",
            json={"key": {"Component_ID": "QX1002"}, "row": {"Unit_Type": "TYPED-X"}}, headers=as_("A"))
    r = api.post("/db/table/Unit_Movements/row?reload=false",
                 json={"row": {"Unit_ID": "QX7777", "Tail": "ZZ-FAK", "Position": "RHENG",
                               "Installed_Date": "2020-01-01"}}, headers=as_("A"))
    assert r.status_code == 200, r.text
    c = _comp(api)
    assert c["QX7777"]["Unit_Kind"] == "ENGINE" and c["QX7777"]["Installed_On_Tail"] == "ZZ-FAK"
    assert c["QX7777"]["Position"] == "RH"
    assert c["QX1002"]["Unit_Type"] == "TYPED-X"
    r = api.post("/db/components/sync?reload=false", headers=as_("A"))
    assert r.status_code == 200 and r.json()["ok"]
