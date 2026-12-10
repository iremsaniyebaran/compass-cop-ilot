"""Features 18 (who knows what) and 19 (fewest messages), on team-written messages (no Elia text, no API)."""

from datetime import datetime
from itertools import combinations
from pathlib import Path

from align.beliefs import beliefs
from align.minimal import cover, gaps, plan
from core.assets import load as load_grid
from core.context import Context
from core.extract import ExtractionOut, convert
from core.schema import Channel, Level, Message, SourceClass
from ingest.common import BRUSSELS

GRID = load_grid(Path(__file__).parent / "fixtures" / "grid_mini")
ROSTER = {
    "sara sud": {"crisis_cell": "CC-Sud", "organisation": "Elia", "role": "Regional crisis cell lead South"},
    "pat planner": {"crisis_cell": "CCP", "organisation": "Elia", "role": "CCP lead"},
    "olga ores": {"crisis_cell": "DSO", "organisation": "ORES", "role": "DSO desk"},
    "carl creos": {"crisis_cell": "Neighbouring TSO", "organisation": "Creos", "role": "Dispatcher"},
}
GROUP = "WhatsApp Chat - DSO test"


def at(h, m):
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


def msg(mid, t, sender, text, channel=Channel.teams, to=(), conversation="General"):
    row = ROSTER[sender.lower()]
    cls = SourceClass.elia if row["organisation"] == "Elia" else SourceClass.partner
    return Message(id=f"S1/{mid}", scenario="S1", channel=channel, sent_at=t, sender=sender,
                   sender_cell=row["crisis_cell"], source_class=cls, recipients=list(to), text=text,
                   source_file=f"{channel.value}/mini", conversation=conversation)


def c(value, span, kind="confirmed"):
    return {"asset": "150.71", "attribute": "status", "value": value, "unit": None, "kind": kind,
            "assertion": "explicit", "certainty": "high" if kind == "confirmed" else "low", "is_correction": False,
            "valid_until": None, "evidence_span": span}


ROWS = [
    (msg("w#0", at(15, 12), "Sara Sud", "150.71 out, region on one line.", Channel.whatsapp, ("Olga Ores", "Carl Creos"), GROUP),
     [c("out", "150.71 out")]),
    (msg("t#0", at(18, 48), "Sara Sud", "150.71 back in service."), [c("in_service", "150.71 back in service")]),
    (msg("t#1", at(18, 50), "Pat Planner", "Good news."), []),
    (msg("w#1", at(19, 22), "Olga Ores", "We hear 150.71 is still out?", Channel.whatsapp, ("Sara Sud", "Carl Creos"), GROUP),
     [c("out", "150.71 is still out", "unconfirmed")]),
    (msg("w#2", at(19, 41), "Sara Sud", "150.71 back in service since 18:48.", Channel.whatsapp, ("Olga Ores", "Carl Creos"), GROUP),
     [c("in_service", "150.71 back in service since 18:48")]),
]


def ctx_until(t):
    rows = [(m, cs) for m, cs in ROWS if m.sent_at <= t]
    claims = []
    for m, cs in rows:
        claims += convert(ExtractionOut.model_validate({"claims": cs, "decisions": [], "questions": []}), m, GRID).claims
    return Context.build([m for m, _ in rows], claims, ROSTER)


def colour(b):
    return "green" if b.current else "grey" if b.level is Level.unaware else "amber"


def test_who_knows_what_at_1922_and_after_1941():
    early = {b.cell: b for b in beliefs(ctx_until(at(19, 22)), at(19, 22), GRID)}
    assert colour(early["DSO"]) == "amber" and colour(early["Neighbouring TSO"]) == "amber"
    assert colour(early["CC-Sud"]) == "green" and early["CC-Sud"].level is Level.confirmed   # a rumour heard later
    assert colour(early["CCP"]) == "green" and early["CCP"].level is Level.seen               # wrote after hearing
    # CCC is on the 'reenergised' notify list (config/checkpoints.json) and nobody told it: grey
    assert colour(early["CCC"]) == "grey" and early["CCC"].needs_to_know
    late = {b.cell: b for b in beliefs(ctx_until(at(19, 45)), at(19, 45), GRID)}
    assert {cell for cell, b in late.items() if colour(b) != "green"} == {"CCC"}


