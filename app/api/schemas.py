"""Request schemas and topic-specific validation for the public API."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr
from pydantic import model_validator, field_validator

from ..domain.building import EXITS, NODES, ZONES


class StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SmokePayload(StrictPayload):
    smoke: StrictBool
    temp: float | None = Field(default=None, ge=-50, le=1000)


class DoorPayload(StrictPayload):
    blocked: StrictBool


class CounterPayload(StrictPayload):
    load: float = Field(ge=0, le=1)


class BeaconStatusPayload(StrictPayload):
    ok: StrictBool


class AlarmPayload(StrictPayload):
    active: StrictBool


class NetworkPayload(StrictPayload):
    up: StrictBool


class BatteryPayload(StrictPayload):
    level: StrictInt = Field(ge=0, le=100)


class SilentPayload(StrictPayload):
    on: StrictBool


class ProfilePayload(StrictPayload):
    mobility: Literal["valide", "pmr"] | None = None
    lang: Literal["fr", "en"] | None = None
    familiar: StrictBool | None = None

    @model_validator(mode="after")
    def require_profile_field(self):
        if all(value is None for value in (self.mobility, self.lang, self.familiar)):
            raise ValueError("Le profil doit contenir au moins une préférence.")
        return self


class PositionPayload(StrictPayload):
    beacon: StrictStr
    rssi: float = Field(ge=-120, le=0)

    @field_validator("beacon")
    @classmethod
    def validate_beacon(cls, beacon: str) -> str:
        if beacon != "aucune" and not (
            beacon.startswith("BLE-") and beacon[4:] in NODES
        ):
            raise ValueError("Balise inconnue.")
        return beacon


class WiFiPositionPayload(StrictPayload):
    node: StrictStr
    confidence: float = Field(ge=0, le=1)

    @field_validator("node")
    @classmethod
    def validate_node(cls, node: str) -> str:
        if node not in NODES:
            raise ValueError("Nœud inconnu.")
        return node


class ConfirmPayload(StrictPayload):
    node: StrictStr

    @field_validator("node")
    @classmethod
    def validate_node(cls, node: str) -> str:
        if node not in NODES:
            raise ValueError("Nœud inconnu.")
        return node


class EmptyPayload(StrictPayload):
    pass


PAYLOAD_MODELS = {
    "alarm/fire": AlarmPayload,
    "sensors/beacon/status": BeaconStatusPayload,
    "user/u1/profile": ProfilePayload,
    "user/u1/position": PositionPayload,
    "user/u1/position/wifi": WiFiPositionPayload,
    "user/u1/confirm": ConfirmPayload,
    "user/u1/safe": EmptyPayload,
}


class Event(StrictPayload):
    topic: StrictStr = Field(min_length=1, max_length=128)
    payload: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_topic_and_payload(self):
        model = PAYLOAD_MODELS.get(self.topic)
        if model is None:
            parts = self.topic.split("/")
            if len(parts) == 3 and parts[0] == "sensors" and parts[1] == "smoke":
                if parts[2] not in ZONES:
                    raise ValueError("Zone inconnue.")
                model = SmokePayload
            elif len(parts) == 3 and parts[0] == "sensors" and parts[1] == "door":
                if parts[2] not in NODES or NODES[parts[2]]["kind"] == "exit":
                    raise ValueError("Passage inconnu.")
                model = DoorPayload
            elif len(parts) == 3 and parts[0] == "sensors" and parts[1] == "counter":
                if parts[2] not in EXITS:
                    raise ValueError("Sortie inconnue.")
                model = CounterPayload
            elif (
                len(parts) == 3
                and parts[0] == "device"
                and parts[1] == "u1"
                and parts[2] == "network"
            ):
                model = NetworkPayload
            elif (
                len(parts) == 3
                and parts[0] == "device"
                and parts[1] == "u1"
                and parts[2] == "battery"
            ):
                model = BatteryPayload
            elif (
                len(parts) == 3
                and parts[0] == "device"
                and parts[1] == "u1"
                and parts[2] == "silent"
            ):
                model = SilentPayload
            else:
                raise ValueError("Topic d’événement inconnu.")
        model.model_validate(self.payload)
        return self


class NodeBody(StrictPayload):
    node: StrictStr

    @field_validator("node")
    @classmethod
    def validate_node(cls, node: str) -> str:
        if node not in NODES:
            raise ValueError("Nœud inconnu.")
        return node


class ScenarioReplayRequest(StrictPayload):
    delay_ms: StrictInt = Field(default=350, ge=0, le=10000)


class AdaptationDecision(StrictPayload):
    action: Literal["accept", "refuse", "cancel"]


class ScenarioStep(StrictPayload):
    topic: StrictStr | None = None
    payload: dict | None = None
    move_to: StrictStr | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if self.move_to is not None and self.topic is None and self.payload is None:
            if self.move_to not in NODES:
                raise ValueError("Nœud de déplacement inconnu.")
            return self
        if self.topic is not None and self.move_to is None:
            Event.model_validate({
                "topic": self.topic,
                "payload": self.payload or {},
            })
            return self
        raise ValueError("Une étape doit contenir un événement ou un déplacement.")


class ScenarioDefinition(StrictPayload):
    label: StrictStr
    description: StrictStr
    events: list[ScenarioStep] = Field(min_length=1, max_length=50)
