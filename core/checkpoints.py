"""Incident checkpoints: "which stage is the team at?" (mentor, 9 Dec).

Deterministic rules, no model:
  - progress: which steps are passed, which is next
  - lagging notifications: a step passed but a party that must know was not told in time
    (E40: earthed 16:57, fire brigade told 17:41)
  - permissions: who may confirm a step, who may add or approve checkpoints.
    AI may only create drafts; a draft never counts until a human approves it.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from core.schema import Actor, CheckpointDef, CheckpointList, Incident, ListStatus, RoleLevel

CONFIG = Path(__file__).resolve().parent.parent / "config" / "checkpoints.json"


@lru_cache
def library() -> dict[str, CheckpointList]:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    return {d["incident_type"]: CheckpointList(**d) for d in cfg["lists"]}


def active_steps(incident: Incident) -> list[CheckpointDef]:
    """Only human-approved steps count."""
    return [s for s in incident.checklist.steps if s.approved]


def progress(incident: Incident) -> tuple[list[str], str | None]:
    state = {s.step_id: s for s in incident.steps}
    passed = [d.id for d in active_steps(incident) if state.get(d.id) and state[d.id].passed_at]
    nxt = next((d.id for d in active_steps(incident) if d.id not in passed), None)
    return passed, nxt


def lagging_notifications(incident: Incident, now: datetime) -> list[tuple[str, str, int]]:
    """(step_id, party, minutes late) for parties not told within notify_within_min."""
    state = {s.step_id: s for s in incident.steps}
    out = []
    for d in active_steps(incident):
        s = state.get(d.id)
        if not s or not s.passed_at:
            continue
        for party in d.notify:
            minutes = d.notify_deadlines.get(party, d.notify_within_min)
            if minutes is None:
                continue
            deadline = s.passed_at + timedelta(minutes=minutes)
            told = s.notified.get(party)
            if (told is None and now > deadline) or (told is not None and told > deadline):
                late_until = told or now
                out.append((d.id, party, int((late_until - s.passed_at).total_seconds() // 60)))
    return out


def can_confirm(step: CheckpointDef, cell: str) -> bool:
    return cell in step.confirmed_by_cells


def add_step(checklist: CheckpointList, step: CheckpointDef, actor: Actor, level: RoleLevel | None) -> CheckpointList:
    """Field operators (level 1+) and admins may add steps; AI only adds unapproved drafts."""
    if actor is Actor.ai:
        step = step.model_copy(update={"created_by": Actor.ai, "approved": False, "created_by_level": None})
    else:
        if level is None:
            raise PermissionError("a human author needs a role level")
        step = step.model_copy(update={"created_by": Actor.human, "created_by_level": level, "approved": True})
    return checklist.model_copy(update={"steps": [*checklist.steps, step]})


def approve_step(checklist: CheckpointList, step_id: str, level: RoleLevel, approver: str) -> CheckpointList:
    """Turning an AI draft into a real step needs a human; library changes need an admin."""
    if level < RoleLevel.field:
        raise PermissionError("unknown role")
    steps = [s.model_copy(update={"approved": True}) if s.id == step_id else s for s in checklist.steps]
    return checklist.model_copy(update={"steps": steps, "approved_by": approver})


def save_to_library(checklist: CheckpointList, level: RoleLevel, approver: str) -> CheckpointList:
    if level < RoleLevel.admin:
        raise PermissionError("only an admin may save a checkpoint list to the library")
    if any(not s.approved for s in checklist.steps):
        raise ValueError("unapproved (AI draft) steps cannot go into the library")
    return checklist.model_copy(update={"status": ListStatus.library, "approved_by": approver})
