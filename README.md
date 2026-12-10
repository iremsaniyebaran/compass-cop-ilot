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
- **Which stage is the team at?** Recurring incidents (conductor on a road, iced substation, customer outage...) follow a checkpoint list; each step says who confirms it and who must be told. Field operators and admins create checkpoints; AI only proposes drafts, and a person decides.
- **Is the channel alive?** Every channel and field phone sends an "I'm online" heartbeat every 5 minutes, so silence can be told apart from a dead channel.
- **I just walked in.** One page explains the whole crisis: the situation now, the turning points and corrections, what is at risk, what is still open, and what has been said outside. Every line is sourced.

## Quick start

Needs Python 3.12 and Node 24.

```bash
python3.12 -m venv .venv
.venv/Scripts/activate          # Windows; on macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env            # ANTHROPIC_API_KEY (or `ant auth login`), or GEMINI_API_KEY + COPILOT_MODEL=gemini-...
# unzip Elia's dataset into data/ (see data/README.md)
pytest
python -m core.pipeline S1 --offline     # ledger from the extraction cache (no API calls)
uvicorn api.main:app --port 8000         # API
cd web && npm ci && npm run dev          # web app on http://localhost:5173
```

## Run with Docker (one command)

```bash
DATASET_DIR=/path/to/1_dataset_for_teams docker compose up --build
# open https://localhost:8443   (http://localhost:8080 redirects there)
```

TLS 1.3 with the hybrid post-quantum key exchange X25519MLKEM768. Put a certificate in `certs/` (`tls.crt`,
`tls.key`, e.g. from `mkcert localhost`) or accept the self-signed one nginx makes. Security: `docs/security.md`.

The API container builds the ledger for `COPILOT_SCENARIOS` (default `S1`) from the mounted dataset and the
extraction cache, then serves the API; the web container serves the app and forwards `/api` and `/ws`. Nothing
calls the model unless `COPILOT_EXTRACT=1`; the API container has no route to the internet unless you add
`-f docker-compose.online.yml` (model calls, organisation sign-in). Details, data handling, backups and the
replaceable model layer: [`docs/on-prem.md`](docs/on-prem.md).

## Blind run of S2 and S3 (feature 20, once)

Needs model access (`ant auth login`, a funded `ANTHROPIC_API_KEY`, or a billed `GEMINI_API_KEY` with `COPILOT_MODEL=gemini-...`). Use the same model as for S1. Run once, do not change code afterwards,
report the result as it comes out:

```bash
python -m core.extract S2 --dry-run && python -m core.extract S3 --dry-run   # count and rough cost
python -m core.pipeline S2 && python -m core.pipeline S3                     # extract + ledger + findings
```

The scorecard (`/scorecard`) then fills the S2 and S3 columns; key-based measures stay "n/a (blind)".

## For the team: working with Claude

Project memory lives in `memory-bank/` and `CLAUDE.md` (Turkish). Open the repo in VS Code, start Claude Code and write:

> activeContext.md'ye göre sıradaki işe başla.

Claude works on a `feat/NN-…` branch, asks before every push, opens a PR; CI must be green and a person merges. Roadmap with owners (A–E): `memory-bank/progress.md`.

### Your to-do (Claude can't do these, feature 00)
| When | Task |
|---|---|
| Start | Add teammates as collaborators (İrem) |
| Start | Protect `main`: PR required, status check `ci` (if the plan allows it on a private repo; otherwise team rule) |
| Start | Put your own Anthropic key in `.env` (or `ant auth login`); never paste it anywhere else |
| Start | Unzip Elia's dataset into `data/` (see `data/README.md`) |
| Start | Python 3.12, Node 24; `pip install -e ".[dev]"`; after feature 01 `cd web && npm install` |
| Day 1 | Ask the mentor the questions in `docs/regulations.md` and verify S1-O05 and the checkpoint lists |
| Feature 21 | Pitch, backup video, two timed rehearsals; someone outside the team tries the README on a clean machine |

**Never** put API keys, the dataset or anything from it (`data/`, `cache/`, `runs/`) in the repo, a chat or a test.

## Layout

| Folder | What lives there |
|---|---|
| `core/` | `schema.py` (the contract), extraction, append-only ledger, rules, scores |
| `ingest/` | one reader per channel; parse only |
| `align/` | beliefs, decisions at risk, minimal message set, metrics |
| `sim/` | our answer keys and evaluation runs |
| `web/` | wall + phone UI |
| `config/` | editable rules: `regions.json` (language, DSO, Elia cell per region), `sources.json` (organisation → source class), `freshness.json` (expected update interval per fact type), `checkpoints.json` (checkpoint library per incident type) |
| `prompts/` | model prompts as files |
| `api/` | FastAPI REST + WebSocket replay (feature 01, 09) |
| `docs/` | team-internal documents: project file, scope plan, regulation map |
| `memory-bank/` | project memory for Claude (Turkish) |
| `data/` | Elia dataset (gitignored) |

