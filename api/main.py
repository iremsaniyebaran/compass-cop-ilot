"""COP-ilot API (features 01, 09). Endpoints: memory-bank/productContext.md -> API.

Run:  uvicorn api.main:app --reload --port 8000   (after `python -m core.pipeline S1`)
The web app reaches it through the Vite proxy (/api, /ws), so CORS only needs the dev origin.
Errors always have the shape {"error": "<code>", "message": "<text>"} (systemPatterns.md -> Hata sözleşmesi).
The system never sends a message and never acts on the grid: actions only record a person's decision.
"""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Cookie, Depends, FastAPI, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from align.approvals import Actor, act_on_draft, needed_level
from align.report import Report
from api import auth, oidc, scope
from api.service import NotReady, Service, scenarios
from core import anchor, passkeys, seclog, textsafe, trust
from core.checkpoints import can_confirm, library
from core.ledger import Ledger
from core.parties import field_region
from core.schema import CatchUp, Channel, Message, RoleLevel, Snapshot, SourceClass
from core.values import normalise
from ingest.common import BRUSSELS

DEV_ORIGINS = ["http://localhost:5173"]

ANCHOR_EVERY_S = float(os.environ.get("COPILOT_ANCHOR_EVERY") or 300)


async def _anchor_loop(svc: Service) -> None:
    """Every 5 minutes, sign each ledger's chain head (docs/security.md S2.2). On only with COPILOT_ANCHOR_KEY."""
    key = anchor.private_key()
    while True:
        for s, p in anchor.ledgers(svc.runs_dir):
            try:
                await asyncio.to_thread(anchor.stamp, p, s, key)
            except Exception as e:      # noqa: BLE001 - a failed anchor must not stop the API; it is logged
                seclog.event("anchor_failed", "alert", scenario=s, detail=type(e).__name__)
        await asyncio.sleep(ANCHOR_EVERY_S)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_anchor_loop(_service)) if os.environ.get(anchor.KEY_ENV) else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="COP-ilot", version="0.2.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=2048)      # the map background is ~0.9 MB of GeoJSON
app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])

_service = Service()


def get_service() -> Service:
    return _service


Svc = Annotated[Service, Depends(get_service)]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


@app.exception_handler(ApiError)
async def _api_error(_: Request, e: ApiError) -> JSONResponse:
    return _error(e.status, e.code, e.message)


@app.exception_handler(NotReady)
async def _not_ready(_: Request, e: NotReady) -> JSONResponse:
    s = str(e)
    return _error(404, "scenario_not_ready", f"Scenario {s} isn't prepared yet. Run: python -m core.pipeline {s}")


def _client(request: Request) -> str | None:
    """A keyed pseudonym of the caller's address for the security log (nginx passes X-Real-IP)."""
    return seclog.client_ref(request.headers.get("x-real-ip") or (request.client.host if request.client else None))


def _who(request: Request) -> dict:
    sess = getattr(request.state, "session", None)
    if sess is None:
        return {}
    return {"sid": sess.sid, "cell": sess.actor.cell, "level": int(sess.actor.level)}


@app.exception_handler(auth.SessionError)
async def _session(request: Request, e: auth.SessionError) -> JSONResponse:
    status = 403 if e.code in ("bad_role", "oidc_only") else 401
    refused = request.url.path == "/api/session" and request.method == "POST"      # a role that was not given
    seclog.event("session_refused" if refused else "auth_failed",
                 code=e.code, path=request.url.path, client=_client(request))
    return _error(status, e.code, e.message)


@app.exception_handler(oidc.OidcError)
async def _oidc(request: Request, e: oidc.OidcError) -> JSONResponse:
    status = {"oidc_off": 404, "oidc_not_configured": 503, "oidc_no_role": 403}.get(e.code, 401)
    return _error(status, e.code, e.message)


def current_session(request: Request, copilot_session: Annotated[str | None, Cookie()] = None) -> auth.Session:
    """The signed session (docs/security.md -> S0.1). Every endpoint but health and sign-in needs one (S1.2);
    writes take the actor from here, never from the body."""
    session = auth.read(copilot_session)
    request.state.session = session
    return session


