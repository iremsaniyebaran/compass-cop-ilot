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


# town names that are also everyday words ("a boom fell on the line"): never read as a place
EVERYDAY = {"boom", "berg", "beek", "peer", "lint", "hove", "lede", "geer", "bever", "stein"}
SHORT_TOWNS = {"huy", "ath"}                         # real towns shorter than 4 letters


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


@dataclass
class Grid:
    assets: dict[str, Asset] = field(default_factory=dict)
    circuits: set[str] = field(default_factory=set)       # circuit ids and circuit groups
    stations: dict[str, str] = field(default_factory=dict)  # lower-case station name -> site_id
    systems: dict[str, str] = field(default_factory=dict)   # lower-case word -> system id
    # lower-case municipality or station name -> (shown name, lon, lat): where a free-text place is, offline
    places: dict[str, tuple[str, float, float]] = field(default_factory=dict)

    def place(self, text: str | None) -> tuple[str, float, float] | None:
        """The first municipality or station name in a free-text place ("Nevele pylon 23", "near Bastogne
        church") -> (name, lon, lat). Longest name first, whole words only, at least 4 letters; no geocoding
        service: the names and coordinates come from the grid's own station list."""
        if not text:
            return None
        low = _key(text)
        for name in sorted(self.places, key=len, reverse=True):
            if (len(name) >= 4 or name in SHORT_TOWNS) and name not in EVERYDAY and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", low):
                return self.places[name]
        return None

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
    towns: dict[str, list[tuple[float, float]]] = {}
    shown: dict[str, str] = {}
    with (grid_dir / "stations.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            site = row["site_id"]
            try:
                xy = (float(row["longitude"]), float(row["latitude"]))
            except (KeyError, ValueError):
                xy = None
            for name in (row.get("municipality") or "", row["station"]):
                if xy and name.strip() and not name.startswith("OSM "):
                    towns.setdefault(_key(name), []).append(xy)
                    shown.setdefault(_key(name), name.strip())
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
    for key, pts in towns.items():                       # a town with several stations: their middle
        g.places[key] = (shown[key], sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts))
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
