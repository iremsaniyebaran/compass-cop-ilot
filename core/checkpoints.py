"""Incident checkpoints: "which stage is the team at?" (mentor, 9 Dec).

Deterministic rules, no model:
  - progress: which steps are passed, which is next
  - lagging notifications: a step passed but a party that must know was not told in time
    (E40: earthed 16:57, fire brigade told 17:41)
  - permissions: who may confirm a step, who may add or approve checkpoints.
    AI and field/cell users may only create drafts; a draft never counts until an admin approves it.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from core.parties import canonical_cell, field_region
from core.schema import (
    Actor,
    CheckpointDef,
    CheckpointList,
    Incident,
    ListStatus,
    RoleLevel,
)

CONFIG = Path(__file__).resolve().parent.parent / "config" / "checkpoints.json"


@lru_cache
def library() -> dict[str, CheckpointList]:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    return {d["incident_type"]: CheckpointList(**d) for d in cfg["lists"]}


def active_steps(incident: Incident) -> list[CheckpointDef]:
    """Only human-approved steps count."""
    return [s for s in incident.checklist.steps if s.approved]


def _known_at(t: datetime | None, now: datetime | None) -> datetime | None:
    """A time only counts once it has happened: replay at `now` must not see the future."""
    if t is None or (now is not None and t > now):
        return None
    return t


def progress(incident: Incident, now: datetime | None = None) -> tuple[list[str], str | None]:
    """Passed steps and the next one. With `now`, only steps passed by then count (replay)."""
    state = {s.step_id: s for s in incident.steps}
    passed = [
        d.id for d in active_steps(incident)
        if d.id in state and _known_at(state[d.id].passed_at, now)
    ]
    nxt = next((d.id for d in active_steps(incident) if d.id not in passed), None)
    return passed, nxt


def lagging_notifications(incident: Incident, now: datetime) -> list[tuple[str, str, int]]:
    """(step_id, party, minutes late) for parties not told within notify_within_min.

    Bi-temporal: a step passed or a party told after `now` is not known yet at `now`.
    While a party is still waiting, the delay runs up to `now`; once told, it stops at that time.
    """
    state = {s.step_id: s for s in incident.steps}
    out = []
    for d in active_steps(incident):
        s = state.get(d.id)
        passed_at = _known_at(s.passed_at, now) if s else None
        if passed_at is None:
            continue
        for party in d.notify:
            minutes = d.notify_deadlines.get(party, d.notify_within_min)
            if minutes is None:
                continue
            deadline = passed_at + timedelta(minutes=minutes)
            told = _known_at(s.notified.get(party), now)
            if (told is None and now > deadline) or (told is not None and told > deadline):
                late_until = told or now
                out.append((d.id, party, int((late_until - passed_at).total_seconds() // 60)))
    return out


def can_confirm(step: CheckpointDef, cell: str) -> bool:
    """Cell names are compared after alias resolution (config/parties.json), e.g. CISO -> Cyber cell.
    A field team may confirm what its regional cell may confirm (Field North -> CCNO): it is the team on site."""
    allowed = {canonical_cell(c) for c in step.confirmed_by_cells}
    return canonical_cell(cell) in allowed or field_region(cell) in allowed


def add_step(checklist: CheckpointList, step: CheckpointDef, actor: Actor, level: RoleLevel | None) -> CheckpointList:
    """Anyone with a role may add a step to an incident list; only an admin's step counts at once.

    AI steps and steps added by field (level 1) or cell (level 2) users are drafts until an admin
    approves them (systemPatterns.md, permissions table: approve_step needs level 3).
    """
    if actor is Actor.ai:
        step = step.model_copy(update={
            "created_by": Actor.ai, "approved": False, "created_by_level": None,
            "approved_by": None, "approved_at": None,
        })
    else:
        if level is None:
            raise PermissionError("a human author needs a role level")
        step = step.model_copy(update={
            "created_by": Actor.human, "created_by_level": level, "approved": level >= RoleLevel.admin,
            "approved_by": None, "approved_at": None,
        })
    return checklist.model_copy(update={"steps": [*checklist.steps, step]})


def approve_step(
    checklist: CheckpointList, step_id: str, level: RoleLevel, approver: str, at: datetime | None = None,
) -> CheckpointList:
    """Turning a draft (from AI or the field) into a real step needs an admin.

    Every approval is recorded on the step itself: who and when (EU AI Act Art. 12, record-keeping).
    """
    if level < RoleLevel.admin:
        raise PermissionError("only an admin may approve a draft checkpoint step")
    if step_id not in {s.id for s in checklist.steps}:
        raise KeyError(f"no step '{step_id}' in this list")
    steps = [
        s.model_copy(update={"approved": True, "approved_by": approver, "approved_at": at}) if s.id == step_id else s
        for s in checklist.steps
    ]
    return checklist.model_copy(update={"steps": steps})


def save_to_library(checklist: CheckpointList, level: RoleLevel, approver: str) -> CheckpointList:
    if level < RoleLevel.admin:
        raise PermissionError("only an admin may save a checkpoint list to the library")
    if any(not s.approved for s in checklist.steps):
        raise ValueError("unapproved (AI draft) steps cannot go into the library")
    return checklist.model_copy(update={"status": ListStatus.library, "approved_by": approver})
