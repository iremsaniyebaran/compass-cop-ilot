"""Append-only SQLite ledger, one file per scenario: runs/<S>/ledger.sqlite (feature 05).

The migration is copied verbatim from memory-bank/databaseSchema.md. Rows are never updated or deleted
(triggers refuse it); a correction is a new row. Writing the same id twice is ignored (INSERT OR IGNORE),
so re-running the pipeline is safe. To rebuild, delete the file, not rows.

Hash chain (docs/security.md -> S0.4): the triggers only stop the app; someone with the file can drop them.
So every row written through this class also gets a row in `chain`: row_hash = SHA-256 of the row, link =
SHA-256(previous link + row_hash). `verify()` (or `python -m core.ledger verify <file>`) walks the chain and
finds a changed, removed or slipped-in row. Rows already in a ledger made before the chain existed are sealed
once, when the chain table is created. Limit: whoever can rewrite the file can also rebuild a whole new chain;
anchoring the head outside the machine is phase 2 (S2.2). `head()` gives the value to note down.

Encrypted at rest (S2.3): with COPILOT_LEDGER_KEY set the file is a SQLCipher database (core/dbcrypt.py).
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Self

from core import dbcrypt
from core.schema import Claim, Decision, Message, Question

MIGRATION = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS messages (
  id          TEXT PRIMARY KEY,
  scenario    TEXT NOT NULL,
  channel     TEXT NOT NULL,
  sent_at     TEXT NOT NULL,
  sender_cell TEXT,
  source_class TEXT,
  outbound    INTEGER NOT NULL DEFAULT 0 CHECK (outbound IN (0, 1)),
  json        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_messages_sent ON messages (scenario, sent_at);

CREATE TABLE IF NOT EXISTS claims (
  id          TEXT PRIMARY KEY,
  message_id  TEXT NOT NULL REFERENCES messages (id),
  asset_id    TEXT,
  attribute   TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  json        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_claims_asset ON claims (asset_id, attribute, recorded_at);

CREATE TABLE IF NOT EXISTS decisions (
  id          TEXT PRIMARY KEY,
  message_id  TEXT NOT NULL REFERENCES messages (id),
  owner_cell  TEXT NOT NULL,
  json        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS questions (
  id          TEXT PRIMARY KEY,
  message_id  TEXT NOT NULL REFERENCES messages (id),
  json        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  scenario    TEXT NOT NULL,
  kind        TEXT NOT NULL CHECK (kind IN ('approve_draft','edit_draft','reject_draft','confirm_step','add_step','approve_step','set_eta','open_incident')),
  target_id   TEXT NOT NULL,
  actor_name  TEXT NOT NULL,
  actor_cell  TEXT NOT NULL,
  actor_level INTEGER NOT NULL CHECK (actor_level BETWEEN 1 AND 3),
  at          TEXT NOT NULL,
  payload     TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_approvals_target ON approvals (scenario, target_id, at);

CREATE TABLE IF NOT EXISTS heartbeats (
  source      TEXT NOT NULL,
  scenario    TEXT NOT NULL,
  at          TEXT NOT NULL,
  PRIMARY KEY (scenario, source, at)
);

CREATE TABLE IF NOT EXISTS signatures (
  approval_id        INTEGER PRIMARY KEY REFERENCES approvals (id),
  credential_id      TEXT NOT NULL,
  public_key         TEXT NOT NULL,
  alg                INTEGER NOT NULL,
  action_json        TEXT NOT NULL,
  nonce              TEXT NOT NULL,
  client_data        TEXT NOT NULL,
  authenticator_data TEXT NOT NULL,
  signature          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tombstones (
  tbl           TEXT NOT NULL,
  row_id        TEXT NOT NULL,
  original_hash TEXT NOT NULL,
  redacted_hash TEXT NOT NULL,
  reason        TEXT NOT NULL,
  by_role       TEXT NOT NULL,
  at            TEXT NOT NULL,
  PRIMARY KEY (tbl, row_id)
);

CREATE TABLE IF NOT EXISTS chain (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  tbl         TEXT NOT NULL,
  row_key     TEXT NOT NULL,
  row_hash    TEXT NOT NULL,
  link        TEXT NOT NULL,
  UNIQUE (tbl, row_key)
);

CREATE TRIGGER IF NOT EXISTS messages_no_update  BEFORE UPDATE ON messages  WHEN NOT EXISTS (SELECT 1 FROM tombstones WHERE tbl = 'messages' AND row_id = OLD.id) BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS signatures_no_update BEFORE UPDATE ON signatures BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS signatures_no_delete BEFORE DELETE ON signatures BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS tombstones_no_update BEFORE UPDATE ON tombstones BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS tombstones_no_delete BEFORE DELETE ON tombstones BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS messages_no_delete  BEFORE DELETE ON messages  BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS claims_no_update    BEFORE UPDATE ON claims    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS claims_no_delete    BEFORE DELETE ON claims    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS questions_no_update BEFORE UPDATE ON questions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS questions_no_delete BEFORE DELETE ON questions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS approvals_no_update BEFORE UPDATE ON approvals BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS approvals_no_delete BEFORE DELETE ON approvals BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS heartbeats_no_update BEFORE UPDATE ON heartbeats BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS heartbeats_no_delete BEFORE DELETE ON heartbeats BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS chain_no_update     BEFORE UPDATE ON chain     BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS chain_no_delete     BEFORE DELETE ON chain     BEGIN SELECT RAISE(ABORT, 'append-only'); END;
"""

