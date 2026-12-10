"""Field teams tick checkpoint steps, give the expected end and open incidents in the app (approvals in the
ledger); the incident shows who did it and when, replay-safe. Owners are always Elia cells."""

import sqlite3

from core.ledger import Ledger
from tests.test_obligations_api import client, login  # noqa: F401  (fixture)

AT = "2027-01-19T17:30:00+01:00"
INC = "line_down_on_road:380.901"


def act(api, kind, target, cell="Field North", level=1, payload=None, at=AT):
    login(api, "Ana", cell, level)
    return api.post("/api/actions", json={"scenario": "S1", "kind": kind, "target_id": target, "at": at,
                                             "payload": payload or {}})


def incident(api, at, inc_id=INC):
    snap = api.get("/api/snapshot", params={"scenario": "S1", "at": at}).json()
    return next((i for i in snap["incidents"] if i["id"] == inc_id), None)


def test_field_team_ticks_a_step_on_its_own_region(client):  # noqa: F811
    assert incident(client, AT)["owner_cell"] == "CCNO"          # 380.901 is in Flanders: CC Noord's field team
    r = act(client, "confirm_step", f"{INC}:site_safe")
    assert r.status_code == 200, r.json()
    step = next(s for s in incident(client, AT)["steps"] if s["step_id"] == "site_safe")
    assert step["by_hand"] and step["confirmed_by"] == "Ana (Field North)" and step["passed_at"].startswith("2027-01-19T17:30")
    earlier = incident(client, "2027-01-19T17:20:00+01:00")
    assert not any(s["step_id"] == "site_safe" for s in earlier["steps"])          # replay: not yet ticked then


def test_other_region_and_unknown_steps_are_refused(client):  # noqa: F811
    assert act(client, "confirm_step", f"{INC}:site_safe", cell="Field South").status_code == 403
    assert act(client, "confirm_step", f"{INC}:no_such_step").status_code == 404
    assert act(client, "confirm_step", "line_down_on_road:999.999:site_safe").status_code == 404


def test_expected_end_from_the_field(client):  # noqa: F811
    assert act(client, "set_eta", INC, payload={"eta": "tomorrow"}).status_code == 422
    assert act(client, "set_eta", INC, payload={"eta": "19:30"}).status_code == 200
    inc = incident(client, AT)
    assert inc["eta"].startswith("2027-01-19T19:30") and inc["eta_by"] == "Ana (Field North)"
    assert inc["updated_at"].startswith("2027-01-19T17:30")


def test_open_an_incident_in_the_app(client):  # noqa: F811
    assert act(client, "open_incident", "no_such_type:Otherburg").status_code == 404
    assert act(client, "open_incident", "pole_down:Otherburg pylon 7").status_code == 200
    snap = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    inc = next(i for i in snap["incidents"] if i["incident_type"] == "pole_down")
    assert inc["opened_by"] == "Ana (Field North)" and inc["owner_cell"] == "CCNO" and inc["steps"] == []
    r = act(client, "confirm_step", f"{inc['id']}:crew_on_site")
    assert r.status_code == 200
    inc = next(i for i in client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()["incidents"]
               if i["id"] == inc["id"])
    assert [s["step_id"] for s in inc["steps"]] == ["crew_on_site"]


def test_an_incident_opened_in_the_field_reaches_the_crisis_room(client):  # noqa: F811
    assert act(client, "open_incident", "pole_down:Otherburg pylon 7").status_code == 200
    login(client, "Mia", "Main crisis room", 3)
    def cards(at):
        return [a for a in client.get("/api/snapshot", params={"scenario": "S1", "at": at}).json()["alerts"]
                if a["kind"] == "field_report"]
    [card] = cards(AT)
    assert card["severity"] == "red" and "Ana (Field North)" in card["what_changed"]
    assert card["priority"] == 0                                   # a fresh report from the site goes on top
    assert cards("2027-01-19T17:20:00+01:00") == []                 # replay: not opened yet then


