"""Signed anchors of the ledger's hash chain (docs/security.md -> S2.2).

The hash chain (S0.4) shows that a row was changed, removed or slipped in. It cannot show that someone with
the whole file rebuilt every row and the chain from scratch. An anchor closes that gap: every few minutes the
chain head (the link after N rows) is signed with the server's Ed25519 key and appended to a store kept apart
from the ledger (in production: WORM storage, an object-lock bucket or Elia's RFC 3161 timestamping service).
Later, the ledger must still give the same link after the same N rows for every anchor. A rewritten history
gives another link, and the attacker cannot sign a new anchor without the private key.

  python -m core.anchor keygen                 # once: prints COPILOT_ANCHOR_KEY (secret) and COPILOT_ANCHOR_PUB
  python -m core.anchor stamp [S1 ...]         # sign the current heads (the API also does this every 5 minutes)
  python -m core.anchor verify S1 [...]        # check the ledger against every anchor (exit 1 on a problem)

Ed25519 today; the record carries `alg` so ML-DSA (FIPS 204) can be added next to it in phase 3 without
changing old anchors. Only the public key is needed to verify, so an auditor can check without the secret.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from core import seclog
from core.ledger import Ledger

ROOT = Path(__file__).resolve().parent.parent
KEY_ENV, PUB_ENV, DIR_ENV = "COPILOT_ANCHOR_KEY", "COPILOT_ANCHOR_PUB", "COPILOT_ANCHOR_DIR"
ALG = "Ed25519"


class AnchorError(Exception):
    pass


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _raw_pub(pub: Ed25519PublicKey) -> bytes:
    return pub.public_bytes(Encoding.Raw, PublicFormat.Raw)


def key_id(pub: Ed25519PublicKey) -> str:
    return hashlib.sha256(_raw_pub(pub)).hexdigest()[:16]


def new_keys() -> tuple[str, str]:
    """(private seed, public key), both base64."""
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    return _b64(seed), _b64(_raw_pub(k.public_key()))


def _decode(raw: str | None, env: str) -> bytes:
    if not raw:
        raise AnchorError(f"{env} is not set. Make keys with `python -m core.anchor keygen`.")
    try:
        b = base64.b64decode(raw, validate=True)
    except ValueError:
        raise AnchorError(f"{env} is not base64.") from None
    if len(b) != 32:
        raise AnchorError(f"{env} must be 32 bytes.")
    return b


def private_key(raw: str | None = None) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(_decode(raw if raw is not None else os.environ.get(KEY_ENV), KEY_ENV))


def public_key(raw: str | None = None) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(_decode(raw if raw is not None else os.environ.get(PUB_ENV), PUB_ENV))


def store_dir() -> Path:
    return Path(os.environ.get(DIR_ENV) or ROOT / "anchors")


def _store(scenario: str, where: Path) -> Path:
    return where / f"{scenario}.jsonl"


def _body(record: dict) -> bytes:
    unsigned = {k: v for k, v in record.items() if k != "sig"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")


def anchors(scenario: str, where: Path | None = None) -> list[dict]:
    p = _store(scenario, where or store_dir())
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def stamp(ledger_path: Path, scenario: str, key: Ed25519PrivateKey, where: Path | None = None,
          now: datetime | None = None) -> dict | None:
    """Sign the current head and append it. None when nothing changed since the last anchor."""
    where = where or store_dir()
    with Ledger(ledger_path) as led:
        rows, head = led.chain_rows(), led.head()
    last = anchors(scenario, where)
    if last and last[-1]["head"] == head and last[-1]["rows"] == rows:
        return None
    record = {"format": 1, "scenario": scenario, "rows": rows, "head": head, "alg": ALG,
              "key_id": key_id(key.public_key()),
              "at": (now or datetime.now(UTC)).isoformat(timespec="seconds")}
    record["sig"] = _b64(key.sign(_body(record)))
    where.mkdir(parents=True, exist_ok=True)
    with _store(scenario, where).open("a", encoding="utf-8") as f:          # append only
        f.write(json.dumps(record, sort_keys=True) + "\n")
    seclog.event("anchor_written", "info", scenario=scenario, rows=rows, head=head[:16])
    return record


def verify(ledger_path: Path, scenario: str, pub: Ed25519PublicKey, where: Path | None = None) -> tuple[bool, list[str], int]:
    """(ok, problems, anchors checked). The ledger's own chain first, then every anchor against it."""
    problems: list[str] = []
    recs = anchors(scenario, where)
    with Ledger(ledger_path) as led:
        ok, _, where_broken = led.verify()
        if not ok:
            problems.append(f"chain broken: {where_broken}")
        total = led.chain_rows()
        prev_rows, prev_at = -1, ""
        for i, r in enumerate(recs, 1):
            try:
                if r.get("key_id") != key_id(pub) or r.get("alg") != ALG:
                    raise InvalidSignature
                pub.verify(base64.b64decode(r["sig"]), _body(r))
            except (InvalidSignature, KeyError, ValueError):
                problems.append(f"anchor #{i}: signature not valid for this public key")
                continue
            if r["rows"] < prev_rows or r["at"] < prev_at:
                problems.append(f"anchor #{i}: out of order")
            prev_rows, prev_at = r["rows"], r["at"]
            if r["rows"] > total:
                problems.append(f"anchor #{i}: ledger has {total} rows, {r['rows']} were anchored (rows removed)")
            elif led.link_at(r["rows"]) != r["head"]:
                problems.append(f"anchor #{i}: history before {r['at']} was rewritten")
    if problems:
        seclog.event("anchor_mismatch", "alert", scenario=scenario, problems="; ".join(problems)[:300])
    return not problems, problems, len(recs)


def ledgers(runs_dir: Path, only: list[str] | None = None) -> list[tuple[str, Path]]:
    return [(p.parent.name, p) for p in sorted(runs_dir.glob("*/ledger.sqlite")) if not only or p.parent.name in only]


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    ap = argparse.ArgumentParser(description="Signed anchors of the ledger hash chain (S2.2).")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen", help="print a new key pair (private: COPILOT_ANCHOR_KEY, public: COPILOT_ANCHOR_PUB)")
    st = sub.add_parser("stamp", help="sign the current chain heads")
    st.add_argument("scenarios", nargs="*")
    ve = sub.add_parser("verify", help="check ledgers against their anchors")
    ve.add_argument("scenarios", nargs="*")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "keygen":
            seed, pub = new_keys()
            print(f"{KEY_ENV}={seed}\n{PUB_ENV}={pub}")
            return 0
        if a.cmd == "stamp":
            key = private_key()
            for s, p in ledgers(a.runs, a.scenarios):
                r = stamp(p, s, key)
                print(f"{s}: " + (f"anchored {r['rows']} rows, head {r['head'][:16]}" if r else "no change"))
            return 0
        pub, bad = public_key(), 0
        for s, p in ledgers(a.runs, a.scenarios):
            ok, problems, n = verify(p, s, pub)
            print(f"{s}: {'OK' if ok else 'BROKEN'} ({n} anchors)")
            for x in problems:
                print(f"  {x}")
            bad += not ok
        return 1 if bad else 0
    except AnchorError as e:
        print(f"anchor: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
