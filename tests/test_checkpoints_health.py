from datetime import datetime, timedelta, timezone

import pytest

from core.channel_health import health, status
from core.checkpoints import (
    add_step, approve_step, can_confirm, lagging_notifications, library, progress, save_to_library,
)
from core.schema import (
    Actor, ChannelHealth, CheckpointDef, Heartbeat, Incident, ListStatus, RoleLevel, StepState,
)

CET = timezone(timedelta(hours=1))


def at(h: int, m: int) -> datetime:
    return datetime(2027, 1, 19, h, m, tzinfo=CET)


def e40(notified_fire: datetime | None) -> Incident:
    steps = [
        StepState(step_id="opened", passed_at=at(15, 51), notified={"police": at(16, 0), "fire": at(15, 59)}),
        StepState(step_id="located", passed_at=at(16, 9), notified={"police": at(16, 10), "CCC": at(16, 13)}),
        StepState(step_id="earthed", passed_at=at(16, 57),
                  notified={"fire": notified_fire, "police": notified_fire} if notified_fire else {}),
    ]
    return Incident(id="i1", incident_type="line_down_on_road", asset_ids=["380.141"], opened_at=at(15, 51),
                    owner_cell="CCNO", checklist=library()["line_down_on_road"], steps=steps)


def test_progress_shows_stage():
    passed, nxt = progress(e40(None))
    assert passed == ["opened", "located", "earthed"]
    assert nxt == "site_safe"


def test_e40_fire_brigade_lag_is_flagged():
    late = lagging_notifications(e40(None), now=at(17, 10))
    assert ("earthed", "fire", 13) in late
    late = lagging_notifications(e40(at(17, 41)), now=at(18, 0))
    assert ("earthed", "fire", 44) in late


def test_told_in_time_is_not_flagged():
    assert lagging_notifications(e40(at(17, 0)), now=at(18, 0)) == []


def test_permissions_to_confirm():
    earthed = next(s for s in library()["line_down_on_road"].steps if s.id == "earthed")
    assert can_confirm(earthed, "CCI")
    assert not can_confirm(earthed, "CCC")


def test_ai_can_only_draft_and_drafts_do_not_count():
    lst = library()["iced_substation"]
    draft = CheckpointDef(id="refreeze_watch", label="Refreezing watch overnight", confirmed_by_cells=["CC-Sud"])
    lst2 = add_step(lst, draft, Actor.ai, None)
    assert lst2.steps[-1].approved is False and lst2.steps[-1].created_by is Actor.ai
    inc = Incident(id="i2", incident_type="iced_substation", asset_ids=["Bastogne 220 kV"], opened_at=at(15, 25),
                   owner_cell="CC-Sud", checklist=lst2)
    assert progress(inc)[1] == "technician_on_site"
    assert "refreeze_watch" not in [s.id for s in lst2.steps if s.approved]
    with pytest.raises(ValueError):
        save_to_library(lst2, RoleLevel.admin, "CM")
    lst3 = approve_step(lst2, "refreeze_watch", RoleLevel.field, "field operator")
    assert lst3.steps[-1].approved


def test_field_operator_can_add_but_only_admin_saves_library():
    lst = library()["customer_outage"]
    step = CheckpointDef(id="diesel_check", label="Diesel autonomy of critical customer", confirmed_by_cells=["CCNO"])
    lst2 = add_step(lst, step, Actor.human, RoleLevel.field)
    assert lst2.steps[-1].approved and lst2.steps[-1].created_by_level is RoleLevel.field
    with pytest.raises(PermissionError):
        save_to_library(lst2, RoleLevel.cell, "CCNO lead")
    assert save_to_library(lst2, RoleLevel.admin, "CM").status is ListStatus.library


def test_channel_health_from_heartbeats():
    assert health(at(11, 18), at(11, 20)) is ChannelHealth.online
    assert health(at(11, 18), at(11, 26)) is ChannelHealth.late
    assert health(at(11, 18), at(11, 30)) is ChannelHealth.down
    hbs = [Heartbeat(source="teams", at=at(11, 15)), Heartbeat(source="jabber", at=at(11, 30))]
    s = status(hbs, ["teams", "jabber", "whatsapp"], at(11, 31))
    assert s == {"teams": ChannelHealth.down, "jabber": ChannelHealth.online, "whatsapp": ChannelHealth.down}


def test_nis2_deadlines_per_party():
    inc = Incident(id="i3", incident_type="cyber_incident", asset_ids=["office IT"], opened_at=at(11, 20),
                   owner_cell="CCI", checklist=library()["cyber_incident"],
                   steps=[StepState(step_id="detected", passed_at=at(11, 20))])
    assert lagging_notifications(inc, now=at(20, 0)) == []          # within 24 h: nothing late yet
    late = lagging_notifications(inc, now=at(11, 20) + timedelta(hours=25))
    assert [p for _, p, _ in late] == ["CCB early warning"]          # 72 h and 1 month not due yet


def test_publication_within_60_minutes_of_confirmed_loss():
    def inc(told):
        st = StepState(step_id="loss_confirmed", passed_at=at(15, 5),
                       notified={"CCC": at(15, 6), "neighbour TSO": at(15, 8), **({"Transparency platform / IIP": told} if told else {})})
        return Incident(id="i4", incident_type="capacity_loss", asset_ids=["offshore"], opened_at=at(15, 5),
                        owner_cell="CCP", checklist=library()["capacity_loss"], steps=[st])
    assert lagging_notifications(inc(at(15, 40)), now=at(17, 0)) == []
    assert lagging_notifications(inc(None), now=at(16, 15)) == [("loss_confirmed", "Transparency platform / IIP", 70)]
