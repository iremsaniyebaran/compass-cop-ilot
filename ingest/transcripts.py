"""Reader for speech-to-text transcripts of briefing rounds (one .txt per briefing).

    AUTOMATIC TRANSCRIPT (speech-to-text, unedited) — <room> — YYYY-MM-DD HH:MM
    [HH:MM:SS] Speaker Name: text

Each spoken turn is one message. Everyone in the room heard it, so the recipient is the room
(a briefing is a public announcement for that room). Figures may be spelled out in words.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message
from ingest.common import brussels, is_label, rel

DASH = re.compile(r"\s+[—–]\s+")
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
TURN = re.compile(r"^\[(?P<t>\d{2}:\d{2}:\d{2})\] (?P<speaker>[^:]{1,80}): (?P<text>.*)$")


def _header(line: str) -> tuple[str, datetime] | None:
    """'AUTOMATIC TRANSCRIPT (...) — <room> — 2027-01-19 17:00' -> (room, start)."""
    parts = DASH.split(line.strip())
    if "TRANSCRIPT" not in line.upper() or len(parts) < 3 or not STAMP.match(parts[-1]):
        return None
    return parts[-2].strip(), datetime.fromisoformat(parts[-1])


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    room, start = "Main crisis room", None
    turns: list[tuple[datetime, str, list[str]]] = []
    current: list[str] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        h = _header(line) if start is None else None
        if h:
            room, start = h
            continue
        t = TURN.match(line)
        if t and start is not None:
            hh, mm, ss = (int(x) for x in t["t"].split(":"))
            current = [t["text"]]
            turns.append((brussels(start.replace(hour=hh, minute=mm, second=ss)), t["speaker"].strip(), current))
        elif current is not None and line.strip() and not is_label(line):
            current.append(line)

    briefing = f"{room} briefing {start:%H:%M}" if start else room
    out: list[Message] = []
    for n, (when, speaker, lines) in enumerate(turns):
        text = "\n".join(lines).strip()
        if not text:
            continue
        out.append(
            Message(
                id=f"{scenario}/transcript/{path.stem}#{n}",
                scenario=scenario,
                channel=Channel.transcript,
                sent_at=when,
                sender=speaker,
                recipients=[room],
                conversation=briefing,
                text=text,
                source_file=rel(path, root),
            )
        )
    return out