Sess = Annotated[auth.Session, Depends(current_session)]


@app.exception_handler(passkeys.PasskeyError)
async def _passkey(request: Request, e: passkeys.PasskeyError) -> JSONResponse:
    if e.code == "signature_required":
        seclog.event("signature_missing", path=request.url.path, client=_client(request), **_who(request))
    return _error(403 if e.code in ("signature_required", "no_passkey") else 400, e.code, e.message)


_ceremonies: passkeys.Ceremonies | None = None


def get_passkeys() -> passkeys.Ceremonies:
    """Passkey ceremonies and the credential store (S2.1), made on first use."""
    global _ceremonies
    if _ceremonies is None:
        _ceremonies = passkeys.Ceremonies(passkeys.Store())
    return _ceremonies


Keys = Annotated[passkeys.Ceremonies, Depends(get_passkeys)]


@app.exception_handler(PermissionError)
async def _forbidden(request: Request, e: PermissionError) -> JSONResponse:
    seclog.event("forbidden", action=str(e) or None, path=request.url.path, client=_client(request),
                 **_who(request))
    return _error(403, "forbidden", "Your role can't do this. Ask crisis management.")


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
    return _error(422, "invalid", "Something in this request is invalid.")


def _known(scenario: str) -> str:
    if scenario not in {s["id"] for s in scenarios()}:
        raise ApiError(404, "not_found", f"Scenario {scenario} not found.")
    return scenario


# ------------------------------------------------------------------ read (who may read what: api/scope.py)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/scenarios")
def get_scenarios(_: Sess) -> list[dict]:
    return scenarios()


def scoped_snapshot(svc: Service, scenario: str, at: datetime | None, actor: Actor) -> Snapshot:
    data = svc.data(scenario)
    return scope.scope_snapshot(svc.snapshot(scenario, at), actor, data.grid)


@app.get("/api/snapshot", response_model=Snapshot)
def get_snapshot(svc: Svc, session: Sess, scenario: str, at: datetime | None = None) -> Snapshot:
    return scoped_snapshot(svc, _known(scenario), at, session.actor)


@app.get("/api/messages/{message_id:path}", response_model=Message)
def get_message(message_id: str, svc: Svc, session: Sess) -> Message:
    """Message ids contain '#' (S1/teams/General#34): clients must URL-encode it (%23).
    A field team opens only its own region's sources, with contact details masked (S1.2)."""
    scenario = message_id.split("/", 1)[0]
    if scenario not in {s["id"] for s in scenarios()}:
        raise ApiError(404, "not_found", "Source message not found.")
    m = svc.data(scenario).ctx.messages.get(message_id)
    if m is None:
        raise ApiError(404, "not_found", "Source message not found.")
    actor = session.actor
    if not scope.may_read_message(m, actor, scoped_snapshot(svc, scenario, None, actor)):
        raise PermissionError("read_message")
    return scope.scope_message(m, actor)


@app.get("/api/geo")
def get_geo(scenario: str, svc: Svc, _: Sess) -> dict:
    """GeoJSON of the assets the scenario talks about (one feature per asset, properties.asset_id)."""
    return svc.geo(_known(scenario))


@app.get("/api/align")
def get_align(svc: Svc, session: Sess, scenario: str, at: datetime | None = None) -> dict:
    """Fewest messages (feature 19): '{gaps} gaps, {n} messages', each with a draft a person approves."""
    scope.needs_cell_level(session.actor)
    return svc.align(_known(scenario), at)


@app.get("/api/report", response_model=Report)
def get_report(svc: Svc, session: Sess, scenario: str, at: datetime | None = None) -> Report:
    """Management report (use case 3): grid, customers, incidents, decisions at risk, said outside, who waits."""
    scope.needs_cell_level(session.actor)
    return svc.report(_known(scenario), at)


