"""Is this fact still up to date? (mentor question, 9 Dec)

Deterministic rules, no model:
  expired   - a later *strong* claim gives a different value (or a correction says so),
              or the fact's valid_until has passed
  uncertain - nothing new within the expected update interval for this attribute,
              or a *weak* claim (unconfirmed report, low-certainty inference) says otherwise
              and nobody has confirmed the fact again since,
              or a strong claim in the same minute disagrees and neither is a correction
  current   - otherwise

Strong = confirmed or a correction. Weak = anything else that asserts a value.
Ignored = open questions and public sources (media, social): they never change the picture
on their own (rules 4 and 13). The same value in another language or format is not a change
(rule 5, core/values.py).

Timestamps in the data have minute resolution, so claims in the same minute cannot be ordered;
only an explicit correction settles a same-minute disagreement.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from core.schema import Assertion, Certainty, Claim, ClaimKind, Freshness, SourceClass
from core.values import same_value

CONFIG = Path(__file__).resolve().parent.parent / "config" / "freshness.json"


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def interval(attribute: str) -> timedelta:
    cfg = _config()
    return timedelta(minutes=cfg["attributes"].get(attribute, cfg["default_minutes"]))


def _ignored(c: Claim, sources: Mapping[str, SourceClass] | None) -> bool:
    if c.kind is ClaimKind.question:
        return True
    return bool(sources) and sources.get(c.message_id) is SourceClass.public


def _strong(c: Claim) -> bool:
    if c.assertion is Assertion.inferred and c.certainty is Certainty.low:
        return False
    return c.kind is ClaimKind.confirmed or c.is_correction


def freshness(
    claim: Claim,
    later: list[Claim],
    now: datetime,
    sources: Mapping[str, SourceClass] | None = None,
) -> Freshness:
    """Freshness of `claim` at `now`, given other claims about the same asset + attribute.

    `sources` maps message_id -> SourceClass (from the enriched messages); with it, public
    sources are ignored. Claims recorded after `now` are not known yet and are ignored (replay).
    """
    others = [
        c for c in later
        if c.id != claim.id
        and c.asset_id == claim.asset_id
        and c.attribute == claim.attribute
        and claim.recorded_at <= c.recorded_at <= now
        and not _ignored(c, sources)
    ]

    def differs(c: Claim) -> bool:
        return not same_value(claim.attribute, claim.value, claim.unit, c.value, c.unit)

    after = [c for c in others if c.recorded_at > claim.recorded_at]
    same_minute = [c for c in others if c.recorded_at == claim.recorded_at]

    if any(_strong(c) and differs(c) for c in after):
        return Freshness.expired
    for c in same_minute:
        if _strong(c) and differs(c) and c.is_correction and not claim.is_correction:
            return Freshness.expired
    if claim.valid_until is not None and now > claim.valid_until:
        return Freshness.expired

    # last moment someone said the same value again (a weak repeat also counts as a sign of life)
    reconfirmed = max([claim.recorded_at, *(c.recorded_at for c in after if not differs(c))])
    if any(_strong(c) and differs(c) and not claim.is_correction for c in same_minute):
        return Freshness.uncertain
    if any(differs(c) and c.recorded_at >= reconfirmed for c in after):
        return Freshness.uncertain          # a weak report says otherwise: ask who can confirm
    if now - reconfirmed > interval(claim.attribute):
        return Freshness.uncertain
    return Freshness.current
