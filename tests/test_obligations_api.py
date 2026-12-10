"""Features 08 (obligations, incident stages, channel heartbeats) and 09 (snapshot API, replay).

Team-written messages on the mini grid: line 380.901 falls on the E40, the fire brigade waits for "earthed".
No Elia text, no API key, no network (the live-message extractor gets a fake client).
"""

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import core.extract as extract_mod
from align.snapshot import ScenarioData, snapshot
from api.main import app, get_service
from api.service import Service
from core.assets import load as load_grid
from core.channel_health import status
from core.context import Context
from core.extract import ExtractionOut, convert
from core.ledger import Ledger
from core.schema import Channel, ChannelHealth, Message, Question, Severity, SourceClass
from ingest.common import BRUSSELS
from sim.heartbeats import simulate, sources

FIX = Path(__file__).parent / "fixtures"
GRID = load_grid(FIX / "grid_mini")
ROSTER = {
    "nora north": {"crisis_cell": "CCNO", "organisation": "Elia", "role": "Regional crisis cell lead North"},
    "ivo infra": {"crisis_cell": "CCI", "organisation": "Elia", "role": "CCI lead"},
    "olaf fire": {"crisis_cell": "Fire & rescue", "organisation": "Brandweer Testzone", "role": "Officer on duty"},
    "fien fod": {"crisis_cell": "FOD Economie", "organisation": "FOD Economie", "role": "Duty officer"},
    "carl comms": {"crisis_cell": "CCC", "organisation": "Elia", "role": "Spokesperson"},
}
SOURCE = {"Elia": SourceClass.elia, "Brandweer Testzone": SourceClass.partner, "FOD Economie": SourceClass.authority}


def at(h: int, m: int, day: int = 19, month: int = 1) -> datetime:
    return datetime(2027, month, day, h, m, tzinfo=BRUSSELS)


def msg(mid, t, sender, text, channel=Channel.whatsapp, to=("Olaf Fire",), scenario="S1"):
    row = ROSTER[sender.lower()]
    return Message(id=f"{scenario}/{mid}", scenario=scenario, channel=channel, sent_at=t, sender=sender,
                   sender_cell=row["crisis_cell"], source_class=SOURCE[row["organisation"]], recipients=list(to),
                   text=text, source_file=f"{channel.value}/mini", outbound=SOURCE[row["organisation"]] is SourceClass.elia
                   and channel is not Channel.teams)


def claim(asset, attribute, value, span):
    return {"asset": asset, "attribute": attribute, "value": value, "kind": "confirmed", "assertion": "explicit",
            "certainty": "high", "is_correction": False, "unit": None, "valid_until": None, "evidence_span": span}


def e40(until: datetime, told_at: tuple[int, int] = (17, 41)):
    rows = [
        (msg("w#0", at(15, 50), "Nora North", "Line 380.901 is out after a trip, conductor on the E40."),
         [claim("380.901", "status", "out", "Line 380.901 is out")]),
        (msg("w#1", at(16, 10), "Ivo Infra", "Line 380.901 is open but not earthed. Keep 30 m away."),
         [claim("380.901", "earthed", "no", "not earthed")]),
        (msg("w#2", at(16, 57), "Nora North", "380.901 earthed at both ends.", Channel.teams, to=()),
         [claim("380.901", "earthed", "yes", "380.901 earthed at both ends")]),
        (msg("w#3", at(*told_at), "Nora North", "Sorry, 380.901 is earthed since 16:57. You may approach."),
         [claim("380.901", "earthed", "yes", "380.901 is earthed since 16:57")]),
    ]
    q_msg = msg("w#4", at(17, 18), "Olaf Fire", "Is the line earthed yet? We are still waiting.", to=("Nora North",))
    messages, claims = [q_msg], []
    for m, cs in rows:
        if m.sent_at <= until:
            messages.append(m)
            claims += convert(ExtractionOut.model_validate({"claims": cs, "decisions": [], "questions": []}),
                              m, GRID).claims
    question = Question(id="S1/w#4/q0", text="Is the line earthed yet?", asked_by=["Fire & rescue"],
                        can_answer="CCNO", asset_id="380.901", opened_at=at(17, 18))
    ctx = Context.build([m for m in messages if m.sent_at <= until], claims, ROSTER)
    return ScenarioData("S1", ctx, GRID, [question] if until >= at(17, 18) else [], simulate("S1", messages))


# ------------------------------------------------------------------ 08: incident stages and late notification