@app.get("/api/catchup", response_model=CatchUp)
def get_catchup(svc: Svc, session: Sess, scenario: str, at: datetime | None = None) -> CatchUp:
    """'I just walked in' (feature 13): the crisis on one page at `at`, every line with its sources."""
    scope.needs_cell_level(session.actor)
    return svc.catchup(_known(scenario), at)


@app.get("/api/grid")
def get_grid(svc: Svc, _: Sess) -> dict:
    """The whole network (slim GeoJSON) for the map background."""
    return svc.grid_context()


@app.get("/api/checkpoints")
def get_checkpoints(_: Sess) -> list[dict]:
    """The checkpoint library: incident types a person can open in the app, with their steps."""
    return [{"incident_type": t, "label": cl.label, "steps": [{"id": s.id, "label": s.label} for s in cl.steps]}
            for t, cl in library().items()]


@app.get("/api/scorecard")
def get_scorecard(svc: Svc, _: Sess) -> dict:
    """Scorecard (feature 14): per scenario 'not_run', or Elia's 7 measures + decision-minutes."""
    return svc.scorecard()


@app.get("/api/integrity")
def get_integrity(svc: Svc, session: Sess, scenario: str) -> dict:
    """Walk the ledger's hash chain now (docs/security.md S0.4): {ok, rows, head, broken_at}. A break is a
    security alert."""
    scope.needs_cell_level(session.actor)
    path = svc.ledger_path(_known(scenario))
    if not path.exists():
        raise NotReady(scenario)
    with Ledger(path) as led:
        ok, n, where = led.verify()
        head = led.head()
    if not ok:
        seclog.event("chain_broken", "alert", scenario=scenario, where=where, sid=session.sid)
    out = {"ok": ok, "rows": n, "head": head[:16], "broken_at": None if ok else where, "anchors": None}
    if os.environ.get(anchor.PUB_ENV):                       # signed anchors (S2.2): checked with the public key
        a_ok, problems, count = anchor.verify(path, scenario, anchor.public_key())
        recs = anchor.anchors(scenario)
        out["anchors"] = {"ok": a_ok, "count": count, "last_at": recs[-1]["at"] if recs else None,
                          "problems": problems}
        out["ok"] = ok and a_ok
    return out


# ------------------------------------------------------------------ session (docs/security.md -> S0.1)


class SessionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    cell: str = Field(min_length=1, max_length=40)
    level: int = Field(ge=1, le=3)
    pin: str | None = Field(default=None, max_length=32)


def _secure(request: Request) -> bool:
    """https directly or behind the nginx proxy (X-Forwarded-Proto): only then the cookie is Secure."""
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def _set_session(response: Response, request: Request, token: str) -> None:
    """Path=/ so the replay WebSocket (/ws/replay) carries it too (S1.2)."""
    response.set_cookie(auth.COOKIE, token, max_age=auth.TTL_S, httponly=True, samesite="strict",
                        secure=_secure(request), path="/")
    response.delete_cookie(auth.COOKIE, path="/api")       # a phase-0 cookie (Path=/api) would shadow it


@app.get("/api/auth/mode")
def get_auth_mode() -> dict:
    """'demo': pick a role on "Who are you?". 'oidc': sign in with the organisation's account (S1.1)."""
    return {"mode": auth.mode()}


@app.post("/api/session")
def post_session(body: SessionIn, request: Request, response: Response) -> dict:
    """'Who are you?': the server checks the role and signs it. The browser never sees the token (HttpOnly)."""
    if auth.mode() == "oidc":
        raise auth.SessionError("oidc_only", "Sign in with your organisation account.")
    token = auth.issue(body.name, body.cell, body.level, body.pin)
    _set_session(response, request, token)
    seclog.event("session_issued", "info", via="demo", sid=auth.read(token).sid, cell=body.cell.strip(),
                 level=body.level, client=_client(request))
    return {"name": body.name.strip(), "cell": body.cell.strip(), "level": body.level}


@app.get("/api/auth/login")
def oidc_login(request: Request) -> RedirectResponse:
    url, state = oidc.start()
    r = RedirectResponse(url, status_code=302)
    r.set_cookie(oidc.STATE_COOKIE, state, max_age=oidc.STATE_TTL_S, httponly=True, samesite="lax",
                 secure=_secure(request), path="/api/auth")
    return r


