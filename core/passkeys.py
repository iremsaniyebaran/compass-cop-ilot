"""Passkey-signed approvals (docs/security.md -> S2.1).

A signed session says who clicked; a passkey signature proves it, and keeps proving it later without trusting
the server. The person's device (phone, laptop, security key) holds a private key that never leaves it; using it
needs the person's fingerprint, face or PIN (user verification). Each approval is signed over exactly what was
approved:

    challenge = SHA-256(action_json || nonce)
    action_json = canonical JSON {scenario, kind, target_id, payload, at, actor: {name, cell, level}}

The ledger keeps, chained next to the approval (table `signatures`): the action JSON, the nonce, the credential's
public key, and the authenticator's signed data. `python -m core.passkeys verify runs/S1/ledger.sqlite` checks every
signature with only those rows: the challenge in the signed client data must be the hash of the action, the
signature must hold for the public key, and the action must match the approval row. Nobody can deny an approval or
move a signature to another one.

Policy (COPILOT_SIGNED_APPROVALS): off (demo default) | external (approving or editing a draft to an outside party,
and approving a checkpoint step: the level-3 decisions) | all (every action).
Settings: COPILOT_RP_ID (the site name the passkey is bound to, default "localhost"), COPILOT_RP_ORIGINS (the exact
origins the browser may use), COPILOT_PASSKEY_DB (credential store, default runs/passkeys.sqlite).

Classic signatures (ES256 / Ed25519 / RS256) today; when browsers offer ML-DSA passkeys (FIPS 204), the same rows
carry them (phase 3): the algorithm is stored per signature.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    base64url_to_bytes,
    bytes_to_base64url,
    decode_credential_public_key,
    decoded_public_key_to_cryptography,
    parse_authenticator_data,
    parse_client_data_json,
    verify_signature,
)
from webauthn.helpers.cose import COSEAlgorithmIdentifier
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from core import dbcrypt, pqc, seclog
from core.ledger import Ledger

ROOT = Path(__file__).resolve().parent.parent
CHALLENGE_TTL_S = 300
POLICIES = ("off", "external", "all")
EXTERNAL_KINDS = {"approve_step"}           # plus drafts to outside parties (needed level 3)


class PasskeyError(Exception):
    """code: no_passkey | signature_required | bad_signature | challenge_expired"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def policy() -> str:
    p = (os.environ.get("COPILOT_SIGNED_APPROVALS") or "off").strip().lower()
    return p if p in POLICIES else "off"


def rp_id() -> str:
    return os.environ.get("COPILOT_RP_ID") or "localhost"


def origins() -> list[str]:
    raw = os.environ.get("COPILOT_RP_ORIGINS") or ("http://localhost:5173,http://localhost:4173,"
                                                  "https://localhost:8443,http://localhost:8080")
    return [o.strip() for o in raw.split(",") if o.strip()]


COSE = {"Ed25519": COSEAlgorithmIdentifier.EDDSA, "ES256": COSEAlgorithmIdentifier.ECDSA_SHA_256,
        "RS256": COSEAlgorithmIdentifier.RSASSA_PKCS1_v1_5_SHA_256}


def algorithms() -> list[COSEAlgorithmIdentifier]:
    """The passkey algorithms config/crypto.json allows, in its order (phase 3 adds ML-DSA here)."""
    return [COSE[n] for n in pqc.profile()["passkeys"]["algorithms"] if n in COSE]


def needs_signature(kind: str, level_needed: int) -> bool:
    """Whether this action must carry a passkey signature under the current policy."""
    p = policy()
    if p == "all":
        return True
    if p == "external":
        return kind in EXTERNAL_KINDS or (kind in ("approve_draft", "edit_draft") and level_needed >= 3)
    return False


def person(name: str, cell: str) -> str:
    return f"{name.strip()}|{cell.strip()}"


def action_json(scenario: str, kind: str, target_id: str, payload: dict, at: str | None, name: str, cell: str,
                level: int) -> str:
    body = {"scenario": scenario, "kind": kind, "target_id": target_id, "payload": payload, "at": at,
            "actor": {"name": name, "cell": cell, "level": int(level)}}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def challenge_for(action: str, nonce: str) -> bytes:
    return hashlib.sha256(action.encode("utf-8") + base64url_to_bytes(nonce)).digest()


