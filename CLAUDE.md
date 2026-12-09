# COP-ilot: rules for Claude (read before writing any code)

Team 18 Compass, Elia Group Grid Infrastructure Hackathon, Challenge 3 "Crisis Response Intelligence". Brussels, 9–11 Dec 2026. Submission Fri 11 Dec 09:00.

## What we build
Reads crisis-room exports (NL/FR/EN), builds one sourced picture, infers what each crisis cell believes, flags decisions that rest on facts that changed, and suggests the fewest messages to realign everyone. A human always approves; the system never sends anything.

## Hard rules
1. **`core/schema.py` is the contract.** Use its models everywhere. Do not add fields without telling the team in the group chat.
2. **The model reads; rules decide.** Claude only turns messages into `Claim`/`Decision` objects (structured output, schema-bound). Asset state, scores, conflicts, staleness, decision risk and decision-minutes are computed by deterministic code in `core/` and `align/`.
3. **Every claim has `message_id` + `evidence_span`.** `evidence_span` must be an exact substring of the message. No source, no claim.
4. **False-alarm rule:** an `inferred` claim with `certainty=low` never raises a red alert; it creates a `Question` instead. Red alerts need an explicit claim or a team that acted.
5. **Same fact in another language is not a conflict.**
6. **Done or not in main.** A feature is done when: code in main, tests pass, visible in the UI, correct on scenario S1, one line in README. Unfinished work stays on its branch. Main must always run.
7. **Lanes = folders.** `ingest/` readers (one file per channel, parse only, no model calls) · `core/` extraction, ledger, rules, scores · `align/` beliefs, decisions, minimal messages, metrics · `web/` UI · `sim/` answer keys and evaluation. Stay in your folder; touch `core/schema.py` only by agreement.
8. **Prompts live in `prompts/`** as files, not inline strings.
9. **Model calls are cached** in `cache/` keyed by message id + prompt hash, so replays run offline and cost nothing twice.
10. **Never commit** `data/`, `.env`, `cache/`, or anything from the challenge PDF. API key only in `.env`.
11. **Tests:** pytest, fast, use fixtures in `tests/fixtures/` written by us (never copy Elia data into tests).

## Dataset
`data/1_dataset_for_teams/` (gitignored). Scenarios: S1 winter storm (golden: we tune and build our own answer key on it), S2 substation fire and S3 cyber+sabotage (blind: run once, report as is). Grid: `grid/stations.csv`, `grid/circuits.csv`, `grid/Belgium_synthetic_named.geo.json`. Roster per scenario: `roster_crisis_contacts.csv`.

## Model
Anthropic API, model from `COPILOT_MODEL` (default `claude-opus-5-5`). Structured output against the Pydantic schema. Start with low effort for extraction; measure against S1 before raising it. Handle refusals. Cache the asset list + schema in the prompt prefix.

## Stack
Python 3.12, FastAPI + WebSocket, Pydantic, SQLite (append-only). Web: React + Vite + TypeScript + MapLibre. Docker Compose for one-command run.
