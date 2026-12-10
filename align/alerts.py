"""Alert cards at a moment (features 06-07): what changed, which decision is at risk, who should act,
and a ready draft. Severity red = action needed, amber = check. A low-certainty inference never gives red.

Kinds and titles follow productContext.md -> Alert.kind. Order: red first, then the oldest.
"""

from __future__ import annotations

from datetime import datetime

from align.drafts import make, say
from align.language import party_lang
from align.who_needs import knows, needed_cells, regions, who_needs
from core.assets import Grid
from core.conflict import conflicts, outbound_contradictions, picture, stale
from core.context import Context
from core.parties import canonical_cell
from core.schema import Alert, AssetState, Channel, Claim, Severity, SourceClass
from core.score import authority, customer_cells

AUTHORITY_REASON = "+2 said by"


def _with_unit(value: str, unit: str | None) -> str:
    return f"{value} {unit}" if unit else value


def asset_name(grid: Grid | None, asset_id: str) -> str:
    a = grid.assets.get(asset_id) if grid else None
    if a is None or a.kind == "circuit":
        return asset_id
    return a.name


def region_cells(grid: Grid | None) -> dict[str, str]:
    if grid is None:
        return {}
    profile = regions()
    return {aid: profile[a.region]["elia_cell"] for aid, a in grid.assets.items()
            if a.region in profile and isinstance(profile[a.region], dict) and "elia_cell" in profile[a.region]}


def region_lang(grid: Grid | None, asset_id: str) -> str | None:
    a = grid.assets.get(asset_id) if grid else None
    p = regions().get(a.region) if a and a.region else None
    lang = p.get("lang") if isinstance(p, dict) else None
    return lang.split("+")[0] if lang else None


def _confirmed_by_authority(state: AssetState | None) -> bool:
    return bool(state) and any(r.startswith(AUTHORITY_REASON) for r in state.score_reasons)


def _decision_at_risk(ctx: Context, cell: str, belief: Claim, at: datetime) -> str | None:
    """The stale cell's latest decision taken on or after its stale belief (a dispatch, a text, a promise)."""
    for d in sorted(ctx.decisions, key=lambda d: ctx.messages[d.message_id].sent_at if d.message_id in ctx.messages
                    else at, reverse=True):
        m = ctx.messages.get(d.message_id)
        if m and ctx.sender_cell(d.message_id) == cell and belief.recorded_at <= m.sent_at <= at:
            return d.summary
    return None


