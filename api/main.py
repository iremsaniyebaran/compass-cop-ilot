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
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from align.approvals import Actor, act_on_draft
from api.service import NotReady, Service, scenarios
from core.checkpoints import can_confirm, library
from core.schema import CatchUp, Channel, Message, RoleLevel, Snapshot, SourceClass
from ingest.common import BRUSSELS, data_root

DEV_ORIGINS = ["http://localhost:5173"]

app = FastAPI(title="COP-ilot", version="0.2.0")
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


@lru_cache
def _geo() -> dict:
    path = data_root() / "grid" / "Belgium_synthetic_named.geo.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"features": []}


@app.get("/api/geo")
def get_geo(scenario: str, svc: Svc) -> dict:
    """GeoJSON of the assets the scenario talks about (one feature per asset, properties.asset_id)."""
    snap = svc.snapshot(_known(scenario))
    status = {s.asset_id: s.value for s in snap.assets if s.attribute == "status"}
    wanted = {s.asset_id for s in snap.assets}
    features, seen = [], set()
    for f in _geo()["features"]:
        p = f.get("properties", {})
        for aid in (p.get("site_id"), p.get("circuit_id"), p.get("circuit_group")):
            if aid in wanted and (aid, f["geometry"]["type"]) not in seen and not (
                    p.get("site_id") and f["geometry"]["type"] == "Point" and aid in {x for x, _ in seen}):
                seen.add((aid, f["geometry"]["type"]))
                props = {"asset_id": aid, "name": p.get("display_name") or p.get("name"), "kv": p.get("kv"),
                         "status": status.get(aid, "unknown")}
                features.append({"type": "Feature", "geometry": f["geometry"], "properties": props})
                break
    return {"type": "FeatureCollection", "features": features}


@app.get("/api/catchup", response_model=CatchUp)
def get_catchup(svc: Svc, scenario: str, at: datetime | None = None) -> CatchUp:
    """'I just walked in' (feature 13): the crisis on one page at `at`, every line with its sources."""
    return svc.catchup(_known(scenario), at)


@app.get("/api/scorecard")
def get_scorecard() -> JSONResponse:
    return _error(501, "not_implemented", "The scorecard comes with feature 14.")


# ------------------------------------------------------------------ write (a person's decisions only)


class ActorIn(BaseModel):
    name: str = Field(min_length=1)
    cell: str = Field(min_length=1)
    level: int = Field(ge=1, le=3)


class ActionIn(BaseModel):
    scenario: str
    kind: Literal["approve_draft", "edit_draft", "reject_draft", "confirm_step", "add_step", "approve_step"]
    target_id: str
    actor: ActorIn
    payload: dict = Field(default_factory=dict)
    at: datetime | None = None              # the replay moment the person saw (default: scenario end)


NEEDED = {"confirm_step": RoleLevel.cell, "add_step": RoleLevel.field, "approve_step": RoleLevel.admin}


@app.post("/api/actions")
def post_action(body: ActionIn, svc: Svc) -> dict:
    scenario = _known(body.scenario)
    actor = Actor(body.actor.name, body.actor.cell, RoleLevel(body.actor.level))
    snap = svc.snapshot(scenario, body.at)
    with svc.ledger(scenario) as led:
        if body.kind.endswith("_draft"):
            draft = next((a.draft for a in snap.alerts if a.draft and a.draft.id == body.target_id), None)
            if draft is None:
                raise ApiError(404, "not_found", "Draft not found.")
            approval = act_on_draft(led, scenario, draft, body.kind, actor, snap.at, body.payload.get("text"))
        else:
            if actor.level < NEEDED[body.kind]:
                raise PermissionError(body.kind)
            if body.kind == "confirm_step":
                incident_type, _, step_id = body.target_id.rpartition(":")
                steps = {s.id: s for s in library().get(incident_type.split(":")[0]).steps} \
                    if library().get(incident_type.split(":")[0]) else {}
                if step_id not in steps:
                    raise ApiError(404, "not_found", "Checkpoint step not found.")
                if not can_confirm(steps[step_id], actor.cell):
                    raise PermissionError(body.kind)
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
