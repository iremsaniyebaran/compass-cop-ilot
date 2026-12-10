"""Features 04 and 05: extraction (with a fake Claude client), asset resolution, ledger and state.

No API key, no network, no Elia text: the grid is a team-written mini grid, the model is a fake.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.assets import load as load_grid
from core.extract import ExtractionOut, Extractor, convert
from core.ledger import Ledger
from core.schema import Channel, ClaimKind, Freshness, Message, Score, SourceClass
from core.state import PLACEHOLDER_REASON, asset_states, value_at
from ingest.common import BRUSSELS

FIX = Path(__file__).parent / "fixtures"
GRID = load_grid(FIX / "grid_mini")


def at(h: int, m: int) -> datetime:
    return datetime(2027, 1, 19, h, m, tzinfo=BRUSSELS)


def msg(mid: str, text: str, t: datetime, lang: str = "en", source=SourceClass.elia) -> Message:
    return Message(id=mid, scenario="T", channel=Channel.teams, sent_at=t, sender="Alex Test", sender_cell="CCI",
                   source_class=source, lang=lang, text=text, source_file="teams/x.json")


def claim_out(asset, attribute, value, span, **kw) -> dict:
    return {"asset": asset, "attribute": attribute, "value": value, "kind": kw.get("kind", "confirmed"),
            "assertion": kw.get("assertion", "explicit"), "certainty": kw.get("certainty", "high"),
            "is_correction": kw.get("is_correction", False), "unit": kw.get("unit"),
            "valid_until": kw.get("valid_until"), "evidence_span": span}


def out(claims=(), decisions=(), questions=()) -> ExtractionOut:
    return ExtractionOut.model_validate({"claims": list(claims), "decisions": list(decisions),
                                         "questions": list(questions)})


class FakeClient:
    """Stands in for anthropic.Anthropic: answers from a dict keyed by message text."""

    def __init__(self, answers: dict[str, ExtractionOut | str]):
        self.answers, self.calls = answers, 0
        self.messages = SimpleNamespace(parse=self._parse)
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kw):
        self.calls += 1
        assert kw["model"] and kw["output_config"]["effort"] and kw["output_format"] is ExtractionOut
        text = json.loads(kw["messages"][0]["content"].split("\n", 1)[1])["text"]
        answer = self.answers[text]
        usage = SimpleNamespace(input_tokens=10, output_tokens=20, cache_read_input_tokens=0)
        if answer == "refusal":
            return SimpleNamespace(stop_reason="refusal", stop_details=SimpleNamespace(category="cyber"),
                                   parsed_output=None, usage=usage, model=kw["model"])
        return SimpleNamespace(stop_reason="end_turn", parsed_output=answer, usage=usage, model=kw["model"])


# ------------------------------------------------------------------ 05: asset resolution


def test_resolver_maps_circuits_groups_stations_and_systems():
    assert GRID.resolve("380.901") == "380.901"
    assert GRID.resolve("lijn 380.901 Testville-Otherburg") == "380.901"
    assert GRID.resolve("150.71/72") == "150.71/72"
    assert GRID.resolve("Testville 150 kV") == "T001" == GRID.resolve("poste de Testville")   # one pin per site
    assert GRID.resolve("Testville-Sud") == "T002"                                             # homonym stays apart
    assert GRID.resolve("offshore wind") == "system:offshore" == GRID.resolve("windparken op zee")
    assert GRID.resolve("380.999") is None                     # unknown circuit id is not guessed
    assert GRID.resolve("Some Chemicals plant") is None        # unmapped
    assert GRID.assets["T001"].kind == "substation" and GRID.assets["380.901"].kind == "circuit"


# ------------------------------------------------------------------ 04: extraction


def test_same_fact_in_nl_and_fr_gives_the_same_asset_attribute_and_value(tmp_path):
    nl = msg("T/nl#0", "Lijn 380.901 uit, mislukte herinschakeling.", at(15, 50), "nl")
    fr = msg("T/fr#0", "La ligne 380.901 est hors service.", at(15, 52), "fr")
    fake = FakeClient({
        nl.text: out([claim_out("380.901", "status", "uit", "Lijn 380.901 uit")]),
        fr.text: out([claim_out("ligne 380.901", "status", "hors service", "ligne 380.901 est hors service")]),
    })
    ex = Extractor(GRID, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs", client_factory=lambda: fake)
    a, b = ex.extract(nl).claims[0], ex.extract(fr).claims[0]
    assert (a.asset_id, a.attribute, a.value) == (b.asset_id, b.attribute, b.value) == ("380.901", "status", "out")
    assert a.message_id == "T/nl#0" and a.recorded_at == at(15, 50) and a.id == "T/nl#0/c0"


def test_evidence_must_be_an_exact_substring():
    m = msg("T/a#0", "Testville 150 kV earthed at 16:57.", at(16, 58))
    result = convert(out(
        [claim_out("Testville 150 kV", "earthed", "yes", "Testville 150 kV earthed"),
         claim_out("Testville 150 kV", "status", "out", "the substation is dead")],      # not in the text
        decisions=[{"kind": "dispatch", "summary": "Crew sent", "owner_cell": None, "evidence_span": "nope"}],
        questions=[{"text": "Earthed?", "asset": "Testville", "can_answer": "CCI",
                    "evidence_span": "earthed at 16:57"}],
    ), m, GRID)
    assert [c.attribute for c in result.claims] == ["earthed"] and result.dropped_spans == 2
    assert result.questions[0].asset_id == "T001" and result.questions[0].asked_by == ["CCI"]


def test_eta_becomes_valid_until_on_the_message_day():
    m = msg("T/eta#0", "Power back by 16:00 according to the DSO.", at(13, 50))
    [c] = convert(out([claim_out("Testville", "eta", "16:00", "Power back by 16:00", kind="unconfirmed",
                                 valid_until="16:00")]), m, GRID).claims
    assert c.valid_until == at(16, 0) and c.kind is ClaimKind.unconfirmed


def test_cache_means_no_second_api_call_and_refusals_are_logged(tmp_path):
    ok = msg("T/ok#0", "Line 380.901 out.", at(15, 0))
    no = msg("T/no#0", "Something the model declines.", at(15, 1))
    fake = FakeClient({ok.text: out([claim_out("380.901", "status", "out", "Line 380.901 out")]), no.text: "refusal"})
    kw = {"cache_dir": tmp_path / "cache", "runs_dir": tmp_path / "runs", "client_factory": lambda: fake}
    first = Extractor(GRID, **kw).extract_all([ok, no], workers=2)
    assert fake.calls == 2 and len(first["T/ok#0"].claims) == 1 and first["T/no#0"].claims == []
    log = (tmp_path / "runs" / "T" / "extract_errors.jsonl").read_text(encoding="utf-8")
    assert "T/no#0" in log and "cyber" in log
    second = Extractor(GRID, **kw)
    again = second.extract_all([ok, no])
    assert second.api_calls == 0 and fake.calls == 2                       # both answered from the cache
    assert again["T/ok#0"].claims[0].value == "out"


def test_api_error_skips_the_message_and_keeps_going(tmp_path):
    class Boom:
        def __init__(self):
            self.messages = SimpleNamespace(parse=self._fail)
            self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._fail))

        def _fail(self, **kw):
            raise ConnectionError("network down")

    ex = Extractor(GRID, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", client_factory=Boom)
    assert ex.extract(msg("T/x#0", "x", at(15, 0))).claims == []
    assert "ConnectionError" in (tmp_path / "r" / "T" / "extract_errors.jsonl").read_text(encoding="utf-8")
    assert not list((tmp_path / "c").rglob("*.json"))                      # errors are retried next run


# ------------------------------------------------------------------ 05: ledger and state


def test_ledger_is_append_only(tmp_path):
    m = msg("T/l#0", "Line 380.901 out.", at(15, 0))
    [c] = convert(out([claim_out("380.901", "status", "out", "Line 380.901 out")]), m, GRID).claims
    with Ledger(tmp_path / "ledger.sqlite") as led:
        led.add_messages([m])
        led.add_claims([c])
        led.add_claims([c])                                                 # same id twice: ignored
        assert len(led.claims()) == 1 and led.messages("T")[0].id == "T/l#0"
        for sql in ("UPDATE claims SET attribute = 'x'", "DELETE FROM claims", "UPDATE messages SET channel = 'x'",
                    "DELETE FROM messages"):
            with pytest.raises(sqlite3.DatabaseError, match="append-only"):
                led.db.execute(sql)


def test_state_at_a_moment_follows_the_strongest_latest_claim():
    def c(mid, text, t, value, **kw):
        m = msg(mid, text, t, source=kw.pop("source", SourceClass.elia))
        return m, convert(out([claim_out("380.901", "earthed", value, text, **kw)]), m, GRID).claims[0]

    m1, not_earthed = c("T/1#0", "not earthed", at(16, 10), "no")
    m2, rumour = c("T/2#0", "heard it is earthed", at(16, 30), "yes", kind="unconfirmed")
    m3, earthed = c("T/3#0", "earthed both ends", at(16, 57), "yes")
    m4, media = c("T/4#0", "line is not earthed says a news site", at(17, 5), "no", kind="unconfirmed",
                  source=SourceClass.public)
    claims = [not_earthed, rumour, earthed, media]
    sources = {m.id: m.source_class for m in (m1, m2, m3, m4)}
    assert value_at(claims, "380.901", "earthed", at(16, 40), sources) == "no"     # a rumour does not overturn
    assert value_at(claims, "380.901", "earthed", at(16, 56), sources) == "no"     # 16:57 not known yet
    assert value_at(claims, "380.901", "earthed", at(16, 57), sources) == "yes"
    [s] = asset_states(claims, at(17, 10), sources, {m.id: m for m in (m1, m2, m3, m4)})
    assert s.value == "yes" and s.freshness is Freshness.current                    # media ignored
    assert s.last_confirmed_at == at(16, 57) and s.last_confirmed_by == "CCI"
    assert s.score is Score.medium and s.score_reasons == [PLACEHOLDER_REASON]
    assert set(s.supporting_claim_ids) == {rumour.id, earthed.id}


def test_unmapped_claims_and_questions_do_not_make_rows():
    m = msg("T/u#0", "Plant on diesel. Is Testville back?", at(16, 31))
    r = convert(out([claim_out("Some plant", "status", "partial", "Plant on diesel"),
                     claim_out("Testville", "status", "?", "Is Testville back?", kind="question")]), m, GRID)
    assert r.claims[0].asset_id is None
    assert asset_states(r.claims, at(17, 0)) == []


def test_refusal_fallback_only_for_models_that_support_it(tmp_path):
    kw = {"cache_dir": tmp_path, "runs_dir": tmp_path}
    assert Extractor(GRID, model="claude-opus-5-5", **kw).fallback
    assert not Extractor(GRID, model="claude-haiku-5-5", **kw).fallback       # Haiku 5.5 has no server-side fallback
    assert not Extractor(GRID, model="claude-opus-5-5", fallback=False, **kw).fallback
