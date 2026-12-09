"""Feature 03: logging workbook and EECOMM readers.

The xlsx and PDF fixtures are generated here from team-written text (no Elia data, no binaries in git).
"""

from datetime import datetime, time
from pathlib import Path

import openpyxl
import pymupdf
import pytest

from core.schema import Channel, Message, SourceClass
from ingest import eecomm, logging_xlsx, roster
from ingest.common import BRUSSELS, data_root
from ingest.load import load_scenario

FIX = Path(__file__).parent / "fixtures"
LABEL = "[TEST FIXTURE - written by the team, not Elia data]"


def at(h: int, m: int) -> datetime:
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


def _scenario(tmp_path: Path) -> Path:
    sdir = tmp_path / "SYN-2027-T1_Mini"
    (sdir / "logging").mkdir(parents=True)
    (sdir / "eecomm").mkdir()
    (sdir / "README.md").write_text("# Test\nStarting situation (13:45, Tuesday 19 January 2027)\n", encoding="utf-8")
    return sdir


def _workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    wb.active.title = "Guideline"
    wb["Guideline"].append([LABEL])
    acties = wb.create_sheet("ACTIES")
    acties.append(["time", "Action", "Status", "Who", "Link to sheet"])
    acties.append([time(14, 2), "Ask weather service for hourly updates", "open", "CCP", None])
    acties.append(["15u20", "Send patrol to line X", "closed 15:40", "CCNO", None])
    acties.append([time(16, 0), "Prepare load-shedding plan", "prepared", "CCP", None])
    acties.append([time(16, 5), "Inform fire brigade line X earthed", "closed 16:01", "CCNO", None])
    incident = wb.create_sheet("Line X")
    incident.append(["Time", "Crisis cell", "Status", "Description of the actual state", "Action"])
    incident.append(["15h50", "CCNO", "open", "Line X tripped, reclosing failed", "send patrol"])
    incident.append([None, "CCNO", None, "Vehicle on fire under the line", None])         # inherits 15:50
    incident.append(["16u10", "CCI", "info", "Line X open, not earthed", None])
    incident.append([time(16, 30), "CC-Sud", "info", "Heaters still awaited", None])     # hidden below
    incident.row_dimensions[5].hidden = True
    wb.create_sheet("overview").append(["Asset/incident", "Expected recovery time"])
    wb.create_sheet("Feedback").append(["Feedback"])
    wb["Feedback"].append(["call to fire brigade not logged"])                         # hindsight: skipped
    wb.save(path)


def test_logging_workbook(tmp_path):
    sdir = _scenario(tmp_path)
    path = sdir / "logging" / "Crisis_Logging_T1.xlsx"
    _workbook(path)
    msgs = {m.id: m for m in logging_xlsx.read(path, "T1", sdir)}

    assert all(m.channel is Channel.logging and m.source_class is SourceClass.elia for m in msgs.values())
    assert not any("hindsight" in m.text or "not logged" in m.text for m in msgs.values())   # Feedback skipped
    assert not any(m.conversation and m.conversation.startswith(("overview", "Guideline")) for m in msgs.values())

    # ACTIES: the action at its own time without the final status; the status at its own time
    opened = msgs["T1/logging/ACTIES#3"]
    assert opened.sent_at == at(15, 20) and opened.text == "Send patrol to line X" and opened.sender_cell == "CCNO"
    closed = msgs["T1/logging/ACTIES#3/status"]
    assert closed.sent_at == at(15, 40) and closed.text == "closed 15:40: Send patrol to line X"
    assert "T1/logging/ACTIES#2/status" not in msgs                          # "open" adds nothing
    assert msgs["T1/logging/ACTIES#5/status"].sent_at == at(16, 1)            # closed before it was logged
    untimed = msgs["T1/logging/ACTIES#4/status"]
    assert untimed.sent_at == at(16, 30)                                      # last time in the workbook
    assert untimed.conversation == "ACTIES (final status)"
    assert untimed.text == "status at end of log, prepared: Prepare load-shedding plan"

    # incident sheet: NL/FR/clock times, inherited time, hidden row, source file points at the sheet
    assert msgs["T1/logging/Line X#2"].sent_at == at(15, 50)
    assert msgs["T1/logging/Line X#2"].text == "Line X tripped, reclosing failed | action: send patrol | status: open"
    assert msgs["T1/logging/Line X#3"].sent_at == at(15, 50)
    assert msgs["T1/logging/Line X#4"].sent_at == at(16, 10) and msgs["T1/logging/Line X#4"].sender == "CCI"
    hidden = msgs["T1/logging/Line X#5"]
    assert hidden.conversation == "Line X (hidden)" and hidden.sent_at == at(16, 30)
    assert hidden.source_file == "logging/Crisis_Logging_T1.xlsx#Line X"


