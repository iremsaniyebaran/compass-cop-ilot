from datetime import datetime, timedelta, timezone

from core.freshness import freshness
from core.schema import Assertion, Certainty, Claim, ClaimKind, Freshness, SourceClass
from core.sources import classify

CET = timezone(timedelta(hours=1))


def at(h: int, m: int) -> datetime:
    return datetime(2027, 1, 19, h, m, tzinfo=CET)


def claim(cid: str, value: str, t: datetime, attribute: str = "status", **kw) -> Claim:
    kw.setdefault("kind", ClaimKind.confirmed)
    return Claim(
        id=cid, message_id=f"m-{cid}", asset_id="L1", attribute=attribute, value=value,
        recorded_at=t, evidence_span=value, **kw,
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


def test_same_value_in_another_language_is_not_a_change():
    c = claim("a", "out", at(15, 51))
    assert freshness(c, [claim("b", "uit", at(16, 0))], at(16, 5)) is Freshness.current
    assert freshness(c, [claim("b", "hors service", at(16, 0))], at(16, 5)) is Freshness.current
    assert freshness(c, [claim("b", "terug onder spanning", at(16, 0))], at(16, 5)) is Freshness.expired


def test_same_figure_in_another_format_is_not_a_change():
    loss = claim("a", "1.9", at(15, 5), attribute="loss_mw", unit="GW")
    assert freshness(loss, [claim("b", "1.900 MW", at(15, 21), attribute="loss_mw")], at(15, 30)) is Freshness.current
    assert freshness(loss, [claim("b", "2.8 GW", at(15, 21), attribute="loss_mw")], at(15, 30)) is Freshness.expired
    count = claim("c", "38.000", at(16, 44), attribute="customers_off")
    assert freshness(count, [claim("d", "38,000 households", at(16, 50), attribute="customers_off")],
                     at(17, 0)) is Freshness.current
    assert freshness(count, [claim("d", "21,000", at(18, 31), attribute="customers_off")],
                     at(18, 40)) is Freshness.expired          # a real update (F10: falling counts)


def test_weak_claims_raise_a_question_but_do_not_overturn_a_fact():
    c = claim("a", "out", at(15, 51))
    rumour = claim("b", "in_service", at(16, 0), kind=ClaimKind.unconfirmed,
                   assertion=Assertion.inferred, certainty=Certainty.low)
    assert freshness(c, [rumour], at(16, 5)) is Freshness.uncertain
    report = claim("r", "in_service", at(16, 0), kind=ClaimKind.unconfirmed)
    assert freshness(c, [report], at(16, 5)) is Freshness.uncertain
    again = claim("c", "out", at(16, 10))                       # confirmed again after the rumour
    assert freshness(c, [rumour, again], at(16, 15)) is Freshness.current


def test_open_questions_and_public_sources_are_ignored():
    c = claim("a", "out", at(17, 0))
    question = claim("q", "?", at(17, 5), kind=ClaimKind.question)
    assert freshness(c, [question], at(17, 10)) is Freshness.current
    media = claim("m", "in_service", at(17, 5), kind=ClaimKind.unconfirmed)
    assert freshness(c, [media], at(17, 10), sources={"m-m": SourceClass.public}) is Freshness.current
    assert freshness(c, [media], at(17, 10), sources={"m-m": SourceClass.partner}) is Freshness.uncertain


def test_same_minute_claims():
    old = claim("a", "2.8", at(15, 5), attribute="loss_mw", unit="GW")
    fix = claim("b", "1.9", at(15, 5), attribute="loss_mw", unit="GW", is_correction=True)
    assert freshness(old, [fix], at(15, 10)) is Freshness.expired       # a same-minute correction wins
    assert freshness(fix, [old], at(15, 10)) is Freshness.current       # and is not undone by the old figure
    other = claim("c", "2.0", at(15, 5), attribute="loss_mw", unit="GW")
    assert freshness(old, [other], at(15, 10)) is Freshness.uncertain   # cannot order them: ask


def test_a_correction_that_agrees_keeps_the_fact_fresh():
    operator = claim("a", "1.9", at(14, 49), attribute="loss_mw", unit="GW")
    fix = claim("b", "1.900 MW", at(15, 5), attribute="loss_mw", is_correction=True)
    assert freshness(operator, [fix], at(15, 10)) is Freshness.current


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
