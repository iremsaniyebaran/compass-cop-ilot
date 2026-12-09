"""Score system findings against our own answer key.

Usage:
    python -m sim.evaluate S1 runs/S1_findings.json
    python -m sim.evaluate S1 runs/S1_findings.json --json

Findings file: a JSON list of
    {"category": "conflict", "evidence": [{"channel": "teams", "time": "16:52", "source_file": "teams/CCC.json"}]}
`time` may be "HH:MM" or an ISO datetime. Categories are the ones in the answer key
(except false_alarm, which the system never emits on purpose).

A finding matches a key item when the category is equal and at least one evidence ref
overlaps: same channel, time within 1 minute, and the key hint (if any) is a substring
of the finding's source_file (if the finding gives one).

Any alert-type finding that overlaps a false_alarm item is counted as a false alarm.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

KEYS = Path(__file__).resolve().parent / "answer_keys"
ALERT_CATEGORIES = [
    "conflict",
    "outdated_partner",
    "outbound_inconsistent",
    "external_mismatch",
    "decision_at_risk",
    "unanswered_request",
]
TOLERANCE_MIN = 1


def load_key(scenario: str) -> dict:
    return json.loads((KEYS / f"{scenario}.json").read_text(encoding="utf-8"))


def _minutes(t: str) -> int:
    hhmm = t[11:16] if "T" in t else t[:5]
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def ref_matches(key_ref: dict, found: dict) -> bool:
    if key_ref["channel"] != found.get("channel"):
        return False
    if abs(_minutes(key_ref["time"]) - _minutes(found["time"])) > TOLERANCE_MIN:
        return False
    hint, src = key_ref.get("hint"), found.get("source_file")
    if hint and src and hint.lower() not in src.lower():
        return False
    return True


def overlaps(item: dict, finding: dict) -> bool:
    return any(ref_matches(k, f) for k in item["evidence"] for f in finding.get("evidence", []))


@dataclass
class CategoryScore:
    tp: int = 0
    fn: int = 0
    fp: int = 0
    missed: list[str] = field(default_factory=list)

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None


def evaluate(key: dict, findings: list[dict]) -> dict:
    items = key["items"]
    scores = {c: CategoryScore() for c in ALERT_CATEGORIES}
    used: set[int] = set()

    for c in ALERT_CATEGORIES:
        for item in (i for i in items if i["category"] == c):
            hit = next(
                (n for n, f in enumerate(findings) if n not in used and f.get("category") == c and overlaps(item, f)),
                None,
            )
            if hit is None:
                scores[c].fn += 1
                scores[c].missed.append(item["id"])
            else:
                scores[c].tp += 1
                used.add(hit)

    false_alarm_items = [i for i in items if i["category"] == "false_alarm"]
    false_alarm_hits: list[str] = []
    for n, f in enumerate(findings):
        if f.get("category") not in ALERT_CATEGORIES:
            continue
        fa = next((i["id"] for i in false_alarm_items if overlaps(i, f)), None)
        if fa:
            false_alarm_hits.append(fa)
        if n not in used:
            scores[f["category"]].fp += 1

    dm = [i.get("decision_minutes", 0) for i in items if i["category"] == "decision_at_risk"]
    return {
        "scenario": key["scenario"],
        "categories": {
            c: {
                "found": s.tp, "missed": s.fn, "extra": s.fp,
                "precision": s.precision, "recall": s.recall, "missed_ids": s.missed,
            }
            for c, s in scores.items()
        },
        "false_alarm_traps": {"total": len(false_alarm_items), "triggered": sorted(set(false_alarm_hits))},
        "decision_minutes_baseline": sum(dm),
    }


def _fmt(x: float | None) -> str:
    return "  -  " if x is None else f"{x:5.0%}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("findings", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    report = evaluate(load_key(a.scenario), json.loads(a.findings.read_text(encoding="utf-8")))
    if a.json:
        print(json.dumps(report, indent=2))
        return
    print(f"Scenario {report['scenario']}")
    print(f"{'category':24} found missed extra  prec  recall")
    for c, s in report["categories"].items():
        print(f"{c:24} {s['found']:5} {s['missed']:6} {s['extra']:5} {_fmt(s['precision'])} {_fmt(s['recall'])}")
    fa = report["false_alarm_traps"]
    print(f"false-alarm traps triggered: {len(fa['triggered'])}/{fa['total']} {fa['triggered']}")
    print(f"decision-minutes on wrong information without the tool: {report['decision_minutes_baseline']}")


if __name__ == "__main__":
    main()
