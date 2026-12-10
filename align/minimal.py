"""Fewest messages (feature 19): the smallest set of messages that brings everyone to the confirmed picture.

Gaps: a cell that holds an old value of a critical fact (amber), or needs to know it and knows nothing (grey)
(align/beliefs.py). Candidate messages: a post in a conversation the data shows (a Teams channel, a WhatsApp
group, a Jabber room: it reaches the cells that take part), a briefing to every crisis cell, or a direct message
to one cell. One message can carry every fact its readers miss. Greedy set cover: take the message that closes
the most open gaps (ties: the one with fewer readers, then an existing conversation over a new one), until no gap
is left. Every message is a draft in the readers' language: a person approves it and sends it; nothing is sent.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from align.alerts import asset_name, region_cells
from align.beliefs import beliefs, critical_facts
from align.drafts import _config, fact
from align.language import detect, party_lang
from core.assets import Grid
from core.context import Context, _parties_config
from core.parties import canonical_cell, elia_cells
from core.schema import AlignmentAction, Belief, Channel

AMBER, GREY = 2.0, 1.0      # weight: acting on an old value hurts more than not knowing yet


@dataclass(frozen=True)
class Gap:
    cell: str
    asset_id: str
    attribute: str

    @property
    def id(self) -> str:
        return f"{self.cell}|{self.asset_id}|{self.attribute}"


def gaps(found: list[Belief]) -> dict[Gap, float]:
    return {Gap(b.cell, b.asset_id, b.attribute): AMBER if b.level else GREY
            for b in found if not b.current and (b.level or b.needs_to_know)}


def cover(open_: set, candidates: dict[str, set], prefer: dict[str, int] | None = None) -> list[str]:
    """Greedy set cover: names of the candidates chosen, in order. `prefer`: lower is better on ties."""
    left, chosen = set(open_), []
    prefer = prefer or {}
    while left:
        best = max(candidates, key=lambda n: (len(candidates[n] & left), -len(candidates[n]), -prefer.get(n, 0), n))
        if not candidates[best] & left:
            break                                     # nothing reaches what is left
        chosen.append(best)
        left -= candidates[best]
    return chosen


def _conversations(ctx: Context, at: datetime) -> dict[str, set[str]]:
    """Conversation -> cells that take part (writers and addressed readers), from the messages up to `at`."""
    out: dict[str, set[str]] = {}
    for m in ctx.messages.values():
        if m.sent_at > at or not m.conversation or m.channel not in (Channel.teams, Channel.whatsapp, Channel.jabber):
            continue
        key = f"{m.channel.value}: {m.conversation}"
        out.setdefault(key, set()).add(ctx.sender_cell(m.id))
        out[key] |= {canonical_cell(c) for c in ctx.recipient_cells(m.id)}
    return out


def _lang(ctx: Context, conversation: str | None, cells: set[str]) -> str:
    if conversation:
        votes = Counter(m.lang or detect(m.text) for m in ctx.messages.values()
                        if f"{m.channel.value}: {m.conversation}" == conversation)
        votes.pop(None, None)
        if votes:
            return votes.most_common(1)[0][0]
    if len(cells) == 1:
        return party_lang(ctx, next(iter(cells)))
    return "en"


def _sender(ctx: Context, grid: Grid | None, facts: list[tuple[str, str]], confirmed: dict) -> str:
    """The Elia cell that confirmed the first fact, else the asset's regional cell, else the main crisis room."""
    for key in facts:
        c = confirmed.get(key)
        if c is not None and ctx.sender_cell(c) in elia_cells():
            return ctx.sender_cell(c)
    region = region_cells(grid)
    return next((region[a] for a, _ in facts if a in region), "Main crisis room")


def plan(ctx: Context, at: datetime, grid: Grid | None = None) -> tuple[int, list[AlignmentAction]]:
    """(number of gaps, the fewest messages that close them)."""
    found = beliefs(ctx, at, grid)
    open_ = gaps(found)
    if not open_:
        return 0, []
    truth = {}
    for b in found:
        if b.current and (b.asset_id, b.attribute) not in truth:
            truth[(b.asset_id, b.attribute)] = b
    everyone = {canonical_cell(c) for c in _parties_config()["parties"]["all cells"]["cells"]}
    reach = {"briefing": everyone, **_conversations(ctx, at)}
    reach |= {f"direct: {g.cell}": {g.cell} for g in open_}
    candidates = {name: {g for g in open_ if g.cell in cells} for name, cells in reach.items()}
    prefer = {name: (0 if name.startswith(("teams", "whatsapp", "jabber")) else 1 if name == "briefing" else 2)
              for name in candidates}
    claim_of = {(c.asset_id, c.attribute): c for c in ctx.known(at) if c.asset_id}
    confirmed = {(a, b): c for a, b, c in critical_facts(ctx, at)}
    actions = []
    for name in cover(set(open_), candidates, prefer):
        closes = sorted(candidates[name] & set(open_), key=lambda g: g.id)
        open_ = {g: w for g, w in open_.items() if g not in closes}
        facts = list(dict.fromkeys((g.asset_id, g.attribute) for g in closes))
        conversation = name if name.startswith(("teams", "whatsapp", "jabber")) else None
        to = name.removeprefix("direct: ")
        cells = {g.cell for g in closes}
        lang = _lang(ctx, conversation, cells)
        lines, claim_ids, times = [], [], []
        for asset, attr in facts:
            c = claim_of.get((asset, attr))
            t = truth.get((asset, attr))
            if c is None or t is None:
                continue
            lines.append(fact(attr, asset_name(grid, asset), t.value, c.unit if c.value == t.value else None, lang))
            claim_ids.append(c.id)
            times.append(t.as_of)
        templates = _config()["templates"]["align_update"]
        text = templates.get(lang, templates["en"]).format(time=f"{max(times):%H:%M}" if times else "", facts="; ".join(lines))
        sender = "Main crisis room" if name == "briefing" else _sender(ctx, grid, facts, confirmed)
        key = hashlib.sha256(f"{name}|{'|'.join(g.id for g in closes)}".encode()).hexdigest()[:12]
        actions.append(AlignmentAction(
            id=f"align-{key}", from_cell=sender, to=to, lang=lang, claim_ids=claim_ids, draft_text=text,
            closes_gaps=[g.id for g in closes], weight=sum(AMBER if b.level else GREY for b in found
                                                           if Gap(b.cell, b.asset_id, b.attribute) in closes),
        ))
    return len(gaps(found)), actions
