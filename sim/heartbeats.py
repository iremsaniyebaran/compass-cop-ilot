"""Synthetic channel heartbeats for replay (feature 08). The dataset has none.

Every channel that appears in a scenario sends "I am online" every 5 minutes from its first message
(minus one interval) to the scenario end, except during outages from the scenario README
(config/heartbeats.json). core/channel_health.py turns them into online / late / down.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from core.schema import Heartbeat, Message

CONFIG = Path(__file__).resolve().parent.parent / "config" / "heartbeats.json"


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _windows(scenario: str, channel: str, day: datetime) -> list[tuple[datetime, datetime]]:
    out = []
    for start, end in _config()["outages"].get(scenario, {}).get(channel, []):
        a, b = (day.replace(hour=int(x[:2]), minute=int(x[3:]), second=0, microsecond=0) for x in (start, end))
        out.append((a, b))
    return out


def simulate(scenario: str, messages: list[Message]) -> list[Heartbeat]:
    cfg = _config()
    step = timedelta(minutes=cfg["interval_minutes"])
    if not messages:
        return []
    end = max(m.sent_at for m in messages)
    out: list[Heartbeat] = []
    for channel in cfg["channels"]:
        times = [m.sent_at for m in messages if m.channel.value == channel]
        if not times:
            continue
        t = min(times) - step
        t = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
        outages = _windows(scenario, channel, t)
        while t <= end:
            if not any(a <= t < b for a, b in outages):
                out.append(Heartbeat(source=channel, at=t))
            t += step
    return out


def sources(heartbeats: list[Heartbeat]) -> list[str]:
    return sorted({h.source for h in heartbeats})
