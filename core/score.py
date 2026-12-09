"""Validity score High / Medium / Low (systemPatterns.md -> Puan). Rules only; every point has a reason.

Start 0.
  +2  a cell that may confirm this attribute said it (config/authority.json)
  +1  explicit statement (not an inference)
  +1  each further independent cell saying the same (at most +2; three cells repeating one call count once
      only if they are the same cell)
  -2  a current conflicting claim
  -1  not confirmed within the expected interval, or a weaker report says otherwise (freshness uncertain)
  -1  the value rests on an inference
>= 3 High, 1-2 Medium, <= 0 Low.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from core.context import Context
from core.parties import canonical_cell
from core.schema import Assertion, AssetState, Freshness, Score

CONFIG = Path(__file__).resolve().parent.parent / "config" / "authority.json"


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def authority(attribute: str) -> list[str]:
    cfg = _config()
    return cfg["attributes"].get(attribute, cfg["default"])


def customer_cells() -> set[str]:
    return set(_config()["customer_cells"])


def who_can_confirm(attribute: str, region_cell: str | None = None) -> str:
    cells = authority(attribute)
    return region_cell if region_cell in cells else cells[0]


def score(state: AssetState, ctx: Context) -> tuple[Score, list[str]]:
    claims = {c.id: c for c in ctx.claims}
    supporting = [claims[i] for i in state.supporting_claim_ids if i in claims]
    cells = [ctx.sender_cell(c) for c in supporting]
    allowed = {canonical_cell(c) for c in authority(state.attribute)}
    points, reasons = 0, []

    confirming = sorted({c for c in cells if c in allowed})
    if confirming:
        points += 2
        reasons.append(f"+2 said by {', '.join(confirming)}, who may confirm {state.attribute}")
    else:
        reasons.append(f"+0 not yet said by a cell that may confirm {state.attribute} ({', '.join(sorted(allowed))})")
    latest = supporting[-1] if supporting else None
    if latest is not None and latest.assertion is Assertion.explicit:
        points += 1
        reasons.append("+1 stated explicitly")
    others = len(set(cells)) - 1
    if others > 0:
        bonus = min(others, 2)
        points += bonus
        reasons.append(f"+{bonus} also said by {others} other independent cell(s)")
    if state.conflicting_claim_ids:
        points -= 2
        reasons.append("-2 a current report says otherwise")
    if state.freshness is Freshness.uncertain:
        points -= 1
        reasons.append("-1 not confirmed recently, or a weaker report says otherwise")
    if latest is not None and latest.assertion is Assertion.inferred:
        points -= 1
        reasons.append("-1 rests on an inference")
    label = Score.high if points >= 3 else Score.medium if points >= 1 else Score.low
    return label, reasons
