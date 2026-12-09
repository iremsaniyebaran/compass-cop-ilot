"""Channel health from 5-minute heartbeats.

Silence on a channel means "nothing new" only if its heartbeat still arrives.
  online: last heartbeat within 5 min
  late:   one heartbeat missed (5-10 min)
  down:   two or more missed (> 10 min): facts from this channel become 'uncertain',
          teams that depend on it may have missed the latest update, suggest another channel.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from core.schema import ChannelHealth, Heartbeat

INTERVAL = timedelta(minutes=5)


def health(last: datetime | None, now: datetime, interval: timedelta = INTERVAL) -> ChannelHealth:
    if last is None or now - last > 2 * interval:
        return ChannelHealth.down
    if now - last > interval:
        return ChannelHealth.late
    return ChannelHealth.online


def status(heartbeats: list[Heartbeat], sources: list[str], now: datetime) -> dict[str, ChannelHealth]:
    last: dict[str, datetime] = {}
    for hb in heartbeats:
        if hb.at <= now and (hb.source not in last or hb.at > last[hb.source]):
            last[hb.source] = hb.at
    return {s: health(last.get(s), now) for s in sources}
