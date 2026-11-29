"""HTML page routes."""
from fastapi import APIRouter
from fastapi.responses import FileResponse

from ...config import FRONTEND_ROOT

router = APIRouter()


@router.get("/")
def occupant_page():
    return FileResponse(FRONTEND_ROOT / "pages" / "occupant.html")


@router.get("/simulator")
def simulator_page():
    return FileResponse(FRONTEND_ROOT / "pages" / "simulator.html")


@router.get("/supervision")
def supervision_page():
    return FileResponse(FRONTEND_ROOT / "pages" / "supervision.html")
