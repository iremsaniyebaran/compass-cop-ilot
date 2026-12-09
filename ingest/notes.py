"""Reader for notes (notes/*.txt): whiteboard photos, post-it exports.

    <label line>
    <title> — YYYY-MM-DD HH:MM — <Name>
    <blank>
    lines of the note

Sender = the person who wrote or exported it (resolved through the roster). Internal, never outbound.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message
from ingest.common import brussels, is_label, rel

HEADER = re.compile(r"^(?P<title>.+?)\s+\S\s+(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s+\S\s+(?P<name>.+)$")


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not is_label(line)]
    for i, line in enumerate(lines):
        h = HEADER.match(line.strip())
        if h:
            text = "\n".join(lines[i + 1:]).strip()
            if not text:
                return []
            return [Message(
                id=f"{scenario}/note/{path.stem}#0", scenario=scenario, channel=Channel.note,
                sent_at=brussels(datetime.fromisoformat(h["ts"])), sender=h["name"].strip(),
                conversation=h["title"].strip(), text=text, source_file=rel(path, root),
            )]
    return []
