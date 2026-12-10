"""Draft messages, in the recipient's language, from confirmed facts only (feature 07).

Templates live in config/draft_templates.json, so a draft never says more than the confirmed claim it
is built on. Without API credit there is no model polish: the template text is the draft. A person
approves, edits or rejects every draft; the system never sends anything.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

from core.schema import Claim, ClaimKind, Draft

CONFIG = Path(__file__).resolve().parent.parent / "config" / "draft_templates.json"


@lru_cache
def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


CUSTOMERS = {"nl": "{n} klanten zonder stroom", "fr": "{n} clients sans courant", "en": "{n} customers without power"}
THOUSANDS = {"nl": ".", "fr": " ", "en": ","}


def say(attribute: str, value: str, unit: str | None, lang: str) -> str:
    """'earthed' + 'yes' -> 'geaard' (nl); customer counts in words; other numbers keep their unit."""
    words = _config()["values"].get(attribute, {}).get(value)
    if words:
        return words.get(lang) or words["en"]
    if attribute == "customers_off" and value.isdigit():
        n = f"{int(value):,}".replace(",", THOUSANDS.get(lang, ","))
        return CUSTOMERS.get(lang, CUSTOMERS["en"]).format(n=n)
    if unit and lang in ("nl", "fr") and _DECIMAL.fullmatch(value):
        value = value.replace(".", ",")         # 7,9 km in Dutch and French
    return f"{value} {unit}".strip() if unit else value


_DECIMAL = re.compile(r"-?\d+\.\d+")


def fact(attribute: str, asset: str, value: str, unit: str | None, lang: str) -> str:
    """One fact as a sentence part: '380.141 is geaard', but 'fout op 380.141 gelokaliseerd op 7,9 km'."""
    facts = _config()["facts"]
    forms = facts.get(attribute) or facts["_default"]
    return (forms.get(lang) or forms["en"]).format(asset=asset, value=say(attribute, value, unit, lang))


def make(kind: str, to: str, lang: str, asset: str, truth: Claim, confirmed_by: str,
         old: str | None = None) -> Draft | None:
    """None when the fact is not confirmed: drafts are built from confirmed claims only."""
    if truth.kind is not ClaimKind.confirmed and not truth.is_correction:
        return None
    templates = _config()["templates"].get(kind)
    if not templates:
        return None
    lang = lang if lang in templates else "en"
    text = templates[lang].format(
        asset=asset, value=say(truth.attribute, truth.value, truth.unit, lang),
        fact=fact(truth.attribute, asset, truth.value, truth.unit, lang),
        time=f"{truth.recorded_at:%H:%M}", by=confirmed_by,
        old=say(truth.attribute, old, None, lang) if old else "-",      # its unit is unknown (MW or GW?)
    )
    key = hashlib.sha256(f"{kind}|{to}|{truth.id}".encode()).hexdigest()[:12]
    return Draft(id=f"draft-{key}", to=to, lang=lang, text=text, based_on_claim_ids=[truth.id])
