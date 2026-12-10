"""Conflicts, corrections, stale teams and outgoing texts that contradict the picture (feature 06).

Deterministic rules on claims known at a moment `at` (replay-safe):

conflict      same asset + attribute, different values, both still standing (not expired), from different
              cells, both stated explicitly. The same value in another language or format is no conflict
              (rule 5); a later confirmed value or a correction is an update, not a conflict. A value that only
              outside parties state against the confirmed picture is an external mismatch (feature 12), not
              a conflict.
correction    a claim marked as correction replaces earlier, different values (2.8 GW -> 1.9 GW).
stale team    a cell or partner whose last word on a fact (said or heard) differs from the confirmed picture,
              and who has not said or been told the current value since. Inferred beliefs ("we are going to
              isolate B") count, but never give a red alert (rule 4).
outbound      an e-mail, press text, post or form from Elia states a value that differs from the confirmed
              picture at the moment it was sent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from core.context import Context
from core.freshness import freshness
from core.schema import Assertion, AssetState, Certainty, Claim, ClaimKind, Freshness, SourceClass
from core.score import score, who_can_confirm
from core.state import asset_states
from core.values import comparable, differs, matches


@dataclass
class Conflict:
    asset_id: str
    attribute: str
    sides: list[Claim]                     # one claim per side, latest first
    at: datetime


@dataclass
class Correction:
    asset_id: str
    attribute: str
    old_values: list[str]
    new_value: str
    claim: Claim
    replaced: list[Claim] = field(default_factory=list)


@dataclass
class Stale:
    cell: str
    asset_id: str
    attribute: str
    believes: str
    truth: str
    since: datetime                        # when the current value was confirmed
    belief_claim: Claim
    truth_claim: Claim
    heard: bool                            # the belief comes from being told, not from the cell's own words
    explicit_basis: bool = False           # the cell said or was told the old value explicitly at some point

    @property
    def inferred(self) -> bool:
        """Only an inference, never stated or told explicitly: rule 4, no red alert."""
        weak = self.belief_claim.assertion is Assertion.inferred or self.belief_claim.certainty is Certainty.low
        return weak and not self.explicit_basis


@dataclass
class OutboundContradiction:
    claim: Claim                           # what the outgoing text says
    truth_claim: Claim                     # the picture at that moment
    message_id: str


def _strong(c: Claim) -> bool:
    return c.kind is ClaimKind.confirmed or c.is_correction


def _groups(claims: list[Claim]) -> dict[tuple[str, str], list[Claim]]:
    out: dict[tuple[str, str], list[Claim]] = {}
    for c in claims:
        if c.asset_id is not None and c.kind is not ClaimKind.question:
            out.setdefault((c.asset_id, c.attribute), []).append(c)
    return out


def _picture_claims(ctx: Context, at: datetime) -> list[Claim]:
    sources = ctx.picture_sources()
    return [c for c in ctx.known(at) if sources.get(c.message_id) is not SourceClass.public]


def conflicts(ctx: Context, at: datetime) -> list[Conflict]:
    sources = ctx.picture_sources()
    truths = _truth(ctx, at)
    out = []
    for (asset, attr), cs in _groups(_picture_claims(ctx, at)).items():
        standing = [c for c in cs if c.assertion is Assertion.explicit and comparable(attr, c.value, c.unit)
                    and freshness(c, ctx.claims, at, sources) is not Freshness.expired]
        sides: list[Claim] = []                          # latest claim per distinct value
        cells_per_side: list[set[str]] = []
        elia_side: list[bool] = []                       # an Elia cell stands behind the value
        for c in sorted(standing, key=lambda c: (c.recorded_at, c.id), reverse=True):
            i = next((n for n, s in enumerate(sides) if matches(attr, c.value, c.unit, s.value, s.unit)), None)
            m = ctx.messages.get(c.message_id)
            elia = m is not None and m.source_class is SourceClass.elia
            if i is None:
                sides.append(c)
                cells_per_side.append({ctx.sender_cell(c)})
                elia_side.append(elia)
            else:
                cells_per_side[i].add(ctx.sender_cell(c))
                elia_side[i] = elia_side[i] or elia
        truth = truths.get((asset, attr))
        if truth is not None:                            # outside-only values against the picture: feature 12
            keep = [n for n in range(len(sides)) if elia_side[n]
                    or matches(attr, sides[n].value, sides[n].unit, truth.value, truth.unit)]
            sides = [sides[n] for n in keep]
            cells_per_side = [cells_per_side[n] for n in keep]
        # a conflict needs two values and two cells behind them (one cell hesitating is not a conflict)
        if len(sides) >= 2 and len(set().union(*cells_per_side)) >= 2:
            out.append(Conflict(asset, attr, sides, at))
    return out


def corrections(ctx: Context, at: datetime) -> list[Correction]:
    out = []
    groups = _groups(_picture_claims(ctx, at))
    for c in ctx.known(at):
        if not c.is_correction or c.asset_id is None:
            continue
        earlier = [e for e in groups.get((c.asset_id, c.attribute), [])
                   if e.recorded_at <= c.recorded_at and e.id != c.id
                   and differs(c.attribute, e.value, e.unit, c.value, c.unit)]
        if earlier:
            olds = sorted({e.value + (f" {e.unit}" if e.unit else "") for e in earlier})
            out.append(Correction(c.asset_id, c.attribute, olds, c.value + (f" {c.unit}" if c.unit else ""), c, earlier))
    return out


def picture(ctx: Context, at: datetime, region_cell_of: dict[str, str] | None = None) -> list[AssetState]:
    """Asset states with score, reasons, conflicts and who can confirm (completes core/state.py)."""
    sources = ctx.picture_sources()
    states = asset_states(ctx.claims, at, sources, ctx.messages)
    open_conflicts = {(c.asset_id, c.attribute): c for c in conflicts(ctx, at)}
    out = []
    for s in states:
        conflict = open_conflicts.get((s.asset_id, s.attribute))
        ids = [c.id for c in conflict.sides if c.id not in s.supporting_claim_ids] if conflict else []
        s = s.model_copy(update={
            "conflicting_claim_ids": ids,
            "who_can_confirm": who_can_confirm(s.attribute, (region_cell_of or {}).get(s.asset_id)),
        })
        label, reasons = score(s, ctx)
        out.append(s.model_copy(update={"score": label, "score_reasons": reasons}))
    return out


def _truth(ctx: Context, at: datetime) -> dict[tuple[str, str], Claim]:
    """Per asset + attribute, the confirmed claim that holds at `at` (latest strong, picture sources only)."""
    out = {}
    for key, cs in _groups(_picture_claims(ctx, at)).items():
        strong = [c for c in cs if _strong(c) and comparable(c.attribute, c.value, c.unit)]
        if strong:
            out[key] = strong[-1]
    return out


def _since(cs: list[Claim], truth: Claim) -> Claim:
    """The first strong claim of the current value after the last strong different value."""
    first = truth
    for c in reversed([c for c in cs if _strong(c) and c.recorded_at <= truth.recorded_at]):
        if differs(c.attribute, c.value, c.unit, truth.value, truth.unit):
            break
        first = c
    return first


def stale(ctx: Context, at: datetime) -> list[Stale]:
    out = []
    truth_by_key = _truth(ctx, at)
    groups = _groups(ctx.known(at))                       # beliefs: every claim a cell said or heard
    in_picture = {c.id for c in _picture_claims(ctx, at)}
    for key, truth in truth_by_key.items():
        cs = groups.get(key, [])
        since = _since([c for c in cs if c.id in in_picture], truth)
        last: dict[str, tuple[Claim, bool]] = {}          # cell -> (latest claim said or heard, heard?)
        explicit: dict[str, list[Claim]] = {}             # cell -> explicit claims it said or heard
        for c in cs:
            said_by = ctx.sender_cell(c)
            last[said_by] = (c, False)
            reached = {said_by}
            for cell in ctx.recipient_cells(c.message_id):
                prev = last.get(cell)
                if prev is None or prev[0].recorded_at <= c.recorded_at:
                    last[cell] = (c, True)
                reached.add(cell)
            if c.assertion is Assertion.explicit:
                for cell in reached:
                    explicit.setdefault(cell, []).append(c)
        truth_cell = ctx.sender_cell(since)
        for cell, (belief, heard) in last.items():
            if cell == truth_cell or not differs(key[1], belief.value, belief.unit, truth.value, truth.unit):
                continue
            # older word, a weaker later word, or a wrong figure heard later from an outgoing text: all stale
            basis = any(matches(key[1], e.value, e.unit, belief.value, belief.unit) for e in explicit.get(cell, []))
            out.append(Stale(cell, key[0], key[1], belief.value, truth.value, since.recorded_at,
                             belief, since, heard, basis))
    return out


def outbound_contradictions(ctx: Context, at: datetime) -> list[OutboundContradiction]:
    out = []
    for c in ctx.known(at):
        m = ctx.messages.get(c.message_id)
        if c.asset_id is None or m is None or not ctx.is_external_text(m) or c.kind is ClaimKind.question:
            continue
        truth = _truth(ctx, c.recorded_at).get((c.asset_id, c.attribute))
        if truth is not None and differs(c.attribute, c.value, c.unit, truth.value, truth.unit):
            out.append(OutboundContradiction(c, truth, c.message_id))
    return out
