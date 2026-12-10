# Running COP-ilot inside Elia (on-prem note)

One page for Elia's IT and security teams: how COP-ilot runs in a controlled environment, what leaves the
machine, and what does not.

## What runs where

| Part | Where | Notes |
|---|---|---|
| Web app (wall, cell, phone, "I just walked in", scorecard) | nginx container, https port 8443 (port 8080 redirects) | Static files; forwards `/api` and `/ws` to the API container, so the browser talks to one origin. Installable on phones (PWA). |
| API + rules | Python container (FastAPI) | Reads the exports, keeps an append-only ledger (SQLite), computes the picture with deterministic rules. |
| Model (reading messages into structured claims) | Configurable | The only step that uses a language model. See "Model layer". |

Start everything with one command:

```bash
DATASET_DIR=/path/to/1_dataset_for_teams docker compose up --build
# open https://localhost:8443
```

Settings (environment variables): `COPILOT_SCENARIOS` (default `S1`; e.g. `S1,S2,S3`), `COPILOT_EXTRACT`
(`0` = cache only, the default; `1` = call the model for messages not extracted yet), `COPILOT_MODEL`,
`ANTHROPIC_API_KEY` or `GEMINI_API_KEY` (only with `COPILOT_EXTRACT=1` or live messages), `COPILOT_PORT` (default `8080`,
redirects to https), `COPILOT_HTTPS_PORT` (default `8443`), `COPILOT_SESSION_SECRET` (signs sessions; empty = random
per start), `COPILOT_ADMIN_PIN` (crisis management PIN; empty = none, as in the demo).

## Security

- **Transport.** TLS 1.3 only. Key exchange: hybrid post-quantum **X25519MLKEM768** (ML-KEM, NIST FIPS 203) with
  classic X25519 as fallback, so traffic recorded today cannot be decrypted later with a quantum computer. The
  image build stops if its OpenSSL is older than 3.5. Certificate: `certs/tls.crt` + `certs/tls.key` if present
  (Elia's own PKI, or `mkcert` for a demo), otherwise self-signed.
- **Who did what.** The role is checked by the server and signed into an HttpOnly, SameSite=Strict cookie; every
  approval takes the person from that session, never from the request.
- **Tamper evidence.** Every ledger row is hash-chained (SHA-256). `python -m core.ledger verify runs/S1/ledger.sqlite`
  finds a changed, removed or slipped-in row, even if someone edited the file directly.
- **Containers.** The API runs as a non-root user on a read-only file system (only `cache/` and `runs/` writable);
  both containers drop Linux capabilities they don't need. On Linux the mounted folders must be writable for
  uid 10001: `mkdir -p runs cache && sudo chown -R 10001 runs cache`.
- **Headers and limits.** Content-Security-Policy (only this origin plus the optional basemap), no framing,
  no referrer, rate limits on sign-in, approvals and live messages.
- **Who reads what.** Every endpoint except the health check needs a session, the replay stream included. A field
  team sees its own region only, and phone numbers and e-mail addresses are masked for it.
- **Organisation sign-in (optional).** `COPILOT_AUTH=oidc` switches "Who are you?" to Microsoft Entra ID (or any
  OpenID provider): authorization code + PKCE, signed ID token checked against the provider's keys, multi-factor
  sign-in required, role from group membership (`config/oidc_roles.json`, see the example file), break-glass
  accounts raise a security alert. Settings: `.env.example`.
- **Security log.** `runs/security.jsonl`: refused and missing sessions, forbidden actions, sign-ins, break-glass
  use, model refusals, blocked model calls, a broken chain, backups. No names or message text.
- **Backups.** `python -m core.backup keygen` once (key into `.env` as `COPILOT_BACKUP_KEY`), then
  `python -m core.backup create`: the ledgers, findings and the extraction cache, AES-256-GCM encrypted.
  `python -m core.backup restore backups/<file>.cpb --to <empty folder>` checks every file and every hash chain
  before it writes anything; then move `runs/` and `cache/` into place and start the API, also on another machine
  with no internet.
- **Signed anchors.** With `COPILOT_ANCHOR_KEY` set, the API signs each ledger's chain head every 5 minutes into
  `anchors/` (put it on WORM storage). `python -m core.anchor verify` (public key only) catches even a ledger rebuilt
  from scratch with a fresh chain. With anchoring on, the container keeps the ledger across restarts.
- **Encrypted ledger.** With `COPILOT_LEDGER_KEY` (from Elia's key vault) every ledger is a SQLCipher file (AES-256
  pages with a per-page HMAC). `python -m core.ledger encrypt <file>` turns an existing one into an encrypted one.
- **Signed approvals.** `COPILOT_SIGNED_APPROVALS=external` makes approvals to outside parties need a passkey (the
  person's fingerprint, face or PIN on their own device); the signature is bound to exactly what was approved and is
  checked later with `python -m core.passkeys verify <ledger>`, without trusting the server.
- **Retention.** After the crisis, `python -m core.retention purge <S> --days N --by <role> --reason <ref> --yes`
  blanks raw messages older than N days (text, sender, recipients) behind a chained tombstone; claims, decisions,
  approvals, the chain and its anchors stay valid. The period is Elia's DPO decision (`config/retention.json`).
- **Post-quantum.** Every algorithm is in `config/crypto.json`. Anchors and backup archives carry hybrid signatures
  (Ed25519 + ML-DSA-65, FIPS 204), both must hold; the API image's OpenSSL 3.5 gives model calls and the sign-in the
  hybrid X25519MLKEM768 key exchange (set `COPILOT_REQUIRE_PQ_TLS=1` to refuse calls without it). `python -m core.pqc
  report` shows what is used where; `python -m core.pqc cbom` gives a CycloneDX cryptographic bill of materials.
- Network zones and allowed flows: `docs/network.md`. If COP-ilot itself is attacked: `docs/incident-response.md`.
- Full threat model and roadmap: `docs/security.md`.

### Data flow and the way out

```
 crisis-room exports (read-only mount) ──► API container ──► ledger, cache (runs/, cache/ on the host)
                                             │   ▲
          browser ◄── https (TLS 1.3, ML-KEM) ── nginx ──► API (internal network "backend", no route out)
                                             │
   only with docker-compose.online.yml:      ▼
   model endpoint (https, host on COPILOT_MODEL_HOSTS)   identity provider (COPILOT_AUTH=oidc)
   message text with phone numbers and e-mail addresses replaced by tokens
```

By default the API container has **no route to the internet** (`internal: true` network): offline replay from the
cache needs none, so nothing can leave whatever the code does. A model call or the organisation sign-in needs a way
out, opened on purpose with `docker compose -f docker-compose.yml -f docker-compose.online.yml up --build`. Even then
the API calls only https hosts on `COPILOT_MODEL_HOSTS` (anything else is refused and logged), and contact details
are replaced by tokens before a message leaves and put back in the answer. In production, Elia's egress proxy or
firewall should allow only the model endpoint and the identity provider.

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