@app.get("/api/auth/callback")
def oidc_callback(request: Request, code: str = "", state: str = "", error: str = "",
                  copilot_oidc: Annotated[str | None, Cookie()] = None) -> RedirectResponse:
    """The provider sends the person back here. Errors go back to "Who are you?" with a short code."""
    if error or not code:
        seclog.event("oidc_refused", code="provider_error", client=_client(request))
        r = RedirectResponse("/?signin=failed", status_code=302)
    else:
        try:
            token, _ = oidc.finish(code, state, copilot_oidc, _client(request))
        except oidc.OidcError as e:
            r = RedirectResponse(f"/?signin={e.code}", status_code=302)
        else:
            r = RedirectResponse("/?signin=ok", status_code=302)
            _set_session(r, request, token)
    r.delete_cookie(oidc.STATE_COOKIE, path="/api/auth")
    return r


@app.get("/api/session")
def get_session(session: Sess) -> dict:
    a = session.actor
    return {"name": a.name, "cell": a.cell, "level": int(a.level)}


@app.delete("/api/session")
def delete_session(response: Response) -> dict:
    response.delete_cookie(auth.COOKIE, path="/")
    response.delete_cookie(auth.COOKIE, path="/api")       # a phase-0 cookie, if the browser still has one
    return {"ok": True}


# ------------------------------------------------------------------ write (a person's decisions only)


class ActorIn(BaseModel):
    name: str = Field(min_length=1)
    cell: str = Field(min_length=1)
    level: int = Field(ge=1, le=3)


class ActionIn(BaseModel):
    scenario: str
    kind: Literal["approve_draft", "edit_draft", "reject_draft", "confirm_step", "add_step", "approve_step",
                  "set_eta", "open_incident"]
    target_id: str = Field(max_length=200)
    actor: ActorIn | None = None            # ignored: the actor comes from the signed session (S0.1)
    payload: dict = Field(default_factory=dict)
    at: datetime | None = None              # the replay moment the person saw (default: scenario end)
    signature: dict | None = None           # a passkey assertion over this action (S2.1), when policy asks


def _signed_action(body: ActionIn, actor: Actor) -> str:
    """The exact text a passkey signs for this action (core/passkeys.py action_json)."""
    return passkeys.action_json(body.scenario, body.kind, body.target_id, body.payload,
                                body.at.isoformat() if body.at else None, actor.name, actor.cell, int(actor.level))


# a field team may confirm steps, give the expected end and open an incident, on its own region's incidents only
NEEDED = {"confirm_step": RoleLevel.field, "add_step": RoleLevel.field, "approve_step": RoleLevel.admin,
          "set_eta": RoleLevel.field, "open_incident": RoleLevel.field}


def _check_incident_action(body: ActionIn, actor: Actor, snap) -> bool:
    """Validate confirm_step / set_eta / open_incident against the incidents the person sees right now.
    True: a field team's "done" on a step it may not confirm; it is kept as a report for crisis management,
    which may confirm any step (level 3). A cell that may not confirm a step is still refused."""
    if body.kind == "open_incident":
        itype, _, place = body.target_id.partition(":")
        if itype not in library() or not place.strip():
            raise ApiError(404, "not_found", "Unknown incident type or no place given.")
        lat, lon = body.payload.get("lat"), body.payload.get("lon")
        if lat is not None or lon is not None:          # the phone's GPS: numbers, roughly Belgium and around
            ok = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon))
            if not ok or not (49.0 <= lat <= 52.0 and 2.0 <= lon <= 7.0):
                raise ApiError(422, "bad_location", "The position is not in or near Belgium.")
        return False
    inc_id = body.target_id.rpartition(":")[0] if body.kind == "confirm_step" else body.target_id
    incident = next((i for i in snap.incidents if i.id == inc_id), None)
    if incident is None:
        raise ApiError(404, "not_found", "Incident not found at this moment.")
    if actor.level == RoleLevel.field and incident.owner_cell != field_region(actor.cell):
        raise PermissionError(body.kind)                  # a field team acts on its own region only
    if body.kind == "confirm_step":
        step = next((s for s in incident.checklist.steps if s.id == body.target_id.rpartition(":")[2]), None)
        if step is None:
            raise ApiError(404, "not_found", "Checkpoint step not found.")
        if not can_confirm(step, actor.cell) and actor.level < RoleLevel.admin:
            if actor.level == RoleLevel.field:
                return True                               # the team on site said so: crisis management confirms
            raise PermissionError(body.kind)
    if body.kind == "set_eta" and normalise("eta", str(body.payload.get("eta", "")))[0] != "time":
        raise ApiError(422, "bad_eta", "Give the expected end as HH:MM.")
    return False


