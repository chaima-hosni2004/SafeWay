"""User-controlled, non-safety-critical interface adaptations."""
from fastapi import APIRouter, HTTPException, Request

from ..schemas import AdaptationDecision

router = APIRouter()


@router.post("/api/adaptation")
async def decide_adaptation(decision: AdaptationDecision, request: Request):
    world = request.app.state.world
    status = world.adaptation["status"]
    if decision.action in ("accept", "refuse") and status == "pending":
        world.adaptation["status"] = (
            "accepted" if decision.action == "accept" else "refused"
        )
    elif decision.action == "cancel" and status == "accepted":
        world.adaptation["status"] = "cancelled"
    else:
        raise HTTPException(
            status_code=409,
            detail="Cette adaptation ne peut pas être modifiée dans son état actuel.",
        )
    state = request.app.state.simulation.snapshot(
        "user/u1/adaptation",
        {"action": decision.action},
    )
    await request.app.state.notifications.broadcast(state)
    return state