def test_e40_late_notification_opens_at_1710_and_closes_at_1741():
    snap = snapshot(e40(at(17, 10)), at(17, 10))
    [inc] = [i for i in snap.incidents if i.incident_type == "line_down_on_road"]
    assert [s.step_id for s in inc.steps] == ["opened", "earthed"]
    late = next(a for a in snap.alerts if a.kind == "late_notification" and a.id.endswith(":earthed:fire"))
    assert late.severity is Severity.red and late.title == "fire still waiting: Line earthed"
    assert "13 min" in late.what_changed and late.draft is not None
    assert "(-)" not in late.draft.text and " no" in late.draft.text            # the old value the party had
    assert not any(a.kind == "stale_team" and a.id.endswith(":Fire & rescue") for a in snap.alerts)   # one card
    later = snapshot(e40(at(17, 45)), at(17, 45))
    assert not any(a.id.endswith(":earthed:fire") for a in later.alerts)


def test_outside_question_is_an_obligation_until_answered():
    waiting = snapshot(e40(at(17, 40), told_at=(17, 41)), at(17, 40))
    due = next(a for a in waiting.alerts if a.kind == "obligation_due")
    assert due.title == "Fire & rescue asked 22 min ago" and due.who_should_act == "CCNO"
    answered = snapshot(e40(at(17, 45)), at(17, 45))
    [ob] = answered.obligations
    assert ob.answered_at == at(17, 41) and not any(a.kind == "obligation_due" for a in answered.alerts)
    assert answered.questions[0].closed_at == at(17, 41)


def test_fod_update_rhythm_missed_gives_an_alert():
    updates = [msg(f"c#{i}", t, "Carl Comms", "Update for FOD.", Channel.call, to=("Fien Fod",))
               for i, t in enumerate([at(18, 0), at(18, 30), at(19, 30)])]
    ctx = Context.build(updates, [], ROSTER)
    data = ScenarioData("S1", ctx, GRID)
    assert not any(a.kind == "obligation_due" for a in snapshot(data, at(18, 55)).alerts)
    due = next(a for a in snapshot(data, at(19, 10)).alerts if a.kind == "obligation_due")
    assert due.title.startswith("FOD Economie asked") and due.severity is Severity.red      # authority
    assert not any(a.kind == "obligation_due" for a in snapshot(data, at(19, 35)).alerts)


def test_s3_teams_is_down_during_the_office_it_outage():
    day = {"day": 25, "month": 2}
    msgs = [Message(id=f"S3/t#{i}", scenario="S3", channel=Channel.teams, sent_at=at(h, 0, **day), sender="x",
                    text="x", source_file="t") for i, h in enumerate(range(9, 17))]
    hb = simulate("S3", msgs)
    assert status(hb, sources(hb), at(11, 15, **day))["teams"] is ChannelHealth.online
    assert status(hb, sources(hb), at(11, 30, **day))["teams"] is ChannelHealth.down
    assert status(hb, sources(hb), at(14, 15, **day))["teams"] is ChannelHealth.online


# ------------------------------------------------------------------ 09: API and replay


def login(client, name, cell, level, **extra):
    """Pick a role the way "Who are you?" does: the server signs it into an HttpOnly cookie (S0.1)."""
    r = client.post("/api/session", json={"name": name, "cell": cell, "level": level, **extra})
    assert r.status_code == 200, r.json()
    return r


@pytest.fixture
def client(tmp_path):
    data = e40(at(17, 45))
    with Ledger(tmp_path / "S1" / "ledger.sqlite") as led:
        led.add_messages(data.ctx.messages.values())
        led.add_claims(data.ctx.claims)
        led.add_questions([("S1/w#4", q) for q in data.questions])
    def no_key():
        raise extract_mod.anthropic.AnthropicError("no API key in tests")

    svc = Service(runs_dir=tmp_path, grid_loader=lambda: GRID, cache_dir=tmp_path / "cache", client_factory=no_key)
    app.dependency_overrides[get_service] = lambda: svc
    c = TestClient(app)
    login(c, "Admin", "Main crisis room", 3)           # every read needs a session (S1.2); tests switch roles
    yield c
    app.dependency_overrides.clear()


