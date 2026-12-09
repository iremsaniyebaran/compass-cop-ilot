"""Resolve an asset reference as written in a message to one asset id (deterministic, no model).

    "380.141", "lijn 380.141 Nevele-Waarschoot"  -> "380.141"          (circuit_id)
    "220.142/143"                                 -> "220.142/143"      (circuit_group)
    "Bastogne 220 kV", "poste de Bastogne"        -> site_id of Bastogne (one pin per site)
    "offshore wind", "windparken op zee"          -> "system:offshore"  (config/assets.json)
    anything else                                 -> None ("unmapped")

A substation keeps one id for all its voltage levels (one pin on the map). A circuit id that does not
exist in the grid is not guessed into a near one.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from core.schema import Asset

CONFIG = Path(__file__).resolve().parent.parent / "config" / "assets.json"
CIRCUIT = re.compile(r"(?<![\d.])(\d{2,3})\.(\d{1,4})((?:/\d{1,4})*)(?![\d.])")
KV = re.compile(r"\s*\d{2,3}\s*kv\b", re.IGNORECASE)
NOISE = re.compile(r"^(?:the |la |le |de |het |poste (?:de |d')?|post |station |substation |"
                   r"hoogspanningspost |onderstation |sous-station )+", re.IGNORECASE)


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


@dataclass
class Grid:
    assets: dict[str, Asset] = field(default_factory=dict)
    circuits: set[str] = field(default_factory=set)       # circuit ids and circuit groups
    stations: dict[str, str] = field(default_factory=dict)  # lower-case station name -> site_id
    systems: dict[str, str] = field(default_factory=dict)   # lower-case word -> system id

    def resolve(self, ref: str | None) -> str | None:
        if not ref or not ref.strip():
            return None
        text = ref.strip()
        low = _key(text)
        if low in self.systems:
            return self.systems[low]
        m = CIRCUIT.search(text)
        if m:
            base = f"{m[1]}.{m[2]}"
            group = base + m[3] if m[3] else None
            if group and group in self.circuits:
                return group
            if base in self.circuits:
                return base
            return None                                   # a circuit-like id the grid does not know
        name = _key(NOISE.sub("", KV.sub("", text)))
        if name in self.stations:
            return self.stations[name]
        for word, system in self.systems.items():
            # multi-word names may sit inside a longer reference; single words must match exactly
            if " " in word and re.search(rf"\b{re.escape(word)}\b", low):
                return system
        return None


def _systems() -> tuple[dict[str, str], dict[str, Asset]]:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    words, assets = {}, {}
    for system, names in cfg["systems"].items():
        assets[system] = Asset(id=system, kind="system", name=names[0], aliases=names)
        for n in names:
            words[_key(n)] = system
    return words, assets


def load(grid_dir: Path) -> Grid:
    g = Grid()
    g.systems, g.assets = _systems()
    with (grid_dir / "stations.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            site = row["site_id"]
            g.stations.setdefault(_key(row["station"]), site)
            g.stations.setdefault(_key(row["display_name"]), site)
            a = g.assets.get(site)
            if a is None:
                g.assets[site] = Asset(
                    id=site, kind="substation", name=row["station"], aliases=[row["display_name"]],
                    kv=int(row["kv"]) if row["kv"].isdigit() else None, region=row["region"] or None,
                    lon=float(row["longitude"]), lat=float(row["latitude"]),
                )
            else:
                a.aliases.append(row["display_name"])
    with (grid_dir / "circuits.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            for cid in filter(None, (row["circuit_id"], row["circuit_group"])):
                g.circuits.add(cid)
                g.assets.setdefault(cid, Asset(
                    id=cid, kind="circuit", name=f"{cid} {row['from_name']} - {row['to_name']}",
                    kv=int(row["kv"]) if row["kv"].isdigit() else None,
                ))
    return g


@lru_cache
def load_cached(grid_dir: str) -> Grid:
    return load(Path(grid_dir))
