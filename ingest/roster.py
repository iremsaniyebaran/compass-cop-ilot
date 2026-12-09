"""Resolve sender names to role and crisis cell with roster_crisis_contacts.csv."""

from __future__ import annotations

import csv
from pathlib import Path

from core.schema import Message


def load(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return {row["name"].strip().lower(): row for row in csv.DictReader(f)}


def enrich(messages: list[Message], roster: dict[str, dict[str, str]]) -> list[Message]:
    out = []
    for m in messages:
        row = roster.get(m.sender.strip().lower())
        if row:
            m = m.model_copy(update={"sender_role": row.get("role"), "sender_cell": row.get("crisis_cell")})
        out.append(m)
    return out
