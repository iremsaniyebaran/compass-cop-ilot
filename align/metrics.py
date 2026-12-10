"""Scorecard (feature 14): Elia's 7 measures + decision-minutes, per scenario, by rules.

Inputs are what the tool produced, never re-tuned: the findings file the pipeline wrote (runs/<S>/findings.json),
the picture and the 'I just walked in' page at the scenario end, the map features. Measures that need an answer
key (conflict detection, false alarms, detection delay) use sim/evaluate.py on the same findings file, so the
scorecard and `python -m sim.evaluate S1 runs/S1/findings.json` always agree. S2 and S3 are blind: the jury
holds their keys, so those measures read "n/a (blind)".

  traceability       every alert cites at least one source message that exists, and every claim's evidence
                     span is an exact part of its message (target 100%)
  conflict detection recall of the 'conflict' category against the key (target 100%)
  false alarms       false-alarm traps triggered (target 0)
  teams up to date   cells and partners still working with old information at the end (target 0)
  map coherence      assets with more than one pin, and pins whose colour differs from the table (target 0)
  handover quality   share of 'I just walked in' lines with sources, and of open items with an owner (100%)
  time to understand the catch-up page length (one screen) and how many minutes after a change could be known
                     the tool showed it (median, against the key)
  decision-minutes   minutes decisions ran on wrong information. Without the tool: the key's minutes. With the
                     tool: for each key decision the tool flagged, the minutes from the fact change to the moment
                     the card showed (if the crisis room acts on the card); unflagged ones keep the key's minutes.
                     The detail also gives what the tool itself measured over the replay (align/decisions.py).
"""

from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass

from align.decisions import risks
from align.snapshot import ScenarioData
from core.schema import CatchUp, Snapshot
from sim.evaluate import _minutes, evaluate, overlaps

BLIND = "n/a (blind: the jury holds the key)"


@dataclass
class Measure:
    id: str
    label: str
    value: str
    detail: str
    ok: bool | None            # None: not measurable here


def _pct(n: int, d: int) -> str:
    return "–" if d == 0 else f"{round(100 * n / d)}%"


def traceability(data: ScenarioData, findings: list[dict]) -> Measure:
    ctx = data.ctx
    sourced = sum(1 for f in findings if f.get("evidence"))
    spans = sum(1 for c in ctx.claims if (m := ctx.messages.get(c.message_id)) and c.evidence_span in m.text)
    ok = sourced == len(findings) and spans == len(ctx.claims)
    return Measure("traceability", "Traceability", _pct(sourced + spans, len(findings) + len(ctx.claims)),
                   f"{sourced}/{len(findings)} alerts cite their sources; {spans}/{len(ctx.claims)} claims quote "
                   f"their message word for word", ok)


def conflict_detection(report: dict | None) -> Measure:
    if report is None:
        return Measure("conflict_detection", "Conflict detection", BLIND, "", None)
    c = report["categories"]["conflict"]
    total = c["found"] + c["missed"]
    return Measure("conflict_detection", "Conflict detection", _pct(c["found"], total),
                   f"{c['found']} of {total} conflicts in the key found; missed: {', '.join(c['missed_ids']) or 'none'}",
                   c["missed"] == 0)


def false_alarms(report: dict | None) -> Measure:
    if report is None:
        return Measure("false_alarms", "False alarms", BLIND, "", None)
    fa = report["false_alarm_traps"]
    n = len(fa["triggered"])
    return Measure("false_alarms", "False alarms", str(n),
                   f"{n} of {fa['total']} false-alarm traps triggered" + (f": {', '.join(fa['triggered'])}" if n else ""),
                   n == 0)


def teams_up_to_date(end: Snapshot) -> Measure:
    stale = [a for a in end.alerts if a.kind in ("stale_team", "late_notification")]   # teams, not the public
    who = sorted({a.title.split(" is working")[0].split(" still waiting")[0] for a in stale})
    return Measure("teams_up_to_date", "Teams up to date", str(len(stale)),
                   f"still on old information at {end.at:%H:%M}: {', '.join(who) or 'nobody'}", not stale)


