"""Reader for social media and SMS broadcasts (social/*.csv).

social_media_export.csv: timestamp,platform,account,lang,text,label
    A post from an Elia account leaves Elia (outbound, cell CCC). Every other post is `public`
    (rule 13): watched, never enough on its own to change the picture.
sms_broadcast_log.csv: timestamp,system,audience,lang,text,label
    Elia's own staff broadcasts (Actito): Elia, internal, not outbound; sender = the system.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from core.schema import Channel, Message, SourceClass
from ingest.common import is_label, rel


def _elia(account: str) -> bool:
    return account.lstrip("@").lower().startswith("elia")


def read(path: Path, scenario: str, root: Path) -> list[Message]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for n, row in enumerate(rows):
        text = (row.get("text") or "").strip()
        if not text or is_label(text) or not row.get("timestamp"):
            continue
        common = {
            "id": f"{scenario}/social/{path.stem}#{n}", "scenario": scenario, "channel": Channel.social,
            "sent_at": datetime.fromisoformat(row["timestamp"]), "lang": (row.get("lang") or None),
            "text": text, "source_file": rel(path, root),
        }
        if "account" in row:                                   # social media post
            account = row["account"].strip()
            elia = _elia(account)
            out.append(Message(
                **common, sender=account, sender_cell="CCC" if elia else None, sender_org="Elia" if elia else None,
                source_class=SourceClass.elia if elia else SourceClass.public,
                conversation=row.get("platform") or None, recipients=["public"], outbound=elia,
            ))
        else:                                                  # staff SMS broadcast
            out.append(Message(
                **common, sender=row.get("system") or "SMS broadcast", sender_org="Elia",
                source_class=SourceClass.elia, conversation=row.get("audience") or None,
            ))
    return out
