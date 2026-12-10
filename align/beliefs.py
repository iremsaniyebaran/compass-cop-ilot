"""Who knows what (feature 18): per cell and critical fact, the value the cell last said or heard, and how well.

Critical facts: facts whose confirmed value changed at least once up to `at` (the ones people can be wrong
about), newest change first, at most MAX_FACTS. Cells: every cell that said or heard something about the fact,
and every cell on the fact's notify list (align/who_needs.needed_cells). Public senders without a cell are not
teams and are left out.

  level 0 unaware    said or heard nothing about the fact            -> grey (shown only if it needs to know)
  level 1 told       heard the value
  level 2 seen       heard it and wrote again in that conversation afterwards
  level 3 confirmed  said the value itself
  level 4 common     heard it in a briefing to every crisis cell
  colour             green when the value is the confirmed picture, amber when it is an older value
The value a cell holds is the last confirmed one it said or heard (or its own words); a weaker word heard
later does not replace it.
"""

from __future__ import annotations

from datetime import datetime

from align.who_needs import needed_cells
from core.assets import Grid
from core.conflict import _picture_claims, _strong
from core.context import Context
from core.parties import canonical_cell
from core.schema import Belief, Channel, Claim, ClaimKind, Level, SourceClass
from core.values import comparable, differs, matches

MAX_FACTS = 8


def critical_facts(ctx: Context, at: datetime) -> list[tuple[str, str, Claim]]:
    """(asset, attribute, first confirmed claim of the current value) for facts whose value changed, newest first."""
    history: dict[tuple[str, str], list[Claim]] = {}
    for c in _picture_claims(ctx, at):
        if _strong(c) and c.asset_id is not None and comparable(c.attribute, c.value, c.unit):
            history.setdefault((c.asset_id, c.attribute), []).append(c)
    out = []
    for (asset, attr), cs in history.items():
        values = []
        for c in cs:
            if not values or differs(attr, values[-1].value, values[-1].unit, c.value, c.unit):
                values.append(c)
        if len(values) >= 2:
            out.append((values[-1].recorded_at, asset, attr, values[-1]))   # who changed it to the current value
    out.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    return [(a, b, t) for _, a, b, t in out[:MAX_FACTS]]


def _team(ctx: Context, cell: str, mid: str) -> bool:
    m = ctx.messages.get(mid)
    return not (m is not None and m.source_class is SourceClass.public and not m.sender_cell and cell == ctx.sender_cell(mid))


def beliefs(ctx: Context, at: datetime, grid: Grid | None = None) -> list[Belief]:
    known = [c for c in ctx.known(at) if c.kind is not ClaimKind.question and c.asset_id is not None]
    out = []
    for asset, attr, truth in critical_facts(ctx, at):
        needed = needed_cells(truth, grid) | {ctx.sender_cell(truth)}
        heard: dict[str, list[tuple[Claim, bool]]] = {}                 # cell -> [(claim, said by the cell?)]
        for c in (x for x in known if (x.asset_id, x.attribute) == (asset, attr) and comparable(attr, x.value, x.unit)):
            said_by = ctx.sender_cell(c)
            if _team(ctx, said_by, c.message_id):
                heard.setdefault(said_by, []).append((c, True))
            for cell in ctx.recipient_cells(c.message_id):
                heard.setdefault(canonical_cell(cell), []).append((c, False))
        for cell in sorted(set(heard) | needed):
            rows = heard.get(cell, [])
            if not rows:
                out.append(Belief(cell=cell, asset_id=asset, attribute=attr, value="", level=Level.unaware,
                                  evidence_message_ids=[], as_of=at, current=False, needs_to_know=True))
                continue
            # a weaker word heard later (unconfirmed, a rumour) does not replace a confirmed value the cell knows
            strong = [(c, s) for c, s in rows if _strong(c) or s]
            last, _ = (strong or rows)[-1]
            same = [(c, s) for c, s in rows if matches(attr, c.value, c.unit, last.value, last.unit)]
            m = ctx.messages[last.message_id]
            if any(s for _, s in same):
                level = Level.confirmed
            elif m.channel is Channel.transcript:
                level = Level.common
            elif any(ctx.sender_cell(x.id) == cell and x.conversation == m.conversation and x.sent_at > m.sent_at
                     and x.sent_at <= at for x in ctx.messages.values()):
                level = Level.seen
            else:
                level = Level.told
            out.append(Belief(
                cell=cell, asset_id=asset, attribute=attr, value=last.value, level=level,
                evidence_message_ids=list(dict.fromkeys(c.message_id for c, _ in same[-2:])), as_of=last.recorded_at,
                current=matches(attr, last.value, last.unit, truth.value, truth.unit), needs_to_know=cell in needed,
            ))
    return out
