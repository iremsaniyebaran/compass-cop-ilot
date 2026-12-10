"""Management report (Elia's use case 3: "handover and management reports"). Rules only, no model.

One page for crisis management, the board or a minister's cabinet at a moment `at`: the grid in numbers, customers
and capacity, every incident with its stage and expected end, decisions running on wrong information, what was said
outside that contradicts the picture, who outside Elia is still waiting for us, and the next three actions.
Built from the same Snapshot as the Wall, so it never says something the Wall does not; every line keeps the
messages it comes from.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from align.alerts import asset_name
from align.decisions import risks
from align.snapshot import ScenarioData
from core.schema import AssetState, DecisionStatus, Snapshot

MAX_LINES = 8
OUTSIDE_KINDS = ("outbound_check", "external_mismatch", "update_needed")


class ReportLine(BaseModel):
    text: str
    detail: str | None = None
    tone: str = "info"                       # red | amber | green | info
    evidence_message_ids: list[str] = Field(default_factory=list)


class ReportSection(BaseModel):
    key: str
    title: str
    summary: str                             # the one-line answer a manager reads first
    lines: list[ReportLine] = Field(default_factory=list)


class Report(BaseModel):
    scenario: str
    at: datetime
    headline: str
    sections: list[ReportSection]


def _msgs(a: AssetState) -> list[str]:
    return list(dict.fromkeys(c.rsplit("/", 1)[0] for c in a.supporting_claim_ids))


def _hhmm(t: datetime | None) -> str:
    return t.strftime("%H:%M") if t else "–"


def _status_text(value: str) -> str:
    return {"out": "out of service", "partial": "partly in service", "in_service": "in service"}.get(value, value)


def report(data: ScenarioData, snap: Snapshot) -> Report:
    at, ctx, grid = snap.at, data.ctx, data.grid
    name = lambda aid: asset_name(grid, aid)

    # 1. grid status
    status = [a for a in snap.assets if a.attribute == "status"]
    count = {v: sum(1 for a in status if a.value == v) for v in ("out", "partial", "in_service")}
    out = sorted((a for a in status if a.value in ("out", "partial")), key=lambda a: a.as_of, reverse=True)
    grid_section = ReportSection(
        key="grid", title="Grid status",
        summary=f"{count['out']} out of service, {count['partial']} partly, {count['in_service']} back or in service",
        lines=[ReportLine(text=f"{name(a.asset_id)}: {_status_text(a.value)}",
                          detail=f"since {_hhmm(a.last_confirmed_at or a.as_of)} · confidence {a.score.value}",
                          tone="red" if a.value == "out" else "amber", evidence_message_ids=_msgs(a))
               for a in out[:MAX_LINES]],
    )

    # 2. customers and capacity: the current value per area, as the table holds it
    def numeric(a: AssetState) -> float | None:
        try:
            return float(a.value.replace(",", ""))
        except ValueError:
            return None

    customers = [a for a in snap.assets if a.attribute == "customers_off" and (numeric(a) or 0) > 0]
    capacity = [a for a in snap.assets if a.attribute == "loss_mw" and (numeric(a) or 0) > 0]
    sure = int(sum(numeric(a) or 0 for a in customers if a.kind.value == "confirmed"))
    unsure = int(sum(numeric(a) or 0 for a in customers if a.kind.value != "confirmed"))
    if customers:
        people = f"{sure:,} customers without power (confirmed)" + (f" + {unsure:,} unconfirmed" if unsure else "")
    else:
        people = "no customers reported without power"
    supply = ReportSection(
        key="supply", title="Customers and capacity",
        summary=people + (f"; {len(capacity)} capacity loss(es)" if capacity else ""),
        lines=[ReportLine(text=f"{name(a.asset_id)}: {a.value} customers without power",
                          detail=f"as of {_hhmm(a.last_confirmed_at or a.as_of)} · {a.kind.value}", tone="amber",
                          evidence_message_ids=_msgs(a)) for a in customers[:MAX_LINES]]
        + [ReportLine(text=f"{name(a.asset_id).removeprefix('system:')}: capacity lost {a.value}",
                      detail=f"as of {_hhmm(a.last_confirmed_at or a.as_of)} · {a.kind.value}", tone="amber",
                      evidence_message_ids=_msgs(a)) for a in capacity[:MAX_LINES]],
    )

    # 3. incidents: stage and expected end
    inc_lines = []
    for i in sorted(snap.incidents, key=lambda i: i.updated_at or i.opened_at, reverse=True):
        passed = {s.step_id for s in i.steps if s.passed_at and s.passed_at <= at}
        nxt = next((s.label for s in i.checklist.steps if s.id not in passed), None)
        done = len(passed) == len(i.checklist.steps)
        eta = f" · expected end {_hhmm(i.eta)} ({i.eta_by})" if i.eta else ""
        inc_lines.append(ReportLine(
            text=f"{i.checklist.label.split(' (')[0]} · {name(i.asset_ids[0])}",
            detail=(f"{len(passed)}/{len(i.checklist.steps)} steps"
                    + (" · all done" if done else f" · next: {nxt.split(' (')[0]}") + eta
                    + f" · {i.owner_cell} · last update {_hhmm(i.updated_at or i.opened_at)}"),
            tone="green" if done else "amber",
            evidence_message_ids=list(dict.fromkeys(
                [m for s in i.steps for m in s.evidence_message_ids]
                or [m for a in snap.assets if a.asset_id == i.asset_ids[0] for m in _msgs(a)])),   # no step yet: the asset's facts
        ))
    open_inc = sum(1 for line in inc_lines if line.tone != "green")
    incidents = ReportSection(key="incidents", title="Incidents",
                              summary=f"{len(inc_lines)} incident(s), {open_inc} still open", lines=inc_lines[:MAX_LINES])

    # 4. decisions running on wrong information
    found = risks(ctx, at)
    open_risks = [r for r in found if r.decision.status is DecisionStatus.at_risk]
    minutes = sum(r.minutes(at) for r in found)
    decisions = ReportSection(
        key="decisions", title="Decisions on wrong information",
        summary=(f"{len(open_risks)} still open, {len(found) - len(open_risks)} put right; "
                 f"{minutes} decision-minutes so far"),
        lines=[ReportLine(text=r.decision.summary,
                          detail=(f"{r.minutes(at)} min on wrong information (since {_hhmm(r.decision.at_risk_since)}): "
                                  f"it assumed {r.basis.value}, now {r.truth.value} · {r.decision.owner_cell}"),
                          tone="red", evidence_message_ids=r.evidence)
               for r in sorted(open_risks, key=lambda r: -r.minutes(at))[:MAX_LINES]],   # longest on wrong information first
    )

    # 5. what was said outside and does not match the picture
    said = [a for a in snap.alerts if a.kind in OUTSIDE_KINDS]
    outside = ReportSection(
        key="outside", title="Said outside",
        summary=f"{len(said)} public or official text(s) to correct" if said else "nothing published contradicts the picture",
        lines=[ReportLine(text=a.title, detail=a.what_changed, tone=a.severity.value,
                          evidence_message_ids=a.evidence_message_ids) for a in said[:MAX_LINES]],
    )

    # 6. who outside Elia is waiting for an answer
    waiting = [o for o in snap.obligations if o.answered_at is None or o.answered_at > at]
    overdue = [o for o in waiting if o.due_at and o.due_at <= at]
    requests = ReportSection(
        key="requests", title="Authorities and partners waiting",
        summary=f"{len(waiting)} open request(s), {len(overdue)} overdue",
        lines=[ReportLine(text=f"{o.requester}: {o.request}",
                          detail=f"asked {_hhmm(o.opened_at)} · due {_hhmm(o.due_at)} · {o.owner_cell or 'no owner yet'}",
                          tone="red" if o in overdue else "amber", evidence_message_ids=[o.message_id])
               for o in sorted(waiting, key=lambda o: o.due_at or at)[:MAX_LINES]],
    )

    # 7. the next three actions (the Wall's "Do now")
    nxt_actions, groups = [], set()
    for a in snap.alerts:
        if len(nxt_actions) == 3:
            break
        if a.group and a.group in groups:
            continue
        groups.add(a.group)
        nxt_actions.append(ReportLine(text=a.title, detail=f"{a.what_changed} · who: {a.who_should_act or '–'}",
                                      tone=a.severity.value, evidence_message_ids=a.evidence_message_ids))
    actions = ReportSection(key="actions", title="Next actions", summary="the first three cards of \"Do now\"",
                            lines=nxt_actions)

    read = sum(1 for m in ctx.messages.values() if m.sent_at <= at)
    headline = (f"{read} messages read · {count['out']} assets out · {open_inc} open incident(s) · "
                f"{len(open_risks)} decision(s) at risk · {len(overdue)} overdue request(s)")
    return Report(scenario=snap.scenario, at=at, headline=headline,
                  sections=[grid_section, supply, incidents, decisions, outside, requests, actions])