# ------------------------------------------------------------------ credential store


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or os.environ.get("COPILOT_PASSKEY_DB") or ROOT / "runs" / "passkeys.sqlite")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS credentials (
                credential_id TEXT PRIMARY KEY, person TEXT NOT NULL, public_key TEXT NOT NULL,
                sign_count INTEGER NOT NULL, created_at TEXT NOT NULL)""")

    def _db(self):
        return dbcrypt.connect(self.path, dbcrypt.ledger_key())

    def add(self, credential_id: str, who: str, public_key: bytes, sign_count: int) -> None:
        with self._lock, self._db() as db:
            db.execute("INSERT INTO credentials VALUES (?, ?, ?, ?, ?)",
                       (credential_id, who, bytes_to_base64url(public_key), sign_count,
                        datetime.now(UTC).isoformat(timespec="seconds")))

    def of(self, who: str) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT credential_id, public_key, sign_count FROM credentials WHERE person = ?", (who,))
            return [{"credential_id": r[0], "public_key": base64url_to_bytes(r[1]), "sign_count": r[2]} for r in rows]

    def bump(self, credential_id: str, sign_count: int) -> None:
        with self._lock, self._db() as db:
            db.execute("UPDATE credentials SET sign_count = ? WHERE credential_id = ?", (sign_count, credential_id))


# ------------------------------------------------------------------ ceremonies (challenges kept in memory)


@dataclass
class Pending:
    kind: str                  # "register" | "sign"
    who: str
    exp: float
    action: str = ""
    nonce: str = ""


class Ceremonies:
    def __init__(self, store: Store):
        self.store = store
        self._pending: dict[str, Pending] = {}
        self._lock = threading.Lock()

    def _keep(self, challenge: bytes, p: Pending) -> None:
        with self._lock:
            now = time.time()
            for k in [k for k, v in self._pending.items() if v.exp < now]:
                del self._pending[k]
            self._pending[bytes_to_base64url(challenge)] = p

    def _take(self, credential: dict, kind: str, who: str) -> tuple[bytes, Pending]:
        try:
            client = parse_client_data_json(base64url_to_bytes(credential["response"]["clientDataJSON"]))
        except (KeyError, TypeError, ValueError):
            raise PasskeyError("bad_signature", "The passkey answer could not be read. Try again.") from None
        key = bytes_to_base64url(client.challenge)
        with self._lock:
            p = self._pending.pop(key, None)
        if p is None or p.exp < time.time() or p.kind != kind or p.who != who:
            raise PasskeyError("challenge_expired", "This passkey request expired. Try again.")
        return client.challenge, p

    def register_options(self, name: str, cell: str) -> dict:
        who = person(name, cell)
        opts = generate_registration_options(
            rp_id=rp_id(), rp_name="COP-ilot", user_name=name, user_display_name=f"{name} ({cell})",
            user_id=hashlib.sha256(who.encode("utf-8")).digest()[:16],
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED,
                user_verification=UserVerificationRequirement.REQUIRED),
            exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["credential_id"]))
                                 for c in self.store.of(who)],
            supported_pub_key_algs=algorithms())
        self._keep(opts.challenge, Pending("register", who, time.time() + CHALLENGE_TTL_S))
        return json.loads(options_to_json(opts))

    def register(self, name: str, cell: str, credential: dict) -> str:
        who = person(name, cell)
        challenge, _ = self._take(credential, "register", who)
        try:
            v = verify_registration_response(credential=credential, expected_challenge=challenge,
                                             expected_rp_id=rp_id(), expected_origin=origins(),
                                             require_user_verification=True, supported_pub_key_algs=algorithms())
        except InvalidRegistrationResponse as e:
            seclog.event("passkey_refused", "warning", step="register", detail=str(e)[:120])
            raise PasskeyError("bad_signature", "The passkey could not be registered. Try again.") from None
        cid = bytes_to_base64url(v.credential_id)
        self.store.add(cid, who, v.credential_public_key, v.sign_count)
        seclog.event("passkey_registered", "info", credential=cid[:12])
        return cid

    def sign_options(self, action: str, name: str, cell: str) -> dict:
        who = person(name, cell)
        creds = self.store.of(who)
        if not creds:
            raise PasskeyError("no_passkey", "Set up a passkey on this device first.")
        nonce = bytes_to_base64url(secrets.token_bytes(16))
        challenge = challenge_for(action, nonce)
        opts = generate_authentication_options(
            rp_id=rp_id(), challenge=challenge, user_verification=UserVerificationRequirement.REQUIRED,
            allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["credential_id"]))
                               for c in creds])
        self._keep(challenge, Pending("sign", who, time.time() + CHALLENGE_TTL_S, action, nonce))
        return json.loads(options_to_json(opts))

    def check(self, credential: dict, action: str, name: str, cell: str) -> dict:
        """Verify a signed approval; returns the evidence to store in the ledger (Ledger.add_signature)."""
        who = person(name, cell)
        challenge, p = self._take(credential, "sign", who)
        if p.action != action:
            raise PasskeyError("bad_signature", "The signature is for a different action. Try again.")
        cid = credential.get("id") or credential.get("rawId") or ""
        cred = next((c for c in self.store.of(who) if c["credential_id"] == cid), None)
        if cred is None:
            raise PasskeyError("bad_signature", "This passkey is not registered for you.")
        try:
            v = verify_authentication_response(
                credential=credential, expected_challenge=challenge, expected_rp_id=rp_id(),
                expected_origin=origins(), credential_public_key=cred["public_key"],
                credential_current_sign_count=cred["sign_count"], require_user_verification=True)
        except InvalidAuthenticationResponse as e:
            seclog.event("passkey_refused", "warning", step="sign", detail=str(e)[:120])
            raise PasskeyError("bad_signature", "The passkey signature is not valid.") from None
        self.store.bump(cid, v.new_sign_count)
        resp = credential["response"]
        alg = decode_credential_public_key(cred["public_key"]).alg
        return {"credential_id": cid, "public_key": bytes_to_base64url(cred["public_key"]), "alg": int(alg),
                "action_json": action, "nonce": p.nonce, "client_data": resp["clientDataJSON"],
                "authenticator_data": resp["authenticatorData"], "signature": resp["signature"]}


# ------------------------------------------------------------------ offline verification (an auditor's check)


def verify_row(sig: dict, approval: dict | None) -> str | None:
    """None if this stored signature proves its approval; else what is wrong."""
    try:
        client_raw = base64url_to_bytes(sig["client_data"])
        client = parse_client_data_json(client_raw)
        if client.type != "webauthn.get":
            return "not an approval signature"
        if client.challenge != challenge_for(sig["action_json"], sig["nonce"]):
            return "signed challenge is not this action"
        auth_raw = base64url_to_bytes(sig["authenticator_data"])
        auth = parse_authenticator_data(auth_raw)
        if not auth.flags.uv:
            return "no user verification"
        decoded = decode_credential_public_key(base64url_to_bytes(sig["public_key"]))
        verify_signature(public_key=decoded_public_key_to_cryptography(decoded), signature_alg=decoded.alg,
                         signature=base64url_to_bytes(sig["signature"]),
                         data=auth_raw + hashlib.sha256(client_raw).digest())
    except Exception as e:      # noqa: BLE001 - any parse or crypto failure means "not proven"
        return f"signature not valid ({type(e).__name__})"
    if approval is None:
        return "approval row missing"
    act = json.loads(sig["action_json"])
    row = (approval["kind"], approval["target_id"], approval["actor_name"], approval["actor_cell"],
           approval["actor_level"])
    if row != (act["kind"], act["target_id"], act["actor"]["name"], act["actor"]["cell"], act["actor"]["level"]):
        return "signed action differs from the approval row"
    return None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] != "verify":
        print("usage: python -m core.passkeys verify <ledger.sqlite> [...]")
        return 2
    bad = 0
    for path in argv[1:]:
        with Ledger(path) as led:
            sigs = led.signatures()
            problems = [(s["approval_id"], verify_row(s, led.approval(s["approval_id"]))) for s in sigs]
        problems = [(i, p) for i, p in problems if p]
        print(f"{path}: {len(sigs) - len(problems)}/{len(sigs)} signed approvals proven")
        for i, p in problems:
            print(f"  approval {i}: {p}")
        bad += bool(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

