"""What outside parties asked of Elia and are waiting for (feature 08). Rules only.

  question  a partner or authority asked something (an extracted Question on a message they sent).
            It is answered by the first later Elia message that reaches them and carries a fact about the
            same asset (and the same attribute, when the question names one). The E40 fire brigade asked
            at 16:12 and 17:18; it was answered at 17:41.
  cadence   an outside party asked for updates at a rhythm (config/freshness.json cadence_requests, e.g.
            FOD Economie every 30 min). Counted from Elia's first message to that party; each gap longer
            than the rhythm is an overdue obligation until the next message.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from core.context import Context
from core.parties import canonical_cell
from core.schema import Obligation, Question, SourceClass

ROOT = Path(__file__).resolve().parent.parent
OUTSIDE = (SourceClass.authority, SourceClass.partner, SourceClass.world)


@lru_cache
def _config() -> dict:
    return json.loads((ROOT / "config" / "obligations.json").read_text(encoding="utf-8"))


@lru_cache
def cadences() -> dict[str, int]:
    cfg = json.loads((ROOT / "config" / "freshness.json").read_text(encoding="utf-8"))
    return {k: v for k, v in cfg.get("cadence_requests", {}).items() if not k.startswith("_")}


@dataclass
class Due:
    obligation: Obligation
    overdue_since: datetime | None          # None: still within its due time, or answered
    kind: str                                # question | cadence


def _elia_messages_to(ctx: Context, cell: str, after: datetime, at: datetime) -> list:
    return sorted(
        (m for m in ctx.messages.values()
         if m.source_class is SourceClass.elia and after <= m.sent_at <= at and cell in ctx.recipient_cells(m.id)),
        key=lambda m: m.sent_at,
    )


def question_obligations(ctx: Context, questions: list[Question], at: datetime) -> list[Due]:
    out = []
    for q in questions:
        mid = q.id.rsplit("/q", 1)[0]
        m = ctx.messages.get(mid)
        if m is None or q.opened_at > at or m.source_class not in OUTSIDE:
            continue
        cell = ctx.sender_cell(mid)
        answer = None
        for reply in _elia_messages_to(ctx, cell, q.opened_at, at):
            facts = [c for c in ctx.claims if c.message_id == reply.id]
            if (q.asset_id is None and facts) or (q.asset_id is not None and any(c.asset_id == q.asset_id for c in facts)):
                answer = reply
                break
        due_min = _config()["question_due_minutes"].get(m.source_class.value, 15)
        ob = Obligation(
            id=f"obligation:{q.id}", message_id=mid, requester=cell, source_class=m.source_class,
            request=q.text, owner_cell=canonical_cell(q.can_answer) if q.can_answer else None,
            due_at=q.opened_at + timedelta(minutes=due_min), opened_at=q.opened_at,
            answered_at=answer.sent_at if answer else None, answer_message_id=answer.id if answer else None,
        )
        overdue = ob.due_at if answer is None and at > ob.due_at else None
        out.append(Due(ob, overdue, "question"))
    return out


def cadence_obligations(ctx: Context, at: datetime) -> list[Due]:
    out = []
    for party, minutes in cadences().items():
        cell = canonical_cell(party)
        sent = _elia_messages_to(ctx, cell, datetime.min.replace(tzinfo=at.tzinfo), at)
        if not sent:
            continue
        last = sent[-1]
        due = last.sent_at + timedelta(minutes=minutes)
        ob = Obligation(
            id=f"cadence:{cell}", message_id=last.id, requester=cell, source_class=SourceClass.authority,
            request=f"update every {minutes} min", owner_cell="CCC", due_at=due, opened_at=sent[0].sent_at,
        )
        out.append(Due(ob, due if at > due else None, "cadence"))
    return out


def obligations(ctx: Context, questions: list[Question], at: datetime) -> list[Due]:
    return question_obligations(ctx, questions, at) + cadence_obligations(ctx, at)


def red_after() -> timedelta:
    return timedelta(minutes=_config()["red_after_minutes"])
