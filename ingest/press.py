"""Reader for press texts: Elia press releases (.docx) and news articles (.html).

Press release (.docx), file name HHMM_<published|draft>_<title>.docx:
    PRESS RELEASE | DRAFT – NOT FOR DISTRIBUTION
    Elia (synthetic) — DD/MM/YYYY HH:MM
    Language: NL
    <Heading 1 title> + paragraphs
A published release leaves Elia (outbound). A draft does not leave yet, but like every Elia text for
the outside it never shapes the picture (rule 24): it is checked against it, before it goes out.

News article (.html): outlet in <h3>, headline in <h1>, time in <time datetime>, paragraphs in <article>.
Source class `public` (rule 13). A paragraph that starts with "Update HH:MM" / "Mise à jour 19h50" /
"Update: ..." after an "Updated: HH:MM" line was added later: it becomes its own message at that time
(replay honesty, rule 21).
"""

from __future__ import annotations

import re
from datetime import datetime, time
from pathlib import Path

import docx
from bs4 import BeautifulSoup

from core.schema import Channel, Message, SourceClass
from ingest.common import brussels, is_label, rel, scenario_date

PRESS_OFFICE = "Elia press office"
BYLINE = re.compile(r"(?P<d>\d{2})/(?P<m>\d{2})/(?P<y>\d{4})\s+(?P<h>\d{1,2}):(?P<mi>\d{2})")
LANGUAGE = re.compile(r"^Language:\s*(?P<lang>[A-Za-z]{2})\b")
STEM = re.compile(r"^(?P<hhmm>\d{4})_(?P<kind>published|draft)_", re.IGNORECASE)
UPDATE = re.compile(r"^\s*(update[ds]?|mise à jour|bijgewerkt|update)\s*:?\s*(?P<h>\d{1,2})\s*[h:u.]\s*(?P<mi>\d{2})",
                    re.IGNORECASE)


def _release(path: Path, scenario: str, root: Path) -> list[Message]:
    stem = STEM.match(path.stem)
    kind = stem["kind"].lower() if stem else "published"
    when, lang, title, body = None, None, None, []
    for p in docx.Document(str(path)).paragraphs:
        text = p.text.strip()
        if not text or is_label(text):
            continue
        if when is None and (b := BYLINE.search(text)):
            when = brussels(datetime(int(b["y"]), int(b["m"]), int(b["d"]), int(b["h"]), int(b["mi"])))
            continue
        if lang is None and (lm := LANGUAGE.match(text)):
            lang = lm["lang"].lower()
            continue
        if p.style is not None and p.style.name.startswith("Heading"):
            title = text
            continue
        if title is None:                      # "PRESS RELEASE", "DRAFT – NOT FOR DISTRIBUTION"
            continue
        body.append(text)
    if when is None and stem:
        hhmm = stem["hhmm"]
        when = brussels(datetime.combine(scenario_date(root), time(int(hhmm[:2]), int(hhmm[2:]))))
    if when is None or not (title or body):
        return []
    return [Message(
        id=f"{scenario}/press/{path.stem}#0", scenario=scenario, channel=Channel.press, sent_at=when,
        sender=PRESS_OFFICE, sender_cell="CCC", sender_org="Elia", source_class=SourceClass.elia,
        recipients=["Press"], conversation=kind, lang=lang, text="\n\n".join(filter(None, [title, *body])),
        source_file=rel(path, root), outbound=kind == "published",
    )]


def _article(path: Path, scenario: str, root: Path) -> list[Message]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    stamp = soup.find("time")
    if stamp is None or not stamp.get("datetime"):
        return []
    when = datetime.fromisoformat(str(stamp["datetime"]))
    outlet = soup.h3.get_text(strip=True) if soup.h3 else path.stem
    headline = soup.h1.get_text(strip=True) if soup.h1 else ""
    lang = (soup.html.get("lang") if soup.html else None) or None
    first, later = [headline] if headline else [], []
    for p in (soup.article or soup).find_all("p"):
        text = p.get_text(" ", strip=True)
        if not text or is_label(text):
            continue
        up = UPDATE.match(text)
        if up and p.find_parent("header") is None:
            at = when.replace(hour=int(up["h"]), minute=int(up["mi"]))
            later.append((at, text))
        elif p.find_parent("header") is None:
            first.append(text)

    def make(n: int, at: datetime, text: str) -> Message:
        return Message(
            id=f"{scenario}/press/{path.stem}#{n}", scenario=scenario, channel=Channel.press, sent_at=at,
            sender=outlet, sender_cell="Press", sender_org=outlet, source_class=SourceClass.public,
            conversation=headline or None, lang=str(lang) if lang else None, text=text, source_file=rel(path, root),
        )

    out = [make(0, when, "\n\n".join(first))] if first else []
    out += [make(i + 1, at, text) for i, (at, text) in enumerate(later)]
    return out


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    if path.suffix.lower() == ".docx":
        return _release(path, scenario, root)
    if path.suffix.lower() in (".html", ".htm"):
        return _article(path, scenario, root)
    return []
