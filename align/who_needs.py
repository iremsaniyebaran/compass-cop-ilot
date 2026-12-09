"""Who needs to know a newly confirmed fact (feature 07). Rules only.

Parties come from:
  - the checkpoint step the new value passes (config/notify.json -> config/checkpoints.json `notify`),
    resolved to roster cells through config/parties.json;
  - the region's DSO for status and customer changes on a mapped substation (config/regions.json).
A party that already said or heard the current value since it was confirmed is left out.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from core.assets import Grid
from core.checkpoints import library
from core.context import Context
from core.parties import canonical_cell, cells_for, party_kind
from core.schema import Claim
from core.values import same_value

ROOT = Path(__file__).resolve().parent.parent


@lru_cache
def _notify() -> dict:
    return json.loads((ROOT / "config" / "notify.json").read_text(encoding="utf-8"))


@lru_cache
def regions() -> dict:
    return json.loads((ROOT / "config" / "regions.json").read_text(encoding="utf-8"))


@dataclass
class NeedToKnow:
    party: str                 # party label: "fire", "Fluvius", ...
    cell: str                  # roster cell that stands for it
    reason: str


def knows(ctx: Context, cell: str, truth: Claim, since: datetime, at: datetime) -> bool:
    for c in ctx.known(at):
        if (c.asset_id, c.attribute) != (truth.asset_id, truth.attribute) or c.recorded_at < since:
            continue
        if not same_value(c.attribute, c.value, c.unit, truth.value, truth.unit):
            continue
        if ctx.sender_cell(c) == cell or cell in ctx.recipient_cells(c.message_id):
            return True
    return False


def needed(truth: Claim, grid: Grid | None = None) -> list[NeedToKnow]:
    """Every party (and its roster cell) that must know this fact, whether or not it knows it already."""
    cfg = _notify()
    out: list[NeedToKnow] = []
    step = cfg["steps"].get(f"{truth.attribute}:{truth.value}") or cfg["steps"].get(f"{truth.attribute}:*")
    if step:
        for lst in library().values():
            for s in lst.steps:
                if s.id != step:
                    continue
                for party in s.notify:
                    if party_kind(party) != "cell":
                        continue                              # filings and publications: feature 08
                    for cell in cells_for(party):
                        out.append(NeedToKnow(party, cell, f"step '{s.label}' passed ({lst.label})"))
    asset = grid.assets.get(truth.asset_id) if grid and truth.asset_id else None
    if asset and asset.region and truth.attribute in cfg["region_dso_attributes"]:
        for dso in regions().get(asset.region, {}).get("dso", []):
            out.append(NeedToKnow(dso, "DSO", f"DSO for {asset.region}"))
    return out


def needed_cells(truth: Claim, grid: Grid | None = None) -> set[str]:
    return {canonical_cell(n.cell) for n in needed(truth, grid)}


def who_needs(ctx: Context, truth: Claim, since: datetime, at: datetime, grid: Grid | None = None) -> list[NeedToKnow]:
    seen, result = set(), []
    for n in needed(truth, grid):
        if (n.party, n.cell) in seen or n.cell == ctx.sender_cell(truth):
            continue
        seen.add((n.party, n.cell))
        if not knows(ctx, n.cell, truth, since, at):
            result.append(n)
    return result
