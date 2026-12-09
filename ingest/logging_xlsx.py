"""Reader for the crisis logging workbook (Crisis_Logging_*.xlsx).

Sheets
  ACTIES         action list: time, Action, Status, Who, Link to sheet
  <incident>     one sheet per incident: Time, Crisis cell, Status, Description of the actual state, Action
  Guideline, overview, Feedback   skipped: instructions, an untimed summary, and the post-crisis
                 debrief (reading the debrief into the replay would leak hindsight into the timeline)

Times come as clock objects, "15u50" (NL) or "15h12" (FR); the date comes from the scenario.
A row without a time continues the row above it. Hidden rows are read and their conversation
gets " (hidden)".

ACTIES status is the state at export (end of the crisis), not at the row's time. To keep replay
honest, an action becomes up to two messages:
  - "opened" at the row time, with the action text only;
  - its status, at the time written in it ("closed 17:41" -> 17:41), or, when the status carries
    no time ("closed", "ongoing", "prepared"), at the last time logged in the workbook.
"open" adds nothing to the opening message and gives no second message.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from pathlib import Path

import openpyxl

from core.schema import Channel, Message, SourceClass
from ingest.common import brussels, rel, scenario_date

SKIP = {"guideline", "overview", "feedback"}
CLOCK = re.compile(r"(\d{1,2})\s*[:hHuU.]\s*(\d{2})")


def _clock(value: object) -> time | None:
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, time):
        return value
    if isinstance(value, str):
        m = CLOCK.search(value)
        if m and int(m[1]) < 24 and int(m[2]) < 60:
            return time(int(m[1]), int(m[2]))
    return None


def _text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _get(row: tuple, col: dict[str, int], key: str) -> str:
    i = col.get(key)
    return _text(row[i]) if i is not None and i < len(row) else ""


def _columns(header: tuple) -> dict[str, int]:
    """Map known column names (lower-case prefix) to indexes."""
    names = {"time": "time", "action": "action", "status": "status", "who": "who",
             "crisis cell": "cell", "description": "description"}
    out = {}
    for i, h in enumerate(header):
        low = _text(h).lower()
        for prefix, key in names.items():
            if low.startswith(prefix) and key not in out:
                out[key] = i
    return out


def _message(scenario: str, mid: str, when: datetime, who: str, conversation: str, text: str,
             source: str) -> Message:
    return Message(
        id=mid,
        scenario=scenario,
        channel=Channel.logging,
        sent_at=when,
        sender=who or "logging",
        sender_cell=who or None,
        source_class=SourceClass.elia,          # the workbook is kept by Elia's crisis cells
        conversation=conversation,
        text=text,
        source_file=source,
    )


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    day: date = scenario_date(root)
    wb = openpyxl.load_workbook(path)
    base = rel(path, root)
    out: list[Message] = []
    pending_status: list[tuple[str, str, str, str, str]] = []   # untimed final statuses
    last_seen: datetime | None = None

    def at(t: time) -> datetime:
        nonlocal last_seen
        when = brussels(datetime.combine(day, t))
        last_seen = max(last_seen, when) if last_seen else when
        return when

    for ws in wb.worksheets:
        if ws.title.strip().lower() in SKIP:
            continue
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        col = _columns(rows[0])
        source = f"{base}#{ws.title}"
        acties = ws.title.strip().upper() == "ACTIES"
        previous: time | None = None
        for r, row in enumerate(rows[1:], start=2):
            t = _clock(row[col["time"]]) if "time" in col and col["time"] < len(row) else None
            t = t or previous
            if t is None:
                continue
            previous = t
            hidden = bool(ws.row_dimensions[r].hidden)
            conversation = ws.title + (" (hidden)" if hidden else "")
            mid = f"{scenario}/logging/{ws.title}#{r}"

            if acties:
                action, status, who = _get(row, col, "action"), _get(row, col, "status"), _get(row, col, "who")
                if not action:
                    continue
                out.append(_message(scenario, mid, at(t), who, conversation, action, source))
                low = status.lower()
                if not status or low == "open":
                    continue
                closed_at = _clock(status)
                if closed_at:
                    out.append(_message(scenario, f"{mid}/status", at(closed_at), who, conversation,
                                        f"{status}: {action}", source))
                else:
                    pending_status.append((f"{mid}/status", who, conversation, f"{status}: {action}", source))
            else:
                description, action, status = (_get(row, col, k) for k in ("description", "action", "status"))
                text = " | ".join(p for p in (
                    description,
                    f"action: {action}" if action else "",
                    f"status: {status}" if status else "",
                ) if p)
                if description or action:
                    out.append(_message(scenario, mid, at(t), _get(row, col, "cell"), conversation, text, source))

    for mid, who, conversation, text, source in pending_status:
        out.append(_message(scenario, mid, last_seen, who, f"{conversation} (final status)",
                            f"status at end of log, {text}", source))
    return out
