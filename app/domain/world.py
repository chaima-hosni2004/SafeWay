"""Domain state for the simulated building and occupant."""
from collections import deque

DEFAULT_USER = dict(id="u1", node="C3", perceived="C3", confidence=0.9, lang="fr",
                    mobility="valide", familiar=True, battery=80, silent=False,
                    safe_confirmed=False, position_conflict=False,
                    position_source="default")


class World:
    def __init__(self):
        self.log = deque(maxlen=200)
        self.context_history = deque(maxlen=200)
        self.context_updated_at = {}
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
        self.adaptation = {"id": "detailed-guidance", "status": "idle"}
        self.position_sources = {}
        self.log.clear()
        self.context_history.clear()
        self.context_updated_at.clear()
