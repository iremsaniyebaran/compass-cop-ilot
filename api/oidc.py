"""The organisation's sign-in: OpenID Connect, e.g. Microsoft Entra ID (docs/security.md -> S1.1).

On with COPILOT_AUTH=oidc. Then nobody picks a role: the identity provider says who the person is, and their
group membership says which cell and level they have. Multi-factor sign-in is required (the `amr` claim must
say "mfa"; turn the check off with OIDC_REQUIRE_MFA=0 only if Conditional Access enforces MFA and the
provider does not send `amr`).

Flow (authorization code + PKCE, a confidential server client):
  GET /api/auth/login     -> redirect to the provider, with state, nonce and a PKCE challenge kept in a
                             short-lived signed cookie (SameSite=Lax: it must come back on the provider's
                             redirect, a top-level GET from another site)
  GET /api/auth/callback  -> check state, swap the code for tokens, verify the ID token (signature from the
                             provider's JWKS, issuer, audience, expiry, nonce, MFA), map groups to a role,
                             then issue the same signed session as the demo (api/auth.py, via="oidc")

Settings (environment; the secret never in a file):
  OIDC_ISSUER         https://login.microsoftonline.com/<tenant-id>/v2.0
  OIDC_CLIENT_ID      the app registration's client id
  OIDC_CLIENT_SECRET  its client secret
  OIDC_REDIRECT_URI   https://<host>/api/auth/callback (registered at the provider)
  OIDC_ROLE_MAP       group -> role file (default config/oidc_roles.json; example: config/oidc_roles.example.json)
  OIDC_REQUIRE_MFA    1 (default) or 0

Role map: {"groups": {"<group object id>": {"cell": "CCNO", "level": 2}, ...}, "break_glass": ["<user oid>"]}.
Several groups: the highest level wins (the first listed on a tie). A break-glass account (an emergency account
made beforehand, for when the normal sign-in path is down) becomes crisis management and every use is a
security alert. Somebody in none of the groups is refused.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet

from api import auth
from core import pqc, seclog

ROOT = Path(__file__).resolve().parent.parent
STATE_COOKIE = "copilot_oidc"
STATE_TTL_S = 600
ALGORITHMS = list(pqc.profile()["id_tokens"])          # config/crypto.json
JWKS_TTL_S = 3600


class OidcError(Exception):
    """code: oidc_off | oidc_not_configured | oidc_state | oidc_failed | oidc_no_mfa | oidc_no_role"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


@dataclass(frozen=True)
class Settings:
    issuer: str
    client_id: str
    client_secret: str
    redirect_uri: str
    role_map: Path
    require_mfa: bool


def settings() -> Settings:
    if auth.mode() != "oidc":
        raise OidcError("oidc_off", "The organisation sign-in is not switched on.")
    env = os.environ
    missing = [k for k in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET", "OIDC_REDIRECT_URI")
               if not env.get(k)]
    if missing:
        raise OidcError("oidc_not_configured", "Sign-in is not set up on this server. Ask the administrator.")
    return Settings(env["OIDC_ISSUER"].rstrip("/"), env["OIDC_CLIENT_ID"], env["OIDC_CLIENT_SECRET"],
                    env["OIDC_REDIRECT_URI"], Path(env.get("OIDC_ROLE_MAP") or ROOT / "config" / "oidc_roles.json"),
                    env.get("OIDC_REQUIRE_MFA", "1") != "0")


# ------------------------------------------------------------------ provider documents (cached)


