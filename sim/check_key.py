"""Check an answer key against the scenario's messages (feature 16): every evidence ref must point at a message.

    python -m sim.check_key S1

A ref points at a message when the channel is equal, the time differs by at most 1 minute and the hint (if any)
is part of the message's source file: the same rule sim/evaluate.py uses for findings. This checks the key's
references only; it never compares the key with the tool's findings (the key must stay independent of the tool).
Only for the golden scenario: S2 and S3 have no key of ours.
"""

from __future__ import annotations

import argparse

from dotenv import load_dotenv

from ingest.load import load_scenario
from sim.evaluate import load_key, ref_matches


def broken_refs(key: dict, messages: list) -> list[tuple[str, dict]]:
    found = [{"channel": m.channel.value, "time": m.sent_at.strftime("%H:%M"), "source_file": m.source_file}
             for m in messages]
    return [(item["id"], ref) for item in key["items"] for ref in item.get("evidence", [])
            if not any(ref_matches(ref, f) for f in found)]


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(description="Check that every evidence ref of an answer key points at a message.")
    ap.add_argument("scenario")
    a = ap.parse_args()
    key = load_key(a.scenario)
    bad = broken_refs(key, load_scenario(a.scenario))
    total = sum(len(i.get("evidence", [])) for i in key["items"])
    print(f"Key {a.scenario} v{key.get('version')}: {len(key['items'])} items, {total} evidence refs, "
          f"{len(bad)} pointing at no message")
    for item_id, ref in bad:
        print(f"  {item_id}: {ref}")


if __name__ == "__main__":
    main()
