"""Phone numbers and e-mail addresses in message text (docs/security.md -> S1.2, S1.3).

Two uses, same detector:
- mask(): a field team (level 1) sees "[phone]" / "[email]" instead of a contact detail it does not need.
- pseudonymise() / restore(): before a message goes to a model provider, each contact detail becomes a
  stable token ("[PHONE-1]"); the model's answer is turned back before the evidence check, so every
  `evidence_span` is still checked against the original message text.

Deterministic and conservative: circuit ids ("220.142/143"), times, dates and figures ("2.800 MW") are not
phone numbers. A Belgian or international number has 9 to 13 digits and starts with 0, + or 00.
"""

from __future__ import annotations

import re

EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w+./])(?:\+|00)?0?\d{1,4}(?:[ ./-]?\(?\d{1,4}\)?){2,6}(?![\w/])")
DIGITS = re.compile(r"\d")
DATE = re.compile(r"^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}(?!\d)")


def _is_phone(s: str) -> bool:
    s = s.strip()
    if not s.startswith(("0", "+")) or DATE.match(s):
        return False
    n = len(DIGITS.findall(s))
    return 9 <= n <= 13


def find(text: str) -> list[tuple[int, int, str]]:
    """(start, end, kind) for each contact detail, in order; kind is 'email' or 'phone'."""
    spans = [(m.start(), m.end(), "email") for m in EMAIL.finditer(text)]
    taken = [(a, b) for a, b, _ in spans]
    for m in PHONE.finditer(text):
        a, b = m.start(), m.end()
        while b > a and text[b - 1] in " ./-":
            b -= 1
        if _is_phone(text[a:b]) and not any(a < y and x < b for x, y in taken):
            spans.append((a, b, "phone"))
    return sorted(spans)


def mask(text: str | None) -> str | None:
    if not text:
        return text
    out, last = [], 0
    for a, b, kind in find(text):
        out += [text[last:a], f"[{kind}]"]
        last = b
    return "".join(out) + text[last:]


def pseudonymise(text: str, table: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """Replace contact details with tokens. `table` maps token -> original and is reused across fields,
    so the same number gets the same token in the sender, recipients and text."""
    table = {} if table is None else table
    seen = {v: k for k, v in table.items()}
    out, last = [], 0
    for a, b, kind in find(text):
        value = text[a:b]
        token = seen.get(value)
        if token is None:
            n = sum(1 for t in table if t.startswith(f"[{kind.upper()}-")) + 1
            token = f"[{kind.upper()}-{n}]"
            table[token], seen[value] = value, token
        out += [text[last:a], token]
        last = b
    return "".join(out) + text[last:], table


def restore(text: str | None, table: dict[str, str]) -> str | None:
    if not text or not table:
        return text
    for token, value in table.items():
        text = text.replace(token, value)
    return text
