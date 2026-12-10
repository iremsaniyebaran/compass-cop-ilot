"""Features 06-07 on the golden 14:21 example from the Challenge PDF (team-written messages, mini grid).

13:30 the regional cell says substation B is out; 13:40 it tells maintenance team C; 13:50 customer D hears
"out, back around 16:00"; 14:05 the infrastructure room says B is back; 14:10 team C writes it is on its way
to isolate B; 14:20 the communication room's press draft still says out. Expected at 14:21: a stale-information
alert for team C with a draft, a contradiction alert on the press draft, one row for B ("in service, not yet
confirmed by the regional cell") with a low score, an open question, and after confirmation a call-back to D.
"""

from datetime import datetime
from pathlib import Path

import pytest

from align.alerts import build
from align.approvals import Actor, act_on_draft, send_log, with_status
from align.drafts import make
from align.language import detect, party_lang
from core.assets import load as load_grid
from core.conflict import conflicts, corrections, picture
from core.context import Context
from core.extract import ExtractionOut, convert
from core.ledger import Ledger
from core.schema import Channel, DraftStatus, Message, RoleLevel, Score, Severity, SourceClass

FIX = Path(__file__).parent / "fixtures"
GRID = load_grid(FIX / "grid_mini")          # Testville (T001) is substation "B", in Flanders -> CCNO


def at(h: int, m: int) -> datetime:
    from ingest.common import BRUSSELS
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


ROSTER = {
    "robin north": {"crisis_cell": "CCNO", "organisation": "Elia", "role": "Regional crisis cell lead North"},
    "sam field": {"crisis_cell": "Field North", "organisation": "Elia", "role": "Maintenance team lead"},
    "alex infra": {"crisis_cell": "CCI", "organisation": "Elia", "role": "CCI lead"},
    "lee comms": {"crisis_cell": "CCC", "organisation": "Elia", "role": "Spokesperson"},
    "pat planner": {"crisis_cell": "CCP", "organisation": "Elia", "role": "Adequacy expert"},
    "kim dso": {"crisis_cell": "DSO", "organisation": "Testnet", "role": "DSO dispatcher"},
    "fay authority": {"crisis_cell": "FOD Economie", "organisation": "FOD Economie", "role": "Duty officer"},
    "dana customer": {"crisis_cell": "Grid user", "organisation": "Test Plant", "role": "Plant manager"},
}
CELLS = {k: v["crisis_cell"] for k, v in ROSTER.items()}


def message(mid, t, sender, text, channel=Channel.teams, to=(), outbound=False, source=SourceClass.elia):
    return Message(id=mid, scenario="G", channel=channel, sent_at=t, sender=sender,
                   sender_cell=CELLS[sender.lower()], source_class=source, recipients=list(to),
                   text=text, source_file=f"{channel.value}/golden", outbound=outbound)


def claim(asset, attribute, value, span, **kw):
    return {"asset": asset, "attribute": attribute, "value": value, "kind": kw.get("kind", "confirmed"),
            "assertion": kw.get("assertion", "explicit"), "certainty": kw.get("certainty", "high"),
            "is_correction": kw.get("is_correction", False), "unit": kw.get("unit"),
            "valid_until": kw.get("valid_until"), "evidence_span": span}


def extract(m: Message, claims=(), decisions=()):
    return convert(ExtractionOut.model_validate({"claims": list(claims), "decisions": list(decisions),
                                                 "questions": []}), m, GRID)


