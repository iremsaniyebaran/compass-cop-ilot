"""Feature 11: press, social, form and note readers on team-written fixtures (built in tmp_path).

No Elia text: every file below is invented for the test; .docx files are generated, not stored.
"""

from datetime import datetime

import docx
import pytest

from core.context import Context
from core.schema import Channel, Message, SourceClass
from ingest import forms, notes, press, social
from ingest.common import BRUSSELS
from ingest.load import mark_outbound

LABEL = "[TEST FIXTURE – NOT REAL]"
PEOPLE = {
    "nina note": {"crisis_cell": "CCI", "organisation": "Elia", "role": "CCI secretary"},
    "nccn duty officer": {"crisis_cell": "NCCN", "organisation": "NCCN", "role": "Duty officer"},
}


@pytest.fixture
def sdir(tmp_path):
    (tmp_path / "README.md").write_text("Test day: Tuesday 19 January 2027\n", encoding="utf-8")
    for d in ("press", "social", "forms", "notes"):
        (tmp_path / d).mkdir()
    return tmp_path


def _docx(path, paragraphs, table=None):
    d = docx.Document()
    for style, text in paragraphs:
        d.add_paragraph(text, style=style)
    if table:
        t = d.add_table(rows=0, cols=2)
        for k, v in table:
            row = t.add_row().cells
            row[0].text, row[1].text = k, v
    d.save(str(path))


def at(h, m):
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


def test_press_release_published_and_draft(sdir):
    for kind in ("published", "draft"):
        _docx(sdir / "press" / f"1500_{kind}_Test_release.docx", [
            ("Normal", LABEL), ("Normal", "PRESS RELEASE"), ("Normal", "Elia (synthetic) — 19/01/2027 15:00"),
            ("Normal", "Language: FR"), ("Heading 1", "Test: la ligne 380.901 hors service"),
            ("Normal", "La ligne 380.901 est hors service."), ("Normal", LABEL),
        ])
    [pub] = press.read(sdir / "press" / "1500_published_Test_release.docx", "S1", sdir)
    [draft] = press.read(sdir / "press" / "1500_draft_Test_release.docx", "S1", sdir)
    assert pub.sent_at == at(15, 0) and pub.lang == "fr" and pub.channel is Channel.press
    assert pub.text.startswith("Test: la ligne 380.901") and LABEL not in pub.text
    assert pub.outbound and pub.sender_cell == "CCC" and pub.source_class is SourceClass.elia
    assert not draft.outbound and draft.conversation == "draft"
    ctx = Context.build([pub, draft], [], {})
    assert ctx.is_external_text(pub) and ctx.is_external_text(draft)        # rule 24: never shapes the picture


def test_news_article_late_update_is_its_own_message(sdir):
    (sdir / "press" / "1600_news_Test_Gazette.html").write_text(
        '<!DOCTYPE html><html lang="nl"><head><title>x</title></head><body>'
        f"<div>{LABEL} – fictional news outlet</div><header><h3>Test Gazette</h3><h1>Lijn valt op weg</h1>"
        '<time datetime="2027-01-19T16:00:00+01:00">19/01/2027 16:00</time><p><em>Updated: 17:10</em></p></header>'
        "<article><p>Een lijn ligt op de weg.</p><p>Update 17u10: de lijn is geaard.</p></article></body></html>",
        encoding="utf-8")
    first, update = press.read(sdir / "press" / "1600_news_Test_Gazette.html", "S1", sdir)
    assert first.sent_at == at(16, 0) and "geaard" not in first.text and first.text.startswith("Lijn valt op weg")
    assert update.sent_at == at(17, 10) and "geaard" in update.text
    assert first.source_class is SourceClass.public and first.sender == "Test Gazette" and first.lang == "nl"


def test_social_posts_and_sms_broadcast(sdir):
    (sdir / "social" / "social_media_export.csv").write_text(
        "timestamp,platform,account,lang,text,label\n"
        f"2027-01-19T15:05:00+01:00,X,@Elia_test,en,Line 380.901 is out.,{LABEL}\n"
        f"2027-01-19T15:10:00+01:00,X,@someone_test,nl,Is de lijn uit?,{LABEL}\n", encoding="utf-8")
    (sdir / "social" / "sms_broadcast_log.csv").write_text(
        "timestamp,system,audience,lang,text,label\n"
        f"2027-01-19T14:00:00+01:00,TestSMS,All crisis staff,en,Crisis cells active.,{LABEL}\n", encoding="utf-8")
    elia, citizen = social.read(sdir / "social" / "social_media_export.csv", "S1", sdir)
    [sms] = social.read(sdir / "social" / "sms_broadcast_log.csv", "S1", sdir)
    assert elia.outbound and elia.source_class is SourceClass.elia and elia.sender_cell == "CCC"
    assert not citizen.outbound and citizen.source_class is SourceClass.public
    assert sms.source_class is SourceClass.elia and not sms.outbound and sms.conversation == "All crisis staff"


def test_forms_from_elia_and_from_nccn(sdir):
    _docx(sdir / "forms" / "1655_Notification_form_test.docx", [("Normal", LABEL), ("Heading 1", "Notification form test")],
          [("Organisation", "Elia (TSO) — test"), ("Time of notification", "16:55"), ("Customers affected", "approx. 1,000")])
    _docx(sdir / "forms" / "1745_NCCN_alert_test.docx", [("Normal", LABEL), ("Heading 1", "NCCN alert test")],
          [("Issuer", "NCCN"), ("Time", "17:48 (publication)"), ("Message", "Limit use")])
    [mine] = forms.read(sdir / "forms" / "1655_Notification_form_test.docx", "S1", sdir)
    [theirs] = forms.read(sdir / "forms" / "1745_NCCN_alert_test.docx", "S1", sdir)
    assert mine.sent_at == at(16, 55) and mine.outbound and mine.source_class is SourceClass.elia
    assert "Customers affected: approx. 1,000" in mine.text and mine.recipients == ["NCCN duty officer"]
    assert theirs.sent_at == at(17, 48) and theirs.source_class is SourceClass.authority and not theirs.outbound
    assert mark_outbound([mine], PEOPLE)[0].outbound                         # reader's flag survives the loader


def test_note_header_and_sender(sdir):
    (sdir / "notes" / "1650_test_whiteboard.txt").write_text(
        f"{LABEL}\nWhiteboard CCI — 2027-01-19 16:50 — Nina Note\n\n380.901: earthed?\n{LABEL}\n", encoding="utf-8")
    [m] = notes.read(sdir / "notes" / "1650_test_whiteboard.txt", "S1", sdir)
    assert isinstance(m, Message) and m.sent_at == at(16, 50) and m.sender == "Nina Note"
    assert m.text == "380.901: earthed?" and m.conversation == "Whiteboard CCI" and not m.outbound
