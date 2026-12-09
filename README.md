# COP-ilot

**Who knows what, and which decisions are now wrong.**
Elia Group Grid Infrastructure Hackathon 2026 · Challenge 3: Crisis Response Intelligence · Team 18 Compass

COP-ilot reads the exports a crisis room already produces (Teams, WhatsApp, Jabber, call notes, briefing transcripts, e-mail, the logging workbook, EECOMM snapshots, press, social, NCCN forms) in Dutch, French and English and:

1. builds **one sourced picture**: every fact linked to its message, time and sender role; confirmed / unconfirmed / open question; conflicts flagged;
2. infers **who knows what** per crisis cell from the cells' own messages;
3. flags **decisions at risk** (dispatches, press texts, promises to partners) when a fact they rely on changes, and suggests the **fewest messages** to realign everyone. A human approves every message.

We measure Elia's 7 metrics plus **decision-minutes on wrong information**.

### Built for the questions a crisis room really asks
- **Is this still up to date?** Every fact is *current*, *uncertain* (no word within its expected update interval) or *expired* (superseded, corrected, or past its ETA), with who can confirm it.
- **Not only our own chat.** Authorities (NCCN, FOD Economie, the minister's cabinet, governors), partners (DSOs, neighbouring TSOs, fire, police), outside events (weather, cyber, sabotage) and the media each count differently. Authority requests become tracked obligations with deadlines; outside parties who are out of date or wrong get a suggested correction; media never changes the picture on its own.
- **I just walked in.** One page explains the whole crisis: the situation now, the turning points and corrections, what is at risk, what is still open, and what has been said outside. Every line is sourced.

## Quick start

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows; on macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env            # add your ANTHROPIC_API_KEY
# unzip Elia's dataset into data/ (see data/README.md)
pytest
```

## Layout

| Folder | What lives there |
|---|---|
| `core/` | `schema.py` (the contract), extraction, append-only ledger, rules, scores |
| `ingest/` | one reader per channel; parse only |
| `align/` | beliefs, decisions at risk, minimal message set, metrics |
| `sim/` | our answer keys and evaluation runs |
| `web/` | wall + phone UI |
| `config/` | editable rules: `regions.json` (language, DSO, Elia cell per region), `sources.json` (organisation → source class), `freshness.json` (expected update interval per fact type) |
| `prompts/` | model prompts as files |
| `data/` | Elia dataset (gitignored) |

## Adding a new channel
Write `ingest/<channel>.py` with a `read(path, scenario, root) -> list[Message]` function (see `ingest/teams.py`), add a fixture and a test in `tests/`. Nothing else changes.

## Status

| Feature | Done |
|---|---|
| Schema / contract | ✅ |
| Teams reader + roster resolution (role, cell, organisation, source class) | ✅ |
| Freshness rules (current / uncertain / expired) | ✅ |
| Source classes (authority / partner / world / public) | ✅ |
| Obligations + unanswered outside questions | ⬜ |
| External mismatch + suggested correction | ⬜ |
| "I just walked in" page | ⬜ |
| Other readers | ⬜ |
| Claude extraction + cache | ⬜ |
| Ledger + rules + scores | ⬜ |
| Table + map + replay | ⬜ |
| Who needs to know + drafts + send log | ⬜ |
| External message check, handover | ⬜ |
| 7-metric scorecard (golden / blind) | ⬜ |
| Who knows what · decisions at risk · fewest messages · decision-minutes | ⬜ |
| On-prem note, Docker Compose | ⬜ |

All data in this project is synthetic. The Elia dataset is not included in this repository.
