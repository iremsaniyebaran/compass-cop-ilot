"""'I just walked in' (feature 13): the whole crisis on one page, every line with its sources.

Built by rules from the Snapshot at `at` (sourced claims, incidents, alerts, obligations): no line without a
source message (CatchUpLine.message_ids is never empty). Sentences come from templates; a model may polish
the wording later (prompts/catchup.md) but never adds a fact.

  situation        at most 5 lines: each incident's latest step, the key figures, what is still out, how many
                   things need action now
  turning points   corrections and checkpoint steps, latest last
  decisions at risk decisions an alert says rest on information that has changed
  still open       unanswered requests, open questions, alerts with someone to act, owners first
  said outside     what outside parties say wrongly, what we said that no longer holds, our latest texts out
"""

from __future__ import annotations

import re

from align.alerts import asset_name
from align.drafts import say
from align.snapshot import ScenarioData
from core.conflict import corrections
from core.schema import Alert, CatchUp, CatchUpLine, Severity, Snapshot

MAX_SITUATION, MAX_LINES = 5, 6     # one screen: the chips already show time, channel and cell
CHIP = re.compile(r"\s*\(\d\d:\d\d · [^)]*\)")
KEY_FIGURES = {"loss_mw": "generation lost", "customers_off": "customers without power",
               "load_shedding": "load shedding", "adequacy_margin": "adequacy margin"}
ACT_KINDS = ("late_notification", "external_mismatch", "stale_team", "customer_callback", "conflict",
             "outbound_check", "update_needed", "who_needs_to_know", "question")


def _uniq(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(i for i in ids if i))


def _short(label: str) -> str:
    """'Loss confirmed by national dispatch (publication clock starts: ...)' -> 'Loss confirmed by national dispatch'."""
    return re.sub(r"\s*\([^)]*\)", "", label).strip()


def _fact(name: str, attribute: str) -> str:
    """'load-shedding' + 'load_shedding' -> 'load-shedding'; 'offshore' + 'loss_mw' -> 'offshore loss mw'."""
    words = attribute.replace("_", " ")
    return name if words in name.lower().replace("-", " ") else f"{name} {words}"


def _line(text: str, ids: list[str], **kw) -> CatchUpLine | None:
    """A line with its sources; '(16:57 · Teams · CCI)' inside the text is dropped, the chip shows it."""
    ids = _uniq(ids)
    return CatchUpLine(text=CHIP.sub("", text), message_ids=ids, **kw) if ids else None


def _situation(data: ScenarioData, snap: Snapshot, claim_msg: dict[str, str]) -> list[CatchUpLine]:
    grid, out = data.grid, []
    for inc in sorted(snap.incidents, key=lambda i: i.opened_at):
        passed = [s for s in inc.steps if s.passed_at and s.passed_at <= snap.at]
        if not passed:
            continue
        last = max(passed, key=lambda s: s.passed_at)
        label = next((s.label for s in inc.checklist.steps if s.id == last.step_id), last.step_id)
        waiting = [a.title.split(" still waiting")[0] for a in snap.alerts
                   if a.kind == "late_notification" and a.id.startswith(f"late_notification:{inc.id}:")]
        text = f"{asset_name(grid, inc.asset_ids[0])}: {_short(label)} at {last.passed_at:%H:%M}"
        text += f"; still to tell: {', '.join(dict.fromkeys(waiting))}." if waiting else "."
        out.append(_line(text, last.evidence_message_ids, owner=inc.owner_cell, flag="red" if waiting else None))
    out_of_service = [s for s in snap.assets if s.attribute == "status" and s.value == "out"]
    if out_of_service:
        names = ", ".join(asset_name(grid, s.asset_id) for s in out_of_service)
        out.append(_line(f"Still out of service: {names}.",
                         [claim_msg.get(s.supporting_claim_ids[-1], "") for s in out_of_service if s.supporting_claim_ids]))
    with_incident = {inc.asset_ids[0] for inc in snap.incidents}
    for s in snap.assets:
        if s.attribute in KEY_FIGURES and not (s.attribute == "customers_off" and s.asset_id in with_incident):
            when = s.last_confirmed_at or s.as_of
            value = say(s.attribute, s.value, None, "en")
            what = value if s.attribute == "customers_off" else f"{KEY_FIGURES[s.attribute]} {value}"
            out.append(_line(f"{asset_name(grid, s.asset_id)}: {what} (since {when:%H:%M}, {s.score.value} confidence).",
                             [claim_msg.get(i, "") for i in s.supporting_claim_ids]))
    red = [a for a in snap.alerts if a.severity is Severity.red]
    if red:
        out.append(_line(f"{len(red)} {'thing needs' if len(red) == 1 else 'things need'} action now (see Still open).",
                         [a.evidence_message_ids[0] for a in red if a.evidence_message_ids], flag="red"))
    lines = [x for x in out if x]
    if len(lines) > MAX_SITUATION:                       # keep the action count, cut from the middle
        lines = lines[:MAX_SITUATION - 1] + lines[-1:] if red else lines[:MAX_SITUATION]
    return lines