def build(ctx: Context, at: datetime, grid: Grid | None = None) -> list[Alert]:
    states = {(s.asset_id, s.attribute): s for s in picture(ctx, at, region_cells(grid))}
    alerts: dict[str, Alert] = {}

    def add(a: Alert) -> None:
        alerts.setdefault(a.id, a)

    # ---- conflicts
    for cf in conflicts(ctx, at):
        a, b = cf.sides[0], cf.sides[1]
        confirmed = all(s.kind.value == "confirmed" for s in cf.sides)
        state = states.get((cf.asset_id, cf.attribute))
        add(Alert(
            id=f"conflict:{cf.asset_id}:{cf.attribute}", kind="conflict",
            severity=Severity.red if confirmed else Severity.amber,
            title=f"Conflict: {asset_name(grid, cf.asset_id)} {cf.attribute}",
            what_changed=f"{a.value} ({ctx.chip(a.message_id)}) vs {b.value} ({ctx.chip(b.message_id)})",
            who_should_act=state.who_can_confirm if state else None,
            evidence_message_ids=[s.message_id for s in cf.sides],
            created_at=max(s.recorded_at for s in cf.sides),
        ))

    # ---- stale teams, open questions to the confirming cell, customer call-backs
    elia_cells = {canonical_cell(m.sender_cell) for m in ctx.messages.values()
                  if m.source_class is SourceClass.elia and m.sender_cell}
    for s in stale(ctx, at):
        said_in_public = ctx.messages.get(s.belief_claim.message_id)
        if not s.heard and said_in_public is not None and said_in_public.source_class is SourceClass.public:
            continue          # a public source's own words are watched as external mismatches (feature 12)
        state = states.get((s.asset_id, s.attribute))
        name = asset_name(grid, s.asset_id)
        lang = party_lang(ctx, s.cell, region_lang(grid, s.asset_id))
        by = ctx.sender_cell(s.truth_claim)
        heard_or_said = "heard" if s.heard else "said"
        what = (f"{name} {s.attribute} is {s.truth} since {s.since:%H:%M} ({ctx.chip(s.truth_claim.message_id)}); "
                f"{s.cell} last {heard_or_said} {s.believes} ({ctx.chip(s.belief_claim.message_id)})")
        supporting = state.supporting_claim_ids if state else []
        evidence = list(dict.fromkeys(
            [s.truth_claim.message_id]
            + [c.message_id for c in ctx.claims if c.id in supporting and c.recorded_at <= at][:5]
            + [s.belief_claim.message_id]))
        if s.cell in authority(s.attribute):
            # the cell that may confirm: ask it if nobody with authority confirmed yet; otherwise it is the source
            if not _confirmed_by_authority(state):
                add(Alert(
                    id=f"question:{s.asset_id}:{s.attribute}:{s.cell}", kind="question", severity=Severity.amber,
                    title=f"Open question: Can {s.cell} confirm {name} is {say(s.attribute, s.truth, None, 'en')}?",
                    what_changed=what, who_should_act=s.cell, evidence_message_ids=evidence, created_at=s.since,
                ))
            continue
        if canonical_cell(s.cell) in customer_cells():
            if _confirmed_by_authority(state):
                add(Alert(
                    id=f"customer_callback:{s.asset_id}:{s.attribute}:{s.cell}", kind="customer_callback",
                    severity=Severity.amber, title=f"Call back {s.cell}", what_changed=what,
                    who_should_act=by, evidence_message_ids=evidence, created_at=s.since,
                    draft=make("customer_callback", s.cell, lang, name, s.truth_claim, by, s.believes),
                ))
            continue
        risk = _decision_at_risk(ctx, s.cell, s.belief_claim, at)
        if (s.heard and canonical_cell(s.cell) in elia_cells and risk is None
                and canonical_cell(s.cell) not in needed_cells(s.truth_claim, grid)):
            # an Elia cell that only heard the old value, took no decision on it and is not on the fact's
            # notify list does not need a card (rule 27): no alert flood when a channel-wide post changes
            continue
        # a typed-in message nobody could vouch for is a weak report: it may warn, never in red (S1.4, rule 4)
        unverified = (said_in_public is not None and said_in_public.channel is Channel.live
                      and said_in_public.source_class is None)
        add(Alert(
            id=f"stale_team:{s.asset_id}:{s.attribute}:{s.cell}", kind="stale_team",
            severity=Severity.amber if s.inferred or unverified else Severity.red,
            title=f"{s.cell} is working with old information", what_changed=what,
            decision_at_risk=risk,
            who_should_act=by, evidence_message_ids=evidence,
            created_at=max(s.since, s.belief_claim.recorded_at),
            draft=make("stale_team", s.cell, lang, name, s.truth_claim, by, s.believes),
        ))

    # ---- outgoing texts that contradict the picture
    for oc in outbound_contradictions(ctx, at):
        c, t = oc.claim, oc.truth_claim
        add(Alert(
            id=f"outbound_check:{oc.message_id}:{c.asset_id}:{c.attribute}", kind="outbound_check",
            severity=Severity.red, title="Outgoing text contradicts the picture",
            what_changed=(f"{ctx.chip(oc.message_id)} says {asset_name(grid, c.asset_id)} {c.attribute} "
                          f"{_with_unit(c.value, c.unit)}; the picture then: {_with_unit(t.value, t.unit)} "
                          f"({ctx.chip(t.message_id)})"),
            who_should_act=ctx.sender_cell(oc.message_id), evidence_message_ids=[oc.message_id, t.message_id],
            created_at=c.recorded_at,
        ))

    # ---- who needs to know a confirmed change (parties that never held a belief about it)
    told_or_stale = {(a.id.split(":")[1], a.id.split(":")[2], a.id.split(":")[-1]) for a in alerts.values()
                     if a.kind in ("stale_team", "customer_callback", "question")}
    for (asset_id, attribute), state in states.items():
        truth = next((c for c in ctx.claims if c.id == state.supporting_claim_ids[-1]), None)
        if truth is None or truth.kind.value != "confirmed" or not _confirmed_by_authority(state):
            continue
        since = min(c.recorded_at for c in ctx.claims if c.id in state.supporting_claim_ids)
        parties = [n for n in who_needs(ctx, truth, since, at, grid)
                   if (asset_id, attribute, n.cell) not in told_or_stale and not knows(ctx, n.cell, truth, since, at)]
        if not parties:
            continue
        name = asset_name(grid, asset_id)
        first = parties[0]
        by = ctx.sender_cell(truth)
        add(Alert(
            id=f"who_needs_to_know:{asset_id}:{attribute}:{truth.value}", kind="who_needs_to_know",
            severity=Severity.amber,
            title=f"{len(parties)} parties need to know: {name} {say(attribute, truth.value, truth.unit, 'en')}",
            what_changed=(f"{name} {attribute} is {truth.value} ({ctx.chip(truth.message_id)}); not told yet: "
                          + ", ".join(f"{n.party} ({n.reason})" for n in parties)),
            who_should_act=by, evidence_message_ids=[truth.message_id], created_at=since,
            draft=make("who_needs_to_know", first.party, party_lang(ctx, first.cell, region_lang(grid, asset_id)),
                       name, truth, by),
        ))

    return sorted(alerts.values(), key=lambda a: (a.severity is not Severity.red, a.created_at, a.id))
