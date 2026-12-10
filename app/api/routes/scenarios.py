"""List and replay validated, local JSON demonstration scenarios."""
import asyncio
import json
import logging
import re

from fastapi import APIRouter, HTTPException, Request
from pydantic import ValidationError

from ...config import SCENARIOS_ROOT
from ..schemas import ScenarioDefinition, ScenarioReplayRequest

logger = logging.getLogger(__name__)
router = APIRouter()
SCENARIO_ID = re.compile(r"s[1-7]\Z")


def _read_scenario(scenario_id: str) -> ScenarioDefinition:
    if not SCENARIO_ID.fullmatch(scenario_id):
        raise HTTPException(status_code=404, detail="Scénario inconnu.")
    path = SCENARIOS_ROOT / f"{scenario_id}.json"
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError as exception:
        raise HTTPException(status_code=404, detail="Scénario inconnu.") from exception
    except OSError as exception:
        logger.exception("Could not read scenario %s", scenario_id)
        raise HTTPException(status_code=500, detail="Scénario indisponible.") from exception
    try:
        return ScenarioDefinition.model_validate(json.loads(content))
    except (json.JSONDecodeError, ValidationError) as exception:
        logger.exception("Scenario file is invalid: %s", path)
        raise HTTPException(status_code=500, detail="Fichier de scénario invalide.") from exception


@router.get("/api/scenarios")
def list_scenarios():
    return [
        {
            "id": scenario_id,
            "label": scenario.label,
            "description": scenario.description,
            "events": len(scenario.events),
        }
        for scenario_id in ("s1", "s2", "s3", "s4", "s5", "s6", "s7")
        if (scenario := _read_scenario(scenario_id))
    ]


@router.post("/api/sim/scenarios/{scenario_id}/replay")
async def replay_scenario(
    scenario_id: str,
    replay: ScenarioReplayRequest,
    request: Request,
):
    scenario = _read_scenario(scenario_id)
    simulation = request.app.state.simulation
    state = simulation.reset()
    await request.app.state.notifications.broadcast(state)

    for index, event in enumerate(scenario.events):
        if event.move_to is not None:
            state = simulation.move(event.move_to)
        else:
            payload = event.payload or {}
            request.app.state.bus.publish(event.topic, payload)
            state = simulation.snapshot(event.topic, payload)
        await request.app.state.notifications.broadcast(state)
        if replay.delay_ms and index < len(scenario.events) - 1:
            await asyncio.sleep(replay.delay_ms / 1000)
    return state
