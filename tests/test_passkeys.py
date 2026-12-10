"""Passkey-signed approvals (docs/security.md -> S2.1). A software authenticator made in the test (a P-256 key, the
WebAuthn byte formats); no browser, no network."""

import base64
import hashlib
import json
import os

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from api.main import get_service
from core import passkeys
from core.ledger import Ledger
from tests.test_obligations_api import client, login  # noqa: F401  (fixture)
from tests.test_security import AT, _late_draft

ORIGIN = "http://localhost:5173"


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


class Authenticator:
    """A passkey on a device: signs only after 'the person' verified (uv flag), like a phone with a fingerprint."""

    def __init__(self, uv: bool = True, rp_id: str = "localhost"):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(16)
        self.counter, self.uv = 0, uv
        self.rp_hash = hashlib.sha256(rp_id.encode()).digest()

    def _cose(self) -> bytes:
        n = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})

    def _client(self, kind: str, options: dict) -> bytes:
        return json.dumps({"type": kind, "challenge": options["challenge"], "origin": ORIGIN,
                           "crossOrigin": False}).encode()

    def create(self, options: dict) -> dict:
        flags = 0x41 | (0x04 if self.uv else 0)
        auth = (self.rp_hash + bytes([flags]) + self.counter.to_bytes(4, "big") + bytes(16)
                + len(self.cred_id).to_bytes(2, "big") + self.cred_id + self._cose())
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64(self._client("webauthn.create", options)),
                             "attestationObject": b64(att)}, "clientExtensionResults": {}}

    def get(self, options: dict) -> dict:
        self.counter += 1
        client_data = self._client("webauthn.get", options)
        auth = self.rp_hash + bytes([0x01 | (0x04 if self.uv else 0)]) + self.counter.to_bytes(4, "big")
        sig = self.key.sign(auth + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64(client_data), "authenticatorData": b64(auth),
                             "signature": b64(sig), "userHandle": None}, "clientExtensionResults": {}}


def register(client, device):  # noqa: F811
    options = client.post("/api/passkeys/register/options").json()["options"]
    return client.post("/api/passkeys/register", json={"credential": device.create(options)})


def approve(client, draft, signature=None):  # noqa: F811
    body = {"scenario": "S1", "kind": "approve_draft", "target_id": draft, "at": AT, "payload": {}}
    if signature is not None:
        body["signature"] = signature
    return client.post("/api/actions", json=body)


def sign(client, device, draft, **override):  # noqa: F811
    body = {"scenario": "S1", "kind": "approve_draft", "target_id": draft, "at": AT, "payload": {}, **override}
    return device.get(client.post("/api/actions/sign-options", json=body).json()["options"])


@pytest.fixture
def signed_policy(monkeypatch):
    monkeypatch.setenv("COPILOT_SIGNED_APPROVALS", "external")


def test_external_approval_needs_and_keeps_a_passkey_signature(client, signed_policy, tmp_path):  # noqa: F811
    draft = _late_draft(client)                                  # to the fire brigade: an outside party
    assert client.get("/api/passkeys").json() == {"policy": "external", "registered": 0}
    r = approve(client, draft)
    assert r.status_code == 403 and r.json()["error"] == "signature_required"
    no_key = client.post("/api/actions/sign-options", json={"scenario": "S1", "kind": "approve_draft",
                                                            "target_id": draft, "at": AT, "payload": {}})
    assert no_key.status_code == 403 and no_key.json()["error"] == "no_passkey"
    device = Authenticator()
    assert register(client, device).json()["ok"]
    assert client.get("/api/passkeys").json()["registered"] == 1
    r = approve(client, draft, sign(client, device, draft))
    assert r.status_code == 200 and r.json()["signed"]
    path = client.app.dependency_overrides[get_service]().ledger_path("S1")
    with Ledger(path) as led:
        assert led.verify()[0]
        sigs = led.signatures()
        assert len(sigs) == 1 and sigs[0]["approval_id"] == r.json()["approval_id"]
    assert passkeys.main(["verify", str(path)]) == 0                    # an auditor, with only the ledger


def test_a_signature_is_for_one_action_once(client, signed_policy):  # noqa: F811
    draft = _late_draft(client)
    device = Authenticator()
    register(client, device)
    other = sign(client, device, draft, payload={"text": "something else"})     # signed a different action
    r = approve(client, draft, other)
    assert r.status_code == 400 and r.json()["error"] == "bad_signature"
    good = sign(client, device, draft)
    assert approve(client, draft, good).status_code == 200
    replay = approve(client, draft, good)                                 # the same signature again
    assert replay.status_code == 400 and replay.json()["error"] == "challenge_expired"


def test_someone_elses_passkey_or_role_does_not_count(client, signed_policy):  # noqa: F811
    draft = _late_draft(client)
    alice = Authenticator()
    register(client, alice)                                               # Admin's passkey
    login(client, "Bob", "Main crisis room", 3)
    r = client.post("/api/actions/sign-options", json={"scenario": "S1", "kind": "approve_draft",
                                                       "target_id": draft, "at": AT, "payload": {}})
    assert r.json()["error"] == "no_passkey"                              # Bob has none
    register(client, Authenticator())
    stolen = sign(client, alice, draft)                                   # Bob's challenge, Alice's device
    assert approve(client, draft, stolen).json()["error"] == "bad_signature"
    login(client, "Field op", "Field North", 1)
    field = Authenticator()
    register(client, field)
    r = approve(client, draft, sign(client, field, draft))
    assert r.status_code == 403 and r.json()["error"] == "forbidden"      # a signature never lifts a role


def test_a_passkey_without_user_verification_is_refused(client, signed_policy):  # noqa: F811
    r = register(client, Authenticator(uv=False))
    assert r.status_code == 400 and r.json()["error"] == "bad_signature"


def test_policy_off_changes_nothing(client):  # noqa: F811
    draft = _late_draft(client)
    r = approve(client, draft)
    assert r.status_code == 200 and r.json()["signed"] is False


def test_offline_check_catches_a_moved_or_changed_signature(client, signed_policy):  # noqa: F811
    draft = _late_draft(client)
    device = Authenticator()
    register(client, device)
    approval_id = approve(client, draft, sign(client, device, draft)).json()["approval_id"]
    svc = client.app.dependency_overrides[get_service]()
    with Ledger(svc.ledger_path("S1")) as led:
        sig, row = led.signatures()[0], led.approval(approval_id)
    assert passkeys.verify_row(sig, row) is None
    act = json.loads(sig["action_json"])
    act["target_id"] = "another-draft"
    assert "not this action" in passkeys.verify_row({**sig, "action_json": json.dumps(act)}, row)
    assert "differs" in passkeys.verify_row(sig, {**row, "target_id": "another-draft"})
    assert "not valid" in passkeys.verify_row({**sig, "signature": sig["signature"][:-4] + "AAAA"}, row)


def test_policies(monkeypatch):
    assert passkeys.needs_signature("approve_draft", 3) is False                # off by default
    monkeypatch.setenv("COPILOT_SIGNED_APPROVALS", "external")
    assert passkeys.needs_signature("approve_draft", 3) and passkeys.needs_signature("approve_step", 3)
    assert not passkeys.needs_signature("approve_draft", 2)                     # a draft to an Elia cell
    assert not passkeys.needs_signature("confirm_step", 1)
    monkeypatch.setenv("COPILOT_SIGNED_APPROVALS", "all")
    assert passkeys.needs_signature("confirm_step", 1)
