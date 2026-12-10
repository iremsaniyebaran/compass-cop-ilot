"""One moment of a scenario: picture, alerts, incidents, obligations, channels (features 08-09).

ScenarioData holds what does not change during a replay (messages, claims, decisions, questions, grid,
heartbeats). snapshot(data, at) only looks at what was known at `at`.

Alerts added here on top of align/alerts.py (06-07):
  late_notification  a checkpoint step passed and a party that must know was not told in time (still open
                     at `at`); red when the step's notify time is 5 min or less (safety), else amber. It
                     replaces the stale_team alert for the same party and asset (one card per problem).
                     Filings and publications (CCB, transparency platform / IIP) have no evidence channel in
                     the data: they give no alert yet.
  obligation_due     an outside party asked and is still waiting past its due time (amber; red past 30 min
                     or for an authority).
  channel_down       a channel missed two heartbeats: facts from it may be out of date.
Feature 12 adds external_mismatch and update_needed (align/outbound_check.py).
Feature 17: a decision at risk (align/decisions.py) adds its line to the card that already shows the same
problem (stale team, late notification, outgoing text, external mismatch, call-back); otherwise it gets a
card of its own, "Decision at risk: {decision}".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from align.alerts import asset_name, build, region_cells
from align.beliefs import beliefs
from align.decisions import Risk, risks
from align.drafts import make
from align.incidents import incidents as find_incidents
from align.language import party_lang
from align.obligations import obligations as find_obligations
from align.obligations import red_after
from align.outbound_check import alerts as outside_alerts
from align.who_needs import _notify
from core.assets import Grid
from core.channel_health import status
from core.checkpoints import lagging_notifications
from core.conflict import picture, stale
from core.context import Context
from core.parties import cells_for, party_kind
from core.schema import (
    Alert,
    ChannelHealth,
    DecisionStatus,
    Heartbeat,
    Question,
    Severity,
    Snapshot,
    SourceClass,
)
from sim.heartbeats import sources as hb_sources


@dataclass
class ScenarioData:
    scenario: str
    ctx: Context
    grid: Grid | None = None
    questions: list[Question] = field(default_factory=list)
    heartbeats: list[Heartbeat] = field(default_factory=list)
    approvals: list[dict] = field(default_factory=list)      # what people did in the app (ledger), for incidents

    @property
    def start(self) -> datetime:
        return min(m.sent_at for m in self.ctx.messages.values())

    @property
    def end(self) -> datetime:
        return max(m.sent_at for m in self.ctx.messages.values())


def _late_alerts(data: ScenarioData, at: datetime, incs) -> tuple[list[Alert], set[tuple[str, str]]]:
    """Late-notification alerts, and the (asset, cell) pairs they cover."""
    ctx, out, covered = data.ctx, [], set()
    behind = stale(ctx, at)              # one entry per (asset, attribute, cell): who still believes what
    for inc in incs:
        steps = {s.id: s for s in inc.checklist.steps}
        state = {s.step_id: s for s in inc.steps}
        for step_id, party, minutes in lagging_notifications(inc, at):
            told = state[step_id].notified.get(party)
            if (told is not None and told <= at) or party_kind(party) != "cell":
                continue                     # told already (late, but closed), or a filing/publication
            step = steps[step_id]
            asset = inc.asset_ids[0]
            ev = state[step_id].evidence_message_ids
            first_cell = cells_for(party)[0]
            hit = next((c for c in ctx.claims if c.message_id in ev and c.asset_id == asset), None)
            draft = None
            if hit is not None:
                by = ctx.sender_cell(hit)
                old = next((s.believes for s in behind
                            if s.asset_id == asset and s.attribute == hit.attribute and s.cell == first_cell), None)
                # nothing told before: plain information; otherwise say the old value no longer holds
                draft = make("stale_team" if old else "who_needs_to_know", first_cell, party_lang(ctx, first_cell), asset_name(data.grid, asset),
                             hit, by, old)
            red = (step.notify_deadlines.get(party, step.notify_within_min) or 99) <= 5
            covered |= {(asset, c) for c in cells_for(party)}
            party_cells = set(cells_for(party))
            # evidence: the step, every message repeating the same fact since, and the waiting party's own words
            ev = list(dict.fromkeys(ev + [
                c.message_id for c in ctx.known(at)
                if hit is not None and c.asset_id == asset and c.attribute == hit.attribute
                and c.recorded_at >= hit.recorded_at
                and (c.value == hit.value or ctx.sender_cell(c) in party_cells)
            ] + [
                m.id for m in ctx.messages.values()
                if ctx.sender_cell(m.id) in party_cells and state[step_id].passed_at <= m.sent_at <= at
            ]))
            out.append(Alert(
                id=f"late_notification:{inc.id}:{step_id}:{party}", kind="late_notification",
                severity=Severity.red if red else Severity.amber,
                title=f"{party} still waiting: {step.label}",
                what_changed=(f"{asset_name(data.grid, asset)}: '{step.label}' passed at "
                              f"{state[step_id].passed_at:%H:%M} ({ctx.chip(ev[0])}); {party} not told after "
                              f"{minutes} min"),
                who_should_act=inc.owner_cell, draft=draft, evidence_message_ids=ev,
                created_at=state[step_id].passed_at,
            ))
    return out, covered


def _obligation_alerts(data: ScenarioData, at: datetime) -> list[Alert]:
    out = []
    for due in find_obligations(data.ctx, data.questions, at):
        ob = due.obligation
        if due.overdue_since is None:
            continue
        waited = int((at - (ob.opened_at if due.kind == "question" else due.overdue_since)).total_seconds() // 60)
        red = ob.source_class is SourceClass.authority or at - due.overdue_since >= red_after()
        age = f"{waited} min" if waited < 60 else f"{waited // 60} h {waited % 60} min"
        out.append(Alert(
            id=ob.id, kind="obligation_due", severity=Severity.red if red else Severity.amber,
            title=f"{ob.requester} asked {age} ago",
            what_changed=f"{ob.request} ({data.ctx.chip(ob.message_id)}); due {ob.due_at:%H:%M}",
            who_should_act=ob.owner_cell, evidence_message_ids=[ob.message_id], created_at=ob.due_at,
        ))
    return out


def _channel_alerts(data: ScenarioData, at: datetime, channels: dict[str, ChannelHealth]) -> list[Alert]:
    out = []
    for source, health in channels.items():
        if health is not ChannelHealth.down:
            continue
        last = max((h.at for h in data.heartbeats if h.source == source and h.at <= at), default=None)
        if last is None:
            continue      # no heartbeat yet (the first minutes of a replay): not an outage, nothing to act on
        silent = int((at - last).total_seconds() // 60)
        out.append(Alert(
            id=f"channel_down:{source}", kind="channel_down", severity=Severity.red,
            title=f"{source.capitalize()} silent for {silent} min",
            what_changed=(f"No heartbeat from {source} since {last:%H:%M}. Facts from it may be out of date; "
                          f"use another channel for critical messages."),
            evidence_message_ids=[], created_at=last,
        ))
    return out


def _covers(a: Alert, r: Risk) -> bool:
    asset, attr, _ = r.decision.depends_on[0]
    mid = r.decision.message_id
    parties = r.parties or {r.decision.owner_cell}
    if a.kind in ("stale_team", "customer_callback"):
        return any(a.id == f"{a.kind}:{asset}:{attr}:{p}" for p in parties)
    if a.kind == "late_notification":                # same asset, same step (the fact the decision waits for)
        steps = _notify()["steps"]
        step = steps.get(f"{attr}:{r.truth.value}") or steps.get(f"{attr}:*")
        party = a.id.rsplit(":", 1)[-1]
        return (step is not None and f":{asset}:" in f"{a.id}:" and a.id.endswith(f":{step}:{party}")
                and party_kind(party) == "cell" and bool(set(cells_for(party)) & parties))
    if a.kind in ("outbound_check", "update_needed"):
        return a.id.startswith(f"{a.kind}:{mid}:")
    if a.kind == "external_mismatch":
        return a.id.startswith(f"mismatch:{mid}:")
    return False


def _decision_alerts(data: ScenarioData, at: datetime, alerts: list[Alert], found: list[Risk]) -> list[Alert]:
    """Annotate the card that shows the same problem; give the rest a card of their own."""
    ctx, out = data.ctx, list(alerts)
    for r in found:
        if r.decision.status is not DecisionStatus.at_risk:
            continue
        d, b, t = r.decision, r.basis, r.truth
        hit = next((n for n, a in enumerate(out) if _covers(a, r)), None)
        if hit is not None:
            if out[hit].decision_at_risk is None:
                out[hit] = out[hit].model_copy(update={"decision_at_risk": d.summary})
            continue
        name = asset_name(data.grid, b.asset_id)
        outside = sorted(r.parties)
        to = outside[0] if outside else d.owner_cell
        draft = make("stale_team", to, party_lang(ctx, to), name, t, ctx.sender_cell(t), b.value)
        out.append(Alert(
            id=f"decision_at_risk:{d.id}", kind="decision_at_risk",
            severity=Severity.red if d.external or d.kind.value in ("dispatch", "promise") else Severity.amber,
            title=f"Decision at risk: {d.summary}",
            what_changed=(f"{d.summary} ({ctx.chip(d.message_id)}) rests on {name} {b.attribute} {b.value}; "
                          f"the picture: {t.value} since {d.at_risk_since:%H:%M} ({ctx.chip(t.message_id)})"),
            decision_at_risk=d.summary, who_should_act=ctx.sender_cell(t), draft=draft,
            evidence_message_ids=r.evidence, created_at=d.at_risk_since,
        ))
    return out


def _field_alerts(data: ScenarioData, incs: list) -> list[Alert]:
    """An incident a person opened in the app (a field team: "pylon down at Bastogne") is news for the crisis room
    until its checklist is done: one red card, so it reaches the Wall's "Do now", not only the Incidents tab."""
    out = []
    for inc in incs:
        if not inc.opened_by:
            continue
        done = sum(1 for st in inc.steps if st.passed_at)
        total = len(inc.checklist.steps)
        if total and done >= total:
            continue
        where = ", ".join(asset_name(data.grid, a) for a in inc.asset_ids)
        out.append(Alert(
            id=f"field_report:{inc.id}", kind="field_report", severity=Severity.red,
            title=f"New from the field: {inc.checklist.label.lower()} at {where}",
            what_changed=(f"Opened by {inc.opened_by} at {inc.opened_at:%H:%M}. {done} of {total} checkpoints done; "
                          f"owner: {inc.owner_cell}."),
            who_should_act=inc.owner_cell, evidence_message_ids=[], created_at=inc.opened_at,
        ))
    return out


