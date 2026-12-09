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

12. **Freshness is a rule, not a guess.** Every fact is `current` / `uncertain` / `expired` (`core/freshness.py`, intervals in `config/freshness.json`). Uncertain facts show who can confirm.
13. **Not everyone is Elia.** Every message gets a `SourceClass` (`config/sources.json`): `authority` requests create `Obligation`s with a deadline; `partner` reports are verified; `world` events re-check dependent decisions; `public` (media, social) is monitored and never changes the picture on its own. An outside party that contradicts our picture is an `ExternalMismatch` with a suggested correction.
14. **Unanswered outside questions are first-class.** Track who asked, since when, and who owns the answer.
15. **A newcomer must understand everything from one page** (`CatchUp`): situation in ~5 lines, turning points and corrections, decisions at risk, open questions and obligations, what was said outside. Every line sourced.

16. **AI is never the decision maker (EU rule).** AI reads and proposes; rules compute; humans decide. Any AI-created checkpoint step is a draft (`approved=False`) and does not count until a human approves it. Every approval records who and when.
17. **Checkpoints answer "which stage is the team at?"** Recurring incident types have fixed lists in `config/checkpoints.json`. Field operators (level 1) may add steps to their incident; cells (level 2) confirm steps in their area; admins (level 3) create lists, approve field-added steps and save lists to the library (`core/checkpoints.py`). A passed step whose `notify` parties were not told within `notify_within_min` (or the per-party `notify_deadlines`, used for legal deadlines) is an alert.
18. **Channel health:** every reader and field device sends a heartbeat every 5 minutes (`core/channel_health.py`). online ≤5 min, late 5–10, down >10. Facts from a down channel become `uncertain`; teams that depend on it may have missed updates; suggest another channel. The dataset has no heartbeats: simulate them in the demo (S3: Teams down 11:20–14:05).

## Mentor feedback (9 Dec) and the S1 evidence
- "How do you know information is up to date?" → freshness. S1: 220.142 back 18:48; ORES at 19:22 still thinks Arlon-Bastogne is out and keeps crews on alert.
- "Government says things too; what about events outside your control?" → source classes, obligations, mismatches. S1: NCCN 18:00 update says load-shedding tranche 7 activated (only prepared), corrected 18:25; FOD Economie asks for a 30-minute update rhythm; E40 fire brigade waited 16:57 → 17:41 for "line earthed".
- "After the crisis a newcomer knows nothing" → CatchUp page; S1 ends with a handover to the night shift at 21:00.

## Dataset
`data/1_dataset_for_teams/` (gitignored). Scenarios: S1 winter storm (golden: we tune and build our own answer key on it), S2 substation fire and S3 cyber+sabotage (blind: run once, report as is). Grid: `grid/stations.csv`, `grid/circuits.csv`, `grid/Belgium_synthetic_named.geo.json`. Roster per scenario: `roster_crisis_contacts.csv`.

## Evaluation (mentor: "test your system on our scenarios; they are very close to real events")
- `sim/answer_keys/S1.json`: our key, 43 items in 7 categories. Never tune code by reading S2/S3.
- `python -m sim.evaluate S1 <findings.json>`: the pipeline must write findings in this format (category + evidence refs with channel, time, source_file). Run it after every merge; recall must not drop.
- Message ids and `source_file` must keep the dataset's relative path (e.g. `teams/General.json`, `calls/1741_call_CCNO_to_Fire_rescue.txt`) so findings can be matched.

## Model
Anthropic API, model from `COPILOT_MODEL` (default `claude-opus-5-5`). Structured output against the Pydantic schema. Start with low effort for extraction; measure against S1 before raising it. Handle refusals. Cache the asset list + schema in the prompt prefix.

## Stack
Python 3.12, FastAPI + WebSocket, Pydantic, SQLite (append-only). Web: React + Vite + TypeScript + MapLibre. Docker Compose for one-command run.

## Regulations

See `docs/regulations.md` before designing anything that publishes outside Elia, stores personal data, or lets AI influence a decision. Short version: AI only proposes (EU AI Act Art. 14); wrong or stale outage figures sent outside can be a REMIT issue, so external statements must be checked against current facts; legal deadlines (CCB 24 h / 72 h, transparency ≤60 min) belong in checkpoint lists as `notify_within_min`.
