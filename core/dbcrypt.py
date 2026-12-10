"""The ledger encrypted at rest with SQLCipher (docs/security.md -> S2.3).

With COPILOT_LEDGER_KEY set (base64, 32 bytes), every ledger file is a SQLCipher database: AES-256 pages with an
HMAC per page, so a stolen disk or a copied file shows nothing and a changed byte is refused. AES-256 stays strong
against quantum computers. Without the key everything is plain SQLite, as before (demo, tests).

The key comes from the environment, which in production is filled from Elia's key vault or HSM, never from a file
in the repository. Disk encryption (BitLocker / LUKS) on the host comes on top.

  python -m core.ledger keygen                 # prints a new COPILOT_LEDGER_KEY
  python -m core.ledger encrypt runs/S1/ledger.sqlite   # turn an existing plain ledger into an encrypted one
"""

from __future__ import annotations

import base64
import os
import secrets
import sqlite3
from pathlib import Path

KEY_ENV = "COPILOT_LEDGER_KEY"
PLAIN_HEADER = b"SQLite format 3\x00"


class LedgerKeyError(Exception):
    pass


def new_key() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode("ascii")


def ledger_key(raw: str | None = None) -> bytes | None:
    raw = raw if raw is not None else os.environ.get(KEY_ENV)
    if not raw:
        return None
    try:
        key = base64.b64decode(raw, validate=True)
    except ValueError:
        raise LedgerKeyError(f"{KEY_ENV} is not base64.") from None
    if len(key) != 32:
        raise LedgerKeyError(f"{KEY_ENV} must be 32 bytes (AES-256).")
    return key


def is_plain(path: Path) -> bool:
    """A plain SQLite file starts with its magic header; an encrypted one looks random."""
    with open(path, "rb") as f:
        return f.read(16) == PLAIN_HEADER


def _pragma_key(key: bytes) -> str:
    return f"PRAGMA key = \"x'{key.hex()}'\""


def connect(path: Path | str, key: bytes | None = None, readonly: bool = False):
    """A DB-API connection: SQLCipher with a key, the standard sqlite3 without one. Refuses a mismatch
    (an encrypted file without the key, a plain file with it) with a clear message."""
    p = Path(path)
    exists = str(path) != ":memory:" and p.exists() and p.stat().st_size > 0
    if key is None:
        if exists and not is_plain(p):
            raise LedgerKeyError(f"{p} is encrypted: set {KEY_ENV}.")
        if readonly:
            return sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        return sqlite3.connect(str(path))
    if exists and is_plain(p):
        raise LedgerKeyError(f"{p} is not encrypted. Encrypt it first: python -m core.ledger encrypt {p}")
    import sqlcipher3  # imported only when encryption is on

    db = sqlcipher3.connect(f"file:{p.as_posix()}?mode=ro", uri=True) if readonly else sqlcipher3.connect(str(path))
    db.execute(_pragma_key(key))
    try:
        db.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlcipher3.DatabaseError:
        db.close()
        raise LedgerKeyError(f"{p}: wrong {KEY_ENV}, or the file was changed.") from None
    return db


def encrypt_file(path: Path, key: bytes) -> None:
    """Plain ledger -> encrypted ledger in place (via a copy; the plain file is removed only after success)."""
    import sqlcipher3

    if not is_plain(path):
        raise LedgerKeyError(f"{path} is already encrypted.")
    plain = sqlite3.connect(str(path))
    plain.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    plain.close()
    tmp = path.with_suffix(".enc-tmp")
    tmp.unlink(missing_ok=True)
    db = sqlcipher3.connect(str(path))
    try:
        db.execute(f"ATTACH DATABASE ? AS enc KEY \"x'{key.hex()}'\"", (str(tmp),))
        db.execute("SELECT sqlcipher_export('enc')")
        db.execute("DETACH DATABASE enc")
    finally:
        db.close()
    for extra in (path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        extra.unlink(missing_ok=True)
    os.replace(tmp, path)
