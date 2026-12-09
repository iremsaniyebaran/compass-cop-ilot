"""Reader for Microsoft Teams channel exports (one JSON file per channel).

Reference reader: copy this pattern for every new channel.
A reader only parses and normalises. No model calls, no interpretation.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    data = json.loads(path.read_text(encoding="utf-8"))
    channel_name = data.get("channel") or path.stem
    rel = path.relative_to(root).as_posix()
    out: list[Message] = []
    for n, m in enumerate(data.get("messages", [])):
        user = ((m.get("from") or {}).get("user") or {}).get("displayName") or "unknown"
        text = ((m.get("body") or {}).get("content") or "").strip()
        if not text:
            continue
        out.append(
            Message(
                id=f"{scenario}/teams/{path.stem}#{n}",
                scenario=scenario,
                channel=Channel.teams,
                sent_at=datetime.fromisoformat(m["createdDateTime"]),
                sender=user,
                conversation=channel_name,
                text=text,
                source_file=rel,
            )
        )
    return out
