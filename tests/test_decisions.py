"""Feature 17: decisions at risk and decision-minutes, on team-written messages (no Elia text, no API)."""

from datetime import datetime
from pathlib import Path

from align.decisions import risks
from align.snapshot import ScenarioData, snapshot
from core.assets import load as load_grid
from core.context import Context
from core.extract import ExtractionOut, convert
from core.schema import Channel, DecisionStatus, Message, SourceClass
from ingest.common import BRUSSELS

GRID = load_grid(Path(__file__).parent / "fixtures" / "grid_mini")
ROSTER = {
    "nora north": {"crisis_cell": "CCNO", "organisation": "Elia", "role": "Regional crisis cell lead North"},
    "ivo infra": {"crisis_cell": "CCI", "organisation": "Elia", "role": "CCI lead"},
    "carl comms": {"crisis_cell": "CCC", "organisation": "Elia", "role": "Spokesperson"},
    "olaf fire": {"crisis_cell": "Fire & rescue", "organisation": "Brandweer Testzone", "role": "Officer on duty"},
}


def at(h, m):
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


def msg(mid, t, sender, text, channel=Channel.call, to=(), outbound=False):
    row = ROSTER[sender.lower()]
    cls = SourceClass.elia if row["organisation"] == "Elia" else SourceClass.partner
    return Message(id=f"S1/{mid}", scenario="S1", channel=channel, sent_at=t, sender=sender,
                   sender_cell=row["crisis_cell"], source_class=cls, recipients=list(to), text=text,
                   source_file=f"{channel.value}/mini", outbound=outbound)


def c(asset, attribute, value, span):
    return {"asset": asset, "attribute": attribute, "value": value, "unit": None, "kind": "confirmed",
            "assertion": "explicit", "certainty": "high", "is_correction": False, "valid_until": None,
            "evidence_span": span}


def d(kind, summary, span):
    return {"kind": kind, "summary": summary, "owner_cell": None, "evidence_span": span}


def build(rows):
    claims, decisions = [], []
    for m, cs, ds in rows:
        r = convert(ExtractionOut.model_validate({"claims": cs, "decisions": ds, "questions": []}), m, GRID)
        claims += r.claims
        decisions += r.decisions
    return Context.build([m for m, _, _ in rows], claims, ROSTER, decisions)


E40 = [
    (msg("call#0", at(16, 12), "Olaf Fire", "380.901 not earthed. We keep 30 m. Call us back when earthed.",
         to=("Ivo Infra",)),
     [c("380.901", "earthed", "no", "380.901 not earthed")],
     [d("promise", "Call the fire brigade back once the line is earthed", "Call us back when earthed")]),
    (msg("teams#0", at(16, 55), "Ivo Infra", "Earthing crew on site at 380.901.", Channel.teams),
     [c("380.901", "earthed", "no", "Earthing crew on site")], [d("dispatch", "Earthing crew sent", "Earthing crew on site")]),
    (msg("log#0", at(16, 57), "Nora North", "380.901 earthed at both ends.", Channel.logging, to=("Ivo Infra",)),
     [c("380.901", "earthed", "yes", "380.901 earthed at both ends")], []),
    (msg("call#1", at(17, 41), "Nora North", "380.901 earthed since 16:57, you may approach.", to=("Olaf Fire",),
         outbound=True),
     [c("380.901", "earthed", "yes", "380.901 earthed since 16:57")], []),
]


def test_e40_promise_runs_44_minutes_on_wrong_information():
    ctx = build(E40)
    [r] = risks(ctx, at(20, 0))               # the earthing crew's own decision: its cell knew at once
    assert r.decision.summary.startswith("Call the fire brigade back") and r.parties == {"Fire & rescue"}
    assert r.decision.at_risk_since == at(16, 57) and r.decision.resolved_at == at(17, 41)
    assert r.decision.status is DecisionStatus.resolved and r.minutes(at(20, 0)) == 44
    assert risks(ctx, at(17, 0)) == []        # within 5 min: normal reaction time
    [open_] = snapshot(ScenarioData("S1", build(E40[:3]), GRID), at(17, 10)).decisions
    assert open_.status is DecisionStatus.at_risk and open_.resolved_at is None


def test_a_public_text_is_closed_by_a_later_published_text():
    rows = [
        (msg("log#0", at(15, 0), "Nora North", "380.901 out.", Channel.logging), [c("380.901", "status", "out", "380.901 out")], []),
        (msg("x#0", at(15, 10), "Carl Comms", "Line 380.901 is out of service.", Channel.social, ("public",), True),
         [c("380.901", "status", "out", "Line 380.901 is out of service")], []),
        (msg("log#1", at(17, 0), "Nora North", "380.901 back in service.", Channel.logging),
         [c("380.901", "status", "in_service", "380.901 back in service")], []),
        (msg("x#1", at(17, 30), "Carl Comms", "Line 380.901 is back in service.", Channel.social, ("public",), True),
         [c("380.901", "status", "in_service", "Line 380.901 is back in service")], []),
    ]
    ctx = build(rows)
    tweet = next(r for r in risks(ctx, at(18, 0)) if r.decision.message_id == "S1/x#0")
    assert tweet.decision.kind.value == "external_text" and tweet.parties == set()
    assert tweet.decision.at_risk_since == at(17, 0) and tweet.minutes(at(18, 0)) == 30