def _pdf(path: Path, doc_time: str, sections: list[tuple[str, str, str]]) -> None:
    lines = ["Emergency Session - TEST", LABEL, "Reference TEST", "Status Open",
             f"Updated Tuesday, 19 January 2027 {doc_time}:00 by CCP secretary"]
    for heading, stamp, text in sections:
        lines += [heading, f"Updated Tuesday, 19 January 2027 {stamp} by CCP secretary", *text.split("\n")]
    lines += ["Attachments", "No attachments have been added."]
    doc = pymupdf.open()
    doc.new_page().insert_text(pymupdf.Point(40, 60), "\n".join(lines), fontsize=9)
    doc.save(path)
    doc.close()


def test_eecomm_emits_only_changed_sections(tmp_path):
    sdir = _scenario(tmp_path)
    v1, v2 = sdir / "eecomm" / "EECOMM_T1_v01_1420.pdf", sdir / "eecomm" / "EECOMM_T1_v02_1500.pdf"
    _pdf(v1, "14:20", [
        ("Situation Report", "14:20", "Storm over area X."),
        ("Transmission or CCP", "14:18", "Line X out.\nImports requested."),
        ("Infrastructure or CCI", "14:19", "Patrol sent."),
    ])
    _pdf(v2, "15:00", [
        ("Situation Report", "15:00", "Storm over area X."),                     # same text: no message
        ("Transmission or CCP", "14:58", "Line X back in service.\nImports requested."),
        ("Infrastructure or CCI", "14:19", "Patrol on site."),                  # changed, stale stamp
        ("Communication or CCC", "14:59", "Press line ready."),                  # new section
    ])
    first = eecomm.read(v1, "T1", sdir)
    assert [m.conversation for m in first] == [
        "EECOMM Situation Report", "EECOMM Transmission or CCP", "EECOMM Infrastructure or CCI"]
    assert first[1].text == "Line X out.\nImports requested." and first[1].sent_at == at(14, 18)
    assert not any("TEST FIXTURE" in m.text or "Attachments" in m.text for m in first)

    second = {m.conversation: m for m in eecomm.read(v2, "T1", sdir)}
    assert set(second) == {"EECOMM Transmission or CCP", "EECOMM Infrastructure or CCI", "EECOMM Communication or CCC"}
    assert second["EECOMM Transmission or CCP"].sent_at == at(14, 58)
    assert second["EECOMM Infrastructure or CCI"].sent_at == at(15, 0)       # export time, not the stale 14:19
    assert second["EECOMM Communication or CCC"].sender_cell == "CCC"
    assert second["EECOMM Transmission or CCP"].source_file == "eecomm/EECOMM_T1_v02_1500.pdf"


def _msg(sender: str, cell: str | None = None) -> Message:
    return Message(id=sender, scenario="T", channel=Channel.eecomm, sent_at=at(15, 0), sender=sender,
                   sender_cell=cell, text="x", source_file="x")


def test_roster_matches_a_unique_role_when_the_name_is_unknown():
    people = roster.load(FIX / "roster_mini.csv")
    by_role = roster.enrich([_msg("CCI lead (Infrastructure)")], people)[0]
    assert by_role.sender_cell == "CCI" and by_role.sender == "CCI lead (Infrastructure)"
    kept = roster.enrich([_msg("CCI lead (Infrastructure)", cell="CCP")], people)[0]
    assert kept.sender_cell == "CCP"                                           # reader's cell wins
    assert roster.enrich([_msg("Unknown role")], people)[0].sender_cell is None


@pytest.mark.dataset
def test_s1_loads_logging_and_eecomm():
    if not (data_root() / "SYN-2027-S1_Winter_storm_icing").exists():
        pytest.skip("Elia dataset not in data/")
    msgs = load_scenario("S1")
    logging = [m for m in msgs if m.channel is Channel.logging]
    assert any(m.conversation.startswith("ACTIES") for m in logging)
    assert any(m.conversation.endswith("(hidden)") for m in logging)
    assert any(m.channel is Channel.eecomm for m in msgs)
    assert all(m.sender_cell or m.source_class in (SourceClass.public, SourceClass.elia) for m in msgs)
