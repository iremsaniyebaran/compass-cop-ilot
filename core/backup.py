"""Encrypted backup and verified restore (docs/security.md -> S1.7).

Goal: if the COP-ilot machine dies during a crisis, another machine runs it again within 15 minutes, from
the backup and the extraction cache, with no internet.

  python -m core.backup keygen                      # once: prints a new key; put it in .env as COPILOT_BACKUP_KEY
  python -m core.backup create                      # ledgers, findings, security log, anchors, cache/ -> backups/*.cpb
  python -m core.backup restore backups/X.cpb --to restored/   # decrypt, check every file, verify every chain

- Each ledger is copied with SQLite's online backup (consistent while the API writes) and its hash chain is
  walked before it goes in; a broken chain is still saved (evidence) but marked, and logged as an alert.
- The bundle is AES-256-GCM encrypted (authenticated: a changed byte makes the restore fail). AES-256 stays
  strong against quantum computers. Key: COPILOT_BACKUP_KEY (base64, 32 bytes), never in a file in the repo.
- Signed (phase 3): with the server's signing keys (COPILOT_ANCHOR_KEY) the bundle gets `<file>.sig.json`, a hybrid
  signature (config/crypto.json `archives.suite`: Ed25519 + ML-DSA-65) over its SHA-256. Anyone with the public keys
  can check where a backup came from without the encryption key; with COPILOT_ANCHOR_PUB set, restore refuses a
  bundle whose signature is missing or wrong, before decrypting anything.
- Restore never writes over a live folder: it needs an empty or new target. It checks each file against the
  manifest's SHA-256 and walks each ledger's chain (core/ledger.py verify): exit 1 on any problem.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import dbcrypt, pqc, seclog
from core.ledger import Ledger

ROOT = Path(__file__).resolve().parent.parent
MAGIC = b"COPILOT-BACKUP-1\n"
KEY_ENV = "COPILOT_BACKUP_KEY"


class BackupError(Exception):
    pass


def new_key() -> str:
    return base64.b64encode(AESGCM.generate_key(bit_length=256)).decode("ascii")


def load_key(raw: str | None = None) -> bytes:
    raw = raw if raw is not None else os.environ.get(KEY_ENV)
    if not raw:
        raise BackupError(f"No backup key. Make one with `python -m core.backup keygen` and set {KEY_ENV}.")
    try:
        key = base64.b64decode(raw, validate=True)
    except ValueError:
        raise BackupError(f"{KEY_ENV} is not base64.") from None
    if len(key) != 32:
        raise BackupError(f"{KEY_ENV} must be 32 bytes (AES-256).")
    return key


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ledger_copy(path: Path) -> bytes:
    """A consistent copy of a live SQLite file (online backup API), as bytes. An encrypted ledger (S2.3) stays
    encrypted in the copy, with the same key."""
    key = dbcrypt.ledger_key()
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "copy.sqlite"
        src_db = dbcrypt.connect(path, key, readonly=True)
        dst_db = dbcrypt.connect(dst, key)
        try:
            src_db.backup(dst_db)
        finally:
            dst_db.close()
            src_db.close()
        return dst.read_bytes()


def _chain(data: bytes) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "check.sqlite"
        p.write_bytes(data)
        with Ledger(p) as led:
            ok, n, where = led.verify()
            return {"ok": ok, "rows": n, "head": led.head(), "broken_at": where}


def _archive_suite() -> list[str]:
    return list(pqc.profile()["archives"]["suite"])


def _sig_path(bundle: Path) -> Path:
    return bundle.with_name(bundle.name + ".sig.json")


def _sig_body(record: dict) -> bytes:
    return json.dumps({k: v for k, v in record.items() if k != "sigs"}, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def sign_bundle(bundle: Path, keys: dict) -> Path:
    """Write the hybrid archive signature next to the bundle."""
    suite = _archive_suite()
    record = {"format": 1, "file": bundle.name, "sha256": _sha(bundle.read_bytes()), "suite": suite,
              "key_ids": pqc.key_ids(keys, suite)}
    record["sigs"], _ = pqc.sign(keys, suite, _sig_body(record))
    out = _sig_path(bundle)
    out.write_text(json.dumps(record, indent=1), encoding="utf-8")
    return out


def check_bundle(bundle: Path, pubs: dict) -> list[str]:
    """Problems with the bundle's archive signature ([] = it came from the server and is unchanged)."""
    p = _sig_path(bundle)
    if not p.exists():
        return ["no archive signature (.sig.json)"]
    try:
        record = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return ["archive signature unreadable"]
    problems = []
    if record.get("sha256") != _sha(bundle.read_bytes()):
        problems.append("the bundle differs from the signed one")
    if record.get("suite") != _archive_suite():
        problems.append(f"signed with {record.get('suite')}, the policy asks for {_archive_suite()}")
    problems += pqc.verify(pubs, _archive_suite(), record.get("sigs", {}), record.get("key_ids", {}),
                           _sig_body(record))
    return problems