def _turning_points(data: ScenarioData, snap: Snapshot) -> list[CatchUpLine]:
    out, seen = [], set()
    for cr in corrections(data.ctx, snap.at):
        key = (cr.asset_id, cr.attribute, cr.new_value)
        if key in seen:
            continue
        seen.add(key)
        olds = " / ".join(cr.old_values)
        out.append(_line(f"{_fact(asset_name(data.grid, cr.asset_id), cr.attribute)} corrected: "
                         f"{olds} → {cr.new_value} ({data.ctx.sender_cell(cr.claim)}).",
                         [cr.claim.message_id] + [r.message_id for r in cr.replaced[-1:]],
                         at=cr.claim.recorded_at, flag="corrected"))
    for inc in snap.incidents:
        labels = {s.id: s.label for s in inc.checklist.steps}
        for s in inc.steps:
            if s.passed_at and s.passed_at <= snap.at:
                out.append(_line(f"{asset_name(data.grid, inc.asset_ids[0])}: {_short(labels.get(s.step_id, s.step_id))}.",
                                 s.evidence_message_ids, at=s.passed_at))
    lines = sorted((x for x in out if x), key=lambda x: x.at)
    return lines[-MAX_LINES:]


def _decisions(snap: Snapshot) -> list[CatchUpLine]:
    out, seen = [], set()
    for a in snap.alerts:
        if a.decision_at_risk and a.decision_at_risk not in seen:
            seen.add(a.decision_at_risk)
            out.append(_line(f"{a.decision_at_risk} ({a.title}).", a.evidence_message_ids,
                             owner=a.who_should_act, flag=a.severity.value))
    return [x for x in out if x][:MAX_LINES]


def _still_open(snap: Snapshot) -> list[CatchUpLine]:
    out: list[tuple[int, CatchUpLine | None]] = []
    for ob in snap.obligations:
        if ob.answered_at is None or ob.answered_at > snap.at:
            late = ob.due_at is not None and ob.due_at <= snap.at
            out.append((0 if late else 1, _line(f"{ob.requester} asked: {_short(ob.request)}" + (
                f" (due {ob.due_at:%H:%M})" if ob.due_at else ""), [ob.message_id], owner=ob.owner_cell,
                flag="red" if late else "amber")))
    for q in snap.questions:
        if q.closed_at is None or q.closed_at > snap.at:
            out.append((1, _line(f"Open question: {q.text}", [re.sub(r"/q\d+$", "", q.id)],
                                 owner=q.can_answer, flag="amber")))
    for a in snap.alerts:
        if a.kind in ACT_KINDS and (a.draft is None or a.draft.status.value == "proposed"):
            out.append((0 if a.severity is Severity.red else 2,
                        _line(_short(a.title), a.evidence_message_ids, owner=a.who_should_act, flag=a.severity.value)))
    lines = [x for _, x in sorted(((r, x) for r, x in out if x), key=lambda p: p[0])]
    seen, result = set(), []
    for x in lines:
        if x.text not in seen:
            seen.add(x.text)
            result.append(x)
    return result[:MAX_LINES]


def _said_outside(data: ScenarioData, snap: Snapshot, alerts: dict[str, Alert]) -> list[CatchUpLine]:
    ctx, out = data.ctx, []
    for x in snap.mismatches:
        open_ = x.resolved_at is None or x.resolved_at > snap.at
        text = f"{x.party} says “{x.says}”" + ("" if open_ else f", corrected {x.resolved_at:%H:%M}")
        out.append(_line(text, [x.message_id], at=x.detected_at,
                         flag=("red" if x.source_class.value != "public" else "amber") if open_ else "corrected"))
    for a in alerts.values():
        if a.kind in ("outbound_check", "update_needed"):
            tag = "contradicts the picture" if a.kind == "outbound_check" else "update needed"
            said = re.sub(r"^\d\d:\d\d · \w+ · ", "", a.what_changed)       # '15:02 · Email · CCC says' -> 'CCC says'
            out.append(_line(said, a.evidence_message_ids, at=a.created_at, flag=tag))
    sent = sorted((m for m in ctx.messages.values() if m.outbound and m.sent_at <= snap.at), key=lambda m: m.sent_at)
    for m in sent[-2:]:
        to = ", ".join(m.recipients[:2]) or m.channel.value
        first = m.text.strip().splitlines()[0][:90]
        out.append(_line(f"To {to}: {first}", [m.id], at=m.sent_at))
    lines = [x for x in out if x]
    flagged = [x for x in lines if x.flag]
    return (flagged[-(MAX_LINES - 2):] + [x for x in lines if not x.flag])[-MAX_LINES:]


def catchup(data: ScenarioData, snap: Snapshot) -> CatchUp:
    claim_msg = {c.id: c.message_id for c in data.ctx.claims}
    return CatchUp(
        scenario=data.scenario, as_of=snap.at,
        situation=_situation(data, snap, claim_msg),
        turning_points=_turning_points(data, snap),
        decisions_at_risk=_decisions(snap),
        still_open=_still_open(snap),
        said_outside=_said_outside(data, snap, {a.id: a for a in snap.alerts}),
    )

