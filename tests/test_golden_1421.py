"""Feature 16: the golden 14:21 example end to end, from files through the real readers (feature 17 included).

tests/fixtures/golden_1421/ is a team-written mini scenario in the dataset's formats (roster, Teams, WhatsApp,
call note; the press draft .docx is generated here, so no binary file is stored) with `extraction.json`, the
hand-made extraction a model is expected to return. No Elia text, no API key.
"""

import json
import shutil
from datetime import datetime
from pathlib import Path

import docx
import pytest

from align.snapshot import ScenarioData, snapshot
from core.assets import load as load_grid
from core.context import Context
from core.extract import ExtractionOut, convert
from core.schema import DecisionStatus, Score, Severity
from ingest import roster
from ingest.common import BRUSSELS
from ingest.load import load_scenario

FIX = Path(__file__).parent / "fixtures"
GRID = load_grid(FIX / "grid_mini")      # Testville (T001) is substation "B", in Flanders -> CCNO
LABEL = "[TEST FIXTURE - written by the team, not Elia data]"


def at(h, m):
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


@pytest.fixture(scope="module")
def golden(tmp_path_factory):
    root = tmp_path_factory.mktemp("golden")
    shutil.copytree(FIX / "golden_1421", root, dirs_exist_ok=True)
    sdir = root / "SYN-2027-G_Golden_1421"
    (sdir / "press").mkdir(exist_ok=True)                  # git keeps no empty folder
    d = docx.Document()
    for style, text in [("Normal", LABEL), ("Normal", "DRAFT – NOT FOR DISTRIBUTION"),
                        ("Normal", "Elia (synthetic) — 19/01/2027 14:20"), ("Normal", "Language: EN"),
                        ("Heading 1", "Testville update"),
                        ("Normal", "Our check: the Testville substation remains out of service.")]:
        d.add_paragraph(text, style=style)
    d.save(str(sdir / "press" / "1420_draft_Testville_update.docx"))
    messages = load_scenario("G", root)
    extraction = json.loads((sdir / "extraction.json").read_text(encoding="utf-8"))
    claims, decisions = [], []
    for m in messages:
        r = convert(ExtractionOut.model_validate(extraction[m.id]), m, GRID)
        assert r.dropped_spans == 0, m.id                    # every hand-made span is in the message
        claims += r.claims
        decisions += r.decisions
    people = roster.load(sdir / "roster_crisis_contacts.csv")

    def until(t):
        msgs = [m for m in messages if m.sent_at <= t]
        ids = {m.id for m in msgs}
        ctx = Context.build(msgs, [c for c in claims if c.message_id in ids], people,
                            [x for x in decisions if x.message_id in ids])
        return ScenarioData("G", ctx, GRID)

    return messages, until


def test_the_readers_see_seven_messages(golden):
    messages, _ = golden
    assert len(messages) == 7 and {m.channel.value for m in messages} == {"teams", "whatsapp", "call", "press"}
    press = next(m for m in messages if m.channel.value == "press")
    assert press.conversation == "draft" and press.sender_cell == "CCC" and not press.outbound


def test_golden_1421_five_outputs_end_to_end(golden):
    _, until = golden
    snap = snapshot(until(at(14, 21)), at(14, 21))
    kinds = {a.kind: a for a in snap.alerts}

    # 1. team C works with old information: red, with its decision and a draft
    stale = next(a for a in snap.alerts if a.kind == "stale_team" and a.title.startswith("Field North"))
    assert stale.severity is Severity.red and stale.decision_at_risk == "Team C goes to Testville to isolate"
    assert stale.draft and stale.draft.to == "Field North" and "back in service" in stale.draft.text
    # 2. the press draft contradicts the picture before it goes out
    out = kinds["outbound_check"]
    assert out.severity is Severity.red and any("press" in m for m in out.evidence_message_ids)
    # 3. one row for B: in service, low score, to be confirmed by the regional cell
    [row] = [s for s in snap.assets if s.asset_id == "T001"]
    assert row.value == "in_service" and row.score is Score.low and row.who_can_confirm == "CCNO"
    # 4. an open question to the cell that can confirm
    assert kinds["question"].who_should_act == "CCNO"
    # 5. no call-back before confirmation; after CC Noord confirms at 14:30 there is one, the question is gone
    assert "customer_callback" not in kinds
    later = {a.kind: a for a in snapshot(until(at(14, 31)), at(14, 31)).alerts}
    assert later["customer_callback"].title == "Call back Grid user" and "question" not in later


def test_golden_decisions_at_risk(golden):
    _, until = golden
    snap = snapshot(until(at(14, 21)), at(14, 21))
    [team_c] = snap.decisions                                 # the promise to the customer waits for CCNO
    assert team_c.summary == "Team C goes to Testville to isolate" and team_c.status is DecisionStatus.at_risk
    assert team_c.at_risk_since == at(14, 10) and team_c.depends_on == [("T001", "status", "out")]
    assert not any(a.kind == "decision_at_risk" for a in snap.alerts)       # shown on team C's card, not twice
    later = snapshot(until(at(14, 40)), at(14, 40))
    promise = next(d for d in later.decisions if d.kind.value == "promise")
    assert promise.at_risk_since == at(14, 30)                # only once the regional cell confirmed
    callback = next(a for a in later.alerts if a.kind == "customer_callback")
    assert callback.decision_at_risk == "Customer told power is back around 16:00"


def test_check_key_finds_refs_that_point_at_no_message(golden):
    from sim.check_key import broken_refs

    messages, _ = golden
    key = {"items": [
        {"id": "G-1", "evidence": [{"channel": "teams", "time": "14:05", "hint": "CCI"},
                                   {"channel": "call", "time": "13:51", "hint": "1350"}]},      # 1 min off: fine
        {"id": "G-2", "evidence": [{"channel": "teams", "time": "14:05", "hint": "General"},     # wrong channel file
                                   {"channel": "email", "time": "13:50"}]},                     # no e-mail at all
    ]}
    assert [i for i, _ in broken_refs(key, messages)] == ["G-2", "G-2"]

