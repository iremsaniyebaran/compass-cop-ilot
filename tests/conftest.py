"""Shared test setup: the security log goes to a temporary file, never to runs/."""

import pytest


@pytest.fixture(autouse=True)
def _security_log(tmp_path, monkeypatch):
    path = tmp_path / "security.jsonl"
    monkeypatch.setenv("COPILOT_SECURITY_LOG", str(path))
    monkeypatch.delenv("COPILOT_AUTH", raising=False)
    monkeypatch.delenv("COPILOT_MODEL_HOSTS", raising=False)
    return path