def _fetch(url: str, form: dict | None = None) -> dict:
    """GET (or POST a form) and parse JSON. https only. Replaced in tests."""
    if not url.startswith("https://"):
        raise OidcError("oidc_failed", "The sign-in provider must be reached over https.")
    data = urllib.parse.urlencode(form).encode("ascii") if form is not None else None
    req = urllib.request.Request(url, data=data, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


_cache: dict[str, tuple[float, dict]] = {}


def _cached(url: str, ttl: float = JWKS_TTL_S, refresh: bool = False) -> dict:
    hit = _cache.get(url)
    if hit and not refresh and time.time() - hit[0] < ttl:
        return hit[1]
    doc = _fetch(url)
    _cache[url] = (time.time(), doc)
    return doc


def discovery(s: Settings) -> dict:
    doc = _cached(f"{s.issuer}/.well-known/openid-configuration")
    if doc.get("issuer", "").rstrip("/") != s.issuer:
        raise OidcError("oidc_failed", "The sign-in provider's settings don't match this server.")
    return doc


# ------------------------------------------------------------------ the state cookie


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def start(now: float | None = None) -> tuple[str, str]:
    """(authorize URL, signed state cookie value)."""
    s = settings()
    doc = discovery(s)
    state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
    query = urllib.parse.urlencode({
        "client_id": s.client_id, "response_type": "code", "redirect_uri": s.redirect_uri,
        "scope": "openid profile", "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256", "response_mode": "query",
    })
    body = json.dumps({"state": state, "nonce": nonce, "verifier": verifier,
                       "exp": int((now or time.time()) + STATE_TTL_S)}, separators=(",", ":")).encode("utf-8")
    return f"{doc['authorization_endpoint']}?{query}", f"{_b64(body)}.{auth._sign(body)}"


def _read_state(cookie: str | None, now: float | None = None) -> dict:
    bad = OidcError("oidc_state", "This sign-in link expired. Start the sign-in again.")
    if not cookie or cookie.count(".") != 1:
        raise bad
    p, sig = cookie.split(".")
    try:
        body = auth._unb64(p)
    except ValueError:
        raise bad from None
    if not secrets.compare_digest(sig, auth._sign(body)):
        raise bad
    data = json.loads(body)
    if data["exp"] < (now or time.time()):
        raise bad
    return data


# ------------------------------------------------------------------ the callback


def _keys(doc: dict, refresh: bool = False) -> KeySet:
    return KeySet.import_key_set(_cached(doc["jwks_uri"], refresh=refresh))


def verify_id_token(id_token: str, s: Settings, nonce: str, now: int | None = None) -> dict:
    doc = discovery(s)
    try:
        try:
            token = jwt.decode(id_token, _keys(doc), algorithms=ALGORITHMS)
        except (JoseError, ValueError):
            token = jwt.decode(id_token, _keys(doc, refresh=True), algorithms=ALGORITHMS)   # keys rotated
        registry = jwt.JWTClaimsRegistry(
            now=now, leeway=60,
            iss={"essential": True, "value": s.issuer}, aud={"essential": True, "value": s.client_id},
            exp={"essential": True}, nonce={"essential": True, "value": nonce}, sub={"essential": True})
        registry.validate(token.claims)
    except (JoseError, ValueError) as e:
        raise OidcError("oidc_failed", "The sign-in could not be verified. Try again.") from e
    claims = token.claims
    if s.require_mfa and "mfa" not in (claims.get("amr") or []):
        raise OidcError("oidc_no_mfa", "Sign in again with multi-factor authentication.")
    return claims


def role_for(claims: dict, role_map: Path) -> tuple[str, int, bool]:
    """(cell, level, break_glass) from the person's groups. OidcError if none matches."""
    try:
        cfg = json.loads(role_map.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise OidcError("oidc_not_configured", "Sign-in is not set up on this server. Ask the administrator.") \
            from None
    if claims.get("oid") and claims["oid"] in cfg.get("break_glass", []):
        return auth.ADMIN_CELL, 3, True
    if "_claim_names" in claims and "groups" in claims.get("_claim_names", {}):
        raise OidcError("oidc_no_role", "Too many groups on this account. Ask the administrator to limit the "
                                        "groups sent to COP-ilot.")
    groups = set(claims.get("groups") or [])
    best: tuple[str, int] | None = None
    for gid, role in cfg.get("groups", {}).items():
        if gid in groups and (best is None or int(role["level"]) > best[1]):
            best = (role["cell"], int(role["level"]))
    if best is None:
        raise OidcError("oidc_no_role", "Your account has no COP-ilot role. Ask crisis management.")
    return best[0], best[1], False


def finish(code: str, state: str, cookie: str | None, client: str | None = None,
           now: float | None = None) -> tuple[str, dict]:
    """The provider sent the person back: (session token, role). Every outcome is a security event."""
    try:
        s = settings()
        saved = _read_state(cookie, now)
        if not state or not secrets.compare_digest(state, saved["state"]):
            raise OidcError("oidc_state", "This sign-in link expired. Start the sign-in again.")
        doc = discovery(s)
        tokens = _fetch(doc["token_endpoint"], {
            "grant_type": "authorization_code", "code": code, "redirect_uri": s.redirect_uri,
            "client_id": s.client_id, "client_secret": s.client_secret, "code_verifier": saved["verifier"],
        })
        if "id_token" not in tokens:
            raise OidcError("oidc_failed", "The sign-in could not be verified. Try again.")
        claims = verify_id_token(tokens["id_token"], s, saved["nonce"], int(now) if now else None)
        cell, level, glass = role_for(claims, s.role_map)
        name = str(claims.get("name") or claims.get("preferred_username") or "Unknown")[:80]
        token = auth.issue(name, cell, level, now=now, via="oidc")
    except (OSError, KeyError, ValueError) as e:      # provider unreachable or an unexpected answer
        seclog.event("oidc_refused", "warning", code="oidc_failed", detail=type(e).__name__, client=client)
        raise OidcError("oidc_failed", "The sign-in provider can't be reached. Try again.") from None
    except OidcError as e:
        seclog.event("oidc_refused", "warning", code=e.code, client=client)
        raise
    except auth.SessionError as e:
        seclog.event("oidc_refused", "warning", code=e.code, client=client)
        raise OidcError("oidc_no_role", "Your account's role doesn't fit COP-ilot. Ask the administrator.") \
            from None
    sid = auth.read(token, now).sid
    if glass:
        seclog.event("break_glass_used", "alert", sid=sid, cell=cell, level=level, client=client)
    seclog.event("session_issued", "info", via="oidc", sid=sid, cell=cell, level=level, client=client)
    return token, {"name": name, "cell": cell, "level": level}
