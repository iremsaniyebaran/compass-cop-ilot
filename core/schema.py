"""COP-ilot data contract.

Single source of truth for every lane (ingest, core, align, web).
Change it only after telling the team: every other module depends on it.

Three layers:
  1. Fact      -> Claim, Asset            (what is true now, with source)
  2. Belief    -> Belief                  (which cell believes what, with evidence)
  3. Decision  -> Decision                (which decisions/promises rest on which facts)
Plus: Question (open questions queue) and AlignmentAction (suggested messages).

Mentor feedback (9 Dec) built in:
  - "How do you know it is up to date?"  -> Freshness on every AssetState (core/freshness.py)
  - "Not only WhatsApp, government too"  -> SourceClass, Obligation, ExternalMismatch
  - "A newcomer must understand it all"  -> CatchUp page
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum, IntEnum
from typing import Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------- messages


class Channel(str, Enum):
    teams = "teams"
    whatsapp = "whatsapp"
    jabber = "jabber"
    email = "email"
    call = "call"                # call notes written by secretaries
    transcript = "transcript"    # speech-to-text of briefing rounds
    logging = "logging"          # crisis logging workbook (xlsx)
    eecomm = "eecomm"            # crisis tool snapshots (pdf)
    press = "press"              # press releases / news articles
    social = "social"            # social media + SMS broadcast
    form = "form"                # NCCN notification forms
    note = "note"                # whiteboard / post-its
    live = "live"                # typed in during the demo


class SourceClass(str, Enum):
    """Who is speaking. Decides how a message may change the picture."""

    elia = "elia"                  # Elia crisis cells and field staff
    authority = "authority"        # NCCN, FOD Economie, Cabinet, governor: can create obligations
    partner = "partner"            # DSOs, neighbouring TSOs, fire, police, grid users: reports to verify
    world = "world"                # weather service, vendors, incidents outside our control
    public = "public"              # media, social: monitored, never changes the picture on its own


class Message(BaseModel):
    """One raw item from any channel, normalised. Never edited after ingest."""

    id: str                                  # stable: "<scenario>/<channel>/<file>#<n>"
    scenario: str                            # e.g. "S1"
    channel: Channel
    sent_at: datetime                        # Europe/Brussels, tz-aware
    sender: str                              # name as written in the source
    sender_role: str | None = None           # resolved from roster
    sender_cell: str | None = None           # CCP, CCI, CCC, CCNO, CC-Sud, Main crisis room, external...
    sender_org: str | None = None            # organisation from roster
    source_class: SourceClass | None = None  # set by rules from config/sources.json
    recipients: list[str] = Field(default_factory=list)
    conversation: str | None = None          # channel / group / thread name
    lang: str | None = None                  # nl | fr | en
    text: str
    source_file: str                         # relative path inside the dataset
    outbound: bool = False                   # leaves Elia (press, partner, customer, NCCN)


# ---------------------------------------------------------------- facts


class ClaimKind(str, Enum):
    confirmed = "confirmed"
    unconfirmed = "unconfirmed"
    question = "question"


class Assertion(str, Enum):
    explicit = "explicit"        # "B is out"
    inferred = "inferred"        # "we are going to B to isolate" -> believes B is out


class Certainty(str, Enum):
    high = "high"
    low = "low"


class Asset(BaseModel):
    """Grid element, resolved against grid/stations.csv and grid/circuits.csv."""

    id: str                                  # circuit_id ("380.141") or site_id ("S0267")
    kind: str                                # circuit | substation | system | area | other
    name: str                                # display name
    aliases: list[str] = Field(default_factory=list)
    kv: int | None = None
    region: str | None = None                # Flanders | Wallonia | Brussels Capital | ...
    lon: float | None = None
    lat: float | None = None


class Claim(BaseModel):
    """One atomic statement extracted from one message. Append-only."""

    id: str
    message_id: str
    asset_id: str | None                     # None if not resolvable (shown as 'unmapped')
    attribute: str                           # status | earthed | customers_off | loss_mw | eta | ...
    value: str
    unit: str | None = None
    kind: ClaimKind
    assertion: Assertion = Assertion.explicit
    certainty: Certainty = Certainty.high
    valid_from: datetime | None = None       # when it became true in the world
    valid_until: datetime | None = None      # ETAs and forecasts expire ("back at 16:00")
    is_correction: bool = False              # "correction", "nooit 83.000": supersedes earlier values
    recorded_at: datetime                    # when the message was sent
    derived_from_message_id: str | None = None  # relayed / quoted from another message
    evidence_span: str                       # exact substring of the message text
    extractor: str = "claude"                # claude | rule | manual


class Score(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class Freshness(str, Enum):
    current = "current"            # confirmed within the expected update interval
    uncertain = "uncertain"        # interval passed with no new word: ask who can confirm
    expired = "expired"            # superseded, corrected, or past valid_until


class AssetState(BaseModel):
    """Computed by rules (core/), never by the model."""

    asset_id: str
    attribute: str
    value: str
    kind: ClaimKind
    score: Score
    score_reasons: list[str]
    freshness: Freshness = Freshness.current
    last_confirmed_at: datetime | None = None
    last_confirmed_by: str | None = None
    who_can_confirm: str | None = None
    supporting_claim_ids: list[str]
    conflicting_claim_ids: list[str] = Field(default_factory=list)
    as_of: datetime


# ---------------------------------------------------------------- beliefs


class Level(IntEnum):
    unaware = 0
    told = 1
    seen = 2
    confirmed = 3
    common = 4


class Belief(BaseModel):
    cell: str
    asset_id: str
    attribute: str
    value: str
    level: Level
    evidence_message_ids: list[str]
    as_of: datetime
    current: bool = False                    # feature 18: the value is the confirmed picture (green), else old (amber)
    needs_to_know: bool = False              # on the fact's notify list; an unaware cell shows grey only if so


# ---------------------------------------------------------------- decisions


class DecisionKind(str, Enum):
    dispatch = "dispatch"            # team sent somewhere
    external_text = "external_text"  # press release, tweet, NCCN form
    promise = "promise"              # told to a customer / partner / authority
    operation = "operation"          # switching, load shedding plan, import request


class DecisionStatus(str, Enum):
    active = "active"
    at_risk = "at_risk"
    resolved = "resolved"


class Decision(BaseModel):
    id: str
    message_id: str
    owner_cell: str
    kind: DecisionKind
    summary: str
    depends_on: list[tuple[str, str, str]]   # (asset_id, attribute, value at decision time) - set by rules
    external: bool = False
    status: DecisionStatus = DecisionStatus.active
    at_risk_since: datetime | None = None
    resolved_at: datetime | None = None


# ---------------------------------------------------------------- queue + actions


class Question(BaseModel):
    id: str
    text: str
    asked_by: list[str]                      # cells waiting for the answer
    can_answer: str | None                   # cell that can resolve it
    asset_id: str | None = None
    unblocks_decision_ids: list[str] = Field(default_factory=list)
    opened_at: datetime
    closed_at: datetime | None = None


class Obligation(BaseModel):
    """Something an outside party asked of us and is waiting for.

    Created from authority requests ("NCCN wants the consumption call text within 10 min")
    and partner questions ("is the line earthed?"). Unanswered ones are a red flag:
    the E40 fire brigade waited 44 minutes for an answer.
    """

    id: str
    message_id: str
    requester: str                           # organisation / person outside Elia
    source_class: SourceClass
    request: str
    owner_cell: str | None = None
    due_at: datetime | None = None
    opened_at: datetime
    answered_at: datetime | None = None
    answer_message_id: str | None = None


class ExternalMismatch(BaseModel):
    """An outside party says something that contradicts our current picture.

    e.g. NCCN 18:00 update: "tranche 7 activated" while it was only prepared;
    ORES at 19:22 still believes Arlon-Bastogne is out (back since 18:48).
    """

    id: str
    message_id: str
    party: str
    source_class: SourceClass
    says: str
    truth_claim_ids: list[str]
    detected_at: datetime
    suggested_action_id: str | None = None
    resolved_at: datetime | None = None


class CatchUpLine(BaseModel):
    """One line of the 'I just walked in' page, always with its sources (rule: no line without a source)."""

    text: str
    message_ids: list[str] = Field(min_length=1)    # sources, opened by a click
    at: datetime | None = None                       # when it happened (turning points, said outside)
    owner: str | None = None                         # who has to act (still open)
    flag: str | None = None                          # "red", "amber" or a short tag ("corrected", "update needed")


class CatchUp(BaseModel):
    """'I just walked in' page (feature 13): built from sourced facts and alerts only, by rules."""

    scenario: str
    as_of: datetime
    situation: list[CatchUpLine]                     # at most 5 sentences
    turning_points: list[CatchUpLine]                # corrections and checkpoint steps, in time order
    decisions_at_risk: list[CatchUpLine]
    still_open: list[CatchUpLine]                    # questions, requests, untold parties, with owners
    said_outside: list[CatchUpLine]                  # what others say wrongly, what we said that no longer holds


# ---------------------------------------------------------------- roles


class RoleLevel(IntEnum):
    """Mentor (9 Dec): users have levels; read and write rights differ."""

    field = 1      # field operators: own assets; report observations; add checkpoints to their incident
    cell = 2       # CCP, CCI, CCC, CCNO, CC-Sud: confirm steps in their area; approve drafts
    admin = 3      # crisis management / admin panel: approve outbound to authorities and press;
                   # create checkpoints; approve field-added ones; save lists to the library


class Actor(str, Enum):
    human = "human"
    ai = "ai"      # AI may only propose. EU rule: AI is never the decision maker.


# ---------------------------------------------------------------- incidents + checkpoints


class ListStatus(str, Enum):
    draft = "draft"          # proposed (by AI or a person), not yet approved
    approved = "approved"    # approved by a human for this incident
    library = "library"      # saved after review; reused for the next incident of this type


class CheckpointDef(BaseModel):
    id: str                                  # e.g. "earthed"
    label: str
    confirmed_by_cells: list[str]            # who may confirm this step
    notify: list[str] = Field(default_factory=list)   # who must be told once it is passed
    notify_within_min: int | None = None     # lag after which an alert fires
    notify_deadlines: dict[str, int] = Field(default_factory=dict)  # per-party override (minutes), e.g. CCB 24 h / 72 h / 1 month
    created_by: Actor = Actor.human
    created_by_level: RoleLevel | None = None
    approved: bool = True                    # AI- and field-proposed steps start unapproved
    approved_by: str | None = None           # who approved this step (audit trail, AI Act Art. 12)
    approved_at: datetime | None = None


class CheckpointList(BaseModel):
    incident_type: str                       # e.g. "line_down_on_road"
    label: str
    steps: list[CheckpointDef]
    status: ListStatus = ListStatus.library
    created_by: Actor = Actor.human
    approved_by: str | None = None


class StepState(BaseModel):
    step_id: str
    passed_at: datetime | None = None
    evidence_message_ids: list[str] = Field(default_factory=list)
    confirmed_by: str | None = None          # person/cell; must be allowed by confirmed_by_cells
    notified: dict[str, datetime] = Field(default_factory=dict)   # party -> when told
    by_hand: bool = False                    # ticked in the app by a person (field team or cell), not read from a message
    reported_by: str | None = None           # someone who may not confirm this step said it is done: waits for crisis management
    reported_at: datetime | None = None


class IncidentLocation(BaseModel):
    lon: float
    lat: float
    source: Literal["gps", "place", "asset"]  # phone position, a town/station name in the text, a known substation
    label: str                               # "GPS ±12 m", "Nevele", "Bastogne 220 kV"


class Incident(BaseModel):
    id: str
    incident_type: str
    asset_ids: list[str]
    opened_at: datetime
    owner_cell: str
    checklist: CheckpointList
    steps: list[StepState] = Field(default_factory=list)
    opened_by: str | None = None             # a person who opened it in the app; None when read from messages
    eta: datetime | None = None              # expected end: set in the app, else the latest ETA said in a message
    eta_by: str | None = None                # who gave the ETA (person and team, or the cell that said it)
    updated_at: datetime | None = None       # last step, ETA or opening: "last update" for anyone who calls
    location: IncidentLocation | None = None  # where an incident opened in the app is: phone GPS or a place name


# ---------------------------------------------------------------- channel health


class ChannelHealth(str, Enum):
    online = "online"        # heartbeat within 5 min: silence means "nothing new"
    late = "late"            # one heartbeat missed
    down = "down"            # two or more missed: facts from it become uncertain


class Heartbeat(BaseModel):
    """Every channel reader and every field device says 'I am online' every 5 minutes."""

    source: str              # "teams", "whatsapp", "jabber", "device:<team>", ...
    at: datetime


class AlignmentAction(BaseModel):
    """Suggested message. A human approves; the system never sends on its own."""

    id: str
    from_cell: str
    to: str                                  # cell, partner, or "briefing"
    lang: str
    claim_ids: list[str]
    draft_text: str
    closes_gaps: list[str]                   # belief / decision ids it fixes
    weight: float                            # consequence of not knowing
    approved_by: str | None = None
    sent_at: datetime | None = None


# ---------------------------------------------------------------- drafts + alerts (features 06-07)
# From memory-bank/databaseSchema.md. A draft is only a proposal: a human approves, edits or rejects it,
# and even an approved draft is never sent by the system (it goes out through the usual channel).


class DraftStatus(str, Enum):
    proposed = "proposed"
    approved = "approved"
    edited = "edited"
    rejected = "rejected"


class Draft(BaseModel):
    id: str
    to: str                                  # recipient party or cell
    lang: str                                # nl | fr | en (the recipient's language)
    text: str
    based_on_claim_ids: list[str]
    status: DraftStatus = DraftStatus.proposed
    approved_by: str | None = None
    approved_at: datetime | None = None


class Severity(str, Enum):
    red = "red"
    amber = "amber"


class Alert(BaseModel):
    id: str
    kind: str                                # productContext.md -> Alert.kind list
    severity: Severity
    title: str
    what_changed: str
    decision_at_risk: str | None = None
    who_should_act: str | None = None
    draft: Draft | None = None
    evidence_message_ids: list[str]
    created_at: datetime
    priority: int = 2                        # 0 life safety (fire, police waiting), 1 red, 2 amber: "Do now" order
    group: str | None = None                 # cards about the same step or fact (one per party) share a group


# ---------------------------------------------------------------- snapshot (feature 09)


class Snapshot(BaseModel):
    """The whole picture at one moment, as the API and the replay send it (databaseSchema.md)."""

    scenario: str
    at: datetime
    assets: list[AssetState]
    alerts: list[Alert]                      # life safety, red, amber; newest first in each
    incidents: list[Incident]
    beliefs: list[Belief] = Field(default_factory=list)              # feature 18
    obligations: list[Obligation]
    mismatches: list[ExternalMismatch] = Field(default_factory=list)  # feature 12
    channels: dict[str, ChannelHealth]
    questions: list[Question]
    decisions: list[Decision] = Field(default_factory=list)            # feature 17: at risk or resolved
