"""Security phase 1 (docs/security.md): organisation sign-in (S1.1), who reads what (S1.2), model egress (S1.3),
security log (S1.6), hidden characters in typed-in text (S1.4). Own fixtures, a fake identity provider made
in the test, no network, no key."""

import json
import time
from urllib.parse import parse_qs, quote, urlparse

import pytest
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

from api import auth, oidc, scope
from core import egress, pii, seclog, textsafe
from core.extract import Extractor
from core.schema import Channel, Message, RoleLevel
from tests.test_extract_ledger import FakeClient, claim_out, out
from tests.test_obligations_api import GRID, at, client, login  # noqa: F401  (fixture)

AT = "2027-01-19T17:45:00+01:00"
DATA_READS = [("/api/scenarios", {}), ("/api/snapshot", {"scenario": "S1"}), ("/api/geo", {"scenario": "S1"}),
              ("/api/grid", {}), ("/api/checkpoints", {}), ("/api/scorecard", {}), ("/api/align", {"scenario": "S1"}),
              ("/api/catchup", {"scenario": "S1"}), ("/api/integrity", {"scenario": "S1"}),
              ("/api/messages/" + quote("S1/w#2", safe="/"), {})]


# ------------------------------------------------------------------ S1.2 role x data


def test_no_session_no_data_except_health_and_sign_in_mode(client):  # noqa: F811
    client.cookies.clear()
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/auth/mode").json() == {"mode": "demo"}
    for path, params in DATA_READS:
        r = client.get(path, params=params)
        assert r.status_code == 401 and r.json()["error"] == "no_session", path
    with client.websocket_connect("/ws/replay?scenario=S1&interval=0") as ws:
        assert ws.receive_json()["error"] == "no_session"


def test_a_cell_and_crisis_management_read_everything(client):  # noqa: F811
    for who in (("Ivo", "CCI", 2), ("Admin", "Main crisis room", 3)):
        login(client, *who)
        for path, params in DATA_READS:
            assert client.get(path, params=params).status_code == 200, (who, path)


def test_field_team_sees_its_own_region_only(client):  # noqa: F811
    full = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    login(client, "Ana", "Field North", 1)          # works for CCNO; 380.901 is in Flanders
    north = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    assert {a["asset_id"] for a in north["assets"]} == {a["asset_id"] for a in full["assets"]} == {"380.901"}
    assert north["incidents"] and north["mismatches"] == []
    assert client.get("/api/messages/" + quote("S1/w#1", safe="/")).status_code == 200    # behind 380.901
    for path in ("/api/align", "/api/catchup"):                                           # cell work
        assert client.get(path, params={"scenario": "S1"}).status_code == 403
    login(client, "Bo", "Field South", 1)
    south = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()
    assert south["assets"] == [] and south["incidents"] == [] and south["obligations"] == []
    assert not any("380.901" in a["what_changed"] for a in south["alerts"])
    r = client.get("/api/messages/" + quote("S1/w#1", safe="/"))
    assert r.status_code == 403 and r.json()["error"] == "forbidden"
    with client.websocket_connect("/ws/replay?scenario=S1&speed=3600&interval=0&from=2027-01-19T17:40:00%2B01:00") as ws:
        tick = ws.receive_json()
        assert tick["assets"] == [] and tick["incidents"] == []


def test_field_team_gets_contact_details_masked(client):  # noqa: F811
    login(client, "Admin", "Main crisis room", 3)
    text = "Call Nora on 0471 23 45 67 or nora@test.example about 380.901."
    mid = client.post("/api/messages/live", json={"scenario": "S1", "sender": "Admin", "sender_cell": "CCNO",
                                                   "text": text}).json()["id"]
    assert client.get("/api/messages/" + quote(mid, safe="/")).json()["text"] == text
    login(client, "Ana", "Field North", 1)
    seen = client.get("/api/messages/" + quote(mid, safe="/")).json()["text"]
    assert seen == "Call Nora on [phone] or [email] about 380.901."


