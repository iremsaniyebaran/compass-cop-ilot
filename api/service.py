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
from align.findings import replay
from align.metrics import scorecard
from align.minimal import plan
from align.report import Report, report
from align.snapshot import ScenarioData, snapshot
from core.assets import Grid
from core.assets import load as load_grid
from core.context import Context
from core.ledger import Ledger
from core.schema import CatchUp, Draft, Snapshot
from ingest import roster
from ingest.common import data_root, scenario_dir
from sim.evaluate import KEYS
from sim.heartbeats import simulate

ROOT = Path(__file__).resolve().parent.parent


class NotReady(Exception):
    pass


@lru_cache
def scenarios() -> list[dict]:
    return json.loads((ROOT / "config" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


@lru_cache
def grid_geojson() -> dict:
    path = data_root() / "grid" / "Belgium_synthetic_named.geo.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"features": []}


@lru_cache
def grid() -> Grid | None:
    path = data_root() / "grid"
    return load_grid(path) if path.exists() else None


class Service:
    def __init__(self, runs_dir: Path = ROOT / "runs", grid_loader=grid, cache_dir: Path = ROOT / "cache",
                 client_factory=None, geojson_loader=grid_geojson, keys_dir: Path = KEYS):
        self.runs_dir = runs_dir
        self.grid_loader = grid_loader
        self.cache_dir = cache_dir
        self.client_factory = client_factory      # None: the provider of COPILOT_MODEL (Claude or Gemini)
        self.geojson_loader = geojson_loader
        self._grid_context: dict | None = None
        self.keys_dir = keys_dir
        self._scores: dict[str, dict] = {}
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
                                                        simulate(scenario, messages), self._approvals[scenario])
            return self._data[scenario]

    def extractor(self, grid_: Grid):
        from core.extract import Extractor

        # None lets the Extractor pick the provider's client (COPILOT_MODEL=gemini-... -> Gemini)
        return Extractor(grid_, cache_dir=self.cache_dir, runs_dir=self.runs_dir, client_factory=self.client_factory)

    def forget(self, scenario: str) -> None:
        """Drop cached state after a write (live message, approval)."""
        with self._lock:
            self._data.pop(scenario, None)
            self._scores.pop(scenario, None)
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

    def report(self, scenario: str, at: datetime | None = None) -> Report:
        """Management report (use case 3) at `at`, from the same cached snapshot as the Wall."""
        return report(self.data(scenario), self.snapshot(scenario, at))

    def catchup(self, scenario: str, at: datetime | None = None) -> CatchUp:
        """'I just walked in' at `at` (default: scenario end), from the same cached snapshot as the Wall."""
        return catchup(self.data(scenario), self.snapshot(scenario, at))

    def geo(self, scenario: str) -> dict:
        """GeoJSON of the assets the scenario talks about: one feature per asset, coloured by the table."""
        snap = self.snapshot(scenario)
        status = {s.asset_id: s.value for s in snap.assets if s.attribute == "status"}
        wanted = {s.asset_id for s in snap.assets}
        features, seen = [], set()
        for f in self.geojson_loader()["features"]:
            p = f.get("properties", {})
            for aid in (p.get("site_id"), p.get("circuit_id"), p.get("circuit_group")):
                if aid in wanted and aid not in seen:
                    seen.add(aid)
                    props = {"asset_id": aid, "name": p.get("display_name") or p.get("name"), "kv": p.get("kv"),
                             "status": status.get(aid, "unknown")}
                    features.append({"type": "Feature", "geometry": f["geometry"], "properties": props})
                    break
        return {"type": "FeatureCollection", "features": features}

    def grid_context(self) -> dict:
        """The whole network, slim (lines and substations, 4 decimals): drawn faintly under the scenario's assets
        so the map reads as Elia's grid. Same data for every scenario; built once."""
        if self._grid_context is None:
            features, sites = [], set()
            for f in self.geojson_loader()["features"]:
                p, g = f.get("properties", {}), f["geometry"]
                if g["type"] == "LineString" and p.get("kind") == "line":
                    coords = [[round(x, 4), round(y, 4)] for x, y in g["coordinates"]]
                    features.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                                     "properties": {"kv": p.get("kv")}})
                elif g["type"] == "Point" and p.get("node_kind") == "substation" and p.get("site_id") not in sites:
                    sites.add(p.get("site_id"))
                    x, y = g["coordinates"][:2]
                    features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(x, 4), round(y, 4)]},
                                     "properties": {"kv": p.get("kv")}})
            self._grid_context = {"type": "FeatureCollection", "features": features}
        return self._grid_context

    def scorecard(self) -> dict:
        """Per scenario: 'not_run' until its pipeline has run; else the 7 measures + decision-minutes."""
        out = {}
        for sc in scenarios():
            sid = sc["id"]
            if not self.ledger_path(sid).exists():
                out[sid] = {"status": "not_run"}
                continue
            if sid not in self._scores:
                data, end = self.data(sid), self.snapshot(sid)
                path = self.runs_dir / sid / "findings.json"
                findings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else replay(data)
                key_path = self.keys_dir / f"{sid}.json"
                key = json.loads(key_path.read_text(encoding="utf-8")) if key_path.exists() else None
                self._scores[sid] = scorecard(data, end, catchup(data, end), findings,
                                              self.geo(sid)["features"], key)
            out[sid] = self._scores[sid]
        return out

    def align(self, scenario: str, at: datetime | None = None) -> dict:
        """Fewest messages (feature 19): open gaps and the messages that close them, with any approvals so far."""
        data, snap = self.data(scenario), self.snapshot(scenario, at)
        n, actions = plan(data.ctx, snap.at, data.grid)
        decided = latest_by_draft(self._approvals.get(scenario, []), snap.at)
        approved = {a.id: {"status": decided[a.id]["kind"], "by": decided[a.id]["actor_name"], "at": decided[a.id]["at"]}
                    for a in actions if a.id in decided}
        return {"scenario": scenario, "at": snap.at.isoformat(), "gaps": n,
                "messages": [a.model_dump(mode="json") for a in actions], "decided": approved}

    def plan_draft(self, scenario: str, at: datetime | None, action_id: str) -> Draft | None:
        """A planned message as a draft, so a person can approve, edit or reject it like any other."""
        data, snap = self.data(scenario), self.snapshot(scenario, at)
        _, actions = plan(data.ctx, snap.at, data.grid)
        a = next((x for x in actions if x.id == action_id), None)
        return None if a is None else Draft(id=a.id, to=a.to, lang=a.lang, text=a.draft_text,
                                            based_on_claim_ids=a.claim_ids)