def map_coherence(end: Snapshot, features: list[dict]) -> Measure:
    pins: dict[str, int] = {}
    for f in features:
        aid = f["properties"]["asset_id"]
        pins[aid] = pins.get(aid, 0) + 1
    double = [a for a, n in pins.items() if n > 1]
    table = {s.asset_id: s.value for s in end.assets if s.attribute == "status"}
    wrong = [f["properties"]["asset_id"] for f in features
             if f["properties"].get("status", "unknown") != table.get(f["properties"]["asset_id"], "unknown")]
    return Measure("map_coherence", "Map coherence", str(len(double) + len(wrong)),
                   f"{len(pins)} assets on the map; {len(double)} with more than one pin; {len(wrong)} pins whose "
                   f"colour differs from the table", not double and not wrong)


def handover_quality(page: CatchUp) -> Measure:
    lines = page.situation + page.turning_points + page.decisions_at_risk + page.still_open + page.said_outside
    sourced = sum(1 for x in lines if x.message_ids)
    owned = sum(1 for x in page.still_open if x.owner)
    return Measure("handover_quality", "Handover quality", _pct(sourced + owned, len(lines) + len(page.still_open)),
                   f"{sourced}/{len(lines)} lines of 'I just walked in' cite sources; {owned}/{len(page.still_open)} "
                   f"open items have an owner", sourced == len(lines) and owned == len(page.still_open))


def time_to_understand(page: CatchUp, key: dict | None, findings: list[dict]) -> Measure:
    lines = len(page.situation + page.turning_points + page.decisions_at_risk + page.still_open + page.said_outside)
    detail = f"'I just walked in' has {lines} lines on one page"
    delays = []
    for item in (key or {}).get("items", []):
        if item.get("detectable_at") and item["category"] != "false_alarm":
            seen = [_minutes(f["first_seen"]) for f in findings
                    if f.get("category") == item["category"] and overlaps(item, f)]
            if seen:
                delays.append(max(0, min(seen) - _minutes(item["detectable_at"])))
    if delays:
        detail += f"; changes shown a median {statistics.median(delays):g} min after they could be known ({len(delays)} items)"
    return Measure("time_to_understand", "Time to understand", f"{lines} lines", detail, lines <= 30)


def decision_minutes(data: ScenarioData, end: Snapshot, report: dict | None, key: dict | None,
                     findings: list[dict]) -> Measure:
    label = "Decision-minutes on wrong information (without tool / with tool)"
    found = risks(data.ctx, end.at)
    measured = sum(r.minutes(end.at) for r in found)
    own = f"the tool measured {measured} decision-minutes over {len(found)} decisions at risk in the replay"
    if report is None or key is None:
        return Measure("decision_minutes", label, f"– / {measured}", f"{BLIND}; {own}", None)
    with_tool = 0
    for item in (i for i in key["items"] if i["category"] == "decision_at_risk"):
        seen = [_minutes(f["first_seen"]) for f in findings
                if f.get("category") == "decision_at_risk" and overlaps(item, f)]
        if seen and item.get("fact_changed_at"):
            with_tool += max(0, min(seen) - _minutes(item["fact_changed_at"]))
        else:
            with_tool += item.get("decision_minutes", 0)
    without = report["decision_minutes_baseline"]
    return Measure("decision_minutes", label, f"{without} / {with_tool}",
                   f"without the tool: the key; with the tool: minutes until the card showed, for the decisions it "
                   f"flagged; {own}", with_tool < without)


def scorecard(data: ScenarioData, end: Snapshot, page: CatchUp, findings: list[dict], features: list[dict],
              key: dict | None) -> dict:
    report = evaluate(key, findings) if key else None
    measures = [
        traceability(data, findings), conflict_detection(report), false_alarms(report), teams_up_to_date(end),
        map_coherence(end, features), handover_quality(page), time_to_understand(page, key, findings),
        decision_minutes(data, end, report, key, findings),
    ]
    return {"status": "golden" if key else "blind", "as_of": end.at.isoformat(),
            "measures": [asdict(m) for m in measures], "evaluation": report}
