"""What may leave for a model provider, and where to (docs/security.md -> S1.3).

Three checks before any model call:
1. The endpoint: https and a host on the allow-list. Default: Anthropic's and Google's API hosts; on premises
   set COPILOT_MODEL_HOSTS to the in-house model server ("models.elia.internal"). Anything else (a changed
   ANTHROPIC_BASE_URL, a proxy someone slipped in) is refused and logged as a security alert.
2. The content: phone numbers and e-mail addresses are swapped for tokens (core/pii.py) before the message
   leaves, and swapped back in the answer before the evidence check. Names stay: the rules need them to know
   who said what, and they are in Elia's own roster.
3. Post-quantum transport (phase 3): with config/crypto.json `outbound_tls.require_pq` (or COPILOT_REQUIRE_PQ_TLS=1) a
   model call needs a TLS library that offers the hybrid X25519MLKEM768 key exchange (OpenSSL >= 3.5, as in the
   Debian trixie image); otherwise it is refused, so no crisis text travels under classic-only key exchange.

The network rule comes on top (docker-compose.yml): without COPILOT_EXTRACT=1 the API container is on an
internal network with no route out at all.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

from core import pii, pqc, seclog
from core.schema import Message

DEFAULT_HOSTS = {"api.anthropic.com", "generativelanguage.googleapis.com"}


class EgressBlocked(Exception):
    """A model call to a host that is not allowed. The message is skipped (like a provider error)."""


def allowed_hosts() -> set[str]:
    raw = os.environ.get("COPILOT_MODEL_HOSTS")
    if raw is None:
        return set(DEFAULT_HOSTS)
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def endpoint_of(client, provider: str) -> str:
    """The base URL a provider client will call. Unknown client shapes count as the provider's default."""
    if provider == "gemini":
        api = getattr(client, "_api_client", None)
        opts = getattr(api, "_http_options", None)
        url = getattr(opts, "base_url", None)
        return str(url or "https://generativelanguage.googleapis.com/")
    return str(getattr(client, "base_url", None) or "https://api.anthropic.com")


def require_pq_tls() -> bool:
    env = os.environ.get("COPILOT_REQUIRE_PQ_TLS")
    if env is not None:
        return env.strip() == "1"
    return bool(pqc.profile()["outbound_tls"]["require_pq"])


def check(url: str) -> None:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or host not in allowed_hosts():
        seclog.event("egress_blocked", "alert", host=host or None, scheme=u.scheme or None)
        raise EgressBlocked(f"model endpoint not allowed: {u.scheme}://{host}")
    if require_pq_tls() and not pqc.outbound_pq_tls():
        seclog.event("egress_blocked", "alert", host=host, reason="no post-quantum TLS")
        raise EgressBlocked("this machine's TLS library can't do post-quantum key exchange (OpenSSL >= 3.5 needed)")


def outgoing(m: Message) -> tuple[Message, dict[str, str]]:
    """The message as it may leave: contact details replaced by tokens. Returns (copy, token table)."""
    table: dict[str, str] = {}
    sender, table = pii.pseudonymise(m.sender, table)
    recipients = []
    for r in m.recipients:
        r2, table = pii.pseudonymise(r, table)
        recipients.append(r2)
    text, table = pii.pseudonymise(m.text, table)
    conversation = pii.pseudonymise(m.conversation, table)[0] if m.conversation else m.conversation
    if not table:
        return m, table
    return m.model_copy(update={"sender": sender, "recipients": recipients, "text": text,
                                "conversation": conversation}), table


def restore_output(out, table: dict[str, str]):
    """Turn tokens in the model's answer (any pydantic model) back into the original contact details."""
    if out is None or not table:
        return out

    def walk(v):
        if isinstance(v, str):
            return pii.restore(v, table)
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        return v

    return type(out).model_validate(walk(out.model_dump(mode="json")))
