"""The ledger encrypted at rest with SQLCipher (docs/security.md -> S2.3). Keys made in the test."""

import pytest

from core import anchor, backup, dbcrypt
from core.ledger import Ledger
from core.ledger import main as ledger_cli
from tests.test_security import _ledger

SECRET_TEXT = b"earthed at both ends"          # a phrase from the fixture messages


@pytest.fixture
def key(monkeypatch):
    raw = dbcrypt.new_key()
    monkeypatch.setenv(dbcrypt.KEY_ENV, raw)
    return raw


def test_encrypted_ledger_hides_its_content_and_still_works(tmp_path, key, monkeypatch):
    path = tmp_path / "S1" / "ledger.sqlite"
    _ledger(path).close()
    raw = path.read_bytes()
    assert not raw.startswith(dbcrypt.PLAIN_HEADER) and SECRET_TEXT not in raw
    with Ledger(path) as led:
        ok, n, _ = led.verify()
        assert ok and n >= 10 and any("earthed" in m.text for m in led.messages("S1"))
        with pytest.raises(Exception, match="append-only"):                   # triggers hold inside too
            led.db.execute("UPDATE claims SET json = '{}'")
    monkeypatch.delenv(dbcrypt.KEY_ENV)
    with pytest.raises(dbcrypt.LedgerKeyError, match="encrypted"):
        Ledger(path)
    monkeypatch.setenv(dbcrypt.KEY_ENV, dbcrypt.new_key())
    with pytest.raises(dbcrypt.LedgerKeyError, match="wrong"):
        Ledger(path)


def test_a_changed_byte_is_refused(tmp_path, key):
    path = tmp_path / "S1" / "ledger.sqlite"
    _ledger(path).close()
    raw = bytearray(path.read_bytes())
    raw[5000] ^= 0xFF                              # inside the first data pages
    path.write_bytes(bytes(raw))
    with pytest.raises(Exception), Ledger(path) as led:   # noqa: B017 - page HMAC or chain check: refused
        assert led.verify()[0]


def test_encrypt_an_existing_plain_ledger_keeps_the_chain(tmp_path, monkeypatch, capsys):
    path = tmp_path / "S1" / "ledger.sqlite"
    _ledger(path).close()
    with Ledger(path) as led:
        head, rows = led.head(), led.chain_rows()
    raw = dbcrypt.new_key()
    monkeypatch.setenv(dbcrypt.KEY_ENV, raw)
    with pytest.raises(dbcrypt.LedgerKeyError, match="not encrypted"):
        Ledger(path)
    assert ledger_cli(["encrypt", str(path)]) == 0
    assert "encrypted, chain OK" in capsys.readouterr().out
    with Ledger(path) as led:
        assert (led.head(), led.chain_rows()) == (head, rows)               # same history, now encrypted
    assert ledger_cli(["encrypt", str(path)]) == 1                           # twice: refused


def test_backup_and_anchors_work_on_an_encrypted_ledger(tmp_path, key):
    runs = tmp_path / "runs"
    path = runs / "S1" / "ledger.sqlite"
    _ledger(path).close()
    seed, pub = anchor.new_keys()
    anchor.stamp(path, "S1", anchor.private_key(seed), tmp_path / "anchors")
    assert anchor.verify(path, "S1", anchor.public_key(pub), tmp_path / "anchors")[0]
    bkey = backup.load_key(backup.new_key())
    out = backup.create(runs, tmp_path / "cache", tmp_path / "bk", bkey)
    restored = backup.restore(out, tmp_path / "restored", bkey)
    assert restored["S1"]["ok"]
    copy = tmp_path / "restored" / "runs" / "S1" / "ledger.sqlite"
    assert not dbcrypt.is_plain(copy)                                         # still encrypted inside the backup


def test_bad_keys():
    for bad in ("not base64!", "AAAA"):
        with pytest.raises(dbcrypt.LedgerKeyError):
            dbcrypt.ledger_key(bad)
    assert dbcrypt.ledger_key("") is None
