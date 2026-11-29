"""Coordinate simulation actions while keeping route handling out of the API layer."""
import copy

from ..domain import building
from ..domain.world import World
from ..infrastructure.event_bus import EventBus
from .phone_view_service import phone_view
from .rule_engine import evaluate


class SimulationService:
    def __init__(self, world: World, bus: EventBus):
        self.world = world
        self.bus = bus

    def snapshot(self, topic=None, payload=None) -> dict:
        truth = evaluate(self.world, topic, payload)
        phone = phone_view(self.world, truth)
        simulation_world = copy.deepcopy(self.world)
        simulation_world.user["perceived"] = simulation_world.user["node"]
        simulation_world.user["confidence"] = 1.0
        simulation_truth = evaluate(simulation_world)
        return {
            "type": "state",
            "sim": {
                "alarm_manual": self.world.alarm_manual,
                "smoke": self.world.smoke,
                "blocked": sorted(self.world.blocked),
                "exit_load": self.world.exit_load,
                "beacons_ok": self.world.beacons_ok,
                "network_up": self.world.network_up,
                "user": self.world.user,
                "status": simulation_truth["status"],
                "route": simulation_truth["route"],
            },
            "truth": truth,
            "phone": phone,
            "log": list(self.world.log)[-40:],
        }

    def move(self, node: str) -> dict:
        self.world.user["node"] = node
        if self.world.beacons_ok:
            topic, payload = "user/u1/position", {
                "beacon": f"BLE-{node}",
                "rssi": -60,
            }
        else:
            self.world.user["confidence"] = min(
                self.world.user["confidence"], 0.3
            )
            topic, payload = "user/u1/position", {
                "beacon": "aucune",
                "rssi": -100,
            }
        self.bus.publish(topic, payload)
        return self.snapshot(topic, payload)

    def advance(self) -> tuple[dict, bool]:
        state = self.snapshot()
        simulation = state["sim"]
        route = simulation["route"]
        if simulation["status"] != "evacuation" or route is None:
            simulation["advance_blocked_reason"] = {
                "safe": "exit_reached",
                "refuge": "refuge_reached",
                "no_route": "no_safe_route",
            }.get(simulation["status"], "no_alert")
            return state, False
        path, current = route["path"], self.world.user["node"]
        if not path or path[0] != current:
            simulation["advance_blocked_reason"] = "position_mismatch"
            return state, False
        if any(node in self.world.smoke or node in self.world.blocked for node in path[1:]):
            simulation["advance_blocked_reason"] = "unsafe_route"
            return state, False
        if any(
            following not in building.neighbours(node)
            for node, following in zip(path, path[1:])
        ):
            simulation["advance_blocked_reason"] = "unsafe_route"
            return state, False
        if len(path) < 2:
            simulation["advance_blocked_reason"] = "route_complete"
            return state, False
        return self.move(path[1]), True

    def reset(self) -> dict:
        self.world.reset()
        return self.snapshot("sim/reset", {})