# chained tables and the column(s) that name a row (never the rowid: VACUUM may renumber it)
KEYS = {"messages": ("id",), "claims": ("id",), "decisions": ("id",), "questions": ("id",), "approvals": ("id",),
        "heartbeats": ("scenario", "source", "at"), "tombstones": ("tbl", "row_id"), "signatures": ("approval_id",)}
REDACTED = "[removed under the retention policy]"
GENESIS = "0" * 64


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Ledger:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = dbcrypt.connect(path, dbcrypt.ledger_key())
        had_chain = self.db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'chain'").fetchone()
        self._upgrade_retention()
        self.db.executescript(MIGRATION)
        self._upgrade_approvals()
        if not had_chain:
            self._seal_existing()

    def _upgrade_retention(self) -> None:
        """A ledger made before retention (S2.5): its message trigger refused every UPDATE. The new one allows the
        one redaction a tombstone announces; MIGRATION then creates it (and the tombstones table)."""
        row = self.db.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND name = 'messages_no_update'"
                              ).fetchone()
        if row is not None and "tombstones" not in row[0]:
            self.db.execute("DROP TRIGGER messages_no_update")
            self.db.commit()

    def _upgrade_approvals(self) -> None:
        """A ledger made before 'set_eta' / 'open_incident' existed: rebuild the approvals table with the new
        CHECK and copy every row (ids kept). Rows are moved, never changed; the triggers come back with it."""
        row = self.db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'approvals'").fetchone()
        if row is None or "open_incident" in row[0]:
            return
        self.db.executescript("""
            BEGIN;
            DROP TRIGGER IF EXISTS approvals_no_update;
            DROP TRIGGER IF EXISTS approvals_no_delete;
            DROP INDEX IF EXISTS ix_approvals_target;
            ALTER TABLE approvals RENAME TO approvals_v1;
            COMMIT;
        """)
        self.db.executescript(MIGRATION)
        self.db.execute("INSERT INTO approvals SELECT * FROM approvals_v1")
        self.db.execute("DROP TABLE approvals_v1")
        self.db.commit()

    # ---------------------------------------------------------------- hash chain (S0.4)

    def _row(self, tbl: str, key: tuple) -> tuple | None:
        where = " AND ".join(f"{c} = ?" for c in KEYS[tbl])
        return self.db.execute(f"SELECT * FROM {tbl} WHERE {where}", key).fetchone()

    @staticmethod
    def _key_text(key: tuple) -> str:
        return json.dumps(list(key), ensure_ascii=False)

    def head(self) -> str:
        row = self.db.execute("SELECT link FROM chain ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else GENESIS

    def chain_rows(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM chain").fetchone()[0]

    def link_at(self, n: int) -> str | None:
        """The chain head as it was after the first n rows (GENESIS for 0); None if the chain is shorter.
        An anchor (core/anchor.py) signed this value: a rewritten history gives another one."""
        if n == 0:
            return GENESIS
        row = self.db.execute("SELECT link FROM chain ORDER BY seq LIMIT 1 OFFSET ?", (n - 1,)).fetchone()
        return row[0] if row else None

    def _link(self, tbl: str, key: tuple) -> None:
        """Chain one row just written (same transaction as the insert)."""
        row = self._row(tbl, key)
        row_hash = _sha(json.dumps([tbl, *row], ensure_ascii=False, default=str))
        self.db.execute("INSERT INTO chain (tbl, row_key, row_hash, link) VALUES (?, ?, ?, ?)",
                        (tbl, self._key_text(key), row_hash, _sha(self.head() + row_hash)))

    def _seal_existing(self) -> None:
        """A ledger made before the chain: its rows are chained once, in a fixed order."""
        for tbl, cols in KEYS.items():
            for key in self.db.execute(f"SELECT {', '.join(cols)} FROM {tbl} ORDER BY {', '.join(cols)}").fetchall():
                self._link(tbl, tuple(key))
        self.db.commit()

    def _insert(self, tbl: str, sql: str, rows: Iterable[tuple], key_of) -> None:
        """INSERT OR IGNORE row by row: only a row that was really written is chained."""
        for values in rows:
            if self.db.execute(sql, values).rowcount:
                self._link(tbl, key_of(values))
        self.db.commit()

    def verify(self) -> tuple[bool, int, str | None]:
        """(ok, rows checked, first problem). Recomputes every link and row hash; every row must be chained."""
        prev, seen, n = GENESIS, set(), 0
        for seq, tbl, key_text, row_hash, link in self.db.execute(
                "SELECT seq, tbl, row_key, row_hash, link FROM chain ORDER BY seq").fetchall():
            n += 1
            if tbl not in KEYS:
                return False, n, f"chain#{seq}: unknown table {tbl}"
            if link != _sha(prev + row_hash):
                return False, n, f"chain#{seq}: link broken"
            key = tuple(json.loads(key_text))
            row = self._row(tbl, key)
            if row is None:
                return False, n, f"{tbl} {key_text}: row removed"
            now = _sha(json.dumps([tbl, *row], ensure_ascii=False, default=str))
            stone = self._tombstone(tbl, key)
            if stone is not None:        # redacted under the retention policy (S2.5): announced, then exactly this
                if stone[0] != row_hash or stone[1] != now:
                    return False, n, f"{tbl} {key_text}: redacted row changed"
            elif now != row_hash:
                return False, n, f"{tbl} {key_text}: row changed"
            seen.add((tbl, key_text))
            prev = link
        for tbl, cols in KEYS.items():
            for key in self.db.execute(f"SELECT {', '.join(cols)} FROM {tbl}"):
                if (tbl, self._key_text(tuple(key))) not in seen:
                    return False, n, f"{tbl} {self._key_text(tuple(key))}: row not in the chain"
        return True, n, None

    # ---------------------------------------------------------------- signed approvals (S2.1)

    SIGNATURE_COLS = ("approval_id", "credential_id", "public_key", "alg", "action_json", "nonce", "client_data",
                      "authenticator_data", "signature")

    def add_signature(self, approval_id: int, **evidence) -> None:
        """The passkey signature behind one approval (core/passkeys.py); chained like every row."""
        values = (approval_id, *(evidence[c] for c in self.SIGNATURE_COLS[1:]))
        self.db.execute(f"INSERT INTO signatures VALUES ({', '.join('?' * len(values))})", values)
        self._link("signatures", (approval_id,))
        self.db.commit()

    def signatures(self) -> list[dict]:
        return [dict(zip(self.SIGNATURE_COLS, r, strict=True))
                for r in self.db.execute(f"SELECT {', '.join(self.SIGNATURE_COLS)} FROM signatures ORDER BY approval_id")]

    def approval(self, approval_id: int) -> dict | None:
        rows = [r for r in self.db.execute("SELECT scenario FROM approvals WHERE id = ?", (approval_id,))]
        if not rows:
            return None
        return next((a for a in self.approvals(rows[0][0]) if a["id"] == approval_id), None)

    # ---------------------------------------------------------------- retention (S2.5)

    def _tombstone(self, tbl: str, key: tuple) -> tuple[str, str] | None:
        if len(key) != 1:
            return None
        return self.db.execute("SELECT original_hash, redacted_hash FROM tombstones WHERE tbl = ? AND row_id = ?",
                               (tbl, str(key[0]))).fetchone()

    def redact_messages(self, ids: Iterable[str], reason: str, by_role: str, at: str) -> int:
        """Remove the raw content of these messages (text, sender, recipients, conversation); keep id, time, channel,
        cell and source class so claims, decisions and approvals still point somewhere. First a tombstone (chained)
        names the original row's hash and the redacted row's hash, then the row is redacted: the chain stays
        whole and verify() checks the row is exactly what the tombstone announced. Returns how many were redacted."""
        done = 0
        for mid in ids:
            row = self._row("messages", (mid,))
            if row is None or self._tombstone("messages", (mid,)) is not None:
                continue
            chained = self.db.execute("SELECT row_hash FROM chain WHERE tbl = 'messages' AND row_key = ?",
                                      (self._key_text((mid,)),)).fetchone()
            if chained is None:
                continue
            m = Message.model_validate_json(row[-1])
            redacted = m.model_copy(update={"text": REDACTED, "sender": "[removed]", "recipients": [],
                                            "conversation": None}).model_dump_json()
            new_hash = _sha(json.dumps(["messages", *row[:-1], redacted], ensure_ascii=False, default=str))
            self.db.execute("INSERT INTO tombstones VALUES (?, ?, ?, ?, ?, ?, ?)",
                            ("messages", mid, chained[0], new_hash, reason, by_role, at))
            self._link("tombstones", ("messages", mid))
            self.db.execute("UPDATE messages SET json = ? WHERE id = ?", (redacted, mid))
            done += 1
        self.db.commit()
        return done

    def tombstones(self) -> list[dict]:
        cols = ("tbl", "row_id", "original_hash", "redacted_hash", "reason", "by_role", "at")
        return [dict(zip(cols, r, strict=True)) for r in self.db.execute(f"SELECT {', '.join(cols)} FROM tombstones")]

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------- write (insert only)

    def add_messages(self, messages: Iterable[Message]) -> None:
        self._insert(
            "messages",
            "INSERT OR IGNORE INTO messages (id, scenario, channel, sent_at, sender_cell, source_class, outbound, json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ((m.id, m.scenario, m.channel.value, m.sent_at.isoformat(), m.sender_cell,
              m.source_class.value if m.source_class else None, int(m.outbound), m.model_dump_json())
             for m in messages),
            lambda v: (v[0],),
        )

    def add_claims(self, claims: Iterable[Claim]) -> None:
        self._insert(
            "claims",
            "INSERT OR IGNORE INTO claims (id, message_id, asset_id, attribute, recorded_at, json) VALUES (?, ?, ?, ?, ?, ?)",
            ((c.id, c.message_id, c.asset_id, c.attribute, c.recorded_at.isoformat(), c.model_dump_json())
             for c in claims),
            lambda v: (v[0],),
        )

    def add_decisions(self, decisions: Iterable[Decision]) -> None:
        self._insert(
            "decisions",
            "INSERT OR IGNORE INTO decisions (id, message_id, owner_cell, json) VALUES (?, ?, ?, ?)",
            ((d.id, d.message_id, d.owner_cell, d.model_dump_json()) for d in decisions),
            lambda v: (v[0],),
        )

    def add_questions(self, questions: Iterable[tuple[str, Question]]) -> None:
        """(message_id, question) pairs: a Question itself does not carry its message id."""
        self._insert(
            "questions",
            "INSERT OR IGNORE INTO questions (id, message_id, json) VALUES (?, ?, ?)",
            ((q.id, mid, q.model_dump_json()) for mid, q in questions),
            lambda v: (v[0],),
        )

    def add_approval(self, scenario: str, kind: str, target_id: str, actor_name: str, actor_cell: str,
                     actor_level: int, at: str, payload: str = "{}") -> int:
        cur = self.db.execute(
            "INSERT INTO approvals (scenario, kind, target_id, actor_name, actor_cell, actor_level, at, payload)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (scenario, kind, target_id, actor_name, actor_cell, actor_level, at, payload),
        )
        self._link("approvals", (cur.lastrowid,))
        self.db.commit()
        return int(cur.lastrowid)

    def approvals(self, scenario: str) -> list[dict]:
        cols = ("id", "scenario", "kind", "target_id", "actor_name", "actor_cell", "actor_level", "at", "payload")
        rows = self.db.execute(f"SELECT {', '.join(cols)} FROM approvals WHERE scenario = ? ORDER BY at, id",
                               (scenario,))
        return [dict(zip(cols, r, strict=True)) for r in rows]

    # ---------------------------------------------------------------- read

    def messages(self, scenario: str) -> list[Message]:
        rows = self.db.execute("SELECT json FROM messages WHERE scenario = ? ORDER BY sent_at, id", (scenario,))
        return [Message.model_validate_json(r[0]) for r in rows]

    def claims(self) -> list[Claim]:
        rows = self.db.execute("SELECT json FROM claims ORDER BY recorded_at, id")
        return [Claim.model_validate_json(r[0]) for r in rows]

    def decisions(self) -> list[Decision]:
        return [Decision.model_validate_json(r[0]) for r in self.db.execute("SELECT json FROM decisions ORDER BY id")]

    def questions(self) -> list[Question]:
        return [Question.model_validate_json(r[0]) for r in self.db.execute("SELECT json FROM questions ORDER BY id")]


