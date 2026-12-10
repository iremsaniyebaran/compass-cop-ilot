"""Hidden-character clean-up for text people type in (docs/security.md -> S1.4).

A live message can carry characters a person never sees: zero-width spaces that split "380.141" so a rule
misses it, or bidirectional overrides that show "earthed" while the bytes say something else (the "Trojan
Source" trick). Typed-in text is cleaned before it is stored, so what the rules read, what the model reads
and what people see are the same. Messages from the dataset are left as they are (evidence spans must stay
exact substrings of the source).

Also NFKC-normalised: full-width digits and look-alike compatibility forms become plain ones. Look-alike
letters from other scripts (Cyrillic "о" in "38о.141") are not changed; the asset resolver simply does not
match them, so such a message cannot touch a real asset.
"""

from __future__ import annotations

import re
import unicodedata

# zero-width and invisible format characters, bidi embeddings/overrides/isolates, BOM, soft hyphen
HIDDEN = re.compile(r"[\u00ad\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(text: str) -> str:
    return CONTROL.sub("", HIDDEN.sub("", unicodedata.normalize("NFKC", text)))


def hidden_count(text: str) -> int:
    return len(HIDDEN.findall(text)) + len(CONTROL.findall(text))
