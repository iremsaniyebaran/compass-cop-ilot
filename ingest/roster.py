"""Resolve sender names to role, crisis cell, organisation and source class.

Uses roster_crisis_contacts.csv and config/sources.json.
A sender is matched by name; if the name is unknown and the reader left the cell empty, a sender
written as a role ("CCP secretary", "Crisis Manager" in EECOMM) is matched by role, but only when
exactly one roster row has that role.
"""

from __future__ import annotations

import csv
from pathlib import Path

from core.schema import Message
from core.sources import classify


def load(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return {row["name"].strip().lower(): row for row in csv.DictReader(f)}


def _by_role(roster: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    seen: dict[str, list[dict[str, str]]] = {}
    for row in roster.values():
        seen.setdefault((row.get("role") or "").strip().lower(), []).append(row)
    return {role: rows[0] for role, rows in seen.items() if role and len(rows) == 1}


def enrich(messages: list[Message], roster: dict[str, dict[str, str]]) -> list[Message]:
    roles = _by_role(roster)
    out = []
    for m in messages:
        key = m.sender.strip().lower()
        row = roster.get(key) or (roles.get(key) if m.sender_cell is None else None)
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
