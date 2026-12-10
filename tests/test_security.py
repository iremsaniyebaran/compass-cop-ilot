"""Security phase 0 (docs/security.md): server-signed sessions (S0.1), verified live-message source (S0.2),
the ledger hash chain (S0.4). Own fixtures only; no key, no network."""

import sqlite3

import pytest

from api import auth
from core.ledger import Ledger
from core.schema import RoleLevel
from tests.test_obligations_api import client, login  # noqa: F401  (fixture)

AT = "2027-01-19T17:10:00+01:00"


# ------------------------------------------------------------------ S0.1 signed session


def test_token_round_trip_and_tampering():
    t = auth.issue("Ana", "CCNO", 2, now=1000)
    s = auth.read(t, now=1001)
    assert (s.actor.name, s.actor.cell, s.actor.level) == ("Ana", "CCNO", RoleLevel.cell)
    payload, sig = t.split(".")
    forged = auth._b64(auth._unb64(payload).replace(b'"level":2', b'"level":3'))
    for bad in (None, "", "x", f"{forged}.{sig}", f"{payload}.{sig[:-2]}AA", f"{payload}.{sig}.x"):
        with pytest.raises(auth.SessionError) as e:
            auth.read(bad, now=1001)
        assert e.value.code == "no_session"
    with pytest.raises(auth.SessionError):                       # expired after one shift
        auth.read(t, now=1000 + auth.TTL_S + 1)


@pytest.mark.parametrize("name,cell,level", [
    ("Ana", "CCNO", 3),                 # crisis management only in the main room
    ("Ana", "Main crisis room", 2),
    ("Ana", "Field North", 2),          # a field team is level 1
    ("Ana", "CCNO", 1),
    ("Ana", "Fire & rescue", 2),        # not an Elia cell
    ("  ", "CCI", 2),
])
def test_role_combinations_the_app_does_not_offer_are_refused(name, cell, level):
    with pytest.raises(auth.SessionError) as e:
        auth.issue(name, cell, level)
    assert e.value.code == "bad_role"


def test_admin_pin_when_configured(monkeypatch):
    monkeypatch.setenv("COPILOT_ADMIN_PIN", "4821")
    with pytest.raises(auth.SessionError) as e:
        auth.issue("Admin", "Main crisis room", 3)
    assert e.value.code == "pin_required"
    with pytest.raises(auth.SessionError) as e:
        auth.issue("Admin", "Main crisis room", 3, pin="0000")
    assert e.value.code == "bad_pin"
    assert auth.issue("Admin", "Main crisis room", 3, pin="4821")
    assert auth.issue("Ivo", "CCI", 2)                           # the PIN is for crisis management only


def _late_draft(client):  # noqa: F811
    alerts = client.get("/api/snapshot", params={"scenario": "S1", "at": AT}).json()["alerts"]
    return next(a for a in alerts if a["kind"] == "late_notification" and a["draft"])["draft"]["id"]


def test_actor_in_the_body_is_ignored(client):  # noqa: F811
    draft = _late_draft(client)
    action = {"scenario": "S1", "kind": "approve_draft", "target_id": draft, "at": AT, "payload": {},
              "actor": {"name": "Admin", "cell": "Main crisis room", "level": 3}}       # a forged claim
    client.cookies.clear()
    no_session = client.post("/api/actions", json=action)
    assert no_session.status_code == 401 and no_session.json()["error"] == "no_session"
    login(client, "Field op", "Field North", 1)
    assert client.post("/api/actions", json=action).status_code == 403                # the session says level 1
    client.cookies.clear()
    client.cookies.set(auth.COOKIE, "forged.token")
    assert client.post("/api/actions", json=action).status_code == 401


