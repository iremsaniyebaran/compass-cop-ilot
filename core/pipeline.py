"""Load + extract + write the ledger for one scenario (feature 05).

    python -m core.pipeline S1             # extracts what is not cached yet (needs API access)
    python -m core.pipeline S1 --offline   # cache only: no API calls, uncached messages give no claims

Writes runs/<S>/ledger.sqlite (append-only; delete the file to rebuild) and runs/<S>/findings.json (alerts
replayed over the scenario, in sim/evaluate.py format), and prints a summary with the control question of
slice 0: was 380.141 earthed at 16:57 in S1?
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

from core.assets import load as load_grid
from core.extract import Extraction, Extractor
from core.ledger import Ledger
from core.schema import Message
from core.state import asset_states, value_at

ROOT = Path(__file__).resolve().parent.parent


def run(scenario: str, extractor: Extractor, messages: list[Message], runs_dir: Path,
        offline: bool = False, workers: int = 8) -> tuple[Ledger, dict[str, Extraction]]:
    if offline:
        todo = [m for m in messages if extractor.is_cached(m)]
    else:
        todo = messages
    results = extractor.extract_all(todo, workers=workers)
    ledger = Ledger(runs_dir / scenario / "ledger.sqlite")
    ledger.add_messages(messages)
    ledger.add_claims(c for r in results.values() for c in r.claims)
    ledger.add_decisions(d for r in results.values() for d in r.decisions)
    ledger.add_questions((q.id.rsplit("/q", 1)[0], q) for r in results.values() for q in r.questions)
    return ledger, results


def main() -> None:
    from dotenv import load_dotenv

    from ingest.common import BRUSSELS, data_root, scenario_date
    from ingest.load import load_scenario

    load_dotenv()
    ap = argparse.ArgumentParser(description="Load, extract and write the ledger for a scenario.")
    ap.add_argument("scenario")
    ap.add_argument("--offline", action="store_true", help="use the extraction cache only, no API calls")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()

    messages = load_scenario(a.scenario)
    extractor = Extractor(load_grid(data_root() / "grid"))
    uncached = sum(1 for m in messages if not extractor.is_cached(m))
    if uncached and not a.offline and not os.getenv("ANTHROPIC_API_KEY") and not os.getenv("ANTHROPIC_AUTH_TOKEN"):
        print(f"{uncached} messages are not extracted yet and no ANTHROPIC_API_KEY is set (or run `ant auth login`).")
        print("Try `python -m core.extract S1 --dry-run` for a cost estimate, or `--offline` to use the cache only.")
    ledger, results = run(a.scenario, extractor, messages, ROOT / "runs", offline=a.offline, workers=a.workers)
    claims = ledger.claims()
    sources = {m.id: m.source_class for m in messages if m.source_class}
    end = max(m.sent_at for m in messages)
    states = asset_states(claims, end, sources, {m.id: m for m in messages})
    print(f"{a.scenario}: {len(messages)} messages, {len(results)} extracted ({extractor.api_calls} API calls), "
          f"{len(claims)} claims ({sum(1 for c in claims if c.asset_id)} on a known asset), "
          f"{len(ledger.decisions())} decisions, {len(ledger.questions())} questions")
    print(f"  asset states at {end:%H:%M}: {len(states)}  -> {ledger.path.relative_to(ROOT).as_posix()}")
    if a.scenario == "S1":
        at = datetime.combine(scenario_date(next((data_root()).glob("SYN-*-S1_*"))), datetime.min.time())
        at = at.replace(hour=16, minute=57, tzinfo=BRUSSELS)
        print(f"  control: 380.141 earthed at 16:57 -> {value_at(claims, '380.141', 'earthed', at, sources)!r} "
              f"(expected 'yes')")
    write_findings(a.scenario, messages, ledger, extractor.grid)
    ledger.close()


def write_findings(scenario: str, messages: list[Message], ledger: Ledger, grid) -> Path:
    import json

    from align.findings import replay
    from align.snapshot import ScenarioData
    from core.context import Context
    from ingest import roster
    from ingest.common import scenario_dir
    from sim.heartbeats import simulate

    people = roster.load(scenario_dir(scenario) / "roster_crisis_contacts.csv")
    ctx = Context.build(messages, ledger.claims(), people, ledger.decisions())
    data = ScenarioData(scenario, ctx, grid, ledger.questions(), simulate(scenario, messages))
    findings = replay(data)
    path = ROOT / "runs" / scenario / "findings.json"
    path.write_text(json.dumps(findings, ensure_ascii=False, indent=1), encoding="utf-8")
    by_cat: dict[str, int] = {}
    for f in findings:
        by_cat[f["category"]] = by_cat.get(f["category"], 0) + 1
    print(f"  findings: {len(findings)} {by_cat}  -> {path.relative_to(ROOT).as_posix()}")
    return path


if __name__ == "__main__":
    main()