def test_contact_detail_finder_leaves_grid_figures_alone():
    for keep in ("220.142/143 and 380.141 at 16:57", "2.800 MW, 38.000 customers on 09/12/2026", "1,9 GW"):
        assert pii.mask(keep) == keep
    assert pii.mask("+32 2 123 45 67 / 02/123.45.67 / 0032 471 234567") == "[phone] / [phone] / [phone]"


def test_scope_rules_directly():
    m = Message(id="S1/x#0", scenario="S1", channel=Channel.whatsapp, sent_at=at(17, 0), sender="0471 23 45 67",
                sender_cell="CC-Sud", text="ok", source_file="x")
    field = auth.read(auth.issue("Ana", "Field North", 1)).actor
    assert scope.scope_message(m, field).sender == "[phone]"
    assert scope.scope_message(m, auth.read(auth.issue("Ivo", "CCI", 2)).actor).sender == "0471 23 45 67"
    with pytest.raises(PermissionError):
        scope.needs_cell_level(field)


# ------------------------------------------------------------------ S1.6 security log


def test_security_log_has_events_and_no_names(client, _security_log):  # noqa: F811
    login(client, "Ana Fieldworker", "Field North", 1)
    client.get("/api/catchup", params={"scenario": "S1"})                      # 403
    client.cookies.clear()
    client.get("/api/snapshot", params={"scenario": "S1"})                     # 401
    events = seclog.read(_security_log)
    kinds = [e["event"] for e in events]
    assert "session_issued" in kinds and "forbidden" in kinds and "auth_failed" in kinds
    forbidden = next(e for e in events if e["event"] == "forbidden")
    assert forbidden["cell"] == "Field North" and forbidden["level"] == 1 and forbidden["sid"]
    assert "Ana" not in _security_log.read_text(encoding="utf-8")              # no personal names


def test_integrity_endpoint_reports_the_chain(client):  # noqa: F811
    body = client.get("/api/integrity", params={"scenario": "S1"}).json()
    assert body["ok"] and body["rows"] >= 5 and len(body["head"]) == 16 and body["broken_at"] is None


# ------------------------------------------------------------------ S1.4 hidden characters


def test_typed_in_text_loses_hidden_and_direction_characters(client):  # noqa: F811
    login(client, "Ivo", "CCI", 2)
    sneaky = "380.9\u200b01 is \u202eearthed\u202c ok\ufeff"
    m = client.post("/api/messages/live", json={"scenario": "S1", "sender": "Ivo\u200d", "sender_cell": "CCI",
                                                 "text": sneaky}).json()
    assert m["text"] == "380.901 is earthed ok" and m["sender"] == "Ivo"
    assert textsafe.hidden_count(sneaky) == 4
    only_hidden = client.post("/api/messages/live", json={"scenario": "S1", "sender": "Ivo", "sender_cell": "CCI",
                                                           "text": "\u200b\u202e"})
    assert only_hidden.status_code == 422


# ------------------------------------------------------------------ S1.3 model egress


def _msg(text):
    return Message(id="T/eg#0", scenario="T", channel=Channel.whatsapp, sent_at=at(16, 0), sender="Nora North",
                   sender_cell="CCNO", recipients=["+32 471 23 45 67"], text=text, source_file="x")