## Evaluation on Elia's scenarios

`sim/answer_keys/S1.json` is our own answer key for Elia's S1 scenario (the official key is held by the jury): 6 conflicts, 5 outdated partners, 4 inconsistent outbound messages, 4 outside parties saying something wrong, 7 decisions at risk, 6 outside requests, 11 false-alarm traps, and a reference handover. Evidence is referenced by channel, time and file hint; no dataset text is copied.

```bash
python -m sim.evaluate S1 runs/S1_findings.json
```

prints found / missed / extra, precision and recall per category, which false-alarm traps fired, and the decision-minutes on wrong information without a tool (S1 baseline: 689). S1 is the golden scenario we develop on; S2 and S3 are blind and are run once.

## Adding a new channel
Write `ingest/<channel>.py` with a `read(path, scenario, root) -> list[Message]` function (see `ingest/teams.py`), add a fixture and a test in `tests/`. Nothing else changes.

## Status

| Feature | Done |
|---|---|
| Schema / contract | ✅ |
| Skeleton: API health, web app, CI | ✅ |
| Teams reader + roster resolution (role, cell, organisation, source class) | ✅ |
| Freshness rules (current / uncertain / expired) | ✅ |
| Source classes (authority / partner / world / public) | ✅ |
| Incident checkpoints: library, stage, late notifications, permissions (AI drafts only) | ✅ |
| Role levels (field / cell / admin): role picker, Cell and Phone views (feature 15) | ✅ |
| Channel health from 5-minute heartbeats | ✅ |
| Obligations + unanswered outside questions, late notifications, channel-down alerts (feature 08) | ✅ |
| Snapshot API, source messages, map GeoJSON, actions, live messages, WebSocket replay (feature 09) | ✅ |
| External mismatch + suggested correction, update needed (feature 12) | ✅ |
| "I just walked in" page (feature 13) | ✅ |
| Text readers (WhatsApp, Jabber, e-mail, call notes, transcripts) + scenario loader | ✅ |
| Logging workbook + EECOMM readers (replay-safe: final statuses at their own time) | ✅ |
| Other readers (press, social, forms, notes) | ✅ |
| Claude extraction + cache (slim model schema, refusal fallback, offline replay from cache) | ✅ code · ⬜ run on S1 |
| Asset resolution + append-only ledger + state at a moment | ✅ |
| Scores, conflicts, corrections, stale teams, outgoing-text check (feature 06) | ✅ |
| Alert cards, who needs to know, drafts in the recipient's language, approvals, send log (feature 07) | ✅ (template drafts; model polish needs API credit) |
| Wall: Do now, table, map, alert cards, replay, live input (feature 10) | ✅ |
| External message check (feature 12) | ✅ |
| S1 answer key 1.0-rc (43 items, all 101 evidence refs checked) + evaluator + golden 14:21 example end to end (feature 16) | ✅ |
| 7-metric scorecard (golden / blind) (feature 14) | ✅ |
| Decisions at risk + decision-minutes without / with the tool (feature 17) | ✅ |
| Who knows what (3 colours, 5 levels) · fewest messages (greedy set cover) (features 18, 19) | ✅ |
| Installable app (PWA), offline last picture (feature 15) | ✅ (phone install to be tried) |
| On-prem note, Docker Compose (feature 21) | ✅ |
| Security phase 0: signed sessions, verified live input, hash-chained ledger, TLS 1.3 with ML-KEM, hardened containers | ✅ (Docker to be tried) |
| Security phase 2, first half: signed chain anchors (Ed25519), network zones as code (IEC 62443), NIS2 incident runbook | ✅ code + tests (WORM store and network devices at Elia) |
| Security phase 3: post-quantum transition - hybrid Ed25519 + ML-DSA-65 anchors and signed backups, post-quantum TLS to the model, crypto agility (`config/crypto.json`), CBOM | ✅ code + tests (SLH-DSA and ML-DSA passkeys wait for library/browser support) |
| Security phase 2, second half: passkey-signed approvals (optional), ledger encrypted at rest (SQLCipher, optional), retention with chained tombstones | ✅ code + tests (retention period from the DPO; real devices to be tried) |
| Security phase 1: organisation sign-in (OIDC + MFA, optional), who reads what, model egress control, prompt-injection test set, supply chain (locks, audit, SBOM), security log, encrypted backups | ✅ code + tests (real tenant and pen test at Elia) |
| S2 + S3 blind run (feature 20) | ⬜ (needs model access) |

All data in this project is synthetic. The Elia dataset is not included in this repository.
