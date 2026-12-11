# COP-ilot

**Who knows what, and which decisions are now wrong.**

Elia Group Grid Infrastructure Hackathon 2026 · Challenge 3: Crisis Response Intelligence · Team 18 *Compass*

---

## The problem

In a grid crisis the facts change faster than people can tell each other. A line is earthed, but the fire
brigade is still waiting. A press text goes out with yesterday's customer count. A DSO plans on an ETA that
was corrected an hour ago. The information exists, but it is spread over Teams, WhatsApp, Jabber, phone calls,
e-mail, the logging workbook, EECOMM and the press, in Dutch, French and English. Nobody has the whole picture.

## What COP-ilot does

COP-ilot reads what the crisis room already writes and answers three questions:

1. **What is true right now?** One shared picture. Every fact is linked to the message, time and sender it came
   from, and is marked *confirmed*, *unconfirmed* or *open*. Conflicts are flagged, not hidden.
2. **Who knows what?** For each crisis cell and outside partner, COP-ilot works out from their own messages which
   facts they have, which are out of date, and which they never received.
3. **Which decisions are now at risk?** When a fact changes, COP-ilot finds the dispatches, press texts and
   promises that relied on it. It then proposes the **fewest messages** that bring everyone back in line,
   written in the recipient's language.

**A person approves every message.** COP-ilot never sends anything by itself, and the model never changes
the picture on its own: it only extracts facts, and rules decide.

## Results on Elia's scenarios

All numbers come from real model extraction (Claude Haiku 5.5) and can be reproduced with the commands below.

| | S1 Winter storm (development) | S2 Substation fire (blind) | S3 Cyber + sabotage (blind) |
|---|---|---|---|
| Messages read | 552 from 11 channels, 3 languages | 535 | 505 |
| Findings | 43-item answer key (our own) | 41 | 31 |
| Every alert traceable to its source | 100% (78/78 alerts, 820/820 claims) | 100% (41/41, 752/752) | not measured yet |
| Model cost for the whole scenario | about $0.17 | about $0.19 | similar |

**On S1** (where we have our own answer key):

- **Decision-minutes on wrong information:** 689 without a tool, 407 if the team acts when the card appears.
- **The fire brigade on the E40** waited 44 minutes for a line that was already earthed. COP-ilot shows it
  5 minutes after the earthing, and it is first on the *Do now* list 8 minutes later.
- **At 19:30, 17 knowledge gaps** between cells are closed by **4 messages**.
- **Conflicts:** 3 of the 6 planted conflicts found. **False-alarm traps:** 3 of 11 still fire. We show both
  numbers on the scorecard rather than hide them.

S2 and S3 were run **once, blind, without changing code**. Elia holds the official answer keys, so their
accuracy is for the jury to judge.

## The screens

| Screen | For whom | What it shows |
|---|---|---|
| **Wall** (`/wall`) | Crisis management, on the big screen | *Do now* list, alert cards, asset table, map, who-knows-what, replay slider, live input |
| **Overview** (`/overview`) | Pitch and quick status | Four headline numbers, *Needs action* beside *Who knows what* |
| **Simple view** (`/onizleme`) | Anyone, at a glance | The same alerts in plain language, one card at a time |
| **Cell** (`/cell/:id`) | A crisis cell | Only that cell's alerts and drafts |
| **Phone** (`/phone`) | Field operators | Their own assets and checkpoints; open an incident from the field |
| **I just walked in** (`/catchup`) | Someone joining mid-crisis | The situation now, turning points, corrections, open questions, what was said outside |
| **Report** (`/report`) | Handover and after-action | A sourced handover note |
| **Scorecard** (`/scorecard`) | Jury and team | Elia's 7 metrics plus decision-minutes, per scenario |

Every line on every screen opens the message it came from.

## Built for the questions a crisis room really asks

- **Is this still up to date?** Each fact is *current*, *uncertain* (no news within its expected update
  interval) or *expired* (superseded, corrected, or past its ETA), with who can confirm it.
- **Not only our own chat.** Authorities (NCCN, FOD Economie, governors), partners (DSOs, neighbouring TSOs,
  fire, police) and the media count differently. Authority requests become tracked obligations with deadlines.
  Media never changes the picture on its own.
- **Which stage is the team at?** Recurring incidents (conductor on a road, iced substation, customer outage)
  follow a checkpoint list. Each step says who confirms it and who must be told.
- **Is the channel alive?** Every channel and field phone sends a heartbeat every 5 minutes, so silence can be
  told apart from a dead channel.
- **Something new from the field.** An incident a field operator opens on the phone lands at the top of the
  crisis room's *Do now* list.

## How it works

