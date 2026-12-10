"""Signed anchors of the ledger's hash chain (docs/security.md -> S2.2).

The hash chain (S0.4) shows that a row was changed, removed or slipped in. It cannot show that someone with
the whole file rebuilt every row and the chain from scratch. An anchor closes that gap: every few minutes the
chain head (the link after N rows) is signed with the server's keys and appended to a store kept apart
from the ledger (in production: WORM storage, an object-lock bucket or Elia's RFC 3161 timestamping service).
Later, the ledger must still give the same link after the same N rows for every anchor. A rewritten history
gives another link, and the attacker cannot sign a new anchor without the private key.

  python -m core.anchor keygen                 # once: prints COPILOT_ANCHOR_KEY (secret) and COPILOT_ANCHOR_PUB
  python -m core.anchor stamp [S1 ...]         # sign the current heads (the API also does this every 5 minutes)
  python -m core.anchor verify S1 [...]        # check the ledger against every anchor (exit 1 on a problem)

Hybrid since phase 3: every anchor is signed with each algorithm of config/crypto.json `anchors.suite` (Ed25519 +
ML-DSA-65, FIPS 204) and counts only if all hold (core/pqc.py). Phase-2 anchors (format 1, Ed25519 only) are still
read, but one dated after `classic_only_until` is refused: nobody can slip in a classic-only anchor once a quantum
computer could forge it. Only the public keys are needed to verify, so an auditor can check without the secrets.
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

from core import pqc, seclog
from core.ledger import Ledger

ROOT = Path(__file__).resolve().parent.parent
KEY_ENV, PUB_ENV, DIR_ENV = "COPILOT_ANCHOR_KEY", "COPILOT_ANCHOR_PUB", "COPILOT_ANCHOR_DIR"


class AnchorError(Exception):
    pass


def suite() -> list[str]:
    return list(pqc.profile()["anchors"]["suite"])


def new_keys() -> tuple[str, str]:
    """(private key line, public key line) for the anchor suite."""
    return pqc.new_keys(suite())


def private_key(raw: str | None = None) -> dict:
    """The server's anchor keys, {algorithm: key}, from COPILOT_ANCHOR_KEY (or `raw`)."""
    try:
        return pqc.private_keys(raw if raw is not None else os.environ.get(KEY_ENV))
    except pqc.SigningKeyError as e:
        raise AnchorError(f"{KEY_ENV}: {e}. Make keys with `python -m core.anchor keygen`.") from None


def public_key(raw: str | None = None) -> dict:
    try:
        return pqc.public_keys(raw if raw is not None else os.environ.get(PUB_ENV))
    except pqc.SigningKeyError as e:
        raise AnchorError(f"{PUB_ENV}: {e}. Make keys with `python -m core.anchor keygen`.") from None


def store_dir() -> Path:
    return Path(os.environ.get(DIR_ENV) or ROOT / "anchors")


def _store(scenario: str, where: Path) -> Path:
    return where / f"{scenario}.jsonl"


def _body(record: dict) -> bytes:
    unsigned = {k: v for k, v in record.items() if k not in ("sig", "sigs")}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")


def anchors(scenario: str, where: Path | None = None) -> list[dict]:
    p = _store(scenario, where or store_dir())
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def stamp(ledger_path: Path, scenario: str, key: dict, where: Path | None = None,
          now: datetime | None = None) -> dict | None:
    """Sign the current head and append it. None when nothing changed since the last anchor."""
    where = where or store_dir()
    with Ledger(ledger_path) as led:
        rows, head = led.chain_rows(), led.head()
    last = anchors(scenario, where)
    if last and last[-1]["head"] == head and last[-1]["rows"] == rows:
        return None
    record = {"format": 2, "scenario": scenario, "rows": rows, "head": head, "suite": suite(),
              "at": (now or datetime.now(UTC)).isoformat(timespec="seconds")}
    try:
        record["key_ids"] = pqc.key_ids(key, suite())              # key ids are part of what is signed
        record["sigs"], _ = pqc.sign(key, suite(), _body(record))
    except pqc.SigningKeyError as e:
        raise AnchorError(f"{KEY_ENV}: {e}") from None
    where.mkdir(parents=True, exist_ok=True)
    with _store(scenario, where).open("a", encoding="utf-8") as f:          # append only
        f.write(json.dumps(record, sort_keys=True) + "\n")
    seclog.event("anchor_written", "info", scenario=scenario, rows=rows, head=head[:16])
    return record


def _check_signature(r: dict, pub: dict) -> str | None:
    """None if the anchor's signatures hold under the current policy."""
    if r.get("format") == 2:
        if r.get("suite") != suite():
            return f"signed with {r.get('suite')}, the policy asks for {suite()}"
        problems = pqc.verify(pub, suite(), r.get("sigs", {}), r.get("key_ids", {}), _body(r))
        return "; ".join(problems) or None
    # format 1 (phase 2): Ed25519 only; accepted only from before the cut-over to hybrid
    if r.get("at", "") > pqc.profile()["anchors"]["classic_only_until"]:
        return "classic-only signature after the post-quantum cut-over (downgrade)"
    ed = pub.get("Ed25519")
    try:
        if ed is None or r.get("alg") != "Ed25519" or r.get("key_id") != _legacy_id(ed):
            raise InvalidSignature
        ed.verify(base64.b64decode(r["sig"]), _body(r))
    except (InvalidSignature, KeyError, ValueError):
        return "signature not valid for this public key"
    return None


def _legacy_id(ed) -> str:
    return hashlib.sha256(pqc.raw_public(ed)).hexdigest()[:16]


def verify(ledger_path: Path, scenario: str, pub: dict, where: Path | None = None) -> tuple[bool, list[str], int]:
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
            bad = _check_signature(r, pub)
            if bad:
                problems.append(f"anchor #{i}: {bad}")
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
