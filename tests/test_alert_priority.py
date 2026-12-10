"""'Do now' order: life safety first (fire or police waiting), then red, then amber; newest first in each."""

from align.snapshot import snapshot
from tests.test_obligations_api import at, e40


def test_fire_brigade_waiting_comes_first_and_parties_share_a_group():
    snap = snapshot(e40(at(17, 45)), at(17, 10))
    first = snap.alerts[0]
    assert first.priority == 0 and first.kind in ("late_notification", "obligation_due")
    keys = [(a.priority, a.severity.value != "red") for a in snap.alerts]
    assert keys == sorted(keys)                                        # safety, red, amber
    for p in (0, 1, 2):                                                # newest first inside each priority
        times = [a.created_at for a in snap.alerts if a.priority == p and a.severity.value == "red"]
        assert times == sorted(times, reverse=True)
    late = [a for a in snap.alerts if a.kind == "late_notification"]
    assert late and all(a.group == a.id.rsplit(":", 1)[0] for a in late)
