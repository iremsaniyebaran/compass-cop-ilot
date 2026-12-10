"""Append-only SQLite ledger, one file per scenario: runs/<S>/ledger.sqlite (feature 05).

The migration is copied verbatim from memory-bank/databaseSchema.md. Rows are never updated or deleted
(triggers refuse it); a correction is a new row. Writing the same id twice is ignored (INSERT OR IGNORE),
so re-running the pipeline is safe. To rebuild, delete the file, not rows.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Self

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

CREATE TRIGGER IF NOT EXISTS messages_no_update  BEFORE UPDATE ON messages  BEGIN SELECT RAISE(ABORT, 'append-only'); END;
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
"""


class Ledger:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(MIGRATION)
        self._upgrade_approvals()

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

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------- write (insert only)

    def add_messages(self, messages: Iterable[Message]) -> None:
        self.db.executemany(
            "INSERT OR IGNORE INTO messages (id, scenario, channel, sent_at, sender_cell, source_class, outbound, json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(m.id, m.scenario, m.channel.value, m.sent_at.isoformat(), m.sender_cell,
              m.source_class.value if m.source_class else None, int(m.outbound), m.model_dump_json())
             for m in messages],
        )
        self.db.commit()

    def add_claims(self, claims: Iterable[Claim]) -> None:
        self.db.executemany(
            "INSERT OR IGNORE INTO claims (id, message_id, asset_id, attribute, recorded_at, json) VALUES (?, ?, ?, ?, ?, ?)",
            [(c.id, c.message_id, c.asset_id, c.attribute, c.recorded_at.isoformat(), c.model_dump_json())
             for c in claims],
        )
        self.db.commit()

    def add_decisions(self, decisions: Iterable[Decision]) -> None:
        self.db.executemany(
            "INSERT OR IGNORE INTO decisions (id, message_id, owner_cell, json) VALUES (?, ?, ?, ?)",
            [(d.id, d.message_id, d.owner_cell, d.model_dump_json()) for d in decisions],
        )
        self.db.commit()

    def add_questions(self, questions: Iterable[tuple[str, Question]]) -> None:
        """(message_id, question) pairs: a Question itself does not carry its message id."""
        self.db.executemany(
            "INSERT OR IGNORE INTO questions (id, message_id, json) VALUES (?, ?, ?)",
            [(q.id, mid, q.model_dump_json()) for mid, q in questions],
        )
        self.db.commit()

    def add_approval(self, scenario: str, kind: str, target_id: str, actor_name: str, actor_cell: str,
                     actor_level: int, at: str, payload: str = "{}") -> int:
        cur = self.db.execute(
            "INSERT INTO approvals (scenario, kind, target_id, actor_name, actor_cell, actor_level, at, payload)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (scenario, kind, target_id, actor_name, actor_cell, actor_level, at, payload),
        )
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
