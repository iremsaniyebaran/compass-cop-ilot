"""Outside the crisis room (feature 12): what others say, and what we said that no longer holds.

external mismatch  an outside party (authority, partner, world, public) states a fact explicitly and with high
                   certainty, the confirmed picture at that moment says otherwise, and the stated value was
                   never the confirmed picture (wrong, not merely out of date: an out-of-date value is a stale
                   team, feature 06). Rumours ("activated?!", "aurait été activé") are not statements. The
                   mismatch closes when the same party later states another value, or Elia tells that party
                   the confirmed value. Card "Said outside: {party}" with a correction draft; it replaces the
                   stale-team card for the same party and fact (one card per problem).
update needed      a text Elia published (press release, post) stated the picture correctly when it went out,
                   the picture has changed since, and no later published text states the new value. The
                   public has no cell to tell, so this is the only way to see it.
Outgoing texts that contradict the picture when they go out: core/conflict.outbound_contradictions (06).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from align.alerts import asset_name
from align.drafts import make, say
from align.language import party_lang
from core.assets import Grid
from core.conflict import _picture_claims, _strong, _truth
from core.context import Context
from core.schema import (
    Alert,
    Assertion,
    Certainty,
    Channel,
    Claim,
    ClaimKind,
    ExternalMismatch,
    Severity,
    SourceClass,
)
from core.values import same_value

OUTSIDE = (SourceClass.authority, SourceClass.partner, SourceClass.world, SourceClass.public)
PUBLISHED = (Channel.press, Channel.social)
COMMS = "CCC"        # the communication cell answers authorities and the public


@dataclass
class UpdateNeeded:
    message_id: str
    claim: Claim             # what we published
    truth_claim: Claim       # the picture now


def _party(ctx: Context, c: Claim) -> str:
    m = ctx.messages[c.message_id]
    return m.sender_cell or m.sender_org or m.sender


def _held(ctx: Context, c: Claim) -> bool:
    """The value was the confirmed picture at some moment up to the claim (then it is out of date, not wrong)."""
    return any(_strong(p) and (p.asset_id, p.attribute) == (c.asset_id, c.attribute)
               and same_value(c.attribute, p.value, p.unit, c.value, c.unit)
               for p in _picture_claims(ctx, c.recorded_at))


def _resolved_at(ctx: Context, c: Claim, party: str, truth: Claim, at: datetime) -> datetime | None:
    for later in ctx.known(at):
        if later.recorded_at <= c.recorded_at or (later.asset_id, later.attribute) != (c.asset_id, c.attribute):
            continue
        if _party(ctx, later) == party and not same_value(c.attribute, later.value, later.unit, c.value, c.unit):
            return later.recorded_at                      # the party now says something else
        m = ctx.messages[later.message_id]
        if (m.source_class is SourceClass.elia and party in ctx.recipient_cells(m.id)
                and same_value(c.attribute, later.value, later.unit, truth.value, truth.unit)):
            return later.recorded_at                      # Elia told the party the confirmed value
    return None


def external_mismatches(ctx: Context, at: datetime) -> list[ExternalMismatch]:
    out = []
    for c in ctx.known(at):
        m = ctx.messages.get(c.message_id)
        if (m is None or m.source_class not in OUTSIDE or c.asset_id is None or c.kind is ClaimKind.question
                or c.assertion is not Assertion.explicit or c.certainty is not Certainty.high):
            continue
        truth = _truth(ctx, c.recorded_at).get((c.asset_id, c.attribute))
        if truth is None or same_value(c.attribute, c.value, c.unit, truth.value, truth.unit) or _held(ctx, c):
            continue
        party = _party(ctx, c)
        out.append(ExternalMismatch(
            id=f"mismatch:{m.id}:{c.asset_id}:{c.attribute}", message_id=m.id, party=party,
            source_class=m.source_class, says=c.evidence_span, truth_claim_ids=[truth.id],
            detected_at=c.recorded_at, resolved_at=_resolved_at(ctx, c, party, truth, at),
        ))
    return out


def updates_needed(ctx: Context, at: datetime) -> list[UpdateNeeded]:
    now = _truth(ctx, at)
    published = [c for c in ctx.known(at) if c.asset_id is not None and c.kind is not ClaimKind.question
                 and (m := ctx.messages.get(c.message_id)) is not None and m.outbound and m.channel in PUBLISHED]
    latest: dict[tuple[str, str], Claim] = {}
    for c in published:                                   # the last published word on each fact
        latest[(c.asset_id, c.attribute)] = c
    out = []
    for key, c in latest.items():
        then, current = _truth(ctx, c.recorded_at).get(key), now.get(key)
        if then is None or current is None:
            continue
        right_then = same_value(c.attribute, c.value, c.unit, then.value, then.unit)
        if right_then and not same_value(c.attribute, c.value, c.unit, current.value, current.unit):
            out.append(UpdateNeeded(c.message_id, c, current))
    return out


def alerts(ctx: Context, at: datetime, grid: Grid | None = None) -> tuple[list[Alert], list[ExternalMismatch]]:
    """Cards for open external mismatches and needed updates, plus every mismatch seen so far (for the Snapshot)."""
    found = external_mismatches(ctx, at)
    claims = {c.id: c for c in ctx.claims}
    out = []
    for x in found:
        if x.resolved_at is not None and x.resolved_at <= at:
            continue
        m = ctx.messages[x.message_id]
        truth = claims[x.truth_claim_ids[0]]
        said = next(c for c in ctx.claims if c.message_id == m.id and (c.asset_id, c.attribute)
                    == (truth.asset_id, truth.attribute))
        name, by = asset_name(grid, truth.asset_id), ctx.sender_cell(truth)
        lang = party_lang(ctx, x.party, m.lang)
        out.append(Alert(
            id=x.id, kind="external_mismatch",
            severity=Severity.amber if x.source_class is SourceClass.public else Severity.red,
            title=f"Said outside: {x.party}",
            what_changed=(f"{x.party} says {name} {truth.attribute} {say(truth.attribute, said.value, said.unit, 'en')} "
                          f"({ctx.chip(m.id)}); the picture: {say(truth.attribute, truth.value, truth.unit, 'en')} "
                          f"({ctx.chip(truth.message_id)})"),
            who_should_act=by if x.source_class is SourceClass.partner else COMMS,
            draft=make("external_mismatch", x.party, lang, name, truth, by, said.value),
            evidence_message_ids=[m.id, truth.message_id], created_at=x.detected_at,
        ))
    for u in updates_needed(ctx, at):
        m = ctx.messages[u.message_id]
        name, by = asset_name(grid, u.claim.asset_id), ctx.sender_cell(u.truth_claim)
        out.append(Alert(
            id=f"update_needed:{u.message_id}:{u.claim.asset_id}:{u.claim.attribute}", kind="update_needed",
            severity=Severity.amber, title=f"Update needed: what we published on {name}",
            what_changed=(f"Published {ctx.chip(m.id)}: {name} {u.claim.attribute} "
                          f"{say(u.claim.attribute, u.claim.value, u.claim.unit, 'en')}; now "
                          f"{say(u.truth_claim.attribute, u.truth_claim.value, u.truth_claim.unit, 'en')} "
                          f"({ctx.chip(u.truth_claim.message_id)})"),
            who_should_act=COMMS,
            draft=make("update_needed", "public", m.lang or "en", name, u.truth_claim, by, u.claim.value),
            evidence_message_ids=[m.id, u.truth_claim.message_id], created_at=u.truth_claim.recorded_at,
        ))
    return out, found
