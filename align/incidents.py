"""Incidents and their checkpoint stages, recognised from claims (feature 08). Rules only.

An incident is opened on an asset when its claims match a type in config/incidents.json; its checklist
comes from the checkpoint library. A step is passed by the first confirmed claim that matches the step
rule (attribute:value). A notify party counts as told when an Elia message reaching one of its roster
cells (config/parties.json) carries the same fact on the same asset. core/checkpoints.py then says which
step is next and which party was told late, replay-safe.
"""

from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from core.assets import Grid
from core.checkpoints import library
from core.context import Context
from core.parties import cells_for, party_kind
from core.schema import Claim, ClaimKind, Incident, SourceClass, StepState
from core.values import same_value

ROOT = Path(__file__).resolve().parent.parent


@lru_cache
def _config() -> dict:
    return json.loads((ROOT / "config" / "incidents.json").read_text(encoding="utf-8"))


def _matches(c: Claim, rule: str) -> bool:
    attribute, _, value = rule.partition(":")
    return c.attribute == attribute and (value == "*" or same_value(attribute, c.value, c.unit, value, None))


def _strong(c: Claim) -> bool:
    return c.kind is ClaimKind.confirmed or c.is_correction


def _places(ctx: Context, c: Claim, words: list[str], kind: str | None, grid: Grid | None) -> bool:
    """The keyword belongs to this asset: it is in the claim's own quote, or the message speaks about this asset
    alone (of its kind). A briefing that lists five lines and mentions the E40 once does not put all five on it."""
    m = ctx.messages.get(c.message_id)
    if m is None:
        return False
    if any(w in (c.evidence_span or "").lower() for w in words):
        return True
    if not any(w in m.text.lower() for w in words):
        return False
    same_kind = {x.asset_id for x in ctx.claims if x.message_id == m.id and x.asset_id
                 and (not kind or not grid or x.asset_id not in grid.assets or grid.assets[x.asset_id].kind == kind)}
    return same_kind <= {c.asset_id}


def _detected(ctx: Context, grid: Grid | None, at: datetime) -> list[tuple[str, str, Claim]]:
    """(incident type, asset id, opening claim) for every asset whose claims match a type."""
    out = []
    by_asset: dict[str, list[Claim]] = {}
    for c in ctx.known(at):
        if c.asset_id:
            by_asset.setdefault(c.asset_id, []).append(c)
    for itype, rule in _config()["detect"].items():
        for asset_id, cs in by_asset.items():
            kind = grid.assets[asset_id].kind if grid and asset_id in grid.assets else None
            if rule.get("asset_kind") and kind != rule["asset_kind"]:
                continue
            hits = [c for c in cs if (not rule.get("attribute") or c.attribute == rule["attribute"])
                    and (not rule.get("value") or same_value(c.attribute, c.value, c.unit, rule["value"], None))]
            if not hits:
                continue
            words = [w.lower() for w in rule.get("keywords", [])]
            if words and not any(_places(ctx, c, words, rule.get("asset_kind"), grid) for c in cs):
                continue
            out.append((itype, asset_id, hits[0]))
    return out


def _told(ctx: Context, cells: set[str], asset_id: str, step_claim: Claim, at: datetime) -> datetime | None:
    for c in ctx.known(at):
        m = ctx.messages.get(c.message_id)
        if (m is None or m.source_class is not SourceClass.elia or c.asset_id != asset_id
                or c.recorded_at < step_claim.recorded_at
                or not same_value(c.attribute, c.value, c.unit, step_claim.value, step_claim.unit)
                or c.attribute != step_claim.attribute):
            continue
        if cells & (ctx.recipient_cells(c.message_id) | {ctx.sender_cell(c)}):
            return c.recorded_at
    return None


def incidents(ctx: Context, at: datetime, grid: Grid | None = None) -> list[Incident]:
    lib = library()
    rules = _config()["steps"]
    out = []
    for itype, asset_id, opening in _detected(ctx, grid, at):
        checklist = lib.get(itype)
        if checklist is None:
            continue
        cs = [c for c in ctx.known(at) if c.asset_id == asset_id and _strong(c)]
        states = []
        for step in checklist.steps:
            rule = rules.get(itype, {}).get(step.id)
            hit = next((c for c in cs if rule and _matches(c, rule)), None)
            if hit is None:
                continue
            notified = {}
            for party in step.notify:
                if party_kind(party) != "cell":
                    continue
                told = _told(ctx, set(cells_for(party)), asset_id, hit, at)
                if told is not None:
                    notified[party] = told
            states.append(StepState(step_id=step.id, passed_at=hit.recorded_at,
                                    evidence_message_ids=[hit.message_id], confirmed_by=ctx.sender_cell(hit),
                                    notified=notified))
        out.append(Incident(id=f"{itype}:{asset_id}", incident_type=itype, asset_ids=[asset_id],
                            opened_at=opening.recorded_at, owner_cell=ctx.sender_cell(opening),
                            checklist=checklist, steps=states))
    return out
