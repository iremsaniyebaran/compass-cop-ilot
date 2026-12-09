from sim.evaluate import ALERT_CATEGORIES, evaluate, load_key

KEY = {
    "scenario": "T",
    "items": [
        {"id": "C1", "category": "conflict", "evidence": [{"channel": "teams", "time": "15:05", "hint": "General"}]},
        {"id": "O1", "category": "outdated_partner", "evidence": [{"channel": "call", "time": "17:41", "hint": "1741"}]},
        {"id": "D1", "category": "decision_at_risk", "decision_minutes": 44, "evidence": [{"channel": "call", "time": "16:12"}]},
        {"id": "F1", "category": "false_alarm", "evidence": [{"channel": "social", "time": "17:05"}]},
    ],
}


def test_perfect_run():
    findings = [
        {"category": "conflict", "evidence": [{"channel": "teams", "time": "2027-01-19T15:06:00+01:00", "source_file": "teams/General.json"}]},
        {"category": "outdated_partner", "evidence": [{"channel": "call", "time": "17:41", "source_file": "calls/1741_call.txt"}]},
        {"category": "decision_at_risk", "evidence": [{"channel": "call", "time": "16:12"}]},
    ]
    r = evaluate(KEY, findings)
    assert r["categories"]["conflict"]["recall"] == 1
    assert r["categories"]["outdated_partner"]["precision"] == 1
    assert r["false_alarm_traps"]["triggered"] == []
    assert r["decision_minutes_baseline"] == 44


def test_wrong_file_time_or_category_does_not_match():
    findings = [
        {"category": "conflict", "evidence": [{"channel": "teams", "time": "15:05", "source_file": "teams/CCC.json"}]},
        {"category": "conflict", "evidence": [{"channel": "teams", "time": "15:10", "source_file": "teams/General.json"}]},
        {"category": "outdated_partner", "evidence": [{"channel": "teams", "time": "15:05"}]},
    ]
    r = evaluate(KEY, findings)
    assert r["categories"]["conflict"]["found"] == 0
    assert r["categories"]["conflict"]["extra"] == 2
    assert r["categories"]["outdated_partner"]["missed_ids"] == ["O1"]


def test_false_alarm_trap_is_reported():
    findings = [{"category": "conflict", "evidence": [{"channel": "social", "time": "17:05"}]}]
    r = evaluate(KEY, findings)
    assert r["false_alarm_traps"]["triggered"] == ["F1"]


def test_s1_key_is_well_formed():
    key = load_key("S1")
    ids = [i["id"] for i in key["items"]]
    assert len(ids) == len(set(ids))
    cats = {i["category"] for i in key["items"]}
    assert cats <= set(ALERT_CATEGORIES) | {"false_alarm"}
    for i in key["items"]:
        assert i["evidence"], i["id"]
        for ref in i["evidence"]:
            assert ref["channel"] and len(ref["time"]) == 5
    empty = evaluate(key, [])
    assert all(c["found"] == 0 for c in empty["categories"].values())
    assert empty["decision_minutes_baseline"] > 0
