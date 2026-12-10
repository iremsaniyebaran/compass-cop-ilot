"""Crypto agility as code (docs/security.md phase 3): config/crypto.json is the one source, and nginx, the code and
the inventory follow it. A change that drops post-quantum protection fails here."""

import json

from core import anchor, passkeys, pqc
from core.backup import _archive_suite


def test_every_signature_suite_is_hybrid():
    p = pqc.profile()
    for suite in (p["anchors"]["suite"], p["archives"]["suite"]):
        assert any(pqc.SCHEMES[n].pq for n in suite) and any(not pqc.SCHEMES[n].pq for n in suite)
    assert anchor.suite() == p["anchors"]["suite"] and _archive_suite() == p["archives"]["suite"]


def test_nginx_offers_the_hybrid_key_exchange_first():
    assert pqc._nginx_groups()[0] == pqc.profile()["tls"]["groups"][0] == "X25519MLKEM768"
    assert pqc._nginx_groups() == pqc.profile()["tls"]["groups"]


def test_code_reads_its_algorithms_from_the_profile():
    from api import oidc

    assert oidc.ALGORITHMS == pqc.profile()["id_tokens"]
    assert [int(a) for a in passkeys.algorithms()] == [-8, -7, -257]


def test_inventory_and_cbom():
    rows = pqc.inventory()
    assert {r["layer"] for r in rows} >= {"Chain anchors", "Ledger at rest", "Browser to server (TLS 1.3 key exchange)"}
    assert next(r for r in rows if r["layer"] == "Chain anchors")["quantum_safe"]
    bom = pqc.cbom()
    assert bom["bomFormat"] == "CycloneDX" and bom["specVersion"] == "1.6"
    assert all(c["type"] == "cryptographic-asset" for c in bom["components"]) and len(bom["components"]) == len(rows)
    json.dumps(bom)
