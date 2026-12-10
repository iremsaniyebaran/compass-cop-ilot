"""Checkpoint notify parties and cell names, resolved against the roster vocabulary.

config/checkpoints.json speaks of parties ("fire", "neighbour TSO"); the roster speaks of
crisis cells ("Fire & rescue", "Neighbouring TSO"). Without this mapping a message to the fire
brigade would never count as "fire was told", and every such step would raise a false late-notice
alert. Deterministic, no model.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "parties.json"


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def known_parties() -> set[str]:
    return set(_config()["parties"])


def elia_cells() -> set[str]:
    return set(_config()["elia_cells"])


def canonical_cell(name: str) -> str:
    """'CISO' -> 'Cyber cell', 'CC Noord' -> 'CCNO'; unknown names pass through unchanged."""
    aliases = _config()["cell_aliases"]
    key = name.strip()
    return aliases.get(key, key)


def field_region(cell: str) -> str | None:
    """'Field North' -> 'CCNO': the regional cell a field team works for (config/parties.json field_teams)."""
    return _config().get("field_teams", {}).get(cell.strip())


def party_kind(party: str) -> str:
    return _config()["parties"][party]["kind"]


def cells_for(party: str) -> list[str]:
    """Roster cells that count as reaching `party`. KeyError for a party missing in config."""
    return list(_config()["parties"][party]["cells"])


def parties_reached(cells: set[str] | list[str] | str) -> set[str]:
    """Notify parties satisfied once `cells` have been told (used to fill StepState.notified).

    'any' parties need one of their cells; 'all' parties (e.g. "all cells") need every one.
    """
    told = {canonical_cell(c) for c in ([cells] if isinstance(cells, str) else cells)}
    out = set()
    for party, d in _config()["parties"].items():
        wanted = {canonical_cell(c) for c in d["cells"]}
        if not wanted:
            continue
        if d.get("match", "any") == "all":
            if wanted <= told:
                out.add(party)
        elif wanted & told:
            out.add(party)
    return out
