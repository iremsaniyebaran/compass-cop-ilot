"""Retention: remove raw crisis messages once they are no longer needed (docs/security.md -> S2.5).

GDPR (Art. 5(1)(e), storage limitation; lawful basis Art. 6(1)(c)/(e)) asks that raw messages, which hold names
and contact details, are not kept longer than needed. What stays is the record of what the crisis room knew and
decided: claims (with their short quotes), decisions, approvals, the hash chain and its anchors.

The period comes from Elia's DPO (config/retention.json `raw_messages_days`); until it is set nothing happens
unless an operator gives --days on purpose. Each removal is announced by a chained tombstone first
(core/ledger.py redact_messages), so the chain and the anchors stay valid and the removal itself is on record.
The extraction cache of a removed message goes too (it would hold the model's reading of the raw text).

  python -m core.retention plan S1 --days 90          # what would be removed (nothing is changed)
  python -m core.retention purge S1 --days 90 --by "Main crisis room" --reason "retention, DPO ref ..." --yes
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from core import seclog
from core.ledger import Ledger

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "retention.json"


class RetentionError(Exception):
    pass


def configured_days(path: Path = CONFIG) -> int | None:
    return json.loads(path.read_text(encoding="utf-8")).get("raw_messages_days")


def due(led: Ledger, scenario: str, days: int, now: datetime) -> list[str]:
    """Ids of messages sent before now - days that still hold their raw content."""
    if days < 0:
        raise RetentionError("days must be 0 or more")
    cutoff = now - timedelta(days=days)
    done = {t["row_id"] for t in led.tombstones() if t["tbl"] == "messages"}
    return [m.id for m in led.messages(scenario) if m.sent_at < cutoff and m.id not in done]


def _drop_cache(cache_dir: Path, scenario: str, ids: list[str]) -> int:
    n = 0
    for mid in ids:
        key = hashlib.sha256(mid.encode("utf-8")).hexdigest()[:16]
        for f in (cache_dir / scenario).glob(f"{key}_*.json"):
            f.unlink()
            n += 1
    return n


def purge(ledger_path: Path, scenario: str, days: int, by_role: str, reason: str, cache_dir: Path | None = None,
          now: datetime | None = None) -> tuple[int, int]:
    """(messages redacted, cache files removed)."""
    if not reason.strip() or not by_role.strip():
        raise RetentionError("Say who removes (--by, a role or cell) and why (--reason, e.g. the DPO reference).")
    now = now or datetime.now(UTC)
    with Ledger(ledger_path) as led:
        ids = due(led, scenario, days, now)
        n = led.redact_messages(ids, reason.strip(), by_role.strip(), now.isoformat(timespec="seconds"))
        ok, _, where = led.verify()
    if not ok:
        raise RetentionError(f"chain check failed after the removal: {where}")
    cached = _drop_cache(cache_dir, scenario, ids) if cache_dir else 0
    seclog.event("retention_purge", "info", scenario=scenario, messages=n, cache_files=cached, days=days)
    return n, cached


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Remove raw crisis messages after the retention period (S2.5).")
    ap.add_argument("cmd", choices=["plan", "purge"])
    ap.add_argument("scenario")
    ap.add_argument("--days", type=int, default=None, help="retention period; default: config/retention.json")
    ap.add_argument("--by", default="", help="role or cell that orders the removal (no personal name)")
    ap.add_argument("--reason", default="")
    ap.add_argument("--yes", action="store_true", help="really remove (purge only)")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--cache", type=Path, default=ROOT / "cache")
    a = ap.parse_args(argv)
    days = a.days if a.days is not None else configured_days()
    path = a.runs / a.scenario / "ledger.sqlite"
    try:
        if days is None:
            raise RetentionError("No retention period: the DPO sets raw_messages_days in config/retention.json, "
                                 "or give --days on purpose.")
        if not path.exists():
            raise RetentionError(f"{path} not found")
        if a.cmd == "plan":
            with Ledger(path) as led:
                ids = due(led, a.scenario, days, datetime.now(UTC))
            print(f"{a.scenario}: {len(ids)} messages older than {days} days would lose their raw content")
            return 0
        if not a.yes:
            raise RetentionError("This removes raw messages for good. Run `plan` first, then add --yes.")
        n, cached = purge(path, a.scenario, days, a.by, a.reason, a.cache)
        print(f"{a.scenario}: {n} messages redacted, {cached} cache files removed; chain OK")
        return 0
    except RetentionError as e:
        print(f"retention: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
