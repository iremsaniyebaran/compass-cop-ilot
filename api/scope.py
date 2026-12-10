"""Who may read what (docs/security.md -> S1.2): role x data, decided on the server.

| Data                                         | no session | field (1)              | cell (2) | admin (3) |
|----------------------------------------------|------------|------------------------|----------|-----------|
| health, sign-in mode                         | yes        | yes                    | yes      | yes       |
| scenarios, checkpoint library, grid, geo, scorecard | 401  | yes                    | yes      | yes       |
| snapshot, replay                             | 401        | own region only        | all      | all       |
| a source message                             | 401        | own region, contact details masked | all | all |
| fewest messages, "I just walked in"          | 401        | 403                    | all      | all       |

"Own region" for a field team is the regional cell it works for (config/parties.json field_teams:
Field North -> CCNO) and the assets in that cell's region (config/regions.json elia_cell). A field team
sees the incidents, assets, alerts, questions, decisions and promises of its region; external
statements and press checks are cell work and are left out. It may open a source message only if the
message is behind something it sees, or was sent by or to its own team or regional cell.
Deterministic: the same rules for the API, the replay stream and the tests.
"""

from __future__ import annotations

from align.alerts import region_cells
from align.approvals import Actor
from core import pii
from core.assets import Grid
from core.parties import canonical_cell, field_region
from core.schema import Message, RoleLevel, Snapshot


def needs_cell_level(actor: Actor) -> None:
    if actor.level < RoleLevel.cell:
        raise PermissionError("read")


def _cells(actor: Actor) -> set[str]:
    return {c for c in (actor.cell, field_region(actor.cell)) if c}


def _own_assets(snap: Snapshot, actor: Actor, grid: Grid | None) -> set[str]:
    cells = _cells(actor)
    own = {aid for aid, cell in region_cells(grid).items() if cell in cells}
    for i in snap.incidents:
        if i.owner_cell in cells:
            own.update(i.asset_ids)
    return own


def scope_snapshot(snap: Snapshot, actor: Actor, grid: Grid | None) -> Snapshot:
    """The picture this person may see. Cells and crisis management see everything."""
    if actor.level >= RoleLevel.cell:
        return snap
    cells = _cells(actor)
    own = _own_assets(snap, actor, grid)

    def mentions_own(*texts: str | None) -> bool:
        return any(aid in t for t in texts if t for aid in own)

    return snap.model_copy(update={
        "assets": [a for a in snap.assets if a.asset_id in own],
        "incidents": [i for i in snap.incidents if i.owner_cell in cells],
        "alerts": [a for a in snap.alerts
                   if canonical_cell(a.who_should_act or "") in cells or mentions_own(a.title, a.what_changed)],
        "beliefs": [b for b in snap.beliefs if b.asset_id in own],
        "obligations": [o for o in snap.obligations if o.owner_cell in cells],
        "mismatches": [],
        "questions": [q for q in snap.questions
                      if q.asset_id in own or q.can_answer in cells or cells & set(q.asked_by)],
        "decisions": [d for d in snap.decisions if d.owner_cell in cells],
    })


def visible_message_ids(snap: Snapshot) -> set[str]:
    """Every source message behind something in this (already scoped) picture."""
    ids: set[str] = set()
    for a in snap.assets:
        ids.update(c.rsplit("/", 1)[0] for c in (*a.supporting_claim_ids, *a.conflicting_claim_ids))
    for al in snap.alerts:
        ids.update(al.evidence_message_ids)
    for i in snap.incidents:
        for s in i.steps:
            ids.update(s.evidence_message_ids)
    for b in snap.beliefs:
        ids.update(b.evidence_message_ids)
    for o in snap.obligations:
        ids.update(x for x in (o.message_id, o.answer_message_id) if x)
    ids.update(d.message_id for d in snap.decisions)
    return ids


def may_read_message(m: Message, actor: Actor, scoped: Snapshot) -> bool:
    if actor.level >= RoleLevel.cell:
        return True
    cells = _cells(actor)
    if m.sender_cell and canonical_cell(m.sender_cell) in cells:
        return True
    if cells & {canonical_cell(r) for r in m.recipients}:
        return True
    return m.id in visible_message_ids(scoped)


def scope_message(m: Message, actor: Actor) -> Message:
    """A field team does not need phone numbers and e-mail addresses: they are masked."""
    if actor.level >= RoleLevel.cell:
        return m
    return m.model_copy(update={"text": pii.mask(m.text) or "", "sender": pii.mask(m.sender) or "",
                                "recipients": [pii.mask(r) or "" for r in m.recipients]})
