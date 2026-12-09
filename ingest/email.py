"""Reader for e-mails (.eml, RFC 822).

One message per file. Text = subject + body (the subject often carries the fact: "CORRECTION ...").
The trailing synthetic-data footer ("--" + label line) is dropped. Thread = subject without RE:/FW:.
"""

from __future__ import annotations

import re
from email import message_from_bytes, policy
from email.utils import getaddresses
from pathlib import Path

from core.schema import Channel, Message
from ingest.common import BRUSSELS, is_label, rel

REPLY = re.compile(r"^\s*((re|fw|fwd|tr)\s*:\s*)+", re.IGNORECASE)


def _who(name: str, address: str) -> str:
    return (name or address).strip()


def _body(text: str) -> str:
    lines = [line for line in text.splitlines() if not is_label(line)]
    while lines and lines[-1].strip() in {"", "--"}:
        lines.pop()
    return "\n".join(lines).strip()


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    m = message_from_bytes(path.read_bytes(), policy=policy.default)
    subject = str(m["Subject"] or "").strip()
    part = m.get_body(preferencelist=("plain", "html"))
    body = _body(part.get_content() if part is not None else "")
    senders = getaddresses([str(m["From"] or "")])
    recipients = getaddresses([str(v) for v in (m.get_all("To") or []) + (m.get_all("Cc") or [])])
    text = f"{subject}\n\n{body}".strip()
    if not text or m["Date"] is None:
        return []
    return [
        Message(
            id=f"{scenario}/email/{path.stem}#0",
            scenario=scenario,
            channel=Channel.email,
            sent_at=m["Date"].datetime.astimezone(BRUSSELS),
            sender=_who(*senders[0]) if senders else "unknown",
            recipients=[_who(n, a) for n, a in recipients if n or a],
            conversation=REPLY.sub("", subject).strip() or None,
            text=text,
            source_file=rel(path, root),
        )
    ]
