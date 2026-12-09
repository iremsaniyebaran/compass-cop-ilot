"""Reader for Cisco Jabber persistent chat exports (backup channel when Teams is down).

    # Cisco Jabber persistent chat export - room: <room> - <label>
    [YYYY-MM-DD HH:MM:SS] <Sender Name> text
    continuation line (no timestamp)

Recipients are the other people seen writing in the same room.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message
from ingest.common import brussels, is_label, rel

LINE = re.compile(r"^\[(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] <(?P<sender>[^>]+)> ?(?P<text>.*)$")
ROOM = re.compile(r"room:\s*(?P<room>.+?)\s*(?: - \[|$)")


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    room = path.stem
    items: list[tuple[datetime, str, list[str]]] = []
    current: list[str] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            r = ROOM.search(line)
            if r:
                room = r["room"]
            continue
        m = LINE.match(line)
        if m:
            current = [m["text"]]
            items.append((brussels(datetime.fromisoformat(m["ts"])), m["sender"].strip(), current))
        elif current is not None and line.strip() and not is_label(line):
            current.append(line)

    participants = sorted({sender for _, sender, _ in items})
    out: list[Message] = []
    for n, (when, sender, lines) in enumerate(items):
        text = "\n".join(lines).strip()
        if not text:
            continue
        out.append(
            Message(
                id=f"{scenario}/jabber/{path.stem}#{n}",
                scenario=scenario,
                channel=Channel.jabber,
                sent_at=when,
                sender=sender,
                recipients=[p for p in participants if p != sender],
                conversation=room,
                text=text,
                source_file=rel(path, root),
            )
        )
    return out
