"""Feature 12: external mismatches and needed updates, on team-written messages (no Elia text, no API)."""

from datetime import datetime
from pathlib import Path

from align.outbound_check import external_mismatches, updates_needed
from align.snapshot import ScenarioData, snapshot
from core.assets import load as load_grid
from core.conflict import conflicts
from core.context import Context
from core.extract import ExtractionOut, convert
from core.schema import Channel, Message, Severity, SourceClass
from ingest.common import BRUSSELS

GRID = load_grid(Path(__file__).parent / "fixtures" / "grid_mini")
ROSTER = {
    "paula planning": {"crisis_cell": "CCP", "organisation": "Elia", "role": "CCP lead"},
    "carl comms": {"crisis_cell": "CCC", "organisation": "Elia", "role": "Spokesperson"},
    "nina nccn": {"crisis_cell": "NCCN", "organisation": "NCCN", "role": "Duty officer"},
    "dirk dso": {"crisis_cell": "DSO", "organisation": "Fluvius", "role": "DSO desk"},
}
LS = "load-shedding tranches 7+8"


def at(h, m):
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


def msg(mid, t, sender, text, channel=Channel.teams, to=(), source=None, outbound=False):
    row = ROSTER.get(sender.lower(), {})
    cls = source or {"Elia": SourceClass.elia, "NCCN": SourceClass.authority,
                     "Fluvius": SourceClass.partner}.get(row.get("organisation", ""), SourceClass.public)
    return Message(id=f"S1/{mid}", scenario="S1", channel=channel, sent_at=t, sender=sender,
                   sender_cell=row.get("crisis_cell"), source_class=cls, recipients=list(to), text=text,
                   source_file=f"{channel.value}/mini", outbound=outbound)


def c(asset, attribute, value, span, certainty="high", kind="confirmed", unit=None):
    return {"asset": asset, "attribute": attribute, "value": value, "unit": unit, "kind": kind,
            "assertion": "explicit", "certainty": certainty, "is_correction": False, "valid_until": None,
            "evidence_span": span}


def build(rows):
    claims = []
    for m, cs in rows:
        claims += convert(ExtractionOut.model_validate({"claims": cs, "decisions": [], "questions": []}), m, GRID).claims
    return Context.build([m for m, _ in rows], claims, ROSTER)


PREPARED = (msg("t#0", at(17, 20), "Paula Planning", "Tranches 7+8 prepared, NOT activated."),
            [c(LS, "load_shedding", "prepared", "Tranches 7+8 prepared")])


def test_authority_states_a_wrong_fact_until_it_corrects_it():
    rows = [
        PREPARED,
        (msg("e#0", at(18, 5), "Nina Nccn", "Update: Elia has activated tranche 7.", Channel.email),
         [c(LS, "load_shedding", "activated", "Elia has activated tranche 7")]),
        (msg("e#1", at(18, 32), "Nina Nccn", "Correction: tranches are prepared, not activated.", Channel.email),
         [c(LS, "load_shedding", "prepared", "tranches are prepared")]),
    ]
    ctx = build(rows)
    snap = snapshot(ScenarioData("S1", ctx, GRID), at(18, 10))
    card = next(a for a in snap.alerts if a.kind == "external_mismatch")
    assert card.title == "Said outside: NCCN" and card.severity is Severity.red and card.who_should_act == "CCC"
    assert card.draft is not None and "prepared only" in card.draft.text and "activated" in card.draft.text
    assert not any(a.kind == "stale_team" and a.id.endswith(":NCCN") for a in snap.alerts)   # one card
    assert not conflicts(ctx, at(18, 10))                     # outside party against the picture: no conflict
    [x] = external_mismatches(ctx, at(19, 0))
    assert x.resolved_at == at(18, 32)
    assert not any(a.kind == "external_mismatch" for a in snapshot(ScenarioData("S1", ctx, GRID), at(19, 0)).alerts)


def test_rumours_and_out_of_date_values_are_not_mismatches():
    rows = [
        (msg("w#0", at(16, 0), "Dirk Dso", "About 12,000 customers out.", Channel.whatsapp),
         [c("Testville", "customers_off", "12000", "About 12,000 customers out")]),
        (msg("w#1", at(16, 30), "Dirk Dso", "Now 5,000 customers out.", Channel.whatsapp),
         [c("Testville", "customers_off", "5000", "Now 5,000 customers out")]),
        PREPARED,
        (msg("s#0", at(18, 2), "@someone", "Load shedding activated?!", Channel.social),
         [c(LS, "load_shedding", "activated", "Load shedding activated?!", certainty="low", kind="unconfirmed")]),
        (msg("n#0", at(18, 40), "Test Gazette", "Testville: 12,000 customers without power.", Channel.press),
         [c("Testville", "customers_off", "12000", "12,000 customers without power")]),
    ]
    ctx = build(rows)
    assert all(x.asset_id for x in ctx.claims)                 # the test is not empty: every fact resolved
    assert external_mismatches(ctx, at(19, 0)) == []           # a rumour; a figure that was true earlier


def test_published_text_needs_an_update_until_a_new_one_goes_out():
    rows = [
        (msg("l#0", at(15, 0), "Paula Planning", "380.901 out."), [c("380.901", "status", "out", "380.901 out")]),
        (msg("x#0", at(15, 10), "Carl Comms", "Line 380.901 is out of service.", Channel.social, ["public"],
             SourceClass.elia, outbound=True), [c("380.901", "status", "out", "Line 380.901 is out of service")]),
        (msg("l#1", at(17, 0), "Paula Planning", "380.901 back in service."),
         [c("380.901", "status", "in_service", "380.901 back in service")]),
        (msg("x#1", at(17, 30), "Carl Comms", "Line 380.901 is back in service.", Channel.social, ["public"],
             SourceClass.elia, outbound=True), [c("380.901", "status", "in_service", "Line 380.901 is back in service")]),
    ]
    ctx = build(rows)
    [u] = updates_needed(ctx, at(17, 10))
    assert u.message_id == "S1/x#0" and u.truth_claim.value == "in_service"
    card = next(a for a in snapshot(ScenarioData("S1", ctx, GRID), at(17, 10)).alerts if a.kind == "update_needed")
    assert card.severity is Severity.amber and card.title == "Update needed: what we published on 380.901"
    assert updates_needed(ctx, at(17, 40)) == []
