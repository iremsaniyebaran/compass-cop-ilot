"""Feature 02: text readers (WhatsApp, Jabber, e-mail, call notes, transcripts) and the scenario loader.

Fixtures are written by the team; no Elia text. The last test needs the dataset and is skipped in CI.
"""

import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from core.schema import Channel, SourceClass
from ingest import calls, email, jabber, transcripts, whatsapp
from ingest.common import BRUSSELS, brussels, data_root, scenario_dir
from ingest.load import load_scenario

FIX = Path(__file__).parent / "fixtures"


def test_brussels_time_follows_eu_summer_time():
    assert brussels(datetime(2027, 1, 19, 16, 57)).utcoffset() == timedelta(hours=1)
    assert brussels(datetime(2027, 3, 28, 1, 59)).utcoffset() == timedelta(hours=1)    # last Sunday of March
    assert brussels(datetime(2027, 3, 28, 3, 0)).utcoffset() == timedelta(hours=2)
    assert brussels(datetime(2027, 10, 31, 2, 30)).utcoffset() == timedelta(hours=2)   # first pass of 02:30
    assert brussels(datetime(2027, 10, 31, 2, 30, fold=1)).utcoffset() == timedelta(hours=1)
    assert brussels(datetime(2027, 10, 31, 3, 0)).utcoffset() == timedelta(hours=1)


def test_whatsapp_skips_system_lines_and_joins_continuations():
    msgs = whatsapp.read(FIX / "whatsapp_mini.txt", "T", FIX)
    assert [m.sender for m in msgs] == ["Kim Fire", "Robin North", "Robin North", "Kim Fire"]
    assert msgs[1].text == "Not yet earthed. Keep 30 m away.\nEarthing crew is on its way."
    assert msgs[0].sent_at == datetime(2027, 1, 19, 14, 2, tzinfo=BRUSSELS)
    assert msgs[0].sent_at.utcoffset() == timedelta(hours=1)
    assert msgs[1].recipients == ["Kim Fire"]
    assert msgs[0].channel is Channel.whatsapp and msgs[0].id == "T/whatsapp/whatsapp_mini#0"
    assert msgs[0].source_file == "whatsapp_mini.txt"


def test_jabber_room_from_header_and_seconds():
    msgs = jabber.read(FIX / "jabber_mini.txt", "T", FIX)
    assert len(msgs) == 3
    assert msgs[0].conversation == "TEST crisis"
    assert msgs[1].sent_at.second == 30
    assert msgs[1].text == "CCNO in.\nLine X still out, crew en route."
    assert msgs[1].recipients == ["Alex Test"]


def test_email_subject_body_recipients_and_footer():
    [m] = email.read(FIX / "email_mini.eml", "T", FIX)
    assert m.sender == "Robin North"
    assert m.recipients == ["Kim Fire", "Alex Test"]
    assert m.conversation == "[TEST] Substation B earthed"                 # RE: stripped: thread key
    assert m.text.startswith("RE: [TEST] Substation B earthed\n\n")
    assert "Your crew may approach." in m.text                              # quoted-printable decoded
    assert "TEST FIXTURE" not in m.text and not m.text.endswith("--")       # footer dropped
    assert m.sent_at.utcoffset() == timedelta(hours=1) and m.sent_at.hour == 14


def test_call_note_header_and_nested_parentheses():
    [m] = calls.read(FIX / "call_mini.txt", "T", FIX)
    assert m.sender == "Kim Fire" and m.recipients == ["Robin North"]
    assert m.sent_at == datetime(2027, 1, 19, 14, 12, tzinfo=BRUSSELS)
    assert m.conversation == "phone"
    assert m.text.startswith("Fire officer asks")


def test_transcript_turns_are_heard_by_the_room():
    msgs = transcripts.read(FIX / "transcript_mini.txt", "T", FIX)
    assert [m.sender for m in msgs] == ["Alex Test", "Robin North"]
    assert msgs[1].sent_at == datetime(2027, 1, 19, 17, 0, 40, tzinfo=BRUSSELS)
    assert msgs[0].recipients == ["Main crisis room"]
    assert msgs[0].conversation == "Main crisis room briefing 17:00"


def _mini_scenario(tmp_path: Path) -> Path:
    sdir = tmp_path / "SYN-2027-T1_Mini"
    layout = {
        "teams": "teams_mini.json", "whatsapp": "whatsapp_mini.txt", "jabber": "jabber_mini.txt",
        "email": "email_mini.eml", "calls": "call_mini.txt", "transcripts": "transcript_mini.txt",
    }
    for folder, name in layout.items():
        (sdir / folder).mkdir(parents=True)
        shutil.copy(FIX / name, sdir / folder / name)
    shutil.copy(FIX / "roster_mini.csv", sdir / "roster_crisis_contacts.csv")
    return sdir


def test_load_scenario_enriches_sorts_and_marks_outbound(tmp_path):
    sdir = _mini_scenario(tmp_path)
    assert scenario_dir("T1", tmp_path) == sdir
    msgs = load_scenario("T1", root=tmp_path)
    assert len(msgs) == 2 + 4 + 3 + 1 + 1 + 2
    assert [m.sent_at for m in msgs] == sorted(m.sent_at for m in msgs)
    assert all(m.sent_at.tzinfo is BRUSSELS for m in msgs)
    assert all(m.source_file.split("/")[0] in {"teams", "whatsapp", "jabber", "email", "calls", "transcripts"}
               for m in msgs)
    by_id = {m.id: m for m in msgs}
    # Elia -> fire brigade: outbound; fire brigade -> Elia: inbound
    assert by_id["T1/whatsapp/whatsapp_mini#1"].outbound
    assert not by_id["T1/whatsapp/whatsapp_mini#0"].outbound
    assert by_id["T1/whatsapp/whatsapp_mini#0"].source_class is SourceClass.partner
    assert by_id["T1/email/email_mini#0"].outbound
    assert not by_id["T1/call/call_mini#0"].outbound
    # a briefing is heard by the room, which is not a party outside Elia
    assert not any(m.outbound for m in msgs if m.channel is Channel.transcript)
    # the rule follows the roster: Alex Test's organisation ("Test") is not Elia
    assert by_id["T1/jabber/jabber_mini#1"].outbound          # Robin (Elia) -> Alex (outside Elia)
    assert not by_id["T1/jabber/jabber_mini#0"].outbound      # Alex is not Elia: never outbound


@pytest.mark.dataset
def test_s1_loads_every_text_channel():
    if not (data_root() / "SYN-2027-S1_Winter_storm_icing").exists():
        pytest.skip("Elia dataset not in data/")
    msgs = load_scenario("S1")
    channels = {m.channel for m in msgs}
    assert {Channel.teams, Channel.whatsapp, Channel.email, Channel.call, Channel.transcript} <= channels
    assert all(m.sent_at.tzinfo is BRUSSELS for m in msgs)
    # every sender resolved through the roster; public posts and staff SMS broadcasts have no cell (11)
    assert all(m.sender_cell or m.source_class in (SourceClass.public, SourceClass.elia) for m in msgs)
    assert any(m.outbound for m in msgs)
