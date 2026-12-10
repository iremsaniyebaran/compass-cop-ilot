"""Retention: raw messages removed with a chained tombstone (docs/security.md -> S2.5). Own fixture ledger."""

import hashlib
import sqlite3
from datetime import UTC, datetime

import pytest

from core import anchor, retention, seclog
from core.ledger import REDACTED, Ledger
from tests.test_security import _ledger

LATER = datetime(2027, 6, 1, tzinfo=UTC)            # months after the fixture crisis (19 Jan 2027)


@pytest.fixture
def ledger(tmp_path):
    path = tmp_path / "runs" / "S1" / "ledger.sqlite"
    _ledger(path).close()
    return path


def test_purge_redacts_raw_messages_and_keeps_the_record(ledger, tmp_path, _security_log):
    seed, pub = anchor.new_keys()
    anchor.stamp(ledger, "S1", anchor.private_key(seed), tmp_path / "anchors")
    with Ledger(ledger) as led:
        before = {m.id: m for m in led.messages("S1")}
        claims_before = led.claims()
    cache = tmp_path / "cache"
    (cache / "S1").mkdir(parents=True)
    some = next(iter(before))
    (cache / "S1" / f"{hashlib.sha256(some.encode()).hexdigest()[:16]}_abc.json").write_text("{}", encoding="utf-8")

    n, cached = retention.purge(ledger, "S1", 90, "Main crisis room", "test: DPO ref 0", cache, now=LATER)
    assert n == len(before) and cached == 1
    with Ledger(ledger) as led:
        after = {m.id: m for m in led.messages("S1")}
        assert all(m.text == REDACTED and m.sender == "[removed]" and m.recipients == [] for m in after.values())
        assert all((a.sent_at, a.channel, a.sender_cell) == (before[i].sent_at, before[i].channel, before[i].sender_cell)
                   for i, a in after.items())
        assert led.claims() == claims_before and len(led.approvals("S1")) == 1     # the record stays
        assert led.verify()[0] and len(led.tombstones()) == n
        assert all(t["reason"] == "test: DPO ref 0" and t["by_role"] == "Main crisis room" for t in led.tombstones())
    assert anchor.verify(ledger, "S1", anchor.public_key(pub), tmp_path / "anchors")[0]   # old anchors still hold
    assert retention.purge(ledger, "S1", 90, "Main crisis room", "again", now=LATER)[0] == 0
    assert any(e["event"] == "retention_purge" for e in seclog.read(_security_log))


def test_only_messages_older_than_the_period(ledger):
    with Ledger(ledger) as led:
        assert retention.due(led, "S1", 90, datetime(2027, 1, 20, tzinfo=UTC)) == []       # one day later: keep
        assert len(retention.due(led, "S1", 90, LATER)) > 0


def test_an_update_without_a_tombstone_is_still_refused_and_a_changed_redaction_is_found(ledger):
    with Ledger(ledger) as led:
        mid = led.messages("S1")[0].id
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            led.db.execute("UPDATE messages SET json = '{}' WHERE id = ?", (mid,))
        led.redact_messages([mid], "test", "Main crisis room", "2027-06-01T00:00:00+00:00")
        led.db.execute("UPDATE messages SET json = replace(json, ?, 'something else') WHERE id = ?", (REDACTED, mid))
        led.db.commit()
        ok, _, where = led.verify()
    assert not ok and "redacted row changed" in where


def test_a_forged_tombstone_does_not_hide_a_change(ledger):
    """Someone with the file adds a tombstone by hand to excuse an edit: its hashes don't match the chain."""
    db = sqlite3.connect(ledger)
    mid = db.execute("SELECT id FROM messages LIMIT 1").fetchone()[0]
    db.execute("INSERT INTO tombstones VALUES ('messages', ?, 'x', 'y', 'forged', 'nobody', 'now')", (mid,))
    db.execute("UPDATE messages SET json = replace(json, 'earthed', 'not earthed') WHERE id = ?", (mid,))
    db.commit()
    db.close()
    with Ledger(ledger) as led:
        ok, _, where = led.verify()
    assert not ok and "redacted row changed" in where


def test_an_old_ledger_gets_the_new_trigger(tmp_path):
    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE messages (id TEXT PRIMARY KEY, scenario TEXT NOT NULL, channel TEXT NOT NULL, "
               "sent_at TEXT NOT NULL, sender_cell TEXT, source_class TEXT, outbound INTEGER NOT NULL DEFAULT 0, "
               "json TEXT NOT NULL)")
    db.execute("CREATE TRIGGER messages_no_update BEFORE UPDATE ON messages BEGIN SELECT RAISE(ABORT, 'append-only'); END")
    db.commit()
    db.close()
    with Ledger(path) as led:
        sql = led.db.execute("SELECT sql FROM sqlite_master WHERE name = 'messages_no_update'").fetchone()[0]
    assert "tombstones" in sql


def test_cli_needs_a_period_and_a_yes(ledger, tmp_path, capsys):
    runs = str(tmp_path / "runs")
    assert retention.configured_days() is None                            # the DPO has not set it yet
    assert retention.main(["plan", "S1", "--runs", runs]) == 1
    assert "No retention period" in capsys.readouterr().err
    assert retention.main(["plan", "S1", "--runs", runs, "--days", "0"]) == 0
    assert retention.main(["purge", "S1", "--runs", runs, "--days", "0", "--by", "x", "--reason", "y"]) == 1
    assert "--yes" in capsys.readouterr().err
    assert retention.main(["purge", "S1", "--runs", runs, "--days", "0", "--by", " ", "--reason", "y", "--yes"]) == 1
