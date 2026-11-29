"""Validated sensor and user event ingestion."""
from fastapi import APIRouter, Request

from ..schemas import Event

router = APIRouter()


@router.post("/api/event")
async def api_event(event: Event, request: Request):
    bus = request.app.state.bus
    bus.publish(event.topic, event.payload)
    state = request.app.state.simulation.snapshot(event.topic, event.payload)
    await request.app.state.notifications.broadcast(state)
    return state
