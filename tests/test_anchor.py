"""Signed anchors of the ledger chain (docs/security.md -> S2.2). Keys made in the test; own fixture ledger."""

import pytest

from api.main import get_service
from core import anchor, seclog
from core.ledger import Ledger
from tests.test_obligations_api import at, client, e40  # noqa: F401  (fixture)
from tests.test_security import AT, _ledger


def keys():
    seed, pub = anchor.new_keys()
    return anchor.private_key(seed), anchor.public_key(pub)


def test_stamp_verify_and_only_new_heads(tmp_path, _security_log):
    path, store = tmp_path / "S1" / "ledger.sqlite", tmp_path / "anchors"
    _ledger(path).close()
    key, pub = keys()
    first = anchor.stamp(path, "S1", key, store)
    assert first and first["rows"] >= 10 and first["alg"] == "Ed25519"
    assert anchor.stamp(path, "S1", key, store) is None                        # nothing new, nothing written
    with Ledger(path) as led:
        led.add_approval("S1", "approve_draft", "d2", "Admin", "Main crisis room", 3, AT)
    assert anchor.stamp(path, "S1", key, store)["rows"] == first["rows"] + 1
    assert anchor.verify(path, "S1", pub, store) == (True, [], 2)
    assert any(e["event"] == "anchor_written" for e in seclog.read(_security_log))


def _rebuild(path, *, change=False, drop_approval=False):
    """What an attacker with the whole file can do: build a new ledger with a fresh, valid chain."""
    path.unlink()
    data = e40(at(17, 45))
    led = Ledger(path)
    led.add_messages(data.ctx.messages.values())
    claims = data.ctx.claims
    if change:
        claims = [c.model_copy(update={"value": "in_service"}) if c.value == "out" else c for c in claims]
    led.add_claims(claims)
    if not drop_approval:
        led.add_approval("S1", "approve_draft", "d1", "Admin", "Main crisis room", 3, AT)
    led.close()


@pytest.mark.parametrize("how,expected", [
    ({"change": True}, "rewritten"),
    ({"drop_approval": True}, "rows removed"),
])
def test_a_rebuilt_ledger_passes_its_own_chain_but_not_the_anchor(tmp_path, how, expected, _security_log):
    path, store = tmp_path / "S1" / "ledger.sqlite", tmp_path / "anchors"
    _ledger(path).close()
    key, pub = keys()
    anchor.stamp(path, "S1", key, store)
    _rebuild(path, **how)
    with Ledger(path) as led:
        assert led.verify()[0]                                                   # the chain alone says OK
    ok, problems, _ = anchor.verify(path, "S1", pub, store)
    assert not ok and expected in problems[0]
    assert any(e["event"] == "anchor_mismatch" and e["severity"] == "alert" for e in seclog.read(_security_log))


def test_an_identical_rebuild_still_matches(tmp_path):
    """The pipeline rebuilds deterministically: the same data gives the same chain, so old anchors still hold."""
    path, store = tmp_path / "S1" / "ledger.sqlite", tmp_path / "anchors"
    _ledger(path).close()
    key, pub = keys()
    anchor.stamp(path, "S1", key, store)
    _rebuild(path)
    assert anchor.verify(path, "S1", pub, store)[0]


def test_forged_or_foreign_anchors_are_refused(tmp_path):
    path, store = tmp_path / "S1" / "ledger.sqlite", tmp_path / "anchors"
    _ledger(path).close()
    key, pub = keys()
    other, _ = keys()
    anchor.stamp(path, "S1", other, store)                                     # signed by someone else's key
    ok, problems, _ = anchor.verify(path, "S1", pub, store)
    assert not ok and "signature" in problems[0]
    (store / "S1.jsonl").unlink()
    anchor.stamp(path, "S1", key, store)
    line = (store / "S1.jsonl").read_text(encoding="utf-8").replace('"rows": ', '"rows": 1')   # edited record
    (store / "S1.jsonl").write_text(line, encoding="utf-8")
    assert not anchor.verify(path, "S1", pub, store)[0]


def test_keys_and_cli(tmp_path, monkeypatch, capsys):
    with pytest.raises(anchor.AnchorError):
        anchor.private_key("")
    with pytest.raises(anchor.AnchorError):
        anchor.public_key("AAAA")
    runs = tmp_path / "runs"
    _ledger(runs / "S1" / "ledger.sqlite").close()
    assert anchor.main(["keygen"]) == 0
    seed, pub = (line.split("=", 1)[1] for line in capsys.readouterr().out.split())
    monkeypatch.setenv(anchor.KEY_ENV, seed)
    monkeypatch.setenv(anchor.PUB_ENV, pub)
    monkeypatch.setenv(anchor.DIR_ENV, str(tmp_path / "anchors"))
    assert anchor.main(["--runs", str(runs), "stamp"]) == 0
    assert anchor.main(["--runs", str(runs), "verify"]) == 0
    assert "S1: OK (1 anchors)" in capsys.readouterr().out


def test_integrity_endpoint_reports_anchors(client, tmp_path, monkeypatch):  # noqa: F811
    seed, pub = anchor.new_keys()
    monkeypatch.setenv(anchor.PUB_ENV, pub)
    monkeypatch.setenv(anchor.DIR_ENV, str(tmp_path / "anchors"))
    svc = client.app.dependency_overrides[get_service]()
    body = client.get("/api/integrity", params={"scenario": "S1"}).json()
    assert body["ok"] and body["anchors"] == {"ok": True, "count": 0, "last_at": None, "problems": []}
    anchor.stamp(svc.ledger_path("S1"), "S1", anchor.private_key(seed))
    body = client.get("/api/integrity", params={"scenario": "S1"}).json()
    assert body["ok"] and body["anchors"]["count"] == 1 and body["anchors"]["last_at"]
    monkeypatch.setenv(anchor.PUB_ENV, anchor.new_keys()[1])                     # someone else's key
    body = client.get("/api/integrity", params={"scenario": "S1"}).json()
    assert not body["ok"] and "signature" in body["anchors"]["problems"][0]