def _step_reports(data: ScenarioData, incs: list) -> list[Alert]:
    """A step someone said is done but may not confirm (a field team on a CCC or CISO step): crisis management
    confirms it with one click (Wall), then the checklist moves on."""
    out = []
    for inc in incs:
        labels = {s.id: s for s in inc.checklist.steps}
        where = ", ".join(asset_name(data.grid, a) for a in inc.asset_ids)
        for st in inc.steps:
            if st.passed_at or not st.reported_by or st.reported_at is None:
                continue
            step = labels.get(st.step_id)
            label = step.label if step else st.step_id
            who = ", ".join(step.confirmed_by_cells) if step else "another cell"
            out.append(Alert(
                id=f"step_report:{inc.id}:{st.step_id}", kind="step_report", severity=Severity.red,
                title=f"Confirm: {st.reported_by} says '{label}' is done at {where}",
                what_changed=(f"{inc.checklist.label}: {st.reported_by} marked this step done at {st.reported_at:%H:%M}. "
                              f"Only {who} or crisis management may confirm it; the checklist waits until then."),
                who_should_act="Main crisis room", evidence_message_ids=[], created_at=st.reported_at,
            ))
    return out


# parties whose waiting is a safety matter: a fire brigade kept 30 m away, police closing a motorway
SAFETY_PARTIES = {"fire", "police", "Fire & rescue", "Police"}
PER_PARTY = ("late_notification", "stale_team")      # one card per party: grouped per step / fact on the screen


