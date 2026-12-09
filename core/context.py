"""Shared context for the rules: messages, claims, who is in which cell, who was told what.

Rule 25 (who may overrule): a confirmed claim only replaces earlier values when it comes from an Elia cell
or from a party that may confirm that attribute (config/authority.json: e.g. the DSO for customer counts).
A partner or authority repeating a figure ("FOD: 2.8 GW") is kept as a report: it can make a fact
uncertain and shows what that party believes, but it never overrules the cell that knows.

Rule 26 (EECOMM is a summary): a crisis-tool snapshot is rewritten every hour or so by a secretary and lags
behind the cells' own channels. Its statements count as reports: they can make a fact uncertain or show a
lagging section, but never overrule a fresher fact from Teams, the log, a call or a briefing.

Rule 24 (external texts): a statement Elia sends out in an e-mail, press text, post or form is checked
against the picture; it never shapes the picture. So outbound messages on those channels count as
`public` for picture building, like media. Operational messages to partners (calls, WhatsApp) still count:
"line not earthed, keep 30 m" to the fire brigade is a fact from the cell that knows.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from core.parties import _config as _parties_config
from core.parties import canonical_cell
from core.schema import Channel, Claim, ClaimKind, Decision, Message, SourceClass

EXTERNAL_TEXT_CHANNELS = {Channel.email, Channel.press, Channel.social, Channel.form}


@dataclass
class Context:
    messages: dict[str, Message]
    claims: list[Claim]
    cell_of: dict[str, str] = field(default_factory=dict)    # lower-case person name -> roster cell
    decisions: list[Decision] = field(default_factory=list)

    @classmethod
    def build(cls, messages: Iterable[Message], claims: Iterable[Claim],
              roster: dict[str, dict[str, str]] | None = None,
              decisions: Iterable[Decision] = ()) -> Context:
        msgs = {m.id: m for m in messages}
        cell_of = {name: row.get("crisis_cell", "") for name, row in (roster or {}).items()}
        for m in msgs.values():                                   # people who wrote, if not in the roster
            if m.sender_cell:
                cell_of.setdefault(m.sender.strip().lower(), m.sender_cell)
        ctx = cls(msgs, [], cell_of, list(decisions))
        ctx.claims = sorted((ctx._weigh(c) for c in claims), key=lambda c: (c.recorded_at, c.id))
        return ctx

    def _weigh(self, c: Claim) -> Claim:
        """Rule 25: a confirmed claim from outside Elia, on an attribute that party may not confirm, is a report."""
        from core.score import authority  # local import: core.score imports this module

        m = self.messages.get(c.message_id)
        if c.kind is not ClaimKind.confirmed and not c.is_correction:
            return c
        if m is not None and m.channel is Channel.eecomm:                       # rule 26
            return c.model_copy(update={"kind": ClaimKind.unconfirmed, "is_correction": False})
        if m is None or m.source_class in (None, SourceClass.elia):
            return c
        if canonical_cell(m.sender_cell or m.sender) in {canonical_cell(x) for x in authority(c.attribute)}:
            return c
        return c.model_copy(update={"kind": ClaimKind.unconfirmed, "is_correction": False})

    # ------------------------------------------------------------------ sources

    def is_external_text(self, m: Message) -> bool:
        """Elia text for the outside: sent (outbound) or a press/post/form not yet published (a draft)."""
        if m.channel not in EXTERNAL_TEXT_CHANNELS:
            return False
        return m.outbound or (m.source_class is SourceClass.elia and m.channel is not Channel.email
                              and m.conversation == "draft")

    def picture_sources(self) -> dict[str, SourceClass]:
        """message_id -> source class for picture building (external texts count as public)."""
        out = {}
        for mid, m in self.messages.items():
            if self.is_external_text(m):
                out[mid] = SourceClass.public
            elif m.source_class:
                out[mid] = m.source_class
        return out

    def known(self, at: datetime) -> list[Claim]:
        return [c for c in self.claims if c.recorded_at <= at]

    # ------------------------------------------------------------------ cells

    def sender_cell(self, claim_or_mid: Claim | str) -> str:
        mid = claim_or_mid if isinstance(claim_or_mid, str) else claim_or_mid.message_id
        m = self.messages.get(mid)
        if m is None:
            return "unknown"
        return canonical_cell(m.sender_cell or m.sender)

    def channel_members(self, conversation: str | None) -> set[str]:
        """Cells seen writing in a Teams channel: a post there reaches them (exports carry no member list)."""
        if not conversation:
            return set()
        if not hasattr(self, "_members"):
            members: dict[str, set[str]] = {}
            for m in self.messages.values():
                if m.channel is Channel.teams and m.conversation:
                    members.setdefault(m.conversation, set()).add(self.sender_cell(m.id))
            self._members = members
        return self._members.get(conversation, set())

    def recipient_cells(self, mid: str) -> set[str]:
        """Cells that received a message. A briefing in the main crisis room reaches every crisis cell;
        a Teams post reaches the cells that write in that channel."""
        m = self.messages.get(mid)
        if m is None:
            return set()
        everyone = set(_parties_config()["parties"]["all cells"]["cells"])
        out = set(self.channel_members(m.conversation)) if m.channel is Channel.teams and not m.recipients else set()
        for r in m.recipients:
            name = r.strip()
            if m.channel is Channel.transcript and canonical_cell(name) == "Main crisis room":
                out |= everyone
                continue
            cell = self.cell_of.get(name.lower()) or (canonical_cell(name) if name in everyone else None)
            if cell:
                out.add(canonical_cell(cell))
        out.discard(self.sender_cell(mid))
        return out

    def chip(self, mid: str) -> str:
        """Source chip text: '16:57 · Teams · CCI'."""
        m = self.messages.get(mid)
        if m is None:
            return mid
        return f"{m.sent_at:%H:%M} · {m.channel.value.capitalize()} · {self.sender_cell(mid)}"
