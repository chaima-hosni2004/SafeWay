"""Normalize sensor events into the current domain context."""
import time

from ..config import (
    POSITION_SOURCE_MAX_AGE_SECONDS,
    RSSI_HIGH_DBM,
    RSSI_MEDIUM_DBM,
    SMOKE_TEMPERATURE_C,
)
from ..domain.building import NODES
from ..domain.world import World
from ..infrastructure.event_bus import EventBus


def rssi_to_confidence(rssi: float) -> float:
    """Convert BLE signal strength into a bounded position-confidence estimate."""
    if rssi >= RSSI_HIGH_DBM:
        return 0.9
    if rssi >= RSSI_MEDIUM_DBM:
        return 0.6
    return 0.3


def _reconcile_position(world: World):
    now = time.time()
    sources = [
        source
        for source in world.position_sources.values()
        if source is not None
        and now - source["updated_at"] <= POSITION_SOURCE_MAX_AGE_SECONDS
    ]
    if not sources:
        return
    if len({source["node"] for source in sources}) > 1:
        world.user["position_conflict"] = True
        world.user["position_source"] = "conflict"
        world.user["confidence"] = min(
            0.3,
            *(source["confidence"] for source in sources),
        )
        return
    best = max(sources, key=lambda source: source["confidence"])
    world.user["perceived"] = best["node"]
    world.user["confidence"] = best["confidence"]
    world.user["position_conflict"] = False
    world.user["position_source"] = best["name"]


class ContextManager:
    def __init__(self, world: World, bus: EventBus):
        self.w = world
        for pattern in ("sensors/#", "device/#", "user/#", "alarm/#"):
            bus.subscribe(pattern, self.on_event)

    def on_event(self, topic: str, payload: dict):
        world, parts = self.w, topic.split("/")
        head = parts[0]
        if topic.startswith("sensors/smoke/"):
            zone = parts[2]
            temperature = payload.get("temp")
            if payload.get("smoke") or (
                temperature is not None and temperature > SMOKE_TEMPERATURE_C
            ):
                world.smoke[zone] = temperature if temperature is not None else 70
            else:
                world.smoke.pop(zone, None)
        elif topic.startswith("sensors/door/"):
            (world.blocked.add if payload["blocked"] else world.blocked.discard)(parts[2])
        elif topic.startswith("sensors/counter/"):
            world.exit_load[parts[2]] = float(payload["load"])
        elif topic == "sensors/beacon/status":
            world.beacons_ok = payload["ok"]
            if not world.beacons_ok:
                world.position_sources["ble"] = None
                _reconcile_position(world)
                if not world.user["position_source"] == "wifi":
                    world.user["confidence"] = min(world.user["confidence"], 0.3)
                    world.user["position_source"] = "unknown"
            else:
                self._record_position("ble", world.user["node"], 0.9)
        elif head == "alarm":
            world.alarm_manual = payload.get("active", False)
        elif head == "device":
            if parts[2] == "network":
                world.network_up = payload["up"]
                world.offline_since = None if world.network_up else time.time()
            elif parts[2] == "battery":
                world.user["battery"] = payload["level"]
            elif parts[2] == "silent":
                world.user["silent"] = payload["on"]
        elif head == "user":
            if parts[2] == "profile":
                for key in ("mobility", "lang", "familiar"):
                    if key in payload:
                        world.user[key] = payload[key]
                if payload.get("familiar") is False and world.adaptation["status"] in ("idle", "dismissed"):
                    world.adaptation["status"] = "pending"
                elif payload.get("familiar") is True and world.adaptation["status"] == "pending":
                    world.adaptation["status"] = "dismissed"
            elif parts[2] == "position":
                if len(parts) == 4 and parts[3] == "wifi":
                    self._record_position("wifi", payload["node"], payload["confidence"])
                elif len(parts) == 3 and world.beacons_ok:
                    node = payload["beacon"].removeprefix("BLE-")
                    if node in NODES:
                        self._record_position(
                            "ble",
                            node,
                            rssi_to_confidence(payload["rssi"]),
                        )
            elif parts[2] == "confirm":
                world.user["perceived"] = payload["node"]
                world.user["confidence"] = 1.0
                world.user["position_conflict"] = False
                world.user["position_source"] = "confirmed"
                world.position_sources.clear()
            elif parts[2] == "safe":
                world.user["safe_confirmed"] = True
        received_at = time.time()
        world.context_updated_at[topic] = received_at
        world.context_history.append({
            "t": received_at,
            "topic": topic,
            "payload": dict(payload),
        })

    def _record_position(self, source: str, node: str, confidence: float):
        self.w.position_sources[source] = {
            "name": source,
            "node": node,
            "confidence": confidence,
            "updated_at": time.time(),
        }
        _reconcile_position(self.w)


def context_snapshot(world: World) -> dict:
    """Expose the current context dimensions and their observed history."""
    updated_at = world.context_updated_at
    position_topics = (
        "user/u1/position",
        "user/u1/position/wifi",
        "user/u1/confirm",
    )
    position_updated = max(
        (updated_at[topic] for topic in position_topics if topic in updated_at),
        default=None,
    )
    return {
        "dimensions": {
            "user": {
                "position": {
                    "node": world.user["perceived"],
                    "floor": NODES[world.user["perceived"]]["floor"],
                    "confidence": world.user["confidence"],
                    "source": world.user["position_source"],
                    "conflict": world.user["position_conflict"],
                    "sources": dict(world.position_sources),
                    "updated_at": position_updated,
                },
                "profile": {
                    "mobility": world.user["mobility"],
                    "lang": world.user["lang"],
                    "familiar": world.user["familiar"],
                    "updated_at": updated_at.get("user/u1/profile"),
                },
            },
            "platform": {
                "network_up": {
                    "value": world.network_up,
                    "updated_at": updated_at.get("device/u1/network"),
                },
                "battery": {
                    "value": world.user["battery"],
                    "updated_at": updated_at.get("device/u1/battery"),
                },
                "silent": {
                    "value": world.user["silent"],
                    "updated_at": updated_at.get("device/u1/silent"),
                },
            },
            "environment": {
                "alarm": {
                    "value": world.alarm_manual or bool(world.smoke),
                    "updated_at": max(
                        (
                            timestamp
                            for topic, timestamp in updated_at.items()
                            if topic == "alarm/fire" or topic.startswith("sensors/smoke/")
                        ),
                        default=None,
                    ),
                },
                "smoke": dict(world.smoke),
                "blocked": sorted(world.blocked),
                "exit_load": dict(world.exit_load),
                "beacons_ok": world.beacons_ok,
            },
        },
        "updated_at": dict(updated_at),
        "history": list(world.context_history)[-40:],
    }