def golden(until: datetime) -> Context:
    rows = [
        (message("G/1", at(13, 30), "Robin North", "Substation Testville is out."),
         [claim("Testville", "status", "out", "Substation Testville is out")], []),
        (message("G/2", at(13, 40), "Robin North", "Testville is out, please go and isolate it.",
                 Channel.whatsapp, to=["Sam Field"]),
         [claim("Testville", "status", "out", "Testville is out")], []),
        (message("G/3", at(13, 50), "Robin North", "Testville is out, power back around 16:00.", Channel.call,
                 to=["Dana Customer"], outbound=True),
         [claim("Testville", "status", "out", "Testville is out")], []),
        (message("G/4", at(14, 5), "Alex Infra", "Testville is back in service."),
         [claim("Testville", "status", "in_service", "Testville is back in service")], []),
        (message("G/5", at(14, 10), "Sam Field", "On our way to Testville to isolate.", Channel.whatsapp,
                 to=["Robin North"]),
         [claim("Testville", "status", "out", "On our way to Testville to isolate", kind="unconfirmed",
                assertion="inferred", certainty="low")],
         [{"kind": "dispatch", "summary": "Team C goes to Testville to isolate", "owner_cell": None,
           "evidence_span": "On our way to Testville to isolate"}]),
        (message("G/6", at(14, 20), "Lee Comms", "Press draft: the Testville substation remains out of service.",
                 Channel.press, to=["Press"], outbound=True),
         [claim("Testville", "status", "out", "the Testville substation remains out of service")], []),
        (message("G/7", at(14, 30), "Robin North", "Confirmed from CC Noord: Testville back in service."),
         [claim("Testville", "status", "in_service", "Testville back in service")], []),
    ]
    msgs, claims, decisions = [], [], []
    for m, cs, ds in rows:
        if m.sent_at > until:
            continue
        r = extract(m, cs, ds)
        msgs.append(m)
        claims += r.claims
        decisions += r.decisions
    return Context.build(msgs, claims, ROSTER, decisions)


# ------------------------------------------------------------------ the five expected outputs at 14:21


def test_golden_1421_five_outputs():
    ctx = golden(at(14, 21))
    alerts = build(ctx, at(14, 21), GRID)
    kinds = {a.kind: a for a in alerts}

    # 1. team C works with old information: red (it was told "out" explicitly), with its decision and a draft
    stale = next(a for a in alerts if a.kind == "stale_team" and a.title.startswith("Field North"))
    assert stale.severity is Severity.red
    assert stale.decision_at_risk == "Team C goes to Testville to isolate"
    assert stale.draft and stale.draft.to == "Field North" and "back in service" in stale.draft.text

    # 2. the press draft contradicts the picture
    out = kinds["outbound_check"]
    assert out.severity is Severity.red and "G/6" in out.evidence_message_ids and "in_service" in out.what_changed

    # 3. one row for B: in service, not yet confirmed by the regional cell, low score
    [row] = [s for s in picture(ctx, at(14, 21), {"T001": "CCNO"}) if s.asset_id == "T001"]
    assert row.value == "in_service" and row.score is Score.low and row.who_can_confirm == "CCNO"
    assert any("not yet said by a cell that may confirm" in r for r in row.score_reasons)

    # 4. an open question to the cell that can confirm
    question = kinds["question"]
    assert question.who_should_act == "CCNO" and question.title.startswith("Open question: Can CCNO confirm")

    # 5. no call-back to the customer before confirmation ...
    assert "customer_callback" not in kinds
    # ... and after CC Noord confirms at 14:30 there is one, and the question is gone
    later = {a.kind: a for a in build(golden(at(14, 31)), at(14, 31), GRID)}
    callback = later["customer_callback"]
    assert callback.title == "Call back Grid user" and callback.draft and "16:00" not in callback.draft.text
    assert "question" not in later
    # the picture is now High: the regional cell confirmed
    [row] = [s for s in picture(golden(at(14, 31)), at(14, 31), {"T001": "CCNO"}) if s.asset_id == "T001"]
    assert row.score is not Score.low


def test_alerts_are_ordered_red_first_then_oldest():
    alerts = build(golden(at(14, 21)), at(14, 21), GRID)
    reds = [a for a in alerts if a.severity is Severity.red]
    assert alerts[: len(reds)] == reds
    assert [a.created_at for a in reds] == sorted(a.created_at for a in reds)


def test_inference_alone_never_gives_red():
    # team C only ever inferred "out" (nobody told it): amber, not red
    ctx = golden(at(14, 21))
    ctx.messages["G/2"] = ctx.messages["G/2"].model_copy(update={"recipients": []})
    stale = next(a for a in build(ctx, at(14, 21), GRID) if a.title.startswith("Field North"))
    assert stale.severity is Severity.amber


# ------------------------------------------------------------------ feature 06 rules on figures


