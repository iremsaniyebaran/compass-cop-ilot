"""Decisions at risk and decision-minutes (feature 17). Rules only.

Decisions are what people decided, sent, promised or published: the ones the model read from messages
(dispatch, promise, operation, external_text) and, implicitly, every text Elia sends out on an external
channel (e-mail, press, post, form) that states a fact: publishing it is a decision.

  depends on     the facts the decision message states (asset, attribute, value), set by rule
  at risk since  the first moment, from the decision on, when the confirmed picture says otherwise; a promise
                 to a customer (DSO, grid user) waits for a cell that may confirm the attribute (rule 27)
  resolved at    when everyone the decision touches knows the confirmed value: the outside parties it was
                 said to or heard from, else its owner; a public text, when a later published text says it
  decision-minutes  resolved (or now) minus at risk since: how long a decision ran on wrong information
Internal operations (imports, reserves, preparing a plan) are not tracked: the team works from the live
picture and the alerts cover it. Texts sent out, promises, people dispatched and anything that touches an outside
party are.
A decision whose people learn the new value within GRACE_MIN minutes is not at risk (the team that did the
work, the crew told at once); an open one shows once GRACE_MIN minutes have passed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from core.conflict import _picture_claims, _strong
from core.context import EXTERNAL_TEXT_CHANNELS, Context
from core.parties import canonical_cell, elia_cells
from core.schema import Channel, Claim, ClaimKind, Decision, DecisionKind, DecisionStatus
from core.score import authority, customer_cells
from core.values import comparable, differs, matches

PUBLISHED = (Channel.press, Channel.social)
GRACE_MIN = 5          # learning the new value within 5 min is normal reaction time, not a risk


@dataclass
class Risk:
    decision: Decision
    basis: Claim                       # the fact the decision rests on, as its message states it
    truth: Claim                       # the confirmed value that differs
    parties: set[str]                  # who must learn the confirmed value
    resolved_by: str | None = None     # message that closed it
    evidence: list[str] = field(default_factory=list)

    def minutes(self, at: datetime) -> int:
        end = self.decision.resolved_at or at
        return max(0, int((end - self.decision.at_risk_since).total_seconds() // 60))


def _decisions(ctx: Context, at: datetime) -> list[tuple[Decision, list[Claim]]]:
    """Known decisions with the claims of their message (the basis)."""
    by_msg: dict[str, list[Claim]] = {}
    for c in ctx.known(at):
        if c.asset_id is not None and c.kind is not ClaimKind.question:
            by_msg.setdefault(c.message_id, []).append(c)
    out, seen = [], set()
    for d in ctx.decisions:
        m = ctx.messages.get(d.message_id)
        if m is None or m.sent_at > at:
            continue
        seen.add(d.message_id)
        out.append((d, by_msg.get(d.message_id, [])))
    for mid, cs in by_msg.items():                     # implicit: Elia texts sent out on external channels
        m = ctx.messages[mid]
        if mid not in seen and ctx.is_external_text(m) and m.outbound and m.channel in EXTERNAL_TEXT_CHANNELS:
            first = m.text.strip().splitlines()[0][:80]
            out.append((Decision(id=f"{mid}/text", message_id=mid, owner_cell=ctx.sender_cell(mid),
                                 kind=DecisionKind.external_text, summary=f"Sent out: {first}", depends_on=[],
                                 external=True), cs))
    return out


def _parties(ctx: Context, d: Decision) -> set[str]:
    m = ctx.messages[d.message_id]
    touched = {canonical_cell(c) for c in ctx.recipient_cells(d.message_id)} | {ctx.sender_cell(d.message_id)}
    outside = {c for c in touched if c and c not in elia_cells() and c != "unknown"}
    if outside:
        return outside
    if m.channel in PUBLISHED or (m.outbound and not ctx.recipient_cells(d.message_id)):
        return set()                                    # the public: only a new published text closes it
    return {canonical_cell(d.owner_cell)}


def _knows_at(ctx: Context, party: str, key: tuple[str, str], after: datetime, at: datetime,
              truth_then) -> tuple[datetime, str] | None:
    for c in ctx.known(at):
        if (c.asset_id, c.attribute) != key or c.recorded_at < after:
            continue
        t = truth_then(c.recorded_at)
        if t is None or not matches(key[1], c.value, c.unit, t.value, t.unit):
            continue
        if ctx.sender_cell(c) == party or party in {canonical_cell(x) for x in ctx.recipient_cells(c.message_id)}:
            return c.recorded_at, c.message_id
    return None


def _confirmed(ctx: Context, cs: list[Claim], truth: Claim, t: datetime) -> bool:
    """A cell that may confirm the attribute said the current value since it last changed (up to t)."""
    ok = {canonical_cell(x) for x in authority(truth.attribute)}
    for c in reversed([c for c in cs if c.recorded_at <= t]):
        if differs(truth.attribute, c.value, c.unit, truth.value, truth.unit):
            return False                                # reached the previous value: nobody confirmed this one
        if ctx.sender_cell(c) in ok:
            return True
    return False


def risks(ctx: Context, at: datetime) -> list[Risk]:
    strong = [c for c in _picture_claims(ctx, at) if _strong(c) and comparable(c.attribute, c.value, c.unit)]
    history: dict[tuple[str, str], list[Claim]] = {}
    for c in strong:
        history.setdefault((c.asset_id, c.attribute), []).append(c)

    def truth_at(key):
        cs = history.get(key, [])
        return lambda t: next((c for c in reversed(cs) if c.recorded_at <= t), None)

    out = []
    for d, basis in _decisions(ctx, at):
        m = ctx.messages[d.message_id]
        start = m.sent_at
        parties = _parties(ctx, d)
        text_out = d.kind is DecisionKind.external_text or d.external or m.channel in PUBLISHED
        outside = any(x not in elia_cells() for x in parties)
        if not (text_out or outside) and d.kind is DecisionKind.operation:
            continue      # an internal operation (imports, reserves, a plan): the team works from the live picture
        customer = any(p in {canonical_cell(x) for x in customer_cells()} for p in parties)
        found = None
        for b in basis:
            key = (b.asset_id, b.attribute)
            truth_then = truth_at(key)
            moments = [start] + [c.recorded_at for c in history.get(key, []) if c.recorded_at > start]
            for t in moments:
                truth = truth_then(t)
                if truth is None or not differs(key[1], truth.value, truth.unit, b.value, b.unit):
                    continue
                if customer and not _confirmed(ctx, history.get(key, []), truth, t):
                    continue                            # customers hear only confirmed news (rule 27)
                found = (b, truth, max(t, start), truth_then)
                break
            if found:
                break
        if not found:
            continue
        b, truth, since, truth_then = found
        key = (b.asset_id, b.attribute)
        closes: list[tuple[datetime, str]] = []
        if parties:
            for p in parties:
                k = _knows_at(ctx, p, key, since, at, truth_then)
                if k is None:
                    closes = []
                    break
                closes.append(k)
        else:
            closes = [(c.recorded_at, c.message_id) for c in ctx.known(at)
                      if (c.asset_id, c.attribute) == key and c.recorded_at >= since
                      and ctx.messages[c.message_id].outbound and ctx.messages[c.message_id].channel in PUBLISHED
                      and (t := truth_then(c.recorded_at)) is not None and matches(key[1], c.value, c.unit, t.value, t.unit)][:1]
        resolved, by = max(closes) if closes else (None, None)
        if (resolved or at) - since < timedelta(minutes=GRACE_MIN):
            continue                                    # known in time (or not late yet): no risk
        decision = d.model_copy(update={
            "depends_on": [(b.asset_id, b.attribute, b.value)], "at_risk_since": since, "resolved_at": resolved,
            "status": DecisionStatus.resolved if resolved else DecisionStatus.at_risk,
        })
        # evidence of the problem: the decision and the new value; the message that closed it is not evidence
        out.append(Risk(decision, b, truth, parties, by, [d.message_id, truth.message_id]))
    return out


def decisions(ctx: Context, at: datetime) -> list[Decision]:
    """Every known decision with its basis and status at `at` (at risk ones carry their times)."""
    flagged = {r.decision.id: r.decision for r in risks(ctx, at)}
    out = []
    for d, basis in _decisions(ctx, at):
        out.append(flagged.get(d.id) or d.model_copy(update={
            "depends_on": [(b.asset_id, b.attribute, b.value) for b in basis]}))
    return out
