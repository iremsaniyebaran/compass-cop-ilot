"""Crypto agility and the post-quantum transition (docs/security.md -> phase 3).

Every algorithm comes from config/crypto.json. Signatures are hybrid: a classic one (Ed25519) and a post-quantum
one (ML-DSA, NIST FIPS 204) over the same bytes, and a record counts only if all of them hold. If one family is
ever broken, the other still protects; and a record signed today cannot be forged later with a quantum computer.

Keys are written as one line per role, "Ed25519:<base64>,ML-DSA-65:<base64>" (private: 32-byte seeds; public: raw
keys). A bare base64 value is read as an Ed25519 key, the phase-2 format.

  python -m core.pqc report      # what is used where, and whether this machine is post-quantum ready
  python -m core.pqc cbom        # the same as a CycloneDX 1.6 cryptographic bill of materials (JSON)
"""

from __future__ import annotations

import base64
import hashlib
import json
import ssl
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "crypto.json"


class SigningKeyError(Exception):
    """A key line that can't be read, or keys missing for a suite."""


@lru_cache
def profile() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Scheme:
    name: str
    pq: bool                                   # post-quantum (NIST PQC standard)
    nist_level: int                            # NIST security category; 0 = broken by a quantum computer
    generate: Callable[[], object]
    load_private: Callable[[bytes], object]
    load_public: Callable[[bytes], object]
    private_raw: Callable[[object], bytes]


def _mldsa(cls_priv, cls_pub, name: str, level: int) -> Scheme:
    return Scheme(name, True, level, cls_priv.generate, cls_priv.from_seed_bytes, cls_pub.from_public_bytes,
                  lambda k: k.private_bytes_raw())


SCHEMES: dict[str, Scheme] = {
    "Ed25519": Scheme("Ed25519", False, 0, ed25519.Ed25519PrivateKey.generate,
                      ed25519.Ed25519PrivateKey.from_private_bytes, ed25519.Ed25519PublicKey.from_public_bytes,
                      lambda k: k.private_bytes_raw()),
    "ML-DSA-44": _mldsa(mldsa.MLDSA44PrivateKey, mldsa.MLDSA44PublicKey, "ML-DSA-44", 2),
    "ML-DSA-65": _mldsa(mldsa.MLDSA65PrivateKey, mldsa.MLDSA65PublicKey, "ML-DSA-65", 3),
    "ML-DSA-87": _mldsa(mldsa.MLDSA87PrivateKey, mldsa.MLDSA87PublicKey, "ML-DSA-87", 5),
}


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s, validate=True)


def raw_public(pub) -> bytes:
    return pub.public_bytes_raw()


def key_id(name: str, pub) -> str:
    return hashlib.sha256(name.encode() + b":" + raw_public(pub)).hexdigest()[:16]


def _parse(line: str | None, what: str) -> dict[str, bytes]:
    if not line or not line.strip():
        raise SigningKeyError(f"no {what}")
    out = {}
    for part in line.strip().split(","):
        name, sep, value = part.strip().partition(":")
        if not sep:                                  # phase-2 format: a bare Ed25519 key
            name, value = "Ed25519", part.strip()
        if name not in SCHEMES:
            raise SigningKeyError(f"unknown algorithm {name!r} in the {what}")
        try:
            out[name] = _unb64(value)
        except ValueError:
            raise SigningKeyError(f"the {name} part of the {what} is not base64") from None
    return out


def private_keys(line: str | None) -> dict[str, object]:
    try:
        return {n: SCHEMES[n].load_private(b) for n, b in _parse(line, "private key").items()}
    except (ValueError, TypeError) as e:
        raise SigningKeyError(f"a private key could not be loaded ({e})") from None


def public_keys(line: str | None) -> dict[str, object]:
    try:
        return {n: SCHEMES[n].load_public(b) for n, b in _parse(line, "public key").items()}
    except (ValueError, TypeError) as e:
        raise SigningKeyError(f"a public key could not be loaded ({e})") from None


def new_keys(suite: list[str]) -> tuple[str, str]:
    """(private line, public line) for a suite such as ["Ed25519", "ML-DSA-65"]."""
    keys = {n: SCHEMES[n].generate() for n in suite}
    priv = ",".join(f"{n}:{_b64(SCHEMES[n].private_raw(k))}" for n, k in keys.items())
    pub = ",".join(f"{n}:{_b64(raw_public(k.public_key()))}" for n, k in keys.items())
    return priv, pub


def key_ids(keys: dict[str, object], suite: list[str]) -> dict[str, str]:
    missing = [n for n in suite if n not in keys]
    if missing:
        raise SigningKeyError(f"no private key for {', '.join(missing)}: make a full set with keygen")
    return {n: key_id(n, keys[n].public_key()) for n in suite}


def sign(keys: dict[str, object], suite: list[str], data: bytes) -> tuple[dict[str, str], dict[str, str]]:
    """({alg: signature}, {alg: key id}) for every algorithm of the suite. Missing keys are an error: signing with
    fewer algorithms than the suite asks would be a downgrade."""
    missing = [n for n in suite if n not in keys]
    if missing:
        raise SigningKeyError(f"no private key for {', '.join(missing)}: make a full set with keygen")
    return ({n: _b64(keys[n].sign(data)) for n in suite}, {n: key_id(n, keys[n].public_key()) for n in suite})