@app.post("/api/actions")
def post_action(body: ActionIn, svc: Svc, session: Sess, keys: Keys) -> dict:
    scenario = _known(body.scenario)
    actor = session.actor
    if len(json.dumps(body.payload)) > 8000 or len(json.dumps(body.signature or {})) > 16000:
        raise ApiError(422, "invalid", "Something in this request is invalid.")
    snap = svc.snapshot(scenario, body.at)
    draft = None
    report = False
    if body.kind.endswith("_draft"):
        draft = next((a.draft for a in snap.alerts if a.draft and a.draft.id == body.target_id), None)
        if draft is None and body.target_id.startswith("align-"):
            draft = svc.plan_draft(scenario, body.at, body.target_id)      # a fewest-messages draft (19)
        if draft is None:
            raise ApiError(404, "not_found", "Draft not found.")
        level = int(needed_level(draft))
    else:
        level = int(NEEDED[body.kind])
        if actor.level < level:
            raise PermissionError(body.kind)
        if body.kind in ("confirm_step", "set_eta", "open_incident"):
            report = _check_incident_action(body, actor, snap)
    evidence = None
    if body.signature is not None or passkeys.needs_signature(body.kind, level):      # S2.1
        if body.signature is None:
            raise passkeys.PasskeyError("signature_required", "Confirm this with your passkey.")
        if actor.level < level:
            raise PermissionError(body.kind)              # never ask a device to sign what the role can't do
        evidence = keys.check(body.signature, _signed_action(body, actor), actor.name, actor.cell)
    with svc.ledger(scenario) as led:
        if draft is not None:
            approval = act_on_draft(led, scenario, draft, body.kind, actor, snap.at, body.payload.get("text"))
        else:
            payload = {**body.payload, "report": True} if report else body.payload
            approval = led.add_approval(scenario, body.kind, body.target_id, actor.name, actor.cell,
                                        int(actor.level), snap.at.isoformat(), json.dumps(payload))
        if evidence is not None:
            led.add_signature(approval, **evidence)
    svc.forget(scenario)
    return {"ok": True, "approval_id": approval, "signed": evidence is not None, "pending": report}


@app.post("/api/actions/sign-options")
def post_sign_options(body: ActionIn, session: Sess, keys: Keys) -> dict:
    """What the browser's passkey must sign for this exact action (S2.1)."""
    _known(body.scenario)
    return {"options": keys.sign_options(_signed_action(body, session.actor), session.actor.name,
                                         session.actor.cell)}


class PasskeyIn(BaseModel):
    credential: dict


@app.get("/api/passkeys")
def get_passkeys_info(session: Sess, keys: Keys) -> dict:
    a = session.actor
    return {"policy": passkeys.policy(), "registered": len(keys.store.of(passkeys.person(a.name, a.cell)))}


@app.post("/api/passkeys/register/options")
def post_passkey_options(session: Sess, keys: Keys) -> dict:
    return {"options": keys.register_options(session.actor.name, session.actor.cell)}


@app.post("/api/passkeys/register")
def post_passkey(body: PasskeyIn, session: Sess, keys: Keys) -> dict:
    if len(json.dumps(body.credential)) > 16000:
        raise ApiError(422, "invalid", "Something in this request is invalid.")
    return {"ok": True, "credential_id": keys.register(session.actor.name, session.actor.cell, body.credential)}