```mermaid
flowchart LR
  subgraph Channels
    T[Teams] & W[WhatsApp] & J[Jabber] & E[E-mail] & C[Calls] & L[Logging / EECOMM] & P[Press / social / forms]
  end
  Channels --> R["Readers<br/>one per channel<br/>(ingest/)"]
  R --> M["Message<br/>one common format"]
  M --> X["Model extraction<br/>facts, decisions, questions<br/>(cached)"]
  X --> D[("Append-only ledger<br/>hash-chained")]
  D --> A["Rules<br/>freshness, conflicts,<br/>who knows what,<br/>decisions at risk,<br/>fewest messages<br/>(align/)"]
  A --> S["Screens<br/>REST + WebSocket"]
  S -- "person approves" --> D
```

- **Every channel becomes the same `Message`** (who, role, cell, organisation, time, channel, text). After the
  reader, nothing in the system cares where a message came from.
- **The model only extracts.** Claude reads each message once and returns facts, decisions and questions as
  structured data, each tied to a quote from the message. Results are cached, so a replay costs nothing.
- **The ledger never forgets.** Messages, facts, decisions and approvals are only ever appended, and each row is
  chained to the previous one by a hash. The picture at any past minute can be rebuilt exactly.
- **Rules are plain code and config**, not prompts: update intervals per fact type, source classes per
  organisation, checkpoint lists per incident type, all in `config/`.

### From exports to a live crisis

Today the readers read Elia's exported files. The same chain already runs live: `POST /api/messages/live`
takes one message, extracts it, applies the trust rules and updates every screen. A live connector is a small
bridge that turns a new mail in a CC mailbox, a Teams channel message (Microsoft Graph) or a forwarded WhatsApp
message into a `Message` and hands it to that endpoint. The engine does not change. **Adding a channel means
writing one reader**: `ingest/<channel>.py` with `read(path, scenario, root) -> list[Message]`.

## Security and running on premises

COP-ilot is designed to run inside Elia's network.

- **No internet by default.** In Docker the API container has no route out. Model calls only go to an
  allow-listed host, which can be Elia's own model server (`docs/on-prem.md`).
- **Trust rules.** Unknown senders can only add weak information; they cannot change the picture on their own.
  Text is cleaned of hidden characters, and phone numbers and e-mail addresses are pseudonymised before the
  model sees them.
- **Integrity.** Hash-chained ledger with signed anchors (Ed25519 + ML-DSA-65), optional encryption at rest
  (SQLCipher), encrypted backups.
- **Access.** Role levels (field / cell / crisis management), signed sessions, optional organisation sign-in
  (OIDC + MFA) and passkey-signed approvals.
- **Transport.** TLS 1.3 with the hybrid post-quantum key exchange X25519MLKEM768.

Details: [`docs/security.md`](docs/security.md), [`docs/on-prem.md`](docs/on-prem.md),
[`docs/network.md`](docs/network.md).

## Run it

Needs Python 3.12, Node 24 and Elia's dataset. **The dataset and the extraction cache are not in this repository**
(the cache contains dataset text). Unzip the dataset into `data/` (see `data/README.md`).

### Option A: Docker, one command

```bash
DATASET_DIR=/path/to/1_dataset_for_teams docker compose up --build
```

Then open https://localhost:8443 (accept the self-signed certificate, or put your own in `certs/`).
The container builds the picture from the dataset and the extraction cache in `cache/`. Without a cache, add
`-f docker-compose.online.yml` and `COPILOT_EXTRACT=1` so it may call the model once.

### Option B: local development

```bash
python3.12 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                                      # model access: `ant auth login` or ANTHROPIC_API_KEY
python -m core.pipeline S1                                # extract (about $0.17) + build the ledger
uvicorn api.main:app --port 8000
cd web && npm ci && npm run dev                           # http://localhost:5173
```

With a cache folder from the team in `cache/`, use `python -m core.pipeline S1 --offline` instead: no model calls.

Open the app, pick a role (*Crisis management* sees everything; no password in demo mode), pick a scenario and
drag the replay slider.

### Reproduce the numbers

```bash
pytest                                                    # 231 tests
python -m sim.evaluate S1 runs/S1/findings.json           # S1 against our answer key
python -m core.ledger verify runs/S1/ledger.sqlite        # check the hash chain
```

## Repository layout

| Folder | What lives there |
|---|---|
| `core/` | `schema.py` (the contract), extraction, append-only ledger, trust, security |
| `ingest/` | one reader per channel, plus the scenario loader and roster |
| `align/` | freshness, conflicts, beliefs (who knows what), decisions at risk, fewest messages, drafts, snapshot |
| `api/` | FastAPI REST + WebSocket replay |
| `web/` | React app: Wall, Overview, Phone, Cell, Catch-up, Report, Scorecard |
| `config/` | editable rules: regions, source classes, update intervals, checkpoint lists, draft templates |
| `prompts/` | model prompts as files |
| `sim/` | our S1 answer key and the evaluator |
| `tests/` | 231 automated tests (CI runs Python, web and supply-chain checks on every PR) |
| `docs/` | security, on-prem, network notes; team documents |

## Team

Team 18 *Compass*, Elia Group Grid Infrastructure Hackathon, Brussels, December 2026.

All data in this project is synthetic. The Elia dataset is not included in this repository.
