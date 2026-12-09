"""A party's language (nl | fr | en), taken from what the party itself writes. No model.

Counts very common function words per language over the party's own messages; with nothing to go on,
falls back to the region profile (config/regions.json) and then English.
"""

from __future__ import annotations

import re
from collections import Counter

from core.context import Context

WORDS = {
    "nl": {"de", "het", "een", "en", "is", "niet", "van", "we", "wij", "jullie", "op", "naar", "nog", "zijn",
           "voor", "met", "dat", "graag", "lijn", "ploeg", "geen"},
    "fr": {"le", "la", "les", "un", "une", "est", "pas", "des", "et", "nous", "vous", "pour", "sur", "au",
           "du", "en", "que", "ligne", "poste", "merci"},
    "en": {"the", "a", "is", "not", "and", "we", "you", "of", "to", "on", "for", "with", "line", "please",
           "yet", "are", "be"},
}
TOKEN = re.compile(r"[a-zà-ÿ]+")


def detect(text: str) -> str | None:
    tokens = TOKEN.findall(text.lower())
    counts = Counter({lang: sum(1 for t in tokens if t in words) for lang, words in WORDS.items()})
    lang, n = counts.most_common(1)[0]
    return lang if n >= 2 else None


def party_lang(ctx: Context, cell: str, fallback: str | None = None) -> str:
    """Majority language of the messages this cell or party wrote."""
    votes = Counter(
        lang for m in ctx.messages.values()
        if ctx.sender_cell(m.id) == cell and (lang := m.lang or detect(m.text))
    )
    if votes:
        return votes.most_common(1)[0][0]
    return fallback or "en"