def test_fewest_messages_uses_the_group_both_parties_read():
    ctx = ctx_until(at(19, 22))
    n, actions = plan(ctx, at(19, 22), GRID)
    assert n == 3 and len(actions) == 2                  # one post in the group reaches ORES and Creos, + CCC
    a = actions[0]
    assert a.to == f"whatsapp: {GROUP}" and a.from_cell == "CC-Sud" and len(a.closes_gaps) == 2
    assert "150.71" in a.draft_text and "back in service" in a.draft_text


def _optimum(universe, candidates):
    for k in range(1, len(candidates) + 1):
        for combo in combinations(candidates, k):
            if set().union(*(candidates[c] for c in combo)) >= universe:
                return k
    return None


def test_greedy_equals_the_optimum_on_a_known_example():
    # 7 gaps; a briefing reaches the 4 crisis cells, two groups reach the partners, five direct messages
    universe = {"CCP", "CCI", "CCNO", "CC-Sud", "ORES", "Creos", "Fire"}
    candidates = {
        "briefing": {"CCP", "CCI", "CCNO", "CC-Sud"},
        "group DSO": {"ORES", "Creos", "CC-Sud"},
        "group fire": {"Fire", "CCNO"},
        "direct ORES": {"ORES"}, "direct Creos": {"Creos"}, "direct Fire": {"Fire"},
        "direct CCP": {"CCP"}, "direct CCI": {"CCI"},
    }
    chosen = cover(universe, candidates)
    assert set().union(*(candidates[c] for c in chosen)) >= universe
    assert len(chosen) == _optimum(universe, candidates) == 3


def test_gaps_weigh_old_values_more_than_not_knowing():
    found = beliefs(ctx_until(at(19, 22)), at(19, 22), GRID)
    weights = {g.cell: w for g, w in gaps(found).items()}
    assert weights == {"DSO": 2.0, "Neighbouring TSO": 2.0, "CCC": 1.0}


def test_align_api_lists_the_plan_and_records_its_approval(tmp_path):
    from fastapi.testclient import TestClient

    from api.main import app, get_service
    from api.service import Service
    from core.ledger import Ledger

    ctx = ctx_until(at(19, 22))
    with Ledger(tmp_path / "S1" / "ledger.sqlite") as led:
        led.add_messages(ctx.messages.values())
        led.add_claims(ctx.claims)
    svc = Service(runs_dir=tmp_path, grid_loader=lambda: GRID, geojson_loader=lambda: {"features": []})
    app.dependency_overrides[get_service] = lambda: svc
    try:
        client = TestClient(app)
        assert client.post("/api/session", json={"name": "Admin", "cell": "Main crisis room", "level": 3}).status_code == 200
        body = client.get("/api/align", params={"scenario": "S1", "at": "2027-01-19T19:22:00+01:00"}).json()
        # the API has no roster here: Creos never wrote, so its name maps to no cell and it gets its own message
        assert body["gaps"] == 3 and len(body["messages"]) == 3 and body["decided"] == {}
        first = body["messages"][0]
        action = {"scenario": "S1", "kind": "approve_draft", "target_id": first["id"], "at": "2027-01-19T19:22:00+01:00",
                  "payload": {}}
        assert client.post("/api/session", json={"name": "Admin", "cell": "Main crisis room", "level": 3}).status_code == 200
        assert client.post("/api/actions", json=action).json()["ok"]
        after = client.get("/api/align", params={"scenario": "S1", "at": "2027-01-19T19:22:00+01:00"}).json()
        assert after["decided"][first["id"]]["status"] == "approve_draft" and after["decided"][first["id"]]["by"] == "Admin"
        snap = client.get("/api/snapshot", params={"scenario": "S1", "at": "2027-01-19T19:22:00+01:00"}).json()
        assert {b["cell"] for b in snap["beliefs"] if not b["current"]} == {"DSO", "Neighbouring TSO", "CCC"}
    finally:
        app.dependency_overrides.clear()
