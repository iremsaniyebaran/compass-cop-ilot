"""Encrypted backup and verified restore (docs/security.md -> S1.7). Own fixture ledger, keys made in the test."""

import sqlite3

import pytest

from core import backup, pqc, seclog
from core.ledger import Ledger
from tests.test_security import _ledger


@pytest.fixture
def live(tmp_path):
    runs, cache = tmp_path / "runs", tmp_path / "cache"
    _ledger(runs / "S1" / "ledger.sqlite").close()
    (runs / "S1" / "findings.json").write_text('{"findings": []}', encoding="utf-8")
    (cache / "S1").mkdir(parents=True)
    (cache / "S1" / "abc_123.json").write_text('{"output": null}', encoding="utf-8")
    return runs, cache


def test_round_trip_restores_every_file_and_a_verified_chain(tmp_path, live, _security_log):
    key = backup.load_key(backup.new_key())
    out = backup.create(*live, tmp_path / "backups", key)
    assert out.read_bytes().startswith(backup.MAGIC) and b"ledger" not in out.read_bytes()[60:]   # encrypted
    ledgers = backup.restore(out, tmp_path / "restored", key)
    assert ledgers["S1"]["ok"] and ledgers["S1"]["rows"] >= 10
    with Ledger(tmp_path / "restored" / "runs" / "S1" / "ledger.sqlite") as led:
        assert led.verify()[0] and len(led.approvals("S1")) == 1
    assert (tmp_path / "restored" / "cache" / "S1" / "abc_123.json").exists()
    kinds = [e["event"] for e in seclog.read(_security_log)]
    assert "backup_created" in kinds and "backup_restored" in kinds


def test_wrong_key_changed_byte_and_live_folder_are_refused(tmp_path, live, _security_log):
    key = backup.load_key(backup.new_key())
    out = backup.create(*live, tmp_path / "backups", key)
    with pytest.raises(backup.BackupError):
        backup.restore(out, tmp_path / "r1", backup.load_key(backup.new_key()))
    raw = bytearray(out.read_bytes())
    raw[-5] ^= 1
    out.write_bytes(bytes(raw))
    with pytest.raises(backup.BackupError):
        backup.restore(out, tmp_path / "r2", key)
    assert any(e["event"] == "backup_rejected" for e in seclog.read(_security_log))
    with pytest.raises(backup.BackupError):
        backup.restore(out, live[0], key)                          # never over a live folder


def test_a_tampered_ledger_is_kept_as_evidence_but_does_not_restore(tmp_path, live):
    db = sqlite3.connect(live[0] / "S1" / "ledger.sqlite")
    db.execute("DROP TRIGGER claims_no_update")
    db.execute("""UPDATE claims SET json = replace(json, '"out"', '"in_service"')""")
    db.commit()
    db.close()
    key = backup.load_key(backup.new_key())
    out = backup.create(*live, tmp_path / "backups", key)
    with pytest.raises(backup.BackupError, match="chain broken"):
        backup.restore(out, tmp_path / "restored", key)
    assert not (tmp_path / "restored").exists()


def test_keys_are_checked():
    for bad in ("", "not base64!", "AAAA"):
        with pytest.raises(backup.BackupError):
            backup.load_key(bad)


# ------------------------------------------------------------------ phase 3: hybrid archive signature


def test_signed_backup_proves_its_origin_and_refuses_a_swap(tmp_path, live, _security_log):
    priv, pub = pqc.new_keys(["Ed25519", "ML-DSA-65"])
    keys, pubs = pqc.private_keys(priv), pqc.public_keys(pub)
    key = backup.load_key(backup.new_key())
    out = backup.create(*live, tmp_path / "backups", key, signing_keys=keys)
    assert backup.check_bundle(out, pubs) == []
    assert backup.restore(out, tmp_path / "r1", key, pubs)["S1"]["ok"]
    other = backup.create(*live, tmp_path / "other", key)                       # made without the server's keys
    with pytest.raises(backup.BackupError, match="no archive signature"):
        backup.restore(other, tmp_path / "r2", key, pubs)
    other.replace(out)                                                          # swapped under the signed name
    with pytest.raises(backup.BackupError, match="differs"):
        backup.restore(out, tmp_path / "r3", key, pubs)
    _, stranger = pqc.new_keys(["Ed25519", "ML-DSA-65"])
    assert any("another key" in p for p in backup.check_bundle(
        backup.create(*live, tmp_path / "third", key, signing_keys=keys), pqc.public_keys(stranger)))
