"""Bus d'événements de type MQTT (topics hiérarchiques, jokers + et #).
Dans un déploiement réel, on le remplace par un broker MQTT (Mosquitto) sur le serveur edge."""
from typing import Callable


def topic_match(pattern: str, topic: str) -> bool:
    p, t_ = pattern.split("/"), topic.split("/")
    for i, seg in enumerate(p):
        if seg == "#":
            return True
        if i >= len(t_):
            return False
        if seg != "+" and seg != t_[i]:
            return False
    return len(p) == len(t_)


class EventBus:
    def __init__(self):
        self._subs: list[tuple[str, Callable]] = []

    def subscribe(self, pattern: str, handler: Callable):
        self._subs.append((pattern, handler))

    def publish(self, topic: str, payload: dict):
        for pattern, handler in self._subs:
            if topic_match(pattern, topic):
                handler(topic, payload)