def test_session_endpoint(client, monkeypatch):  # noqa: F811
    r = client.post("/api/session", json={"name": "Ana", "cell": "CCNO", "level": 3})
    assert r.status_code == 403 and r.json()["error"] == "bad_role"
    r = login(client, "Ana", "CCNO", 2)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/;" in cookie
    assert client.get("/api/session").json() == {"name": "Ana", "cell": "CCNO", "level": 2}
    monkeypatch.setenv("COPILOT_ADMIN_PIN", "4821")
    r = client.post("/api/session", json={"name": "Admin", "cell": "Main crisis room", "level": 3})
    assert r.status_code == 401 and r.json()["error"] == "pin_required"
    login(client, "Admin", "Main crisis room", 3, pin="4821")
    https = client.post("/api/session", json={"name": "Ivo", "cell": "CCI", "level": 2},
                        headers={"X-Forwarded-Proto": "https"})
    assert "secure" in https.headers["set-cookie"].lower()


# ------------------------------------------------------------------ S0.2 live message source


def live(client, cell, text="380.901 earthed.", sender="Someone"):  # noqa: F811
    return client.post("/api/messages/live", json={"scenario": "S1", "sender": sender, "sender_cell": cell,
                                                    "text": text})


def test_live_message_needs_a_cell_session_and_cannot_borrow_a_cell(client):  # noqa: F811
    client.cookies.clear()
    assert live(client, "CCNO").status_code == 401
    login(client, "Field op", "Field North", 1)
    assert live(client, "CCNO").status_code == 403                    # field teams report through checkpoints
    login(client, "Ivo", "CCI", 2)
    own = live(client, "CCI").json()
    assert own["sender_cell"] == "CCI" and own["source_class"] == "elia"
    assert own["conversation"] == "live, entered by Ivo (CCI)"
    borrowed = live(client, "CCNO").json()                            # CCI typing a "CCNO" message
    assert borrowed["sender_cell"] is None and borrowed["source_class"] is None
    login(client, "Admin", "Main crisis room", 3)
    relayed = live(client, "CCNO").json()                             # crisis management logs a phone call
    assert relayed["sender_cell"] == "CCNO" and relayed["conversation"] == "live, entered by Admin (Main crisis room)"
    assert live(client, "Fire & rescue").json()["source_class"] is None
    assert live(client, "CCI", text="x" * 4001).status_code == 422


# ------------------------------------------------------------------ S0.4 hash chain


def _ledger(path):
    from tests.test_obligations_api import at, e40
    data = e40(at(17, 45))
    led = Ledger(path)
    led.add_messages(data.ctx.messages.values())
    led.add_claims(data.ctx.claims)
    led.add_approval("S1", "approve_draft", "d1", "Admin", "Main crisis room", 3, AT)
    return led


def test_chain_verifies_an_untouched_ledger(tmp_path):
    with _ledger(tmp_path / "l.sqlite") as led:
        ok, n, where = led.verify()
        assert ok and where is None and n >= 10
        led.add_messages([])                                          # nothing new: still the same chain
        assert led.verify()[:2] == (True, n)


@pytest.mark.parametrize("sql", [
    "UPDATE claims SET json = replace(json, '\"out\"', '\"in_service\"') WHERE id = (SELECT min(id) FROM claims)",
    "DELETE FROM approvals",
    ("INSERT INTO approvals (scenario, kind, target_id, actor_name, actor_cell, actor_level, at) "
     "VALUES ('S1', 'approve_draft', 'd2', 'Mallory', 'Main crisis room', 3, '2027-01-19T17:11:00+01:00')"),
    "UPDATE chain SET row_hash = 'x' WHERE seq = 3",
])
def test_chain_finds_tampering_done_outside_the_app(tmp_path, sql):
    path = tmp_path / "l.sqlite"
    _ledger(path).close()
    db = sqlite3.connect(path)                                        # someone with the file: drops the guards
    for t in ("claims", "approvals", "chain"):
        db.execute(f"DROP TRIGGER IF EXISTS {t}_no_update")
        db.execute(f"DROP TRIGGER IF EXISTS {t}_no_delete")
    db.execute(sql)
    db.commit()
    db.close()
    with Ledger(path) as led:
        ok, _, where = led.verify()
    assert not ok and where
