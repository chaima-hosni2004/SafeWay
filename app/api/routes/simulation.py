"""Interactive simulation control endpoints."""
from fastapi import APIRouter, Request

from ..schemas import NodeBody

router = APIRouter()


@router.post("/api/sim/move")
async def api_move(body: NodeBody, request: Request):
    state = request.app.state.simulation.move(body.node)
    await request.app.state.notifications.broadcast(state)
    return state


@router.post("/api/sim/advance")
async def api_advance(request: Request):
    state, moved = request.app.state.simulation.advance()
    if moved:
        await request.app.state.notifications.broadcast(state)
    return state


@router.post("/api/sim/reset")
async def api_reset(request: Request):
    state = request.app.state.simulation.reset()
    await request.app.state.notifications.broadcast(state)
    return state
