"""Shared helpers for channel readers: Brussels time, dataset paths, label lines.

Readers only parse and normalise. No model calls, no interpretation.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Elia's synthetic-data label line, and the label of our own test fixtures
LABEL = re.compile(r"SYNTHETIC\s*\S?\s*EXERCISE|TEST FIXTURE", re.IGNORECASE)


def _last_sunday(year: int, month: int) -> datetime:
    """Last Sunday of a month, as a naive date at 00:00."""
    nxt = datetime(year + (month == 12), month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() + 1) % 7)


class _Brussels(tzinfo):
    """Europe/Brussels without the IANA database (Windows has none and tzdata is not a dependency).

    EU rule since 1996: CEST (UTC+2) from the last Sunday of March 01:00 UTC to the last Sunday
    of October 01:00 UTC, CET (UTC+1) otherwise. Local times in the repeated October hour use `fold`.
    """

    def _dst_window_utc(self, year: int) -> tuple[datetime, datetime]:
        start = _last_sunday(year, 3).replace(hour=1, tzinfo=UTC)
        end = _last_sunday(year, 10).replace(hour=1, tzinfo=UTC)
        return start, end

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1) + self.dst(dt)

    def dst(self, dt: datetime | None) -> timedelta:
        if dt is None:
            return timedelta(0)
        wall = dt.replace(tzinfo=None)
        summer_from = _last_sunday(dt.year, 3).replace(hour=2)     # 02:00 CET -> 03:00 CEST
        summer_until = _last_sunday(dt.year, 10).replace(hour=3)   # 03:00 CEST -> 02:00 CET
        repeated_from = summer_until - timedelta(hours=1)          # 02:00-03:00 happens twice
        if summer_from <= wall < repeated_from:
            return timedelta(hours=1)
        if repeated_from <= wall < summer_until and dt.fold == 0:  # first pass is still summer time
            return timedelta(hours=1)
        return timedelta(0)

    def tzname(self, dt: datetime | None) -> str:
        return "CEST" if self.dst(dt) else "CET"

    def fromutc(self, dt: datetime) -> datetime:
        start, end = self._dst_window_utc(dt.year)
        utc = dt.replace(tzinfo=UTC)
        offset = timedelta(hours=2) if start <= utc < end else timedelta(hours=1)
        local = (dt + offset).replace(tzinfo=self)
        if offset == timedelta(hours=1) and end <= utc < end + timedelta(hours=1):
            local = local.replace(fold=1)
        return local

    def __repr__(self) -> str:
        return "Europe/Brussels"


BRUSSELS = _Brussels()


def brussels(naive: datetime) -> datetime:
    """Attach Brussels time to a naive local timestamp from the data."""
    return naive.replace(tzinfo=BRUSSELS)


def data_root() -> Path:
    """Dataset root: COPILOT_DATA_DIR (relative to the repo or absolute), default data/1_dataset_for_teams."""
    raw = os.getenv("COPILOT_DATA_DIR", "data/1_dataset_for_teams")
    path = Path(raw)
    return path if path.is_absolute() else ROOT / path


def scenario_dir(scenario: str, root: Path | None = None) -> Path:
    """'S1' -> data/1_dataset_for_teams/SYN-2027-S1_Winter_storm_icing."""
    base = root or data_root()
    hits = sorted(p for p in base.glob(f"SYN-*-{scenario}_*") if p.is_dir())
    if not hits:
        raise FileNotFoundError(f"scenario {scenario} not found under {base}")
    return hits[0]


MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
DAY_MONTH_YEAR = re.compile(r"\b(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})\b")


def scenario_date(sdir: Path) -> date:
    """Crisis date for sources that only carry a clock time (logging workbook).

    Taken from the scenario README ("... Tuesday 19 January 2027"), else from the first Teams message.
    """
    readme = sdir / "README.md"
    if readme.exists():
        m = DAY_MONTH_YEAR.search(readme.read_text(encoding="utf-8"))
        if m:
            return date(int(m[3]), MONTHS.index(m[2]) + 1, int(m[1]))
    stamps = sorted(
        s for f in sdir.glob("teams/*.json")
        for s in re.findall(r'"createdDateTime":\s*"(\d{4}-\d{2}-\d{2})', f.read_text(encoding="utf-8"))
    )
    if stamps:
        return date.fromisoformat(stamps[0])
    raise ValueError(f"no crisis date found in {sdir}")


def is_label(line: str) -> bool:
    """The synthetic-data label line that heads and closes every file."""
    return bool(LABEL.search(line)) and len(line) < 120


def rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()
