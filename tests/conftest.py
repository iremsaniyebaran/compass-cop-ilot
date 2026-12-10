"""Shared test setup: the security log and the passkey store go to temporary files, never to runs/; security
settings start from their defaults."""

import pytest


@pytest.fixture(autouse=True)
def _security_log(tmp_path, monkeypatch):
    path = tmp_path / "security.jsonl"
    monkeypatch.setenv("COPILOT_SECURITY_LOG", str(path))
    monkeypatch.delenv("COPILOT_AUTH", raising=False)
    monkeypatch.delenv("COPILOT_MODEL_HOSTS", raising=False)
    monkeypatch.delenv("COPILOT_SIGNED_APPROVALS", raising=False)
    monkeypatch.delenv("COPILOT_LEDGER_KEY", raising=False)
    monkeypatch.setenv("COPILOT_PASSKEY_DB", str(tmp_path / "passkeys.sqlite"))
    import api.main
    monkeypatch.setattr(api.main, "_ceremonies", None)        # a fresh credential store per test
    return path