class LiveIn(BaseModel):
    scenario: str
    sender: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=4000)
    sender_cell: str | None = Field(default=None, max_length=40)
    at: datetime | None = None


def live_source(sender_cell: str | None, actor: Actor) -> tuple[str | None, SourceClass | None]:
    """Who a live message counts as (docs/security.md -> S0.2). A person may type in their own cell's message;
    crisis management (level 3) also logs what another Elia cell said on the phone. Anyone else naming a cell
    gets an unverified message (no cell, no source class): it can raise a question but never confirm a value."""
    if not sender_cell:
        return None, None
    cell = sender_cell.strip()
    if cell not in auth.elia_cells():
        return None, None
    if cell == actor.cell or actor.level == RoleLevel.admin:
        return cell, SourceClass.elia
    return None, None


@app.post("/api/messages/live", response_model=Message)
def post_live(body: LiveIn, svc: Svc, session: Sess) -> Message:
    """A message typed in during the demo. It is stored and read like any other; nothing is sent.
    Who typed it in (from the signed session) is kept next to the message."""
    scenario = _known(body.scenario)
    actor = session.actor
    if actor.level < RoleLevel.cell:
        raise PermissionError("live")
    cell, source = live_source(body.sender_cell, actor)
    data = svc.data(scenario)
    n = sum(1 for m in data.ctx.messages.values() if m.channel is Channel.live)
    sent_at = (body.at or data.end + timedelta(minutes=1)).astimezone(BRUSSELS)
    text = textsafe.clean(body.text)          # no hidden or direction-flipping characters (S1.4)
    if not text.strip():
        raise ApiError(422, "invalid", "Something in this request is invalid.")
    m = Message(id=f"{scenario}/live/{n}", scenario=scenario, channel=Channel.live, sent_at=sent_at,
                sender=textsafe.clean(body.sender).strip(), sender_cell=cell, source_class=source, text=text,
                conversation=f"live, entered by {actor.name} ({actor.cell})", source_file="live")
    result = svc.extractor(data.grid).extract(m) if data.grid else None     # no API access: no claims, logged
    if result is not None:
        result = trust.limit_unverified(result, m)      # an unverified sender adds weak reports only (S1.4)
    with svc.ledger(scenario) as led:
        led.add_messages([m])
        if result:
            led.add_claims(result.claims)
            led.add_decisions(result.decisions)
    svc.forget(scenario)
    return m


# ------------------------------------------------------------------ replay


@app.websocket("/ws/replay")
async def replay(ws: WebSocket, svc: Svc, scenario: str, speed: int = 60,
                 start: Annotated[datetime | None, Query(alias="from")] = None, interval: float = 1.0) -> None:
    """Every `interval` seconds (1 s), a Snapshot; scenario time moves `speed` seconds per tick.
    Needs the session cookie like every read; a field team gets its own region's picture (S1.2)."""
    await ws.accept()
    try:
        actor = auth.read(ws.cookies.get(auth.COOKIE)).actor
    except auth.SessionError as e:
        seclog.event("auth_failed", code=e.code, path="/ws/replay",
                     client=seclog.client_ref(ws.headers.get("x-real-ip") or (ws.client.host if ws.client else None)))
        await ws.send_json({"error": e.code, "message": e.message})
        await ws.close(code=1008)
        return
    try:
        data = svc.data(_known(scenario))
    except (NotReady, ApiError) as e:
        await ws.send_json({"error": "scenario_not_ready" if isinstance(e, NotReady) else e.code,
                            "message": f"Scenario {scenario} isn't prepared yet."})
        await ws.close()
        return
    t = (start or data.start).astimezone(BRUSSELS)
    try:
        while True:
            snap = scope.scope_snapshot(svc.snapshot(scenario, min(t, data.end)), actor, data.grid)
            await ws.send_text(snap.model_dump_json())
            if t >= data.end:
                break
            await asyncio.sleep(max(0.0, interval))
            t += timedelta(seconds=max(1, speed))
        await ws.close()
    except WebSocketDisconnect:
        return