def create(runs_dir: Path, cache_dir: Path, out_dir: Path, key: bytes, now: datetime | None = None,
           anchors_dir: Path | None = None, signing_keys: dict | None = None) -> Path:
    files: dict[str, bytes] = {}
    ledgers: dict[str, dict] = {}
    for led_path in sorted(runs_dir.glob("*/ledger.sqlite")):
        scenario = led_path.parent.name
        data = _ledger_copy(led_path)
        ledgers[scenario] = _chain(data)
        if not ledgers[scenario]["ok"]:
            seclog.event("chain_broken", "alert", scenario=scenario, where=ledgers[scenario]["broken_at"],
                         during="backup")
        files[f"runs/{scenario}/ledger.sqlite"] = data
        findings = led_path.parent / "findings.json"
        if findings.exists():
            files[f"runs/{scenario}/findings.json"] = findings.read_bytes()
    security_log = runs_dir / "security.jsonl"
    if security_log.exists():                       # evidence for an incident (docs/incident-response.md)
        files["runs/security.jsonl"] = security_log.read_bytes()
    if anchors_dir and anchors_dir.exists():        # a second copy; the anchors' own store stays apart (S2.2)
        for f in sorted(anchors_dir.glob("*.jsonl")):
            files[f"anchors/{f.name}"] = f.read_bytes()
    if cache_dir.exists():
        for f in sorted(p for p in cache_dir.rglob("*") if p.is_file()):
            files[f"cache/{f.relative_to(cache_dir).as_posix()}"] = f.read_bytes()
    if not files:
        raise BackupError(f"Nothing to back up in {runs_dir} or {cache_dir}.")
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    manifest = {"format": 1, "created_at": stamp, "ledgers": ledgers,
                "files": {name: _sha(data) for name, data in files.items()}}
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in [("manifest.json", json.dumps(manifest, indent=1).encode("utf-8")), *files.items()]:
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), 0, 0o600
            tar.addfile(info, io.BytesIO(data))
    nonce = os.urandom(12)
    sealed = MAGIC + nonce + AESGCM(key).encrypt(nonce, buf.getvalue(), MAGIC)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"copilot-{stamp}.cpb"
    out.write_bytes(sealed)
    if signing_keys:
        sign_bundle(out, signing_keys)
    seclog.event("backup_created", "info", file=out.name, ledgers=len(ledgers), files=len(files),
                 signed=bool(signing_keys))
    return out


def restore(bundle: Path, target: Path, key: bytes, pubs: dict | None = None) -> dict:
    """Decrypt, check, write to `target` (empty or new). Returns the manifest's ledger part, re-verified.
    With `pubs` (the server's public keys) the archive signature must hold first."""
    if target.exists() and any(target.iterdir()):
        raise BackupError(f"{target} is not empty: restore into a new folder, then move it in place.")
    if pubs is not None:
        problems = check_bundle(bundle, pubs)
        if problems:
            seclog.event("backup_rejected", "alert", file=bundle.name, reason="; ".join(problems)[:300])
            raise BackupError("The backup's signature does not hold: " + "; ".join(problems))
    raw = bundle.read_bytes()
    if not raw.startswith(MAGIC):
        raise BackupError("Not a COP-ilot backup.")
    nonce, sealed = raw[len(MAGIC):len(MAGIC) + 12], raw[len(MAGIC) + 12:]
    try:
        plain = AESGCM(key).decrypt(nonce, sealed, MAGIC)
    except InvalidTag:
        seclog.event("backup_rejected", "alert", file=bundle.name, reason="wrong key or changed bytes")
        raise BackupError("The backup could not be decrypted: wrong key, or the file was changed.") from None
    with tarfile.open(fileobj=io.BytesIO(plain), mode="r:gz") as tar:
        members = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
    manifest = json.loads(members.pop("manifest.json"))
    problems = []
    for name, digest in manifest["files"].items():
        data = members.get(name)
        if data is None or _sha(data) != digest:
            problems.append(f"{name}: missing or changed")
        elif ".." in Path(name).parts or Path(name).is_absolute():
            problems.append(f"{name}: unsafe path")
    extra = set(members) - set(manifest["files"])
    problems += [f"{name}: not in the manifest" for name in sorted(extra)]
    checked = {}
    for name, data in members.items():
        if name.endswith("ledger.sqlite"):
            scenario = Path(name).parent.name
            checked[scenario] = _chain(data)
            if not checked[scenario]["ok"]:
                problems.append(f"{name}: chain broken at {checked[scenario]['broken_at']}")
    if problems:
        seclog.event("backup_rejected", "alert", file=bundle.name, reason="; ".join(problems)[:300])
        raise BackupError("The backup did not pass its checks:\n  " + "\n  ".join(problems))
    for name, data in members.items():
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    seclog.event("backup_restored", "info", file=bundle.name, ledgers=len(checked))
    return checked


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    ap = argparse.ArgumentParser(description="Encrypted COP-ilot backup and verified restore (S1.7).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen", help="print a new AES-256 key (put it in .env as COPILOT_BACKUP_KEY)")
    c = sub.add_parser("create", help="back up runs/ ledgers and findings, and cache/")
    c.add_argument("--runs", type=Path, default=ROOT / "runs")
    c.add_argument("--cache", type=Path, default=ROOT / "cache")
    c.add_argument("--out", type=Path, default=ROOT / "backups")
    c.add_argument("--anchors", type=Path, default=ROOT / "anchors")
    r = sub.add_parser("restore", help="decrypt, check and write a backup into an empty folder")
    r.add_argument("bundle", type=Path)
    r.add_argument("--to", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "keygen":
            print(new_key())
            return 0
        if a.cmd == "create":
            signing = pqc.private_keys(os.environ["COPILOT_ANCHOR_KEY"]) if os.environ.get("COPILOT_ANCHOR_KEY") else None
            out = create(a.runs, a.cache, a.out, load_key(), anchors_dir=a.anchors, signing_keys=signing)
            print(f"backup written: {out}")
            return 0
        pubs = pqc.public_keys(os.environ["COPILOT_ANCHOR_PUB"]) if os.environ.get("COPILOT_ANCHOR_PUB") else None
        ledgers = restore(a.bundle, a.to, load_key(), pubs)
        for s, v in sorted(ledgers.items()):
            print(f"{s}: chain OK, {v['rows']} rows, head {v['head'][:16]}")
        print(f"restored into {a.to}; move runs/ and cache/ from there into place, then start the API")
        return 0
    except (BackupError, pqc.SigningKeyError) as e:
        print(f"backup: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