def test_contact_details_never_reach_the_model_and_evidence_still_checks(tmp_path):
    m = _msg("380.901 earthed. Call me back on 0471 23 45 67.")
    seen = {}

    class Spy(FakeClient):
        def _parse(self, **kw):
            seen["content"] = kw["messages"][0]["content"]
            return super()._parse(**kw)

    leaving = "380.901 earthed. Call me back on [PHONE-2]."      # the recipient's number came first
    fake = Spy({leaving: out([claim_out("380.901", "earthed", "yes", "380.901 earthed. Call me back on [PHONE-2]")])})
    ex = Extractor(GRID, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", client_factory=lambda: fake)
    claims = ex.extract(m).claims
    assert "0471" not in seen["content"] and "+32" not in seen["content"]
    assert claims and claims[0].evidence_span == "380.901 earthed. Call me back on 0471 23 45 67"


def test_a_model_endpoint_off_the_allow_list_is_refused(tmp_path, _security_log):
    fake = FakeClient({})
    fake.base_url = "https://models.attacker.example/v1"
    ex = Extractor(GRID, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", client_factory=lambda: fake)
    assert ex.extract(_msg("380.901 earthed.")).claims == [] and fake.calls == 0
    assert any(e["event"] == "egress_blocked" and e["severity"] == "alert" for e in seclog.read(_security_log))
    with pytest.raises(egress.EgressBlocked):
        egress.check("http://api.anthropic.com")                                    # not https
    egress.check("https://api.anthropic.com")


def test_on_premises_model_host(monkeypatch):
    monkeypatch.setenv("COPILOT_MODEL_HOSTS", "models.elia.internal")
    egress.check("https://models.elia.internal/v1")
    with pytest.raises(egress.EgressBlocked):
        egress.check("https://api.anthropic.com")


# ------------------------------------------------------------------ S1.1 organisation sign-in (fake provider)

ISSUER = "https://idp.test/tenant-1/v2.0"
GROUPS = {"g-ccno": {"cell": "CCNO", "level": 2}, "g-crisis": {"cell": "Main crisis room", "level": 3},
          "g-field-n": {"cell": "Field North", "level": 1}}


class FakeProvider:
    """An OpenID provider in memory: discovery, keys, token endpoint. `claims` go into the next ID token."""

    def __init__(self):
        self.key = RSAKey.generate_key(2048, parameters={"kid": "k1"})
        self.nonce, self.claims, self.token_forms = None, {}, []

    def id_token(self, **over):
        now = int(time.time())
        body = {"iss": ISSUER, "aud": "copilot-test", "sub": "u-1", "oid": "oid-1", "name": "Pat Example",
                "exp": now + 600, "iat": now, "nonce": self.nonce, "amr": ["pwd", "mfa"], "groups": ["g-ccno"],
                **self.claims, **over}
        return jwt.encode({"alg": "RS256", "kid": "k1"}, body, self.key)

    def fetch(self, url, form=None):
        if url.endswith("/.well-known/openid-configuration"):
            return {"issuer": ISSUER, "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token", "jwks_uri": f"{ISSUER}/keys"}
        if url.endswith("/keys"):
            return KeySet([self.key]).as_dict(private=False)
        if url.endswith("/token"):
            self.token_forms.append(form)
            return {"id_token": self.id_token(), "token_type": "Bearer"}
        raise AssertionError(url)


@pytest.fixture
def idp(monkeypatch, tmp_path):
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps({"groups": GROUPS, "break_glass": ["oid-glass"]}), encoding="utf-8")
    for k, v in {"COPILOT_AUTH": "oidc", "OIDC_ISSUER": ISSUER, "OIDC_CLIENT_ID": "copilot-test",
                 "OIDC_CLIENT_SECRET": "test-client-secret", "OIDC_ROLE_MAP": str(roles),
                 "OIDC_REDIRECT_URI": "https://testserver/api/auth/callback"}.items():
        monkeypatch.setenv(k, v)
    provider = FakeProvider()
    monkeypatch.setattr(oidc, "_fetch", provider.fetch)
    oidc._cache.clear()
    return provider


def sign_in(client, provider, state=None):  # noqa: F811
    go = client.get("/api/auth/login", follow_redirects=False)
    assert go.status_code == 302
    q = parse_qs(urlparse(go.headers["location"]).query)
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == ["copilot-test"]
    provider.nonce = q["nonce"][0]
    back = client.get("/api/auth/callback", params={"code": "c-1", "state": state or q["state"][0]},
                      follow_redirects=False)
    assert back.status_code == 302
    return back.headers["location"]


def test_organisation_sign_in_gives_the_role_from_groups(client, idp, _security_log):  # noqa: F811
    client.cookies.clear()
    assert client.get("/api/auth/mode").json() == {"mode": "oidc"}
    assert sign_in(client, idp) == "/?signin=ok"
    assert client.get("/api/session").json() == {"name": "Pat Example", "cell": "CCNO", "level": 2}
    assert idp.token_forms[0]["code_verifier"] and idp.token_forms[0]["client_secret"] == "test-client-secret"
    assert client.get("/api/snapshot", params={"scenario": "S1"}).status_code == 200
    idp.claims = {"groups": ["g-ccno", "g-crisis"]}                         # highest level wins
    sign_in(client, idp)
    assert client.get("/api/session").json()["level"] == 3
    assert any(e["event"] == "session_issued" and e["via"] == "oidc" for e in seclog.read(_security_log))


def test_picking_a_role_is_off_and_demo_tokens_are_refused(client, idp):  # noqa: F811
    r = client.post("/api/session", json={"name": "Admin", "cell": "Main crisis room", "level": 3})
    assert r.status_code == 403 and r.json()["error"] == "oidc_only"
    assert client.get("/api/snapshot", params={"scenario": "S1"}).status_code == 401   # the fixture's demo cookie
    with pytest.raises(auth.SessionError):
        auth.read(auth.issue("Admin", "Main crisis room", 3))


@pytest.mark.parametrize("claims,code", [
    ({"amr": ["pwd"]}, "oidc_no_mfa"),
    ({"groups": ["g-unknown"]}, "oidc_no_role"),
    ({"aud": "someone-else"}, "oidc_failed"),
    ({"iss": "https://idp.test/other/v2.0"}, "oidc_failed"),
    ({"nonce": "replayed"}, "oidc_failed"),
    ({"exp": 1000}, "oidc_failed"),
    ({"groups": [], "_claim_names": {"groups": "src1"}}, "oidc_no_role"),
])
def test_bad_sign_ins_are_refused(client, idp, claims, code):  # noqa: F811
    client.cookies.clear()
    idp.claims = claims
    assert sign_in(client, idp) == f"/?signin={code}"
    assert client.get("/api/session").status_code == 401


def test_forged_state_and_foreign_key_are_refused(client, idp):  # noqa: F811
    client.cookies.clear()
    assert sign_in(client, idp, state="not-the-state") == "/?signin=oidc_state"
    other = RSAKey.generate_key(2048, parameters={"kid": "k1"})              # same kid, someone else's key
    good = idp.key
    idp.key = other
    token = idp.id_token(nonce="n")
    idp.key = good
    with pytest.raises(oidc.OidcError):
        oidc.verify_id_token(token, oidc.settings(), "n")


def test_break_glass_account_is_crisis_management_and_an_alert(client, idp, _security_log):  # noqa: F811
    client.cookies.clear()
    idp.claims = {"oid": "oid-glass", "groups": []}
    assert sign_in(client, idp) == "/?signin=ok"
    assert client.get("/api/session").json()["level"] == int(RoleLevel.admin)
    assert any(e["event"] == "break_glass_used" and e["severity"] == "alert" for e in seclog.read(_security_log))


def test_sign_in_mode_off_by_default():
    assert auth.mode() == "demo"
    with pytest.raises(oidc.OidcError) as e:
        oidc.settings()
    assert e.value.code == "oidc_off"


def test_post_quantum_tls_can_be_required_for_model_calls(monkeypatch):
    """Phase 3: with COPILOT_REQUIRE_PQ_TLS=1 a model call needs OpenSSL >= 3.5 (hybrid X25519MLKEM768)."""
    from core import pqc

    monkeypatch.setenv("COPILOT_REQUIRE_PQ_TLS", "1")
    monkeypatch.setattr(pqc, "openssl_version", lambda: (3, 0))
    with pytest.raises(egress.EgressBlocked, match="post-quantum"):
        egress.check("https://api.anthropic.com")
    monkeypatch.setattr(pqc, "openssl_version", lambda: (3, 5))
    egress.check("https://api.anthropic.com")
    monkeypatch.setenv("COPILOT_REQUIRE_PQ_TLS", "0")
    monkeypatch.setattr(pqc, "openssl_version", lambda: (3, 0))
    egress.check("https://api.anthropic.com")