def test_an_old_ledger_gets_the_new_action_kinds_and_stays_append_only(tmp_path):
    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE approvals (id INTEGER PRIMARY KEY AUTOINCREMENT, scenario TEXT NOT NULL,
          kind TEXT NOT NULL CHECK (kind IN ('approve_draft','confirm_step')), target_id TEXT NOT NULL,
          actor_name TEXT NOT NULL, actor_cell TEXT NOT NULL, actor_level INTEGER NOT NULL, at TEXT NOT NULL,
          payload TEXT NOT NULL DEFAULT '{}');
        INSERT INTO approvals (scenario, kind, target_id, actor_name, actor_cell, actor_level, at)
          VALUES ('S1', 'confirm_step', 'x:y', 'A', 'CCNO', 2, '2027-01-19T17:00:00+01:00');
    """)
    db.close()
    with Ledger(path) as led:
        led.add_approval("S1", "set_eta", "x", "B", "Field North", 1, "2027-01-19T17:01:00+01:00", '{"eta": "19:30"}')
        assert [a["kind"] for a in led.approvals("S1")] == ["confirm_step", "set_eta"]
        try:
            led.db.execute("DELETE FROM approvals")
            raise AssertionError("delete must be refused")
        except sqlite3.DatabaseError as e:
            assert "append-only" in str(e)


def test_a_step_the_field_may_not_confirm_goes_to_crisis_management(client):  # noqa: F811
    # "Repair planned and in handover" is CCI's to confirm, not CC Noord's field team: a report, not a refusal
    r = act(client, "confirm_step", f"{INC}:repair_planned")
    assert r.status_code == 200 and r.json()["pending"] is True
    snap = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    inc = next(i for i in snap["incidents"] if i["id"] == INC)
    step = next(s for s in inc["steps"] if s["step_id"] == "repair_planned")
    assert step["passed_at"] is None and step["reported_by"] == "Ana (Field North)"
    card = next(a for a in snap["alerts"] if a["id"] == f"step_report:{INC}:repair_planned")
    assert card["kind"] == "step_report" and card["who_should_act"] == "Main crisis room"
    # crisis management confirms it: the step passes and the card goes
    assert act(client, "confirm_step", f"{INC}:repair_planned", cell="Main crisis room", level=3).status_code == 200
    snap = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    step = next(s for s in next(i for i in snap["incidents"] if i["id"] == INC)["steps"] if s["step_id"] == "repair_planned")
    assert step["passed_at"] and step["confirmed_by"] == "Ana (Main crisis room)"
    assert not any(a["id"] == f"step_report:{INC}:repair_planned" for a in snap["alerts"])


def test_a_cell_may_not_report_on_another_regions_incident(client):  # noqa: F811
    assert act(client, "confirm_step", f"{INC}:repair_planned", cell="Field South").status_code == 403


def test_an_incident_opened_in_the_app_has_a_place_on_the_map(client):  # noqa: F811
    # a town in free text -> that town (from the grid's own station list, no outside service)
    assert act(client, "open_incident", "pole_down:pylon 23 near Otherburg church").status_code == 200
    # the phone's GPS wins over the text
    assert act(client, "open_incident", "customer_outage:somewhere on the E40",
               payload={"lat": 50.95, "lon": 3.9, "accuracy": 12}).status_code == 200
    # a position far from Belgium is refused
    assert act(client, "open_incident", "pole_down:x", payload={"lat": 40.0, "lon": 3.9}).status_code == 422
    snap = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    by_id = {i["id"]: i for i in snap["incidents"]}
    town = by_id["pole_down:pylon 23 near Otherburg church"]["location"]
    assert town["source"] == "place" and town["label"] == "Otherburg" and town["lat"] and town["lon"]
    gps = by_id["customer_outage:somewhere on the E40"]["location"]
    assert gps == {"lon": 3.9, "lat": 50.95, "source": "gps", "label": "GPS ±12 m"}


def test_no_place_is_guessed_from_everyday_words():
    from core.assets import Grid
    g = Grid(places={"boom": ("Boom", 4.37, 51.09), "nevele": ("Nevele", 3.54, 51.04)})
    assert g.place("a boom fell on the line") is None
    assert g.place("Nevele pylon 23") == ("Nevele", 3.54, 51.04)
    assert g.place("nevelestraat 4") is None                        # whole words only
