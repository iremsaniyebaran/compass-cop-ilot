"""Alerts compare only values that can be compared (real model output is full of free text)."""

import pytest

from core.conflict import conflicts
from core.values import comparable, differs, matches
from tests.test_outbound_check import at, build, c, msg


@pytest.mark.parametrize("attr, a, b, expected", [
    ("loss_mw", "2.8 GW", "1.9 GW", True),                       # S1-C01: a real difference
    ("loss_mw", "2", "1.9", False),                              # rounding
    ("loss_mw", "1.900 MW", "1,9 GW", False),                    # S1-F08: same figure, other format
    ("customers_off", "38000", "83000", True),                   # S1-C02
    ("eta", "16:45", "16:55", False),                            # normal ETA spread
    ("eta", "19:30", "21:00", True),                             # S1-C05
    ("location", "E40 crossing 1.8 km from Nevele", "1.8 km", False),
    ("location", "7.9 km", "1.8 km", True),                      # S1-C03
    ("status", "out", "partial", False),                         # partial is a kind of out
    ("status", "partial", "in_service", True),
    ("load_shedding", "prepared", "not activated", False),
    ("load_shedding", "none", "released", False),
    ("load_shedding", "activated", "prepared", True),            # S1-X01
    ("adequacy_margin", "under_control", "under control", False),
    ("access", "no", "blocked", False),
    ("other", "ok visually", "conductor down", False),           # free-text attribute
    ("loss_mw", "strong drop", "1.9 GW", False),                 # free text against a number
    ("load_shedding", "no", "unknown", False),                   # unknown never differs
])
def test_differs(attr, a, b, expected):
    assert differs(attr, a, None, b, None) is expected


def test_matches_needs_two_comparable_values():
    assert matches("status", "uit", None, "out", None)
    assert not matches("other", "same text", None, "same text", None)       # free text never confirms
    assert not comparable("loss_mw", "strong drop") and comparable("loss_mw", "1.9 GW")


def test_free_text_from_two_cells_is_no_conflict_but_a_real_difference_is():
    rows = [
        (msg("a#0", at(16, 10), "Paula Planning", "380.901: ok visually."), [c("380.901", "other", "ok visually", "ok visually")]),
        (msg("b#0", at(16, 12), "Carl Comms", "380.901: conductor down."), [c("380.901", "other", "conductor down", "conductor down")]),
        (msg("c#0", at(16, 14), "Paula Planning", "380.901 out."), [c("380.901", "status", "out", "380.901 out")]),
        (msg("d#0", at(16, 15), "Carl Comms", "380.901 partially out."), [c("380.901", "status", "partial", "partially out")]),
    ]
    assert conflicts(build(rows), at(16, 20)) == []
    rows.append((msg("e#0", at(16, 16), "Carl Comms", "380.901 back in service."),
                 [c("380.901", "status", "in_service", "380.901 back in service", kind="unconfirmed", certainty="low")]))
    [x] = conflicts(build(rows), at(16, 20))                    # control: a real difference is still a conflict
    assert (x.asset_id, x.attribute) == ("380.901", "status")
