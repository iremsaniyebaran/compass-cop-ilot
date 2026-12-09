from pathlib import Path

from core.schema import Assertion, Certainty, Channel, Claim, ClaimKind
from ingest import roster, teams

FIX = Path(__file__).parent / "fixtures"


def test_teams_reader_normalises_and_skips_empty():
    msgs = teams.read(FIX / "teams_mini.json", scenario="T", root=FIX)
    assert len(msgs) == 2
    assert msgs[0].channel is Channel.teams
    assert msgs[0].id == "T/teams/teams_mini#0"
    assert msgs[0].sent_at.utcoffset().total_seconds() == 3600
    assert msgs[1].source_file == "teams_mini.json"


def test_roster_resolves_role_and_cell():
    msgs = teams.read(FIX / "teams_mini.json", scenario="T", root=FIX)
    msgs = roster.enrich(msgs, roster.load(FIX / "roster_mini.csv"))
    assert msgs[0].sender_cell == "CCI"
    assert msgs[1].sender_role == "Maintenance team lead"


def test_claim_requires_evidence_and_defaults():
    msgs = teams.read(FIX / "teams_mini.json", scenario="T", root=FIX)
    c = Claim(
        id="c1",
        message_id=msgs[1].id,
        asset_id="B",
        attribute="status",
        value="out",
        kind=ClaimKind.unconfirmed,
        assertion=Assertion.inferred,
        certainty=Certainty.low,
        recorded_at=msgs[1].sent_at,
        evidence_span="On our way to B to isolate.",
    )
    assert c.evidence_span in msgs[1].text
    assert c.extractor == "claude"
