"""Is this fact still up to date? (mentor question, 9 Dec)

Deterministic rules, no model:
  expired   - a later claim superseded or corrected it, or its valid_until passed
  uncertain - nothing new within the expected update interval for this attribute
  current   - otherwise
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from core.schema import Claim, Freshness

CONFIG = Path(__file__).resolve().parent.parent / "config" / "freshness.json"


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def interval(attribute: str) -> timedelta:
    cfg = _config()
    return timedelta(minutes=cfg["attributes"].get(attribute, cfg["default_minutes"]))


def freshness(claim: Claim, later: list[Claim], now: datetime) -> Freshness:
    """Freshness of `claim` at `now`, given later claims about the same asset + attribute."""
    same = [
        c for c in later
        if c.asset_id == claim.asset_id
        and c.attribute == claim.attribute
        and claim.recorded_at < c.recorded_at <= now
    ]
    if any(c.value != claim.value or c.is_correction for c in same):
        return Freshness.expired
    if claim.valid_until is not None and now > claim.valid_until:
        return Freshness.expired
    last = max([claim.recorded_at, *(c.recorded_at for c in same)])
    if now - last > interval(claim.attribute):
        return Freshness.uncertain
    return Freshness.current
