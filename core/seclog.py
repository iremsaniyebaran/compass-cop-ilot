"""Security event log (docs/security.md -> S1.6).

One JSON object per line, apart from the application output, so it can be shipped to Elia's SIEM (syslog,
file shipper) as it is. Written for: refused or missing sessions (401), forbidden actions (403), sign-ins
and break-glass use, model refusals, blocked model egress, a broken ledger chain, a failed backup restore.

No personal data goes in: no names, no message text. A person is the session id (`sid`) and the role (cell,
level); a client address is a keyed pseudonym (HMAC), enough to see that requests came from the same place.

Path: COPILOT_SECURITY_LOG (default runs/security.jsonl). The log is also sent to the `copilot.security`
Python logger, so a container's stderr carries it too.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEVERITIES = ("info", "warning", "alert")

_log = logging.getLogger("copilot.security")
_lock = threading.Lock()
_KEY = (os.environ.get("COPILOT_SESSION_SECRET") or "").encode("utf-8") or secrets.token_bytes(32)


def log_path() -> Path:
    return Path(os.environ.get("COPILOT_SECURITY_LOG") or ROOT / "runs" / "security.jsonl")


def client_ref(address: str | None) -> str | None:
    """A keyed pseudonym of a client address (not reversible without the key)."""
    if not address:
        return None
    return hmac.new(_KEY, address.encode("utf-8"), hashlib.sha256).hexdigest()[:12]


def event(kind: str, severity: str = "warning", **fields) -> dict:
    """Write one security event. Never raises: a full disk must not stop the crisis room."""
    if severity not in SEVERITIES:
        severity = "warning"
    record = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": kind, "severity": severity,
              **{k: v for k, v in fields.items() if v is not None}}
    line = json.dumps(record, ensure_ascii=False, sort_keys=True)
    try:
        path = log_path()
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except OSError:
        pass
    _log.log(logging.ERROR if severity == "alert" else logging.WARNING if severity == "warning"
             else logging.INFO, line)
    return record


def read(path: Path | None = None) -> list[dict]:
    p = path or log_path()
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
