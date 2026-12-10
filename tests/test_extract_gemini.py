"""Gemini as the extraction model (COPILOT_MODEL=gemini-...): same prompt, same schema, its own cache entries."""

import json
from types import SimpleNamespace

from core.extract import Extractor, cache_path
from tests.test_extract_ledger import GRID, at, claim_out, msg, out


class FakeGemini:
    """Stands in for google.genai.Client: client.models.generate_content(model=, contents=, config=)."""

    def __init__(self, answers):
        self.answers, self.calls, self.configs = answers, 0, []
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.calls += 1
        self.configs.append(config)
        answer = self.answers[json.loads(contents[contents.index("{"):])["text"]]
        usage = SimpleNamespace(prompt_token_count=2900, candidates_token_count=120, thoughts_token_count=0,
                                cached_content_token_count=0)
        if answer == "blocked":
            cand = SimpleNamespace(finish_reason=SimpleNamespace(name="SAFETY"))
            return SimpleNamespace(candidates=[cand], prompt_feedback=None, usage_metadata=usage, parsed=None, text="")
        cand = SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))
        return SimpleNamespace(candidates=[cand], prompt_feedback=None, usage_metadata=usage, parsed=answer,
                               text=answer.model_dump_json())


def test_gemini_extracts_with_the_same_schema_and_caches_separately(tmp_path):
    m = msg("T/g#0", "Lijn 380.901 uit, mislukte herinschakeling.", at(15, 50), "nl")
    blocked = msg("T/g#1", "Something the model blocks.", at(15, 51))
    fake = FakeGemini({m.text: out([claim_out("380.901", "status", "uit", "Lijn 380.901 uit")]), blocked.text: "blocked"})
    kw = {"cache_dir": tmp_path / "cache", "runs_dir": tmp_path / "runs", "model": "gemini-3.1-flash-lite"}
    ex = Extractor(GRID, client_factory=lambda: fake, **kw)
    [c] = ex.extract(m).claims
    assert (c.asset_id, c.attribute, c.value, c.extractor) == ("380.901", "status", "out", "gemini")
    assert ex.extract(blocked).claims == [] and fake.calls == 2
    assert fake.configs[0].response_schema.__name__ == "ExtractionOut"
    assert "SAFETY" in (tmp_path / "runs" / "T" / "extract_errors.jsonl").read_text(encoding="utf-8")

    p = cache_path(tmp_path / "cache", m, "gemini-3.1-flash-lite")
    assert p.exists() and p.name.endswith("_gemini-3.1-flash-lite.json")
    assert not cache_path(tmp_path / "cache", m, "claude-haiku-5-5").exists()      # Claude entries stay apart
    again = Extractor(GRID, client_factory=lambda: fake, **kw)
    assert again.extract(m).claims[0].value == "out" and fake.calls == 2           # second run: cache only


def test_missing_gemini_key_skips_the_message_instead_of_crashing(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    ex = Extractor(GRID, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", model="gemini-3.1-flash-lite")
    assert ex.extract(msg("T/k#0", "Line 380.901 out.", at(15, 0))).claims == []
    assert (tmp_path / "r" / "T" / "extract_errors.jsonl").exists()


def test_missing_claude_credentials_skip_the_message_instead_of_crashing(tmp_path):
    def no_credentials():
        raise TypeError("Could not resolve authentication method")

    ex = Extractor(GRID, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", client_factory=no_credentials)
    assert ex.extract(msg("T/k#1", "Line 380.901 out.", at(15, 0))).claims == []
    assert "TypeError" in (tmp_path / "r" / "T" / "extract_errors.jsonl").read_text(encoding="utf-8")
