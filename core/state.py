"""The picture at a moment: one row per asset and attribute (feature 05). Rules only, no model.

asset_states(claims, at) looks only at claims recorded at or before `at` (replay) and picks per
(asset, attribute) the value that holds:
  - the latest strong claim (confirmed, or a correction), ignoring open questions and public sources;
  - if there is none, the latest weak claim (unconfirmed report, inference), labelled as such.
Freshness comes from core/freshness.py. Score, conflicts and "who can confirm" are feature 06; until then
the score is a neutral placeholder that says so in its reasons.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime

from core.freshness import freshness
from core.schema import AssetState, Claim, ClaimKind, Message, Score, SourceClass
from core.values import same_value

PLACEHOLDER_REASON = "not scored yet (feature 06)"


def _counts(c: Claim, sources: Mapping[str, SourceClass] | None) -> bool:
    if c.kind is ClaimKind.question or c.asset_id is None:
        return False
    return not (sources and sources.get(c.message_id) is SourceClass.public)


def _strong(c: Claim) -> bool:
    return c.kind is ClaimKind.confirmed or c.is_correction


def asset_states(
    claims: list[Claim],
    at: datetime,
    sources: Mapping[str, SourceClass] | None = None,
    messages: Mapping[str, Message] | None = None,
) -> list[AssetState]:
    """`sources`: message_id -> SourceClass; `messages`: message_id -> Message (for 'confirmed by')."""
    known = [c for c in claims if c.recorded_at <= at and _counts(c, sources)]
    groups: dict[tuple[str, str], list[Claim]] = defaultdict(list)
    for c in known:
        groups[(c.asset_id, c.attribute)].append(c)

    out: list[AssetState] = []
    for (asset_id, attribute), cs in sorted(groups.items()):
        cs.sort(key=lambda c: (c.recorded_at, c.id))
        strong = [c for c in cs if _strong(c)]
        chosen = (strong or cs)[-1]
        supporting = [c for c in cs if same_value(attribute, c.value, c.unit, chosen.value, chosen.unit)]
        confirmed = [c for c in supporting if _strong(c)] or supporting
        last = confirmed[-1]
        sender = messages.get(last.message_id) if messages else None
        out.append(AssetState(
            asset_id=asset_id, attribute=attribute, value=chosen.value, kind=chosen.kind,
            score=Score.medium, score_reasons=[PLACEHOLDER_REASON],
            freshness=freshness(chosen, claims, at, sources),
            last_confirmed_at=last.recorded_at,
            last_confirmed_by=(sender.sender_cell or sender.sender) if sender else None,
            supporting_claim_ids=[c.id for c in supporting],
            as_of=at,
        ))
    return out


def value_at(claims: list[Claim], asset_id: str, attribute: str, at: datetime,
             sources: Mapping[str, SourceClass] | None = None) -> str | None:
    """Shortcut for checks such as 'was 380.141 earthed at 16:57?'."""
    for s in asset_states([c for c in claims if c.asset_id == asset_id and c.attribute == attribute], at, sources):
        return s.value
    return None
