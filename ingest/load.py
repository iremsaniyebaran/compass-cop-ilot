"""Load one scenario: run every channel reader, resolve senders, mark outbound, sort by time.

    python -m ingest.load S1

Outbound rule (schema: "leaves Elia"): the sender is Elia (source class `elia`) and at least one
recipient resolves, through the roster, to a party outside Elia. Recipients that are not in the
roster (rooms such as "Main crisis room", unknown names) do not count either way. A reader may also
mark a message outbound itself: published press releases, Elia posts, Elia's NCCN forms.
"""

from __future__ import annotations

import argparse
import collections
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv

from core.schema import Message, SourceClass
from core.sources import classify
from ingest import (
    calls,
    eecomm,
    email,
    forms,
    jabber,
    logging_xlsx,
    notes,
    press,
    roster,
    social,
    teams,
    transcripts,
    whatsapp,
)
from ingest.common import BRUSSELS, scenario_dir

Reader = Callable[[Path, str, Path], list[Message]]

# folder glob -> reader
READERS: list[tuple[str, Reader]] = [
    ("teams/*.json", teams.read),
    ("whatsapp/*.txt", whatsapp.read),
    ("jabber/*.txt", jabber.read),
    ("email/*.eml", email.read),
    ("calls/*.txt", calls.read),
    ("transcripts/*.txt", transcripts.read),
    ("logging/*.xlsx", logging_xlsx.read),
    ("eecomm/*.pdf", eecomm.read),
    ("press/*.docx", press.read),
    ("press/*.html", press.read),
    ("social/*.csv", social.read),
    ("forms/*.docx", forms.read),
    ("notes/*.txt", notes.read),
]


def _party_class(name: str, people: dict[str, dict[str, str]]) -> SourceClass | None:
    row = people.get(name.strip().lower())
    return classify(row.get("organisation"), row.get("role")) if row else None


def mark_outbound(messages: list[Message], people: dict[str, dict[str, str]]) -> list[Message]:
    out = []
    for m in messages:
        external = any(
            cls not in (None, SourceClass.elia) for cls in (_party_class(r, people) for r in m.recipients)
        )
        out.append(m.model_copy(update={"outbound": m.outbound or (m.source_class is SourceClass.elia and external)}))
    return out


def load_scenario(scenario: str, root: Path | None = None) -> list[Message]:
    """All messages of a scenario, enriched with roster data, in Brussels time, sorted by sent_at."""
    sdir = scenario_dir(scenario, root)
    messages: list[Message] = []
    for pattern, read in READERS:
        for path in sorted(sdir.glob(pattern)):
            messages += read(path, scenario, sdir)
    people = roster.load(sdir / "roster_crisis_contacts.csv")
    messages = mark_outbound(roster.enrich(messages, people), people)
    messages = [m.model_copy(update={"sent_at": m.sent_at.astimezone(BRUSSELS)}) for m in messages]
    return sorted(messages, key=lambda m: (m.sent_at, m.id))


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(description="Load a scenario and count messages per channel.")
    ap.add_argument("scenario", help="S1, S2 or S3")
    a = ap.parse_args()
    msgs = load_scenario(a.scenario)
    per = collections.Counter(m.channel.value for m in msgs)
    outbound = collections.Counter(m.channel.value for m in msgs if m.outbound)
    unresolved = collections.Counter(m.sender for m in msgs if m.sender_cell is None and m.source_class is None)
    print(f"Scenario {a.scenario}: {len(msgs)} messages")
    for channel, n in sorted(per.items()):
        print(f"  {channel:11} {n:4}   outbound {outbound[channel]:3}")
    print(f"  first {msgs[0].sent_at.isoformat()}  last {msgs[-1].sent_at.isoformat()}" if msgs else "  (none)")
    print(f"  senders not in roster: {dict(unresolved) or 'none'}")


if __name__ == "__main__":
    main()
