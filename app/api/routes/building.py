"""Building, rule, and current-state endpoints."""
from fastapi import APIRouter, Request

from ...domain import building
from ...services.context_service import context_snapshot
from ...services.rule_engine import rules_public

router = APIRouter()


@router.get("/api/building")
def api_building():
    return building.public()


@router.get("/api/rules")
def api_rules():
    return rules_public()


@router.get("/api/state")
def api_state(request: Request):
    return request.app.state.simulation.snapshot()


@router.get("/api/context")
def api_context(request: Request):
    return context_snapshot(request.app.state.world)
