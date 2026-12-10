"""Server-signed sessions (docs/security.md -> S0.1).

The role a person picks on "Who are you?" is checked here and given back as a signed token in an HttpOnly
cookie. Every write (approvals, checkpoint steps, live messages) takes the actor from this token, never from
the request body: a browser can no longer claim to be crisis management by sending `level: 3`.

- Token: base64url(JSON {name, cell, level, sid, exp}) + "." + base64url(HMAC-SHA256(secret, payload)).
- Secret: COPILOT_SESSION_SECRET (env). Without it a random secret is made at start-up and kept in memory
  only: sessions then end when the API restarts (the web app signs in again from the saved role).
- Optional COPILOT_ADMIN_PIN: if set, a crisis-management (level 3) session needs it. Unset = the demo's
  "no login" decision (activeContext.md), but the role is still checked and signed by the server.
- COPILOT_AUTH=oidc (docs/security.md -> S1.1): the role comes from the organisation's identity provider
  (api/oidc.py), "Who are you?" can no longer pick one, and a token made by the demo sign-in is refused.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass

from align.approvals import Actor
from core.parties import elia_cells, field_region
from core.schema import RoleLevel

COOKIE = "copilot_session"
TTL_S = 12 * 3600                    # one crisis shift
ADMIN_CELL = "Main crisis room"

_SECRET = (os.environ.get("COPILOT_SESSION_SECRET") or "").encode("utf-8") or secrets.token_bytes(32)


class SessionError(Exception):
    """code: no_session | pin_required | bad_pin | bad_role"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


@dataclass(frozen=True)
class Session:
    actor: Actor
    sid: str            # short session id, written next to every approval's actor for the audit trail


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(payload: bytes) -> str:
    return _b64(hmac.new(_SECRET, payload, hashlib.sha256).digest())


def check_role(name: str, cell: str, level: int) -> None:
    """The role combinations the app offers: crisis management in the main room, a cell, a field team."""
    name, cell = name.strip(), cell.strip()
    if not name or len(name) > 80:
        raise SessionError("bad_role", "Give your name (at most 80 characters).")
    if level == RoleLevel.admin and cell == ADMIN_CELL:
        return
    if level == RoleLevel.cell and cell in elia_cells() and cell != ADMIN_CELL and field_region(cell) is None:
        return
    if level == RoleLevel.field and field_region(cell) is not None:
        return
    raise SessionError("bad_role", "This role and cell don't go together. Pick your role again.")


def mode() -> str:
    """'demo' (pick a role on "Who are you?") or 'oidc' (the organisation's sign-in, S1.1)."""
    return "oidc" if (os.environ.get("COPILOT_AUTH") or "").strip().lower() == "oidc" else "demo"


def issue(name: str, cell: str, level: int, pin: str | None = None, now: float | None = None,
          via: str = "demo") -> str:
    """A signed session token. `via`: 'demo' checks the optional admin PIN; 'oidc' is called by api/oidc.py
    after the identity provider vouched for the person, so no PIN."""
    check_role(name, cell, level)
    want = os.environ.get("COPILOT_ADMIN_PIN") or ""
    if via == "demo" and level == RoleLevel.admin and want:
        if not pin:
            raise SessionError("pin_required", "Enter the crisis management PIN.")
        if not hmac.compare_digest(pin.encode("utf-8"), want.encode("utf-8")):
            raise SessionError("bad_pin", "That PIN is not right.")
    body = {"name": name.strip(), "cell": cell.strip(), "level": int(level), "sid": secrets.token_hex(4),
            "exp": int((now or time.time()) + TTL_S), "via": via}
    payload = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return f"{_b64(payload)}.{_sign(payload)}"


def read(token: str | None, now: float | None = None) -> Session:
    """The session in a cookie value; SessionError('no_session') if missing, forged or expired."""
    ended = SessionError("no_session", "Your session ended. Pick your role again.")
    if not token or token.count(".") != 1:
        raise ended
    p, sig = token.split(".")
    try:
        payload = _unb64(p)
    except ValueError:
        raise ended from None
    if not hmac.compare_digest(sig, _sign(payload)):
        raise ended
    body = json.loads(payload)
    if body["exp"] < (now or time.time()):
        raise ended
    if mode() == "oidc" and body.get("via") != "oidc":
        raise ended                       # a demo token is no good once the organisation's sign-in is on
    return Session(Actor(body["name"], body["cell"], RoleLevel(body["level"])), body["sid"])
