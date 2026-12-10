# Incident response runbook: when COP-ilot itself is attacked

Security roadmap item S2.6 (`docs/security.md`). For Elia's security operations and the COP-ilot owner. This is about
an incident **in COP-ilot** (the tool), not the grid crisis it supports. Belgian NIS2 law: Elia is an essential
entity; significant incidents are reported to the CCB (Centre for Cybersecurity Belgium, via the CCB / CERT.be
notification platform). Personal data breaches also go to the Data Protection Authority (GDPR Art. 33).

> Deadlines below are the legal maxima as we understand them. Elia's CISO and DPO decide the reporting and its
> wording; this runbook gives them the facts fast.

## 1. What counts as an incident (triggers)

| Signal | Where | Severity to start with |
|---|---|---|
| `chain_broken` or `anchor_mismatch` | `runs/security.jsonl`, `GET /api/integrity`, `python -m core.anchor verify` | **High**: the record may have been changed |
| `break_glass_used` without a known reason | security log | High |
| `egress_blocked` | security log | High: something tried to send data to a host that is not allowed |
| `backup_rejected` (wrong key or changed bytes) | security log | High |
| many `forbidden` / `auth_failed` from one client, `oidc_refused` bursts | security log, nginx 429s | Medium: probing or credential attack |
| a prompt-injection attempt that changed anything (should not happen: `tests/test_injection.py`) | review of alerts and drafts | High |
| leaked secret (session secret, backup key, anchor key, OIDC client secret, model API key) | gitleaks in CI, report | High |
| COP-ilot unavailable during a crisis | monitoring | Medium (the crisis room falls back to its usual channels) |

Severity becomes **significant incident (NIS2)** when the CISO judges it can cause severe operational disruption or
loss, or affects others; when in doubt, treat it as significant and report the early warning.

## 2. First hour: contain and keep the evidence

1. **Tell** the COP-ilot owner and Elia's SOC; open an incident ticket; note the time you noticed (the 24 h clock
   starts when Elia becomes aware of a significant incident).
2. **Freeze evidence before changing anything** (on the host, in the COP-ilot folder):
   ```bash
   python -m core.backup create --out evidence/          # ledgers, findings, security log, anchors, cache (encrypted)
   python -m core.ledger verify runs/*/ledger.sqlite > evidence/chain.txt
   python -m core.anchor verify > evidence/anchors.txt   # needs COPILOT_ANCHOR_PUB
   sha256sum evidence/* > evidence/SHA256SUMS
   ```
   Copy `evidence/` and the nginx logs off the host. Do not open the ledger with tools that write.
3. **Contain** (pick what fits):
   - stop new input: `docker compose stop api` (the web shows "Offline – showing …" with the last picture);
   - cut the way out: run without `docker-compose.online.yml` (no model calls, no sign-in);
   - end all sessions: set a new `COPILOT_SESSION_SECRET` and restart (every token becomes invalid);
   - a suspected key leak: rotate it (see 4) before anything else.
4. **Tell the crisis room** (if a crisis is running) through the usual channels: "COP-ilot paused; work from the
   logging workbook and EECOMM." COP-ilot never sends messages and never acts on the grid, so stopping it is safe.

## 3. Reporting clock (NIS2, Belgium)

| When | What | Who |
|---|---|---|
| **≤ 24 h** after awareness | **Early warning** to the CCB: significant incident suspected; whether malicious; whether cross-border impact possible | CISO |
| **≤ 72 h** | **Incident notification**: first assessment, severity, impact, indicators of compromise | CISO, with this runbook's evidence |
| on request | intermediate status report | CISO |
| **≤ 1 month** after the notification | **Final report**: detailed description, root cause / threat type, mitigation, cross-border impact (or a progress report if still ongoing) | CISO + COP-ilot owner |
| **≤ 72 h** (if personal data affected) | GDPR breach notification to the Data Protection Authority; tell the people concerned if the risk is high | DPO |

COP-ilot helps with facts: which rows changed (`chain.txt`), since when the history is unverified (`anchors.txt`: the
last good anchor), who did what (security log: session ids, cells, levels, no names), what left the system (model
calls are limited to allow-listed hosts; `egress_blocked` shows refused attempts).

## 4. Eradicate and recover

1. Find the entry point (security log, nginx logs, host logs, CI history).
2. Rotate every secret that could be exposed: `COPILOT_SESSION_SECRET`, `COPILOT_BACKUP_KEY` (new backups only; keep the
   old key sealed to read old backups), `COPILOT_ANCHOR_KEY` (`python -m core.anchor keygen`, a hybrid Ed25519 + ML-DSA-65 set;
   keep the old **public** keys to verify old anchors and signed backups), `OIDC_CLIENT_SECRET` (Entra), model API keys, TLS key. `COPILOT_LEDGER_KEY`: re-encrypt with a new key on the
   clean host (decrypt with the old one in a sealed step); a suspected passkey device loss: remove its credential
   from `runs/passkeys.sqlite` and let the person register a new one.
3. Rebuild the images from the pinned, scanned sources (`docker compose build --no-cache`), not from the running host.
4. Restore the last good state on a clean host:
   ```bash
   python -m core.backup restore backups/<last-good>.cpb --to restored/   # refuses changed files or broken chains
   python -m core.anchor verify                                         # against the anchor store, not the backup's copy
   ```
   If the ledger itself was changed, keep the changed copy as evidence and rebuild the picture from the dataset and the
   extraction cache (`python -m core.pipeline <S> --offline`); approvals after the last good anchor are re-entered by
   people, with a note.
5. Return to service only when `GET /api/integrity` is `ok` with anchors, and the CISO agrees.

## 5. After the incident

- Lessons learned within two weeks; actions into `docs/security.md` (roadmap) and tests (a new case in
  `tests/test_injection.py` or `tests/test_security_phase1.py` for what happened).
- Update this runbook.

## 6. Yearly exercise

Once a year (and after a large change), a tabletop exercise with the CISO, DPO, SOC and the COP-ilot owner, and a
technical drill on a test installation:

| Drill | Pass when |
|---|---|
| Change a claim in a copy of the ledger directly (SQL) | `core.ledger verify` names the row; `/api/integrity` is not ok; `chain_broken` in the log |
| Rebuild a ledger from scratch with one changed value | `core.anchor verify` reports "history … was rewritten"; `anchor_mismatch` alert |
| Restore yesterday's backup on another machine without internet | running within 15 minutes, chain and anchors OK |
| Break-glass sign-in | alert reaches the SOC within 5 minutes |
| Point `ANTHROPIC_BASE_URL` to another host | call refused, `egress_blocked` alert |
| Report timeline | early warning text ready within 24 h from the drill start |