def _figures():
    msgs = [
        message("F/1", at(14, 25), "Alex Infra", "Offshore loss expected 2.8 GW."),
        message("F/2", at(15, 5), "Pat Planner", "CORRECTION: offshore loss is 1.9 GW, not 2.8 GW."),
        message("F/3", at(16, 44), "Kim Dso", "About 38.000 customers without power.", source=SourceClass.partner),
        message("F/4", at(17, 1), "Lee Comms", "Fluvius gives 38,000 customers. Or 83,000, we have two numbers."),
        message("F/5", at(18, 31), "Kim Dso", "Now 21,000 customers without power.", source=SourceClass.partner),
    ]
    rs = [
        extract(msgs[0], [claim("offshore wind", "loss_mw", "2.8", "Offshore loss expected 2.8 GW", unit="GW",
                                kind="unconfirmed")]),
        extract(msgs[1], [claim("offshore wind", "loss_mw", "1.9", "offshore loss is 1.9 GW, not 2.8 GW", unit="GW",
                                is_correction=True)]),
        extract(msgs[2], [claim("Testville", "customers_off", "38000", "About 38.000 customers without power")]),
        extract(msgs[3], [claim("Testville", "customers_off", "38000", "Fluvius gives 38,000 customers"),
                          claim("Testville", "customers_off", "83000", "Or 83,000, we have two numbers",
                                kind="unconfirmed")]),
        extract(msgs[4], [claim("Testville", "customers_off", "21000", "Now 21,000 customers without power")]),
    ]
    return msgs, [c for r in rs for c in r.claims]


def test_two_figures_from_different_cells_are_a_conflict_a_correction_is_not():
    msgs, claims = _figures()
    ctx = Context.build(msgs, claims, ROSTER)
    found = conflicts(ctx, at(17, 10))
    assert [(c.asset_id, c.attribute) for c in found] == [("T001", "customers_off")]       # 38,000 vs 83,000
    assert {s.value for s in found[0].sides} == {"38000", "83000"}
    [fix] = corrections(ctx, at(17, 10))
    assert fix.asset_id == "system:offshore" and fix.old_values == ["2.8 GW"] and fix.new_value == "1.9 GW"
    assert not any(c.attribute == "loss_mw" for c in found)
    # a falling count from the same source later is an update, not a conflict (answer key trap F10)
    assert conflicts(ctx, at(18, 40)) == []


def test_outgoing_text_never_overrides_the_picture():
    msgs, claims = _figures()
    update = message("F/9", at(17, 0), "Lee Comms", "Update v2: offshore loss 2.8 GW.", Channel.email,
                     to=["Dana Customer"], outbound=True)
    claims += extract(update, [claim("offshore wind", "loss_mw", "2.8", "offshore loss 2.8 GW", unit="GW")]).claims
    ctx = Context.build([*msgs, update], claims, ROSTER)
    [row] = [s for s in picture(ctx, at(17, 5)) if s.asset_id == "system:offshore"]
    assert row.value == "1.9"
    alerts = build(ctx, at(17, 5), GRID)
    assert any(a.kind == "outbound_check" and "F/9" in a.evidence_message_ids for a in alerts)
    # the customer was told 2.8 GW after the correction: it now holds an old figure
    assert any(a.kind == "customer_callback" and "F/9" in a.evidence_message_ids for a in alerts)


def test_a_partner_repeating_an_old_figure_does_not_overrule_the_cell_that_knows():
    msgs, claims = _figures()
    fod = message("F/8", at(18, 15), "Fay Authority", "Statement: about 2.8 GW of offshore wind is lost.",
                  source=SourceClass.authority)
    claims += extract(fod, [claim("offshore wind", "loss_mw", "2.8", "about 2.8 GW of offshore wind is lost",
                                  unit="GW")]).claims
    ctx = Context.build([*msgs, fod], claims, ROSTER)
    [row] = [s for s in picture(ctx, at(18, 20)) if s.asset_id == "system:offshore"]
    assert row.value == "1.9"                                   # still the CCP correction
    stale = next(a for a in build(ctx, at(18, 20), GRID) if a.title.startswith("FOD Economie"))
    assert stale.kind == "stale_team" and "F/8" in stale.evidence_message_ids


