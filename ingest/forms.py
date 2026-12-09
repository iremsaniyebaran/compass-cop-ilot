"""Reader for NCCN forms (forms/*.docx): a heading and a two-column table "field | value".

Issuer: the "Organisation" or "Issuer" row. Elia's own notification form goes to the NCCN duty officer
(outbound, cell CCC: the "Contact" row of the form); a form issued by the NCCN is the authority speaking.
Time: the "Time" / "Time of notification" row (first HH:MM), else the file name HHMM_.
"""

from __future__ import annotations

import re
from datetime import datetime, time
from pathlib import Path

import docx

from core.schema import Channel, Message, SourceClass
from core.sources import classify
from ingest.common import brussels, is_label, rel, scenario_date

CLOCK = re.compile(r"(?P<h>\d{1,2})[:h](?P<m>\d{2})")
NCCN_DESK = "NCCN duty officer"


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    doc = docx.Document(str(path))
    title = next((p.text.strip() for p in doc.paragraphs
                  if p.text.strip() and not is_label(p.text) and p.style is not None
                  and p.style.name.startswith("Heading")), path.stem)
    fields: dict[str, str] = {}
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if len(cells) >= 2 and cells[0]:
                fields[cells[0]] = cells[1]
    clock = next((CLOCK.search(v) for k, v in fields.items() if k.lower().startswith("time") and CLOCK.search(v)),
                 None) or (CLOCK.match(f"{path.stem[:2]}:{path.stem[2:4]}") if path.stem[:4].isdigit() else None)
    if clock is None or not fields:
        return []
    when = brussels(datetime.combine(scenario_date(root), time(int(clock["h"]), int(clock["m"]))))
    issuer = fields.get("Organisation") or fields.get("Issuer") or ""
    cls = classify(issuer, None)
    elia = cls is SourceClass.elia
    text = "\n".join([title, *(f"{k}: {v}" for k, v in fields.items())])
    return [Message(
        id=f"{scenario}/form/{path.stem}#0", scenario=scenario, channel=Channel.form, sent_at=when,
        sender="Elia crisis desk" if elia else (NCCN_DESK if "nccn" in issuer.lower() else issuer or path.stem),
        sender_cell="CCC" if elia else None, sender_org="Elia" if elia else (issuer or None), source_class=cls,
        recipients=[NCCN_DESK] if elia else ["public"], conversation=title, text=text,
        source_file=rel(path, root), outbound=elia,
    )]
