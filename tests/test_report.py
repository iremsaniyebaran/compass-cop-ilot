"""Management report (use case 3): one page from the same snapshot as the Wall, every line with its sources."""

from align.report import report
from align.snapshot import snapshot
from tests.test_obligations_api import at, client, e40  # noqa: F401  (client is a fixture)


def test_report_has_every_section_and_the_e40_incident():
    data = e40(at(17, 45))
    rep = report(data, snapshot(data, at(17, 10)))
    assert [s.key for s in rep.sections] == ["grid", "supply", "incidents", "decisions", "outside", "requests", "actions"]
    incidents = next(s for s in rep.sections if s.key == "incidents")
    line = next(x for x in incidents.lines if "380.901" in x.text)
    assert "steps" in line.detail and line.evidence_message_ids
    assert "messages read" in rep.headline
    actions = next(s for s in rep.sections if s.key == "actions")
    assert 1 <= len(actions.lines) <= 3


def test_report_needs_a_cell_or_crisis_management(client):  # noqa: F811
    assert client.get("/api/report", params={"scenario": "S1"}).status_code == 200      # fixture signs in as Admin
    client.post("/api/session", json={"name": "Ana", "cell": "Field North", "level": 1})
    assert client.get("/api/report", params={"scenario": "S1"}).status_code == 403
