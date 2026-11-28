"""Serveur edge : API REST + WebSocket + pages web.

Lancer :  uvicorn app.main:app --reload
  Application occupant :  http://localhost:8000/
  Supervision :  http://localhost:8000/supervision
  Outil de test indépendant :  http://localhost:8000/simulator
"""
import copy
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import building
from .bus import EventBus
from .rules import evaluate, phone_view, rules_public
from .world import World, ContextManager

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="SafeWay — Guidage d'évacuation intelligent")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

bus = EventBus()
world = World()
ContextManager(world, bus)


class Sockets:
    def __init__(self):
        self.clients: set[WebSocket] = set()

    async def broadcast(self, data: dict):
        msg = json.dumps(data)
        for ws in list(self.clients):
            try:
                await ws.send_text(msg)
            except Exception:
                self.clients.discard(ws)


sockets = Sockets()


def snapshot(topic=None, payload=None) -> dict:
    truth = evaluate(world, topic, payload)
    phone = phone_view(world, truth)
    simulation_world = copy.deepcopy(world)
    simulation_world.user["perceived"] = simulation_world.user["node"]
    simulation_world.user["confidence"] = 1.0
    simulation_truth = evaluate(simulation_world)
    return {
        "type": "state",
        "sim": {
            "alarm_manual": world.alarm_manual, "smoke": world.smoke, "blocked": sorted(world.blocked),
            "exit_load": world.exit_load, "beacons_ok": world.beacons_ok, "network_up": world.network_up,
            "user": world.user, "status": simulation_truth["status"], "route": simulation_truth["route"],
        },
        "truth": truth, "phone": phone,
        "log": list(world.log)[-40:],
    }


class Event(BaseModel):
    topic: str
    payload: dict = {}


class NodeBody(BaseModel):
    node: str


@app.get("/")
def occupant_page():
    return FileResponse(STATIC / "occupant.html")


@app.get("/simulator")
def simulator_page():
    return FileResponse(STATIC / "simulator.html")


@app.get("/supervision")
def supervision_page():
    return FileResponse(STATIC / "supervision.html")


@app.get("/api/building")
def api_building():
    return building.public()


@app.get("/api/rules")
def api_rules():
    return rules_public()


@app.get("/api/state")
def api_state():
    return snapshot()


@app.post("/api/event")
async def api_event(ev: Event):
    """Publie un message sur le bus (équivalent d'un publish MQTT d'un capteur)."""
    bus.publish(ev.topic, ev.payload)
    snap = snapshot(ev.topic, ev.payload)
    await sockets.broadcast(snap)
    return snap


@app.post("/api/sim/move")
async def api_move(body: NodeBody):
    """Déplace physiquement l'utilisateur ; les balises BLE (si elles fonctionnent) publient sa position."""
    if body.node not in building.NODES:
        raise HTTPException(404, "nœud inconnu")
    world.user["node"] = body.node
    if world.beacons_ok:
        topic, payload = "user/u1/position", {"beacon": f"BLE-{body.node}", "rssi": -60}
    else:
        world.user["confidence"] = min(world.user["confidence"], 0.3)  # la position perçue est périmée
        topic, payload = "user/u1/position", {"beacon": "aucune", "rssi": -100}
    bus.publish(topic, payload)
    snap = snapshot(topic, payload)
    await sockets.broadcast(snap)
    return snap


@app.post("/api/sim/advance")
async def api_advance():
    """Avance l'occupant simulé d'un pas sur un itinéraire sûr calculé depuis sa position réelle."""
    snap = snapshot()
    sim = snap["sim"]
    route = sim["route"]
    if sim["status"] != "evacuation" or route is None:
        sim["advance_blocked_reason"] = {
            "safe": "exit_reached",
            "refuge": "refuge_reached",
            "no_route": "no_safe_route",
        }.get(sim["status"], "no_alert")
        return snap
    path, here = route["path"], world.user["node"]
    if not path or path[0] != here:
        sim["advance_blocked_reason"] = "position_mismatch"
        return snap
    if any(node in world.smoke or node in world.blocked for node in path[1:]):
        sim["advance_blocked_reason"] = "unsafe_route"
        return snap
    if any(b not in building.neighbours(a) for a, b in zip(path, path[1:])):
        sim["advance_blocked_reason"] = "unsafe_route"
        return snap
    if len(path) < 2:
        sim["advance_blocked_reason"] = "route_complete"
        return snap
    return await api_move(NodeBody(node=path[1]))


@app.post("/api/sim/reset")
async def api_reset():
    world.reset()
    snap = snapshot("sim/reset", {})
    await sockets.broadcast(snap)
    return snap


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    sockets.clients.add(websocket)
    try:
        await websocket.send_text(json.dumps(snapshot()))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        sockets.clients.discard(websocket)
