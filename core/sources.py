"""Source classification from config/sources.json (deterministic, no model)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from core.schema import SourceClass

CONFIG = Path(__file__).resolve().parent.parent / "config" / "sources.json"


@lru_cache
def _rules() -> tuple[list[tuple[str, SourceClass]], SourceClass]:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    rules = [(k.lower(), SourceClass(v)) for k, v in cfg["rules"]]
    return rules, SourceClass(cfg["default"])


def classify(organisation: str | None, role: str | None = None) -> SourceClass:
    rules, default = _rules()
    for field in (organisation, role):
        text = (field or "").lower()
        if not text:
            continue
        for key, cls in rules:
            if key in text:
                return cls
    return default