SAFETY_FRESH = timedelta(minutes=60)   # an amber safety card older than this is listed by severity like the rest


def _prioritise(ctx, alerts: list[Alert], obligation_msg: dict[str, str], at: datetime) -> list[Alert]:
    """"Do now" order: life safety first (fire or police waiting for us; red, or amber from the last hour), then red,
    then amber;
    newest first in each, so the card that just appeared is on top and a card open since the afternoon sinks
    (it stays listed)."""
    out = []
    for a in alerts:
        party = a.id.rsplit(":", 1)[-1] if a.kind in PER_PARTY else None
        asker = ctx.sender_cell(obligation_msg[a.id]) if a.id in obligation_msg else None
        safety = (party in SAFETY_PARTIES or asker in SAFETY_PARTIES) and (
            a.severity is Severity.red or at - a.created_at <= SAFETY_FRESH)
        safety = safety or (a.kind == "field_report" and at - a.created_at <= SAFETY_FRESH)   # just reported on site
        priority = 0 if safety else 1 if a.severity is Severity.red else 2
        group = a.id.rsplit(":", 1)[0] if party else None
        out.append(a.model_copy(update={"priority": priority, "group": group}))
    out.sort(key=lambda a: (a.priority, a.severity is not Severity.red, -a.created_at.timestamp(), a.id))
    return out