def verify(pubs: dict[str, object], suite: list[str], sigs: dict[str, str], ids: dict[str, str],
           data: bytes) -> list[str]:
    """Problems ([] = valid). Every algorithm of the suite must be present and hold."""
    problems = []
    for n in suite:
        if n not in pubs:
            problems.append(f"no {n} public key to check with")
        elif n not in sigs:
            problems.append(f"{n} signature missing")
        elif ids.get(n) != key_id(n, pubs[n]):
            problems.append(f"{n} signed by another key")
        else:
            try:
                pubs[n].verify(_unb64(sigs[n]), data)
            except (InvalidSignature, ValueError):
                problems.append(f"{n} signature not valid")
    return problems


# ------------------------------------------------------------------ readiness and inventory


def openssl_version() -> tuple[int, int]:
    return ssl.OPENSSL_VERSION_INFO[0], ssl.OPENSSL_VERSION_INFO[1]


def outbound_pq_tls() -> bool:
    """OpenSSL 3.5+ offers X25519MLKEM768 by default in TLS 1.3: the model call is post-quantum if the endpoint
    supports it."""
    want = tuple(int(x) for x in profile()["outbound_tls"]["min_openssl"].split("."))
    return openssl_version() >= want


def _sqlcipher_version() -> str | None:
    try:
        import sqlcipher3
    except ImportError:
        return None
    db = sqlcipher3.connect(":memory:")
    try:
        return db.execute("PRAGMA cipher_version").fetchone()[0]
    finally:
        db.close()


def _nginx_groups() -> list[str]:
    conf = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8")
    line = next((x for x in conf.splitlines() if x.strip().startswith("ssl_ecdh_curve")), "")
    return line.strip().rstrip(";").split(None, 1)[1].split(":") if line else []


# (layer, algorithm, where, quantum-safe, NIST level or note)
def inventory() -> list[dict]:
    p = profile()
    groups = p["tls"]["groups"]
    rows = [
        ("Browser to server (TLS 1.3 key exchange)", " + ".join(groups[:2]) + " hybrid", "web/nginx.conf",
         groups[0].endswith("MLKEM768"), "ML-KEM-768: category 3"),
        ("Server to model endpoint (TLS 1.3)", "X25519MLKEM768 by default with OpenSSL >= 3.5",
         "Dockerfile (Debian trixie, OpenSSL 3.5)", outbound_pq_tls(), f"this machine: {ssl.OPENSSL_VERSION}"),
        ("Ledger integrity", f"{p['hash']} hash chain", "core/ledger.py", True, "128-bit against Grover"),
        ("Chain anchors", " + ".join(p["anchors"]["suite"]) + " hybrid signature", "core/anchor.py",
         any(SCHEMES[n].pq for n in p["anchors"]["suite"]), "ML-DSA-65: category 3"),
        ("Archive (backup) signature", " + ".join(p["archives"]["suite"]) + " hybrid signature", "core/backup.py",
         any(SCHEMES[n].pq for n in p["archives"]["suite"]), p["archives"]["planned"]),
        ("Backup encryption", p["backup_cipher"], "core/backup.py", True, "symmetric, 256-bit key"),
        ("Ledger at rest", p["ledger_cipher"], "core/dbcrypt.py", True,
         f"SQLCipher {_sqlcipher_version() or 'not installed'}"),
        ("Session tokens", p["sessions"], "api/auth.py", True, "symmetric MAC"),
        ("Organisation sign-in (ID tokens)", ", ".join(p["id_tokens"]), "api/oidc.py", False,
         "provider's choice; short-lived, not stored"),
        ("Passkey approval signatures", ", ".join(p["passkeys"]["algorithms"]), "core/passkeys.py", False,
         p["passkeys"]["planned"]),
    ]
    return [{"layer": a, "algorithm": b, "where": c, "quantum_safe": d, "note": e} for a, b, c, d, e in rows]


def cbom() -> dict:
    """A CycloneDX 1.6 cryptographic bill of materials for COP-ilot's own use of cryptography."""
    comps = []
    for i, row in enumerate(inventory()):
        comps.append({
            "type": "cryptographic-asset", "bom-ref": f"crypto-{i}", "name": row["algorithm"],
            "description": f"{row['layer']} ({row['where']})",
            "cryptoProperties": {"assetType": "algorithm",
                                 "algorithmProperties": {"executionEnvironment": "software-plain-ram",
                                                         "nistQuantumSecurityLevel": 3 if row["quantum_safe"] else 0}},
            "properties": [{"name": "cop-ilot:note", "value": row["note"]}],
        })
    return {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
            "metadata": {"timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
                         "component": {"type": "application", "name": "COP-ilot"}},
            "components": comps}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["cbom"]:
        print(json.dumps(cbom(), indent=1))
        return 0
    if argv[:1] != ["report"]:
        print("usage: python -m core.pqc report | cbom")
        return 2
    for row in inventory():
        mark = "PQ " if row["quantum_safe"] else "-- "
        print(f"{mark} {row['layer']}: {row['algorithm']}  [{row['where']}; {row['note']}]")
    print(f"nginx groups: {':'.join(_nginx_groups())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
