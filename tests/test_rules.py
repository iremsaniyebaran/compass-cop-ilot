from datetime import datetime, timedelta, timezone

from core.freshness import freshness
from core.schema import Claim, ClaimKind, Freshness, SourceClass
from core.sources import classify

CET = timezone(timedelta(hours=1))


def at(h: int, m: int) -> datetime:
    return datetime(2027, 1, 19, h, m, tzinfo=CET)


def claim(cid: str, value: str, t: datetime, attribute: str = "status", **kw) -> Claim:
    return Claim(
        id=cid, message_id=f"m-{cid}", asset_id="L1", attribute=attribute, value=value,
        kind=ClaimKind.confirmed, recorded_at=t, evidence_span=value, **kw,
    )


def test_fresh_within_interval():
    c = claim("a", "out", at(15, 12))
    assert freshness(c, [], at(15, 30)) is Freshness.current


def test_uncertain_when_no_word_for_too_long():
    c = claim("a", "out", at(15, 12))          # status interval: 30 min
    assert freshness(c, [], at(15, 50)) is Freshness.uncertain


def test_repeat_of_same_value_keeps_it_fresh():
    c = claim("a", "out", at(15, 12))
    again = claim("b", "out", at(15, 40))
    assert freshness(c, [again], at(16, 0)) is Freshness.current


def test_expired_when_superseded():
    c = claim("a", "out", at(15, 12))
    back = claim("b", "in_service", at(18, 48))
    assert freshness(c, [back], at(19, 22)) is Freshness.expired
    assert freshness(c, [back], at(18, 0)) is not Freshness.expired   # not yet known at 18:00


def test_expired_after_valid_until():
    eta = claim("a", "16:00", at(13, 50), attribute="eta", valid_until=at(16, 0))
    assert freshness(eta, [], at(16, 5)) is Freshness.expired


def test_source_classes():
    assert classify("Elia") is SourceClass.elia
    assert classify("NCCN") is SourceClass.authority
    assert classify("Federal Cabinet Energy") is SourceClass.authority
    assert classify("FOD Economie") is SourceClass.authority
    assert classify("ORES") is SourceClass.partner
    assert classify("Zone de secours Luxembourg") is SourceClass.partner
    assert classify("Centre for Cybersecurity Belgium") is SourceClass.authority
    assert classify("KMI-IRM") is SourceClass.world
    assert classify("Le Courrier du Pays Noir") is SourceClass.public
