"""Normalised comparison of claim values (rule 5: same fact in another language is not a change).

    "uit" == "out" == "hors service"            (status synonyms, config/values.json)
    "1.900 MW" == "1,9 GW" == "1900"  (unit MW)  (numbers: NL/FR/EN separators, unit conversion)
    "38.000" == "38,000" == "38k"               (counts)

Two levels (both deterministic, no model):
  same_value   exact normalised equality: grouping, the asset state, incident rules.
  differs / matches  for alerts and "does this party know it": only values that can be compared
               (a synonym word, a number, a clock time, a distance) are compared, with tolerances.
               Free text ("heat guns requested", "ok visually"), "unknown" and the free-text attributes
               (other, cause, weather, crew_location) never raise an alert and never confirm a value.
               A model reading real messages writes many of these; comparing them as text gave false alarms.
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


# attributes whose values are descriptions, not facts that can be right or wrong against each other
FREE_TEXT_ATTRIBUTES = {"other", "cause", "weather", "crew_location"}
UNKNOWN = {"unknown", "unclear", "n/a", "na", "?", "tbd", "tbc", "onbekend", "inconnu", ""}
REL_TOLERANCE = 0.10           # 2 GW vs 1.9 GW, 30,000 vs 31,000: rounding, not a different fact
TIME_TOLERANCE_MIN = 30        # ETAs 16:45 vs 16:55: normal spread, not a different fact
# status words that are not contradictory for alerts: "partial" is a kind of "out" (the picture keeps both)
STATUS_FAMILY = {"partial": "out", "partially_out": "out", "degraded": "out"}

_TIME = re.compile(r"^(?:at |around |by |om |vers |à |ca\.? )?(?P<h>[01]?\d|2[0-3])\s*[:hu.]\s*(?P<m>[0-5]\d)$")
_KM = re.compile(r"(?P<num>\d+(?:[.,]\d+)?)\s*km\b")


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
    if canonical is None:
        canonical = _synonyms().get(attribute, {}).get(text.replace("_", " "))
    if canonical is not None:
        return ("word", canonical)
    clock = _TIME.match(text)
    if clock:
        return ("time", int(clock.group("h")) * 60 + int(clock.group("m")))
    if attribute == "location":
        km = _KM.search(text)
        if km:
            return ("number", (float(km.group("num").replace(",", ".")), "km"))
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


def comparable(attribute: str, value: str, unit: str | None = None) -> bool:
    """A value that can be right or wrong against another: a synonym word, a number, a time or a distance."""
    if attribute in FREE_TEXT_ATTRIBUTES:
        return False
    text = re.sub(r"\s+", " ", value.strip().lower()).replace("_", " ")
    if text in UNKNOWN:
        return False
    kind, _ = normalise(attribute, value, unit)
    return kind != "text" or attribute in _synonyms() and _looks_like_a_word(text)


def _looks_like_a_word(text: str) -> bool:
    """A short value for an attribute with a closed list ('out', 'activated'): comparable even if not listed."""
    return len(text.split()) <= 2


def _key(attribute: str, value: str, unit: str | None) -> tuple[str, object]:
    kind, v = normalise(attribute, value, unit)
    if kind == "word" and attribute == "status":
        v = STATUS_FAMILY.get(v, v)
    if kind == "text":
        v = value.strip().lower().replace("_", " ")
        if attribute == "status":
            v = STATUS_FAMILY.get(v.replace(" ", "_"), v)
    return kind, v


def differs(attribute: str, a: str, a_unit: str | None, b: str, b_unit: str | None) -> bool:
    """Both values can be compared and they say different things (an alert may follow)."""
    if not (comparable(attribute, a, a_unit) and comparable(attribute, b, b_unit)):
        return False
    (ka, va), (kb, vb) = _key(attribute, a, a_unit), _key(attribute, b, b_unit)
    if ka != kb:
        return False                       # a number against a word: cannot tell
    if ka == "number":
        (xa, ua), (xb, ub) = va, vb
        if ua != ub:
            return False                   # MW against a count: cannot tell
        return abs(xa - xb) > REL_TOLERANCE * max(abs(xa), abs(xb))
    if ka == "time":
        return abs(va - vb) >= TIME_TOLERANCE_MIN
    if attribute == "load_shedding" and "not_activated" in (va, vb):
        return "activated" in (va, vb)     # "none" agrees with "prepared" and "released", not with "activated"
    return va != vb


def matches(attribute: str, a: str, a_unit: str | None, b: str, b_unit: str | None) -> bool:
    """Both values can be compared and say the same thing (within tolerance): the value is known."""
    return (comparable(attribute, a, a_unit) and comparable(attribute, b, b_unit)
            and _key(attribute, a, a_unit)[0] == _key(attribute, b, b_unit)[0]
            and not differs(attribute, a, a_unit, b, b_unit))
