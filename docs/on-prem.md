# Running COP-ilot inside Elia (on-prem note)

One page for Elia's IT and security teams: how COP-ilot runs in a controlled environment, what leaves the
machine, and what does not.

## What runs where

| Part | Where | Notes |
|---|---|---|
| Web app (wall, cell, phone, "I just walked in", scorecard) | nginx container, port 8080 | Static files; forwards `/api` and `/ws` to the API container, so the browser talks to one origin. Installable on phones (PWA). |
| API + rules | Python container (FastAPI) | Reads the exports, keeps an append-only ledger (SQLite), computes the picture with deterministic rules. |
| Model (reading messages into structured claims) | Configurable | The only step that uses a language model. See "Model layer". |

Start everything with one command:

```bash
DATASET_DIR=/path/to/1_dataset_for_teams docker compose up --build
# open http://localhost:8080
```

Settings (environment variables): `COPILOT_SCENARIOS` (default `S1`; e.g. `S1,S2,S3`), `COPILOT_EXTRACT`
(`0` = cache only, the default; `1` = call the model for messages not extracted yet), `COPILOT_MODEL`,
`ANTHROPIC_API_KEY` or `GEMINI_API_KEY` (only with `COPILOT_EXTRACT=1` or live messages), `COPILOT_PORT` (default `8080`).

## Data stays at Elia

- **Map background.** When the network allows it, the browser loads a dark basemap from OpenFreeMap
  (OpenStreetMap data; only map tiles for the area on screen are requested, no crisis data). Elia can host the
  same tiles itself. With no network the map shows Elia's own grid as the background and keeps working.

- **Inputs are exports, not live connections.** COP-ilot reads files the crisis room already produces (Teams and
  WhatsApp exports, e-mail, call notes, the logging workbook, EECOMM snapshots). It does not log in to Teams,
  WhatsApp or the crisis tool, and it never writes to them.
- **Nothing is baked into an image.** The dataset, the extraction cache (`cache/`) and the ledgers (`runs/`) are
  mounted folders on the host. `.dockerignore` keeps them, `.env` and team documents out of every build.
- **The system never sends a message and never acts on the grid.** Drafts wait for a person; an approval is
  recorded (who, cell, level, time) but the person sends the message through the usual channel
  (EU AI Act Art. 14: human oversight).

## Model layer: replaceable

The model is used for one task: turning each message into claims with an exact quote from the message (claims
whose quote is not in the message are dropped). Everything after that (status, freshness, conflicts, who knows
what, decisions at risk, fewest messages) is rule-based code. That makes the model layer replaceable:

1. **Claude or Gemini** under Elia's own agreement: both are already wired in; `COPILOT_MODEL` picks one
   (`claude-...` or `gemini-...`). Same prompt, same output schema, same rules afterwards.
2. **An open-weight model on Elia's own servers:** `core/extract.py` is the only file that calls a model; it takes
   one message and must return the `ExtractionOut` schema. Adding a third client there does not touch the rules.
3. **No model at all during replay:** see below.

## Offline replay

Every extraction is stored in `cache/` on disk. With `COPILOT_EXTRACT=0` (the default) the pipeline uses only that
cache: a scenario replays identically with no network access and no cost. This is how a drill can be replayed
and reviewed afterwards, and how the demo runs if the network fails.

## Audit trail

The ledger is append-only: database triggers refuse UPDATE and DELETE on messages, claims, decisions, questions
and approvals. A correction is a new row. Each claim keeps its source message, its time and its exact quote, so
every line on screen can be traced to what someone wrote or said.

## Known limits (prototype)

- The container rebuilds the ledger from the dataset and the cache at every start (a derived file; rebuilding
  costs nothing). Approvals and live messages typed during a session are therefore kept until the container
  restarts. A production version keeps them in a separate, persistent table.
- No sign-in: the role (crisis management, cell, field) is chosen on the first screen. A production version uses
  Elia's identity provider (e.g. Entra ID) and maps groups to the three role levels.
- Thresholds (update intervals, notification windows) and checkpoint lists are drafts in `config/`; they are
  meant to be set with Elia's crisis procedures.
