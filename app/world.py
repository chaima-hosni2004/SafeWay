"""État du monde (capteurs simulés + utilisateur) et gestionnaire de contexte.

Le ContextManager s'abonne au bus et met à jour l'état courant à partir des mesures brutes.
Il joue le rôle de la « base de contexte » de l'architecture (TD 3)."""
import time
from collections import deque
from .bus import EventBus
from .building import NODES

DEFAULT_USER = dict(id="u1", node="C3", perceived="C3", confidence=0.9, lang="fr",
                    mobility="valide", familiar=True, battery=80, silent=False,
                    safe_confirmed=False)


def rssi_to_confidence(rssi: float) -> float:
    """Qualité du contexte : plus le signal BLE est fort, plus la position est fiable."""
    if rssi >= -70:
        return 0.9
    if rssi >= -85:
        return 0.6
    return 0.3


class World:
    def __init__(self):
        self.log = deque(maxlen=200)
        self.reset()

    def reset(self):
        self.alarm_manual = False
        self.smoke = {}                 # zone -> température mesurée
        self.blocked = set()            # nœuds bloqués (portes, escaliers)
        self.exit_load = {"EXIT_A": 0.15, "EXIT_B": 0.20, "EXIT_C": 0.10}
        self.beacons_ok = True
        self.network_up = True
        self.offline_since = None
        self.user = dict(DEFAULT_USER)
        self.saturated = set()          # mémoire d'hystérésis des sorties
        self.eco = False                # mémoire d'hystérésis de la batterie
        self.assistance_required = False
        self.last_online = None         # dernière vue reçue par le téléphone avant coupure
        self.log.clear()


class ContextManager:
    def __init__(self, world: World, bus: EventBus):
        self.w = world
        for pattern in ("sensors/#", "device/#", "user/#", "alarm/#"):
            bus.subscribe(pattern, self.on_event)

    def on_event(self, topic: str, p: dict):
        w, parts = self.w, topic.split("/")
        head = parts[0]
        if topic.startswith("sensors/smoke/"):
            zone = parts[2]
            if p.get("smoke") or p.get("temp", 0) > 60:
                w.smoke[zone] = p.get("temp", 70)
            else:
                w.smoke.pop(zone, None)
        elif topic.startswith("sensors/door/"):
            (w.blocked.add if p.get("blocked") else w.blocked.discard)(parts[2])
        elif topic.startswith("sensors/counter/"):
            w.exit_load[parts[2]] = float(p["load"])
        elif topic == "sensors/beacon/status":
            w.beacons_ok = bool(p["ok"])
            if not w.beacons_ok:
                w.user["confidence"] = min(w.user["confidence"], 0.3)
            else:
                w.user["perceived"] = w.user["node"]
                w.user["confidence"] = 0.9
        elif head == "alarm":
            w.alarm_manual = bool(p.get("active"))
        elif head == "device":
            if parts[2] == "network":
                w.network_up = bool(p["up"])
                w.offline_since = None if w.network_up else time.time()
            elif parts[2] == "battery":
                w.user["battery"] = int(p["level"])
            elif parts[2] == "silent":
                w.user["silent"] = bool(p["on"])
        elif head == "user":
            if parts[2] == "profile":
                for k in ("mobility", "lang", "familiar"):
                    if k in p:
                        w.user[k] = p[k]
            elif parts[2] == "position" and w.beacons_ok:
                node = p["beacon"].replace("BLE-", "")
                if node in NODES:
                    w.user["perceived"] = node
                    w.user["confidence"] = rssi_to_confidence(float(p.get("rssi", -60)))
            elif parts[2] == "confirm":
                w.user["perceived"] = p["node"]
                w.user["confidence"] = 1.0
            elif parts[2] == "safe":
                w.user["safe_confirmed"] = True
