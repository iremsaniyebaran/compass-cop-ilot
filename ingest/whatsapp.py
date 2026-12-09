"""Reader for WhatsApp group exports (Android format, one .txt per group).

    DD/MM/YYYY, HH:MM - Sender Name: text
    DD/MM/YYYY, HH:MM - system line without a sender (group created, encryption notice)
    continuation line of a multi-line message (no timestamp)

Recipients are the other people seen writing in the same group (an export has no member list).
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message
from ingest.common import brussels, is_label, rel

LINE = re.compile(r"^(?P<date>\d{2}/\d{2}/\d{4}), (?P<time>\d{2}:\d{2}) - (?P<rest>.*)$")
SENDER = re.compile(r"^(?P<sender>[^:]{1,80}): (?P<text>.*)$")
PREFIX = "WhatsApp Chat - "


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    group = path.stem.removeprefix(PREFIX)
    items: list[tuple[datetime, str, list[str]]] = []
    current: list[str] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if m:
            s = SENDER.match(m["rest"])
            if not s:                      # system line: group created, encryption notice
                current = None
                continue
            when = brussels(datetime.strptime(f"{m['date']} {m['time']}", "%d/%m/%Y %H:%M"))
            current = [s["text"]]
            items.append((when, s["sender"].strip(), current))
        elif current is not None and not is_label(line):
            current.append(line)

    participants = sorted({sender for _, sender, _ in items})
    out: list[Message] = []
    for n, (when, sender, lines) in enumerate(items):
        text = "\n".join(lines).strip()
        if not text:
            continue
        out.append(
            Message(
                id=f"{scenario}/whatsapp/{path.stem}#{n}",
                scenario=scenario,
                channel=Channel.whatsapp,
                sent_at=when,
                sender=sender,
                recipients=[p for p in participants if p != sender],
                conversation=group,
                text=text,
                source_file=rel(path, root),
            )
        )
    return out
