"""Findings for sim/evaluate.py: replay the alerts over a scenario and keep each alert's first appearance.

Minimal version for features 06-07 (feature 14 adds the scorecard). Category mapping to the answer key:
  conflict                                        -> conflict
  stale_team / customer_callback, party outside Elia -> outdated_partner
  outbound_check                                  -> outbound_inconsistent
  late_notification, party outside Elia            -> outdated_partner
  obligation_due                                  -> unanswered_request
  external_mismatch                               -> external_mismatch
  every decision at risk (align/decisions.py)     -> decision_at_risk (its message, the new value, the fix)
Each finding cites every evidence message the alert showed while it was open, as {channel, time, source_file}.
"""

from __future__ import annotations

from datetime import datetime

from align.decisions import risks
from align.snapshot import ScenarioData, snapshot
from core.parties import canonical_cell, elia_cells
from core.schema import Alert


def _category(a: Alert) -> str | None:
    if a.kind == "conflict":
        return "conflict"
    if a.kind == "outbound_check":
        return "outbound_inconsistent"
    if a.kind == "obligation_due":
        return "unanswered_request"
    if a.kind == "external_mismatch":
        return "external_mismatch"
    if a.kind == "decision_at_risk":
        return None                                       # counted once per decision, below
    if a.kind in ("stale_team", "customer_callback", "late_notification"):
        party = a.id.split(":")[-1]
        return None if canonical_cell(party) in elia_cells() else "outdated_partner"
    return None


def replay(data: ScenarioData, times: list[datetime] | None = None) -> list[dict]:
    """First appearance of every alert, ticking at each message time (or the given times)."""
    ctx = data.ctx
    ticks = sorted(set(times or [m.sent_at for m in ctx.messages.values()]))
    first: dict[str, tuple[datetime, Alert]] = {}
    seen: dict[str, list[str]] = {}
    for t in ticks:
        for a in snapshot(data, t).alerts:
            first.setdefault(a.id, (t, a))
            seen.setdefault(a.id, [])
            seen[a.id] += [mid for mid in a.evidence_message_ids if mid not in seen[a.id]]
    risky: dict[str, tuple[datetime, list[str]]] = {}
    for t in ticks:                                       # decisions at risk, first seen
        for r in risks(ctx, t):
            _, ev = risky.setdefault(r.decision.id, (t, []))
            ev += [m for m in r.evidence if m not in ev]
    out = []
    for did, (t, ev) in sorted(risky.items(), key=lambda x: (x[1][0], x[0])):
        out.append({"category": "decision_at_risk", "alert_id": f"decision_at_risk:{did}", "kind": "decision_at_risk",
                    "first_seen": t.strftime("%H:%M"), "title": did, "evidence": [
                        {"channel": m.channel.value, "time": m.sent_at.strftime("%H:%M"), "source_file": m.source_file}
                        for mid in ev if (m := ctx.messages.get(mid))]})
    for t, a in sorted(first.values(), key=lambda x: (x[0], x[1].id)):
        cat = _category(a)
        if cat is None:
            continue
        evidence = [
            {"channel": m.channel.value, "time": m.sent_at.strftime("%H:%M"), "source_file": m.source_file}
            for mid in seen[a.id] if (m := ctx.messages.get(mid))
        ]
        out.append({"category": cat, "alert_id": a.id, "kind": a.kind, "first_seen": t.strftime("%H:%M"),
                    "title": a.title, "evidence": evidence})
    return out