def snapshot(data: ScenarioData, at: datetime) -> Snapshot:
    ctx = data.ctx
    incs = find_incidents(ctx, at, data.grid, data.approvals)
    channels = status(data.heartbeats, hb_sources(data.heartbeats), at) if data.heartbeats else {}
    late, covered = _late_alerts(data, at, incs)
    alerts = [a for a in build(ctx, at, data.grid)
              if not (a.kind == "stale_team"
                      and any(a.id.startswith(f"stale_team:{asset}:") and a.id.endswith(f":{cell}")
                              for asset, cell in covered))]
    outside, mismatches = outside_alerts(ctx, at, data.grid)
    # an open external mismatch replaces the stale-team card of the same party on the same fact
    truths = {c.id: c for c in ctx.claims}
    said = {f"stale_team:{t.asset_id}:{t.attribute}:{x.party}" for x in mismatches
            if (x.resolved_at is None or x.resolved_at > at) and (t := truths.get(x.truth_claim_ids[0]))}
    alerts = [a for a in alerts if a.kind != "stale_team" or a.id not in said]
    alerts += late + outside + _obligation_alerts(data, at) + _channel_alerts(data, at, channels)
    alerts += _field_alerts(data, incs) + _step_reports(data, incs)
    found = risks(ctx, at)
    alerts = _decision_alerts(data, at, alerts, found)
    dues = find_obligations(ctx, data.questions, at)
    alerts = _prioritise(ctx, alerts, {d.obligation.id: d.obligation.message_id for d in dues}, at)
    answered = {d.obligation.id.removeprefix("obligation:"): d.obligation.answered_at for d in dues}
    questions = [q.model_copy(update={"closed_at": answered.get(q.id)}) for q in data.questions if q.opened_at <= at]
    return Snapshot(
        scenario=data.scenario, at=at, assets=picture(ctx, at, region_cells(data.grid)), alerts=alerts,
        incidents=incs, obligations=[d.obligation for d in dues], channels=channels, questions=questions,
        mismatches=mismatches, decisions=[r.decision for r in found], beliefs=beliefs(ctx, at, data.grid),
    )