# ------------------------------------------------------------------ feature 07: language, drafts, approvals


def test_draft_follows_the_recipients_language():
    assert detect("De lijn is nog niet geaard, we wachten op jullie") == "nl"
    assert detect("La ligne est hors service, nous attendons le poste") == "fr"
    nl = message("L/1", at(15, 0), "Sam Field", "We zijn ter plaatse, de lijn is nog niet vrij.")
    fr = message("L/2", at(15, 1), "Dana Customer", "Nous sommes sans courant, merci de nous rappeler.",
                 source=SourceClass.partner)
    truth_msg = message("L/3", at(15, 2), "Robin North", "Testville back in service.")
    [truth] = extract(truth_msg, [claim("Testville", "status", "in_service", "Testville back in service")]).claims
    ctx = Context.build([nl, fr, truth_msg], [truth], ROSTER)
    assert party_lang(ctx, "Field North") == "nl" and party_lang(ctx, "Grid user") == "fr"
    d_nl = make("stale_team", "Field North", party_lang(ctx, "Field North"), "Testville", truth, "CCNO", "out")
    d_fr = make("stale_team", "Grid user", party_lang(ctx, "Grid user"), "Testville", truth, "CCNO", "out")
    assert d_nl.lang == "nl" and "terug in dienst" in d_nl.text and "uit dienst" in d_nl.text
    assert d_fr.lang == "fr" and "remis en service" in d_fr.text


def test_drafts_only_from_confirmed_facts():
    m = message("U/1", at(15, 0), "Sam Field", "Heard Testville might be back.")
    [weak] = extract(m, [claim("Testville", "status", "in_service", "Testville might be back",
                               kind="unconfirmed")]).claims
    assert make("stale_team", "CCC", "en", "Testville", weak, "Field North") is None


def test_approval_rights_status_and_send_log(tmp_path):
    ctx = golden(at(14, 31))
    alerts = build(ctx, at(14, 31), GRID)
    internal = next(a.draft for a in alerts if a.kind == "stale_team" and a.title.startswith("Field North"))
    external = next(a.draft for a in alerts if a.kind == "customer_callback")
    cell = Actor("Ann Cell", "CCNO", RoleLevel.cell)
    admin = Actor("Hil Admin", "Main crisis room", RoleLevel.admin)
    with Ledger(tmp_path / "ledger.sqlite") as led:
        with pytest.raises(PermissionError):
            act_on_draft(led, "G", external, "approve_draft", cell, at(14, 32))   # outside Elia needs level 3
        act_on_draft(led, "G", internal, "approve_draft", cell, at(14, 32))
        act_on_draft(led, "G", external, "reject_draft", admin, at(14, 33))
        approved, rejected = with_status(internal, led, "G"), with_status(external, led, "G")
        assert approved.status is DraftStatus.approved and approved.approved_by == "Ann Cell"
        assert rejected.status is DraftStatus.rejected                         # kept, shown as rejected
        log = send_log(ctx, [approved, rejected], at(14, 40))
        sources = [e.source for e in log]
        assert internal.id in sources and external.id not in sources            # rejected never in the log
        assert "G/3" in sources and "G/6" in sources                             # what left Elia in the data
        assert next(e for e in log if e.source == internal.id).sent is False     # approved, not sent by us
        edited = act_on_draft(led, "G", internal, "edit_draft", cell, at(14, 35), "Edited text.")
        assert edited and with_status(internal, led, "G").text == "Edited text."
        assert len(led.approvals("G")) == 3                                      # append-only trail


def test_location_draft_reads_as_a_fault_distance():
    m = message("K/1", at(15, 52), "Robin North", "Foutlokalisatie 7,9 km van Testville.")
    [truth] = extract(m, [claim("Testville", "location", "7.9", "Foutlokalisatie 7,9 km", unit="km")]).claims
    nl = make("who_needs_to_know", "police", "nl", "380.141", truth, "CCNO")
    en = make("stale_team", "CCC", "en", "380.141", truth, "CCNO", "5.2")
    assert "fout op 380.141 gelokaliseerd op 7,9 km" in nl.text and "is 7" not in nl.text
    assert "fault on 380.141 located at 7.9 km" in en.text and "(5.2)" in en.text
