"""COP-ilot API (features 01, 09). Endpoints: memory-bank/productContext.md -> API.

Run:  uvicorn api.main:app --reload --port 8000   (after `python -m core.pipeline S1`)
The web app reaches it through the Vite proxy (/api, /ws), so CORS only needs the dev origin.
Errors always have the shape {"error": "<code>", "message": "<text>"} (systemPatterns.md -> Hata sözleşmesi).
The system never sends a message and never acts on the grid: actions only record a person's decision.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from align.approvals import Actor, act_on_draft
from api.service import NotReady, Service, scenarios
from core.checkpoints import can_confirm, library
from core.parties import field_region
from core.schema import CatchUp, Channel, Message, RoleLevel, Snapshot, SourceClass
from core.values import normalise
from ingest.common import BRUSSELS

DEV_ORIGINS = ["http://localhost:5173"]

app = FastAPI(title="COP-ilot", version="0.2.0")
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


@app.exception_handler(PermissionError)
async def _forbidden(_: Request, e: PermissionError) -> JSONResponse:
    return _error(403, "forbidden", "Your role can't do this. Ask crisis management.")


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
    return _error(422, "invalid", "Something in this request is invalid.")


def _known(scenario: str) -> str:
    if scenario not in {s["id"] for s in scenarios()}:
        raise ApiError(404, "not_found", f"Scenario {scenario} not found.")
    return scenario


# ------------------------------------------------------------------ read


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/scenarios")
def get_scenarios() -> list[dict]:
    return scenarios()


@app.get("/api/snapshot", response_model=Snapshot)
def get_snapshot(svc: Svc, scenario: str, at: datetime | None = None) -> Snapshot:
    return svc.snapshot(_known(scenario), at)


@app.get("/api/messages/{message_id:path}", response_model=Message)
def get_message(message_id: str, svc: Svc) -> Message:
    """Message ids contain '#' (S1/teams/General#34): clients must URL-encode it (%23)."""
    scenario = message_id.split("/", 1)[0]
    if scenario not in {s["id"] for s in scenarios()}:
        raise ApiError(404, "not_found", "Source message not found.")
    m = svc.data(scenario).ctx.messages.get(message_id)
    if m is None:
        raise ApiError(404, "not_found", "Source message not found.")
    return m


@app.get("/api/geo")
def get_geo(scenario: str, svc: Svc) -> dict:
    """GeoJSON of the assets the scenario talks about (one feature per asset, properties.asset_id)."""
    return svc.geo(_known(scenario))


@app.get("/api/align")
def get_align(svc: Svc, scenario: str, at: datetime | None = None) -> dict:
    """Fewest messages (feature 19): '{gaps} gaps, {n} messages', each with a draft a person approves."""
    return svc.align(_known(scenario), at)


@app.get("/api/catchup", response_model=CatchUp)
def get_catchup(svc: Svc, scenario: str, at: datetime | None = None) -> CatchUp:
    """'I just walked in' (feature 13): the crisis on one page at `at`, every line with its sources."""
    return svc.catchup(_known(scenario), at)


@app.get("/api/grid")
def get_grid(svc: Svc) -> dict:
    """The whole network (slim GeoJSON) for the map background."""
    return svc.grid_context()


@app.get("/api/checkpoints")
def get_checkpoints() -> list[dict]:
    """The checkpoint library: incident types a person can open in the app, with their steps."""
    return [{"incident_type": t, "label": cl.label, "steps": [{"id": s.id, "label": s.label} for s in cl.steps]}
            for t, cl in library().items()]


@app.get("/api/scorecard")
def get_scorecard(svc: Svc) -> dict:
    """Scorecard (feature 14): per scenario 'not_run', or Elia's 7 measures + decision-minutes."""
    return svc.scorecard()


# ------------------------------------------------------------------ write (a person's decisions only)


class ActorIn(BaseModel):
    name: str = Field(min_length=1)
    cell: str = Field(min_length=1)
    level: int = Field(ge=1, le=3)


class ActionIn(BaseModel):
    scenario: str
    kind: Literal["approve_draft", "edit_draft", "reject_draft", "confirm_step", "add_step", "approve_step",
                  "set_eta", "open_incident"]
    target_id: str
    actor: ActorIn
    payload: dict = Field(default_factory=dict)
    at: datetime | None = None              # the replay moment the person saw (default: scenario end)


# a field team may confirm steps, give the expected end and open an incident, on its own region's incidents only
NEEDED = {"confirm_step": RoleLevel.field, "add_step": RoleLevel.field, "approve_step": RoleLevel.admin,
          "set_eta": RoleLevel.field, "open_incident": RoleLevel.field}


def _check_incident_action(body: ActionIn, actor: Actor, snap) -> None:
    """Validate confirm_step / set_eta / open_incident against the incidents the person sees right now."""
    if body.kind == "open_incident":
        itype, _, place = body.target_id.partition(":")
        if itype not in library() or not place.strip():
            raise ApiError(404, "not_found", "Unknown incident type or no place given.")
        return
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
        if not can_confirm(step, actor.cell):
            raise PermissionError(body.kind)
    if body.kind == "set_eta" and normalise("eta", str(body.payload.get("eta", "")))[0] != "time":
        raise ApiError(422, "bad_eta", "Give the expected end as HH:MM.")


@app.post("/api/actions")
def post_action(body: ActionIn, svc: Svc) -> dict:
    scenario = _known(body.scenario)
    actor = Actor(body.actor.name, body.actor.cell, RoleLevel(body.actor.level))
    snap = svc.snapshot(scenario, body.at)
    with svc.ledger(scenario) as led:
        if body.kind.endswith("_draft"):
            draft = next((a.draft for a in snap.alerts if a.draft and a.draft.id == body.target_id), None)
            if draft is None and body.target_id.startswith("align-"):
                draft = svc.plan_draft(scenario, body.at, body.target_id)      # a fewest-messages draft (19)
            if draft is None:
                raise ApiError(404, "not_found", "Draft not found.")
            approval = act_on_draft(led, scenario, draft, body.kind, actor, snap.at, body.payload.get("text"))
        else:
            if actor.level < NEEDED[body.kind]:
                raise PermissionError(body.kind)
            if body.kind in ("confirm_step", "set_eta", "open_incident"):
                _check_incident_action(body, actor, snap)
            approval = led.add_approval(scenario, body.kind, body.target_id, actor.name, actor.cell,
                                        int(actor.level), snap.at.isoformat(), json.dumps(body.payload))
    svc.forget(scenario)
    return {"ok": True, "approval_id": approval}


class LiveIn(BaseModel):
    scenario: str
    sender: str = Field(min_length=1)
    text: str = Field(min_length=1)
    sender_cell: str | None = None
    at: datetime | None = None


@app.post("/api/messages/live", response_model=Message)
def post_live(body: LiveIn, svc: Svc) -> Message:
    """A message typed in during the demo. It is stored and read like any other; nothing is sent."""
    scenario = _known(body.scenario)
    data = svc.data(scenario)
    n = sum(1 for m in data.ctx.messages.values() if m.channel is Channel.live)
    sent_at = (body.at or data.end + timedelta(minutes=1)).astimezone(BRUSSELS)
    m = Message(id=f"{scenario}/live/{n}", scenario=scenario, channel=Channel.live, sent_at=sent_at,
                sender=body.sender, sender_cell=body.sender_cell, source_class=SourceClass.elia
                if body.sender_cell else None, text=body.text, source_file="live")
    result = svc.extractor(data.grid).extract(m) if data.grid else None     # no API access: no claims, logged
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
    """Every `interval` seconds (1 s), a Snapshot; scenario time moves `speed` seconds per tick."""
    await ws.accept()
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
            await ws.send_text(svc.snapshot(scenario, min(t, data.end)).model_dump_json())
            if t >= data.end:
                break
            await asyncio.sleep(max(0.0, interval))
            t += timedelta(seconds=max(1, speed))
        await ws.close()
    except WebSocketDisconnect:
        return