def main(argv: list[str]) -> int:
    """python -m core.ledger verify runs/S1/ledger.sqlite [...]: exit 1 if any ledger is broken.
    python -m core.ledger keygen | encrypt <ledger.sqlite> [...]: encryption at rest (S2.3)."""
    from dotenv import load_dotenv

    load_dotenv()
    if argv[:1] == ["keygen"]:
        print(f"{dbcrypt.KEY_ENV}={dbcrypt.new_key()}")
        return 0
    if argv[:1] == ["encrypt"] and len(argv) > 1:
        try:
            key = dbcrypt.ledger_key()
            if key is None:
                raise dbcrypt.LedgerKeyError(f"Set {dbcrypt.KEY_ENV} first (python -m core.ledger keygen).")
            for path in argv[1:]:
                dbcrypt.encrypt_file(Path(path), key)
                with Ledger(path) as led:
                    ok, n, _ = led.verify()
                print(f"{path}: encrypted, chain {'OK' if ok else 'BROKEN'} {n} rows")
        except dbcrypt.LedgerKeyError as e:
            print(f"ledger: {e}", file=sys.stderr)
            return 1
        return 0
    if len(argv) < 2 or argv[0] != "verify":
        print("usage: python -m core.ledger verify|encrypt <ledger.sqlite> [...]  |  python -m core.ledger keygen")
        return 2
    bad = 0
    for path in argv[1:]:
        if not Path(path).exists():
            print(f"{path}: not found")
            bad += 1
            continue
        with Ledger(path) as led:
            ok, n, where = led.verify()
            print(f"{path}: OK {n} rows, head {led.head()[:16]}" if ok else f"{path}: BROKEN at {where}")
        bad += not ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
