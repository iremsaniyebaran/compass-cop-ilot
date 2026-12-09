"""Scenario state for the API: loads the ledger once, caches snapshots per minute (feature 09).

A scenario is ready when `python -m core.pipeline <S>` has written runs/<S>/ledger.sqlite. The API never
calls the model to build a picture: it reads the ledger (live messages are the one exception).
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from align.approvals import apply, latest_by_draft
from align.catchup import catchup
from align.snapshot import ScenarioData, snapshot
from core.assets import Grid
from core.assets import load as load_grid
from core.context import Context
from core.ledger import Ledger
from core.schema import CatchUp, Snapshot
from ingest import roster
from ingest.common import data_root, scenario_dir
from sim.heartbeats import simulate

ROOT = Path(__file__).resolve().parent.parent


class NotReady(Exception):
    pass


@lru_cache
def scenarios() -> list[dict]:
    return json.loads((ROOT / "config" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


@lru_cache
def grid() -> Grid | None:
    path = data_root() / "grid"
    return load_grid(path) if path.exists() else None


class Service:
    def __init__(self, runs_dir: Path = ROOT / "runs", grid_loader=grid, cache_dir: Path = ROOT / "cache",
                 client_factory=None):
        self.runs_dir = runs_dir
        self.grid_loader = grid_loader
        self.cache_dir = cache_dir
        self.client_factory = client_factory      # None: the real Anthropic client (core.extract._client)
        self._data: dict[str, ScenarioData] = {}
        self._approvals: dict[str, list[dict]] = {}
        self._snapshots: dict[tuple[str, str], Snapshot] = {}
        self._lock = threading.Lock()

    def ledger_path(self, scenario: str) -> Path:
        return self.runs_dir / scenario / "ledger.sqlite"

    def ledger(self, scenario: str) -> Ledger:
        if not self.ledger_path(scenario).exists():
            raise NotReady(scenario)
        return Ledger(self.ledger_path(scenario))

    def data(self, scenario: str) -> ScenarioData:
        with self._lock:
            if scenario not in self._data:
                with self.ledger(scenario) as led:
                    messages = led.messages(scenario)
                    if not messages:
                        raise NotReady(scenario)
                    try:
                        people = roster.load(scenario_dir(scenario) / "roster_crisis_contacts.csv")
                    except FileNotFoundError:
                        people = {}
                    ctx = Context.build(messages, led.claims(), people, led.decisions())
                    self._approvals[scenario] = led.approvals(scenario)
                    self._data[scenario] = ScenarioData(scenario, ctx, self.grid_loader(), led.questions(),
                                                        simulate(scenario, messages))
            return self._data[scenario]

    def extractor(self, grid_: Grid):
        from core.extract import Extractor, _client

        return Extractor(grid_, cache_dir=self.cache_dir, runs_dir=self.runs_dir,
                         client_factory=self.client_factory or _client)

    def forget(self, scenario: str) -> None:
        """Drop cached state after a write (live message, approval)."""
        with self._lock:
            self._data.pop(scenario, None)
            for key in [k for k in self._snapshots if k[0] == scenario]:
                del self._snapshots[key]

    def snapshot(self, scenario: str, at: datetime | None = None) -> Snapshot:
        data = self.data(scenario)
        at = min(at or data.end, data.end)
        key = (scenario, at.strftime("%Y-%m-%dT%H:%M"))       # one cached picture per minute
        with self._lock:
            cached = self._snapshots.get(key)
        if cached is not None and cached.at == at:
            return cached
        snap = snapshot(data, at)
        decided = latest_by_draft(self._approvals.get(scenario, []), at)
        if decided:
            snap.alerts = [a.model_copy(update={"draft": apply(a.draft, decided[a.draft.id])})
                           if a.draft and a.draft.id in decided else a for a in snap.alerts]
        with self._lock:
            self._snapshots[key] = snap
        return snap

    def catchup(self, scenario: str, at: datetime | None = None) -> CatchUp:
        """'I just walked in' at `at` (default: scenario end), from the same cached snapshot as the Wall."""
        return catchup(self.data(scenario), self.snapshot(scenario, at))
