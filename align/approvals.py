"""Human actions on drafts, and the send log (feature 07).

Permissions (systemPatterns.md -> Yetki):
  approve_draft / edit_draft / reject_draft, recipient inside Elia    level 2 or more
  the same, recipient outside Elia (authority, partner, press)        level 3
Every action is a new row in the append-only `approvals` table (who, cell, level, when). A draft's status
is the latest action on it. A rejected draft is kept and shows as rejected; nothing is ever deleted.

Send log = what really left Elia in the data (outbound messages) + drafts a person approved or edited.
Approved drafts are marked as not sent automatically: a person sends them through the usual channel.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime

from core.context import Context
from core.ledger import Ledger
from core.parties import canonical_cell, elia_cells
from core.schema import Draft, DraftStatus, RoleLevel

DRAFT_ACTIONS = {"approve_draft": DraftStatus.approved, "edit_draft": DraftStatus.edited,
                 "reject_draft": DraftStatus.rejected}


@dataclass
class Actor:
    name: str
    cell: str
    level: RoleLevel


def needed_level(draft: Draft) -> RoleLevel:
    return RoleLevel.cell if canonical_cell(draft.to) in elia_cells() else RoleLevel.admin


def act_on_draft(ledger: Ledger, scenario: str, draft: Draft, kind: str, actor: Actor, at: datetime,
                 new_text: str | None = None) -> int:
    if kind not in DRAFT_ACTIONS:
        raise ValueError(f"unknown draft action {kind}")
    if actor.level < needed_level(draft):
        raise PermissionError("Your role can't do this. Ask crisis management.")
    if kind == "edit_draft" and not (new_text and new_text.strip()):
        raise ValueError("an edit needs the new text")
    payload = json.dumps({"text": new_text} if new_text else {}, ensure_ascii=False)
    return ledger.add_approval(scenario, kind, draft.id, actor.name, actor.cell, int(actor.level),
                               at.isoformat(), payload)


def with_status(draft: Draft, ledger: Ledger, scenario: str) -> Draft:
    """The draft as the latest human action left it."""
    rows = [r for r in ledger.approvals(scenario) if r["target_id"] == draft.id and r["kind"] in DRAFT_ACTIONS]
    return apply(draft, rows[-1]) if rows else draft


def latest_by_draft(rows: list[dict], at: datetime) -> dict[str, dict]:
    """draft id -> the latest draft action taken at or before `at` (replay shows only what was decided then)."""
    out: dict[str, dict] = {}
    for r in rows:
        if r["kind"] in DRAFT_ACTIONS and datetime.fromisoformat(r["at"]) <= at:
            out[r["target_id"]] = r
    return out


def apply(draft: Draft, last: dict) -> Draft:
    update = {"status": DRAFT_ACTIONS[last["kind"]], "approved_by": last["actor_name"],
              "approved_at": datetime.fromisoformat(last["at"])}
    text = json.loads(last["payload"]).get("text")
    if text:
        update["text"] = text
    return draft.model_copy(update=update)


@dataclass
class SendLogEntry:
    at: datetime
    to: list[str]
    channel: str
    text: str
    source: str                            # message id, or draft id
    sent: bool                             # True: in the data; False: approved here, to be sent by a person


def send_log(ctx: Context, drafts: list[Draft], at: datetime) -> list[SendLogEntry]:
    out = [
        SendLogEntry(m.sent_at, m.recipients, m.channel.value, m.text, m.id, True)
        for m in ctx.messages.values() if m.outbound and m.sent_at <= at
    ]
    out += [
        SendLogEntry(d.approved_at, [d.to], "draft", d.text, d.id, False)
        for d in drafts
        if d.status in (DraftStatus.approved, DraftStatus.edited) and d.approved_at and d.approved_at <= at
    ]
    return sorted(out, key=lambda e: (e.at, e.source))
