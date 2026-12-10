"""Incidents and their checkpoint stages, recognised from claims (feature 08). Rules only.

An incident is opened on an asset when its claims match a type in config/incidents.json; its checklist
comes from the checkpoint library. A step is passed by the first confirmed claim that matches the step
rule (attribute:value). A notify party counts as told when an Elia message reaching one of its roster
cells (config/parties.json) carries the same fact on the same asset. core/checkpoints.py then says which
step is next and which party was told late, replay-safe.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from align.who_needs import regions
from core.assets import Grid
from core.checkpoints import library
from core.context import Context
from core.parties import canonical_cell, cells_for, elia_cells, field_region, party_kind
from core.schema import Claim, ClaimKind, Incident, IncidentLocation, SourceClass, StepState
from core.values import normalise, same_value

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


def _region_cell(grid: Grid | None, asset_id: str) -> str | None:
    a = grid.assets.get(asset_id) if grid else None
    profile = regions().get(a.region) if a else None
    return profile.get("elia_cell") if isinstance(profile, dict) else None


def _owner(ctx: Context, grid: Grid | None, asset_id: str, opening: Claim | None, steps: list,
           actor_cell: str | None = None) -> str:
    """The Elia cell that owns the incident: the asset's regional cell, else the Elia cell that reported it
    (a field team counts for its region), else the first cell that may confirm its first step.
    Never an outside party: a tweet or a DSO message can open an incident, it cannot own it."""
    region = _region_cell(grid, asset_id)
    if region:
        return region
    for cell in (actor_cell, ctx.sender_cell(opening) if opening else None):
        if not cell:
            continue
        if field_region(cell):
            return field_region(cell)
        if canonical_cell(cell) in elia_cells():
            return canonical_cell(cell)
    return canonical_cell(steps[0].confirmed_by_cells[0]) if steps and steps[0].confirmed_by_cells else "Main crisis room"


def _by(a: dict) -> str:
    return f"{a['actor_name']} ({a['actor_cell']})"


def _reported(a: dict) -> bool:
    """A "done" from someone who may not confirm the step (api/main.py): a report for crisis management."""
    try:
        return bool(json.loads(a.get("payload") or "{}").get("report"))
    except ValueError:
        return False


def _in_app(approvals: list[dict] | None, at: datetime) -> tuple[dict[str, dict], dict[str, dict], list[dict], dict[str, dict]]:
    """What people did in the app up to `at`: first confirmation per step, latest ETA per incident, opened incidents,
    and first report per step ("done" from someone who may not confirm it, waiting for crisis management)."""
    steps: dict[str, dict] = {}
    etas: dict[str, dict] = {}
    opened: list[dict] = []
    reports: dict[str, dict] = {}
    for a in approvals or []:
        if datetime.fromisoformat(a["at"]) > at:
            continue
        if a["kind"] == "confirm_step" and _reported(a):
            reports.setdefault(a["target_id"], a)
        elif a["kind"] == "confirm_step":
            steps.setdefault(a["target_id"], a)
        elif a["kind"] == "set_eta":
            etas[a["target_id"]] = a
        elif a["kind"] == "open_incident":
            opened.append(a)
    return steps, etas, opened, reports


def _location(grid: Grid | None, asset_id: str, opened: dict) -> IncidentLocation | None:
    """Where an incident opened in the app is, without any outside service: the phone's GPS if it sent one,
    else a known substation, else the first town or station name in the text the person wrote."""
    try:
        p = json.loads(opened.get("payload") or "{}")
    except ValueError:
        p = {}
    if isinstance(p.get("lat"), (int, float)) and isinstance(p.get("lon"), (int, float)):
        acc = p.get("accuracy")
        label = f"GPS ±{round(acc)} m" if isinstance(acc, (int, float)) else "GPS"
        return IncidentLocation(lon=float(p["lon"]), lat=float(p["lat"]), source="gps", label=label)
    if grid is None:
        return None
    a = grid.assets.get(asset_id)
    if a is not None and a.lon is not None and a.lat is not None:
        return IncidentLocation(lon=a.lon, lat=a.lat, source="asset", label=a.name)
    hit = grid.place(asset_id)
    if hit is not None:
        return IncidentLocation(lon=hit[1], lat=hit[2], source="place", label=hit[0])
    return None


def _clock(text: str, said_at: datetime) -> datetime | None:
    """'19:30' said at `said_at` -> the next such moment: '07:00' said in the evening is tomorrow morning;
    a time just passed (up to 6 h) is not an expected end at all."""
    kind, minutes = normalise("eta", text)
    if kind != "time":
        return None
    when = said_at.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)
    if when < said_at:
        if said_at - when <= timedelta(hours=6):
            return None
        when += timedelta(days=1)
    return when


def incidents(ctx: Context, at: datetime, grid: Grid | None = None, approvals: list[dict] | None = None) -> list[Incident]:
    """Incidents recognised from claims, plus what people did in the app (`approvals` from the ledger):
    incidents they opened, steps they confirmed (a field team on site, a cell) and the expected end they gave."""
    lib = library()
    rules = _config()["steps"]
    confirmed, etas, opened, reports = _in_app(approvals, at)
    found: list[tuple[str, str, Claim | None, dict | None]] = [(t, a, c, None) for t, a, c in _detected(ctx, grid, at)]
    ids = {f"{t}:{a}" for t, a, _, _ in found}
    for a in opened:                                     # opened in the app: "pylon down at Bastogne 14"
        itype, _, place = a["target_id"].partition(":")
        asset_id = (grid.resolve(place) if grid else None) or place
        if itype in lib and f"{itype}:{asset_id}" not in ids:
            found.append((itype, asset_id, None, a))
            ids.add(f"{itype}:{asset_id}")
    out = []
    for itype, asset_id, opening, opened_by in found:
        checklist = lib.get(itype)
        if checklist is None:
            continue
        inc_id = f"{itype}:{asset_id}"
        cs = [c for c in ctx.known(at) if c.asset_id == asset_id and _strong(c)]
        states = []
        for step in checklist.steps:
            rule = rules.get(itype, {}).get(step.id)
            hit = next((c for c in cs if rule and _matches(c, rule)), None)
            by_hand = confirmed.get(f"{inc_id}:{step.id}")
            if hit is None and by_hand is None:
                report = reports.get(f"{inc_id}:{step.id}")
                if report is not None:          # said done, not confirmed yet: crisis management decides
                    states.append(StepState(step_id=step.id, reported_by=_by(report),
                                            reported_at=datetime.fromisoformat(report["at"])))
                continue
            notified = {}
            if hit is not None:
                for party in step.notify:
                    if party_kind(party) != "cell":
                        continue
                    told = _told(ctx, set(cells_for(party)), asset_id, hit, at)
                    if told is not None:
                        notified[party] = told
            hand_at = datetime.fromisoformat(by_hand["at"]) if by_hand else None
            if hit is not None and (hand_at is None or hit.recorded_at <= hand_at):
                states.append(StepState(step_id=step.id, passed_at=hit.recorded_at,
                                        evidence_message_ids=[hit.message_id], confirmed_by=ctx.sender_cell(hit),
                                        notified=notified))
            else:
                states.append(StepState(step_id=step.id, passed_at=hand_at, confirmed_by=_by(by_hand),
                                        evidence_message_ids=[hit.message_id] if hit else [], notified=notified,
                                        by_hand=True))
        opened_at = opening.recorded_at if opening else datetime.fromisoformat(opened_by["at"])
        eta, eta_by, eta_at = None, None, None
        if inc_id in etas:
            e = etas[inc_id]
            set_at = datetime.fromisoformat(e["at"])
            eta, eta_by, eta_at = _clock(json.loads(e["payload"]).get("eta", ""), set_at), _by(e), set_at
        else:          # the latest ETA an Elia cell said about the asset (an outside party's guess is not ours)
            for c in sorted((c for c in ctx.known(at) if c.asset_id == asset_id and c.attribute == "eta"
                             and canonical_cell(ctx.sender_cell(c)) in elia_cells()), key=lambda c: c.recorded_at):
                when = _clock(c.value, c.recorded_at)
                if when is None and c.valid_until and c.valid_until > c.recorded_at:
                    when = c.valid_until
                if when is not None:
                    eta, eta_by, eta_at = when, ctx.sender_cell(c), c.recorded_at
        updated = max([opened_at] + [st.passed_at for st in states if st.passed_at] + ([eta_at] if eta_at else []))
        out.append(Incident(
            location=_location(grid, asset_id, opened_by) if opened_by else None,
            id=inc_id, incident_type=itype, asset_ids=[asset_id], opened_at=opened_at,
            owner_cell=_owner(ctx, grid, asset_id, opening, checklist.steps, opened_by["actor_cell"] if opened_by else None),
            checklist=checklist, steps=states, opened_by=_by(opened_by) if opened_by else None,
            eta=eta, eta_by=eta_by if eta else None, updated_at=updated,
        ))
    return out