def test_api_snapshot_message_and_errors(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert [s["id"] for s in client.get("/api/scenarios").json()] == ["S1", "S2", "S3"]
    snap = client.get("/api/snapshot", params={"scenario": "S1", "at": "2027-01-19T17:10:00+01:00"})
    assert snap.status_code == 200 and snap.elapsed.total_seconds() < 1
    body = snap.json()
    assert body["at"].startswith("2027-01-19T17:10") and any(a["kind"] == "late_notification" for a in body["alerts"])
    assert client.get("/api/messages/" + quote("S1/w#2", safe="/")).json()["sender"] == "Nora North"
    assert client.get("/api/messages/S1/nope").json() == {"error": "not_found", "message": "Source message not found."}
    not_ready = client.get("/api/snapshot", params={"scenario": "S2"})
    assert not_ready.status_code == 404 and not_ready.json()["error"] == "scenario_not_ready"
    bad = client.get("/api/snapshot", params={"scenario": "S1", "at": "not a time"})
    assert bad.status_code == 422 and bad.json()["error"] == "invalid"
    page = client.get("/api/catchup", params={"scenario": "S1", "at": "2027-01-19T17:10:00+01:00"})
    assert page.status_code == 200
    lines = [x for sec in ("situation", "turning_points", "decisions_at_risk", "still_open", "said_outside")
             for x in page.json()[sec]]
    assert lines and all(x["message_ids"] for x in lines)                      # no line without a source


def test_api_actions_check_rights_and_record(client):
    alerts = client.get("/api/snapshot", params={"scenario": "S1", "at": "2027-01-19T17:10:00+01:00"}).json()["alerts"]
    late = next(a for a in alerts if a["kind"] == "late_notification" and a["draft"])
    body = {"scenario": "S1", "kind": "approve_step", "target_id": "line_down_on_road:380.901:site_safe",
            "payload": {}}
    login(client, "Field op", "Field North", 1)
    denied = client.post("/api/actions", json=body)
    assert denied.status_code == 403 and denied.json()["error"] == "forbidden"
    body["kind"], body["target_id"] = "confirm_step", "line_down_on_road:380.901:earthed"
    login(client, "Ivo", "CCI", 2)
    ok = client.post("/api/actions", json=body)
    assert ok.status_code == 200 and ok.json()["ok"] and ok.json()["approval_id"] >= 1
    login(client, "Ivo", "CCC", 2)
    assert client.post("/api/actions", json=body).status_code == 403                         # CCC may not confirm
    draft_action = {"scenario": "S1", "kind": "approve_draft", "target_id": late["draft"]["id"],
                    "payload": {}, "at": "2027-01-19T17:10:00+01:00"}
    login(client, "Cell lead", "CCNO", 2)
    assert client.post("/api/actions", json=draft_action).status_code == 403           # fire brigade: outside Elia
    login(client, "Admin", "Main crisis room", 3)
    assert client.post("/api/actions", json=draft_action).json()["ok"]
    after = client.get("/api/snapshot", params={"scenario": "S1", "at": "2027-01-19T17:10:00+01:00"}).json()["alerts"]
    done = next(a for a in after if a["draft"] and a["draft"]["id"] == late["draft"]["id"])["draft"]
    assert done["status"] == "approved" and done["approved_by"] == "Admin"
    before = client.get("/api/snapshot", params={"scenario": "S1", "at": "2027-01-19T17:05:00+01:00"}).json()["alerts"]
    assert all(a["draft"]["status"] == "proposed" for a in before if a["draft"])        # not yet decided then
    draft_action["target_id"] = "draft-unknown"
    assert client.post("/api/actions", json=draft_action).status_code == 404


def test_api_live_message_is_stored_even_without_api_access(client):
    login(client, "Ivo Infra", "CCI", 2)
    r = client.post("/api/messages/live", json={"scenario": "S1", "sender": "Ivo Infra", "sender_cell": "CCI",
                                                 "text": "380.901 conductor removed from the road."})
    assert r.status_code == 200 and r.json()["channel"] == "live"
    assert client.get("/api/messages/" + quote(r.json()["id"], safe="/")).status_code == 200


def test_replay_streams_snapshots_until_the_end(client):
    with client.websocket_connect("/ws/replay?scenario=S1&speed=1800&interval=0&from=2027-01-19T16:00:00%2B01:00") as ws:
        times = []
        while True:
            try:
                times.append(ws.receive_json()["at"][11:16])
            except WebSocketDisconnect:
                break
    assert times[0] == "16:00" and times[-1] == "17:41" and times == sorted(times)


# ------------------------------------------------------------------ rule 27: no stale-team flood inside Elia


def _teams(mid, t, sender, text, conversation="General"):
    row = ROSTER[sender.lower()]
    return Message(id=f"S1/{mid}", scenario="S1", channel=Channel.teams, sent_at=t, sender=sender,
                   sender_cell=row["crisis_cell"], source_class=SOURCE[row["organisation"]],
                   conversation=conversation, text=text, source_file="teams/mini")


@pytest.mark.parametrize(("carl_says", "card"), [("Noted.", False), ("So 380.901 is not earthed.", True)])
def test_internal_cell_that_only_heard_gets_no_card(carl_says, card):
    rows = [
        (_teams("t#0", at(16, 10), "Nora North", "380.901 is not earthed."),
         [claim("380.901", "earthed", "no", "380.901 is not earthed")]),
        (_teams("t#1", at(16, 12), "Carl Comms", carl_says),
         [claim("380.901", "earthed", "no", "380.901 is not earthed")] if card else []),
        (_teams("t#2", at(16, 57), "Ivo Infra", "380.901 earthed at both ends.", conversation="CCI"),
         [claim("380.901", "earthed", "yes", "380.901 earthed at both ends")]),
    ]
    claims = []
    for m, cs in rows:
        claims += convert(ExtractionOut.model_validate({"claims": cs, "decisions": [], "questions": []}), m, GRID).claims
    ctx = Context.build([m for m, _ in rows], claims, ROSTER)
    alerts = snapshot(ScenarioData("S1", ctx, GRID), at(17, 0)).alerts
    # CCC heard "not earthed" in the channel, is not on the 'earthed' notify list and decided nothing on it
    assert any(a.kind == "stale_team" and a.id.endswith(":CCC") for a in alerts) is card



# ------------------------------------------------------------------ 13: I just walked in


def test_catchup_tells_the_e40_story_with_sources_and_owners():
    from align.catchup import catchup

    data = e40(at(17, 10))
    page = catchup(data, snapshot(data, at(17, 10)))
    assert len(page.situation) <= 5 and page.as_of == at(17, 10)
    e40_line = next(x for x in page.situation if x.text.startswith("380.901"))
    assert "Line earthed at 16:57" in e40_line.text and "fire" in e40_line.text and e40_line.flag == "red"
    assert any(x.text == "380.901: Line earthed." and x.at == at(16, 57) for x in page.turning_points)
    open_ = {x.text: x.owner for x in page.still_open}
    assert open_.get("fire still waiting: Line earthed") == "CCNO"
    assert all(x.message_ids and set(x.message_ids) <= set(data.ctx.messages) for sec in
               (page.situation, page.turning_points, page.still_open, page.said_outside) for x in sec)
    later = catchup(e40(at(17, 45)), snapshot(e40(at(17, 45)), at(17, 45)))
    assert not any("fire still waiting" in x.text for x in later.still_open)


# ------------------------------------------------------------------ 14: scorecard


def test_scorecard_matches_the_evaluator_and_keeps_blind_scenarios_blind(tmp_path):
    import json

    from sim.evaluate import evaluate

    data = e40(at(17, 45))
    with Ledger(tmp_path / "S1" / "ledger.sqlite") as led:
        led.add_messages(data.ctx.messages.values())
        led.add_claims(data.ctx.claims)
    findings = [{"category": "outdated_partner", "first_seen": "17:02", "alert_id": "x",
                 "evidence": [{"channel": "teams", "time": "16:57", "source_file": "teams/mini"}]}]
    (tmp_path / "S1" / "findings.json").write_text(json.dumps(findings), encoding="utf-8")
    key = {"scenario": "S1", "items": [
        {"id": "K-O01", "category": "outdated_partner", "detectable_at": "16:57",
         "evidence": [{"channel": "teams", "time": "16:57"}]},
        {"id": "K-F01", "category": "false_alarm", "evidence": [{"channel": "call", "time": "12:00"}]},
        {"id": "K-D01", "category": "decision_at_risk", "decision_minutes": 44, "evidence": []}]}
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "S1.json").write_text(json.dumps(key), encoding="utf-8")
    svc = Service(runs_dir=tmp_path, grid_loader=lambda: GRID, keys_dir=tmp_path / "keys",
                  geojson_loader=lambda: {"features": []})
    app.dependency_overrides[get_service] = lambda: svc
    try:
        c = TestClient(app)
        login(c, "Jury", "CCNO", 2)
        card = c.get("/api/scorecard").json()
    finally:
        app.dependency_overrides.clear()
    assert card["S2"] == {"status": "not_run"} and card["S3"] == {"status": "not_run"}
    s1 = card["S1"]
    assert s1["status"] == "golden" and s1["evaluation"] == json.loads(json.dumps(evaluate(key, findings)))
    m = {x["id"]: x for x in s1["measures"]}
    assert len(m) == 8 and m["traceability"]["value"] == "100%" and m["false_alarms"]["value"] == "0"
    # the key decision is not flagged in this fixture, so with the tool it keeps its 44 minutes
    assert m["decision_minutes"]["value"] == "44 / 44" and "median 5 min" in m["time_to_understand"]["detail"]
    assert "the tool measured" in m["decision_minutes"]["detail"]
    assert m["handover_quality"]["ok"] is True

