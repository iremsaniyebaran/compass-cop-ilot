"""Normalised comparison of claim values (rule 5: same fact in another language is not a change).

    "uit" == "out" == "hors service"            (status synonyms, config/values.json)
    "1.900 MW" == "1,9 GW" == "1900"  (unit MW)  (numbers: NL/FR/EN separators, unit conversion)
    "38.000" == "38,000" == "38k"               (counts)

Deterministic, no model.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "values.json"

# 1.900 / 38.000 / 38,000 / 1 900 -> thousands separators; 1.9 / 1,9 -> decimals
_NUMBER = re.compile(
    r"^(?:ca\.?|approx\.?|about|ongeveer|environ|~|±)?\s*"
    r"(?P<num>\d{1,3}(?:[.,\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(?P<suffix>k)?\s*(?P<unit>[a-z]*)$"
)


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


@lru_cache
def _synonyms() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for attribute, groups in _config()["synonyms"].items():
        out[attribute] = {word.lower(): canonical for canonical, words in groups.items() for word in words}
    return out


def _number(text: str, unit: str | None) -> tuple[float, str] | None:
    m = _NUMBER.match(text)
    if not m:
        return None
    raw = m.group("num")
    if re.fullmatch(r"\d{1,3}(?:[.,\s]\d{3})+", raw):
        value = float(re.sub(r"[.,\s]", "", raw))
    else:
        value = float(raw.replace(",", "."))
    if m.group("suffix"):
        value *= 1000
    u = (m.group("unit") or unit or "").lower()
    factor = _config()["units"].get(u)
    if isinstance(factor, (int, float)):
        return round(value * factor, 6), "mw"
    # other words after a count ("38,000 households", "6.500 clients") carry no scale: compare the number
    return round(value, 6), ""


def normalise(attribute: str, value: str, unit: str | None = None) -> tuple[str, object]:
    """A comparable key for (attribute, value, unit)."""
    text = re.sub(r"\s+", " ", value.strip().lower())
    canonical = _synonyms().get(attribute, {}).get(text)
    if canonical is not None:
        return ("word", canonical)
    num = _number(text, unit)
    if num is not None:
        return ("number", num)
    return ("text", text)


def canonical_word(attribute: str, value: str) -> str:
    """'uit' -> 'out', 'hors service' -> 'out' for attributes with a synonym list; else value unchanged."""
    text = re.sub(r"\s+", " ", value.strip().lower())
    return _synonyms().get(attribute, {}).get(text, value.strip())


def same_value(attribute: str, a: str, a_unit: str | None, b: str, b_unit: str | None) -> bool:
    return normalise(attribute, a, a_unit) == normalise(attribute, b, b_unit)
