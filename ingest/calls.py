"""Reader for call notes written by secretaries during phone calls (one .txt per call).

    CALL NOTE  —  YYYY-MM-DD HH:MM
    From: Name (role, organisation)
    To:   Name (role, organisation)
    Medium: phone
    Logged by: Name
    ------------------------------------------------------------
    note text (one or more lines)

The note is the secretary's summary of both sides of the call; sender is the caller.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message
from ingest.common import brussels, is_label, rel

TITLE = re.compile(r"CALL NOTE\s*\S\s*(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2})")
FIELD = re.compile(r"^(?P<key>From|To|Medium|Logged by):\s*(?P<value>.*)$")


def _name(value: str) -> str:
    """'Lt. A. Person (Officer on duty, Fire zone (dispatch))' -> 'Lt. A. Person'."""
    return value.split(" (", 1)[0].strip()


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    lines = path.read_text(encoding="utf-8").splitlines()
    when, fields, body_from = None, {}, None
    for i, line in enumerate(lines):
        t = TITLE.search(line)
        if t:
            when = brussels(datetime.fromisoformat(t["ts"]))
            continue
        f = FIELD.match(line)
        if f and body_from is None:
            fields[f["key"]] = f["value"].strip()
            continue
        if line.strip() and set(line.strip()) == {"-"}:
            body_from = i + 1
            break
    if when is None or body_from is None or "From" not in fields:
        return []
    text = "\n".join(line for line in lines[body_from:] if not is_label(line)).strip()
    if not text:
        return []
    return [
        Message(
            id=f"{scenario}/call/{path.stem}#0",
            scenario=scenario,
            channel=Channel.call,
            sent_at=when,
            sender=_name(fields["From"]),
            recipients=[_name(fields["To"])] if fields.get("To") else [],
            conversation=fields.get("Medium") or "phone",
            text=text,
            source_file=rel(path, root),
        )
    ]
