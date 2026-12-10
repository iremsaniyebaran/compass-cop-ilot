# COP-ilot network zones and conduits (IEC 62443)

Security roadmap item S2.4 (`docs/security.md`). For Elia's network and OT security teams.

**In short:** COP-ilot is an IT application. It has **no connection to the OT network (SCADA, EMS, substation
control)**, in either direction, and it never acts on the grid. That is a design rule (the code has no grid
interface) and a network rule (no conduit exists). Data comes in one way, as files the crisis room already exports.

## Zones

| Zone | What is in it | Security level target (IEC 62443-3-3) |
|---|---|---|
| **Z1 Users** | crisis-room PCs, field phones (browser / installed PWA) | Elia corporate endpoint policy |
| **Z2 COP-ilot DMZ** | `web` container: nginx, TLS 1.3 (X25519MLKEM768), security headers, rate limits | SL 2 |
| **Z3 COP-ilot core** | `api` container (rules, ledger), mounted `runs/`, `cache/`, `anchors/`; Docker network `backend` (`internal: true`) | SL 2, SL 3 for the ledger's integrity (hash chain + signed anchors) |
| **Z4 Data intake** | the folder the crisis-room exports land in (Teams/WhatsApp exports, e-mail, logging workbook, EECOMM) | owned by the crisis tooling, read-only for COP-ilot |
| **Z5 External services** (optional) | model endpoint, identity provider (Entra ID) | provider contracts; reached only through Elia's egress proxy |
| **OT** | SCADA / EMS / substations | **no conduit to COP-ilot** |

## Conduits (the only allowed flows)

| # | From → to | Protocol | Control in COP-ilot | Control at Elia |
|---|---|---|---|---|
| C1 | Z1 → Z2 | https 443 (80 only redirects) | TLS 1.3 hybrid post-quantum, HSTS, CSP, rate limits, signed HttpOnly session | firewall: from the corporate / VPN range only |
| C2 | Z2 → Z3 | http on the internal Docker network to `api:8000` | nginx forwards `/api` and `/ws` only; API has no published port | host firewall: no other access to the host |
| C3 | Z4 → Z3 | file read, **one way** | dataset mounted `:ro`; COP-ilot never writes to the source or logs in to it | file drop or data diode / one-way transfer from the crisis tooling |
| C4 | Z3 → Z5 | https to allow-listed hosts | off by default (no route out); `docker-compose.online.yml` opens it on purpose; `COPILOT_MODEL_HOSTS` allow-list; contact details pseudonymised | egress proxy allowing only the model endpoint and the identity provider |
| C5 | Z3 → anchor store | append | signed chain heads every 5 min (`core/anchor.py`) | WORM storage / object lock, or Elia's RFC 3161 timestamping service |
| C6 | Z3 → SIEM | security log lines | `runs/security.jsonl`, no personal data | file shipper / syslog |

Anything not in this table is not allowed. In particular: no inbound connection to Z3, no connection from any COP-ilot
zone to OT, no remote administration port in the containers (there is no SSH; operators use the host's own tooling).

## How it is enforced

- **As code, on every pull request:** `tests/test_deploy_policy.py` reads `docker-compose.yml` and fails CI if the API
  gets a published port or a route out, if the dataset is mounted writable, if any container gets host access
  (privileged, host network, Docker socket) or keeps Linux capabilities, if the web container publishes anything but
  80/443, or if nginx forwards anywhere but the API.
- **In the containers:** non-root API on a read-only file system, `cap_drop: ALL`, `no-new-privileges`
  (`docs/security.md` S0.6).
- **At Elia (to set up for the pilot):** host firewall for C1/C2, the one-way transfer for C3, the egress proxy for
  C4, WORM storage for C5, the SIEM collector for C6. COP-ilot runs in the IT zone; the OT firewall needs no rule for
  it, because there is nothing to allow.
