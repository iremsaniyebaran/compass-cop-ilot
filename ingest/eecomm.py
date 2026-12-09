"""Reader for EECOMM crisis-tool exports (successive PDF snapshots, EECOMM_<ref>_vNN_HHMM.pdf).

Each cell overwrites its own section, so every version is a full snapshot:

    Status Open
    Updated <Weekday>, DD Month YYYY HH:MM:SS by <who>      (document)
    <Section heading>                                        e.g. Situation Report, Transmission or CCP
    Updated <Weekday>, DD Month YYYY HH:MM by <who>          (section)
    section text ...
    Attachments                                              (end)

A section becomes a message only when its text differs from the same section in the previous
version (sorted by file name), stamped with the section's own "Updated" time. If that stamp is not
later than the previous version's stamp for the section, the document time is used instead.
A section that disappears produces nothing. Readers only parse; no interpretation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pymupdf

from core.schema import Channel, Message, SourceClass
from ingest.common import brussels, is_label, rel

UPDATED = re.compile(
    r"^Updated\s+\w+,\s+(?P<day>\d{1,2} \w+ \d{4})\s+(?P<clock>\d{1,2}:\d{2})(?::\d{2})?\s+by\s+(?P<who>.+?)\s*$"
)
END = "Attachments"
DOCUMENT_STATUS = re.compile(r"^Status\b")


@dataclass
class Section:
    heading: str
    updated: datetime
    who: str
    text: str


def _when(m: re.Match) -> datetime:
    return brussels(datetime.strptime(f"{m['day']} {m['clock']}", "%d %B %Y %H:%M"))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse(path: Path) -> tuple[datetime | None, dict[str, Section]]:
    """Document time and sections of one snapshot."""
    with pymupdf.open(path) as doc:
        lines = [line.rstrip() for page in doc for line in page.get_text().splitlines()]
    doc_time: datetime | None = None
    sections: dict[str, Section] = {}
    current: Section | None = None
    body: list[str] = []

    def close() -> None:
        if current is not None:
            current.text = "\n".join(line for line in body if line.strip() and not is_label(line)).strip()
            sections[current.heading] = current

    for i, line in enumerate(lines):
        if line.strip() == END:
            break
        m = UPDATED.match(line.strip())
        if m:
            heading = lines[i - 1].strip() if i > 0 else ""
            if doc_time is None and DOCUMENT_STATUS.match(heading):
                doc_time = _when(m)
                continue
            if body and body[-1].strip() == heading:
                body.pop()                      # the heading line belongs to the new section
            close()
            current, body = Section(heading, _when(m), m["who"], ""), []
            continue
        if current is not None:
            body.append(line)
    close()
    return doc_time, sections


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    versions = sorted(path.parent.glob("*.pdf"))
    index = versions.index(path)
    doc_time, sections = parse(path)
    before: dict[str, Section] = parse(versions[index - 1])[1] if index > 0 else {}
    out: list[Message] = []
    for heading, sec in sections.items():
        old = before.get(heading)
        if not sec.text or (old is not None and _norm(old.text) == _norm(sec.text)):
            continue
        when = sec.updated
        if old is not None and when <= old.updated and doc_time is not None:
            when = doc_time                     # stale stamp on changed text: use the export time
        out.append(
            Message(
                id=f"{scenario}/eecomm/{path.stem}#{heading}",
                scenario=scenario,
                channel=Channel.eecomm,
                sent_at=when,
                sender=sec.who,
                sender_cell=heading.rsplit(" or ", 1)[1].strip() if " or " in heading else None,
                source_class=SourceClass.elia,  # Elia's own crisis tool
                conversation=f"EECOMM {heading}",
                text=sec.text,
                source_file=rel(path, root),
            )
        )
    return out
