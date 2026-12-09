"""Resolve sender names to role, crisis cell, organisation and source class.

Uses roster_crisis_contacts.csv and config/sources.json.
"""

from __future__ import annotations

import csv
from pathlib import Path

from core.schema import Message
from core.sources import classify


def load(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return {row["name"].strip().lower(): row for row in csv.DictReader(f)}


def enrich(messages: list[Message], roster: dict[str, dict[str, str]]) -> list[Message]:
    out = []
    for m in messages:
        row = roster.get(m.sender.strip().lower())
        if row:
            org = row.get("organisation")
            m = m.model_copy(
                update={
                    "sender_role": row.get("role"),
                    "sender_cell": row.get("crisis_cell"),
                    "sender_org": org,
                    "source_class": classify(org, row.get("role")),
                }
            )
        out.append(m)
    return out
