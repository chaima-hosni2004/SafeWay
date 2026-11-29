"""Application composition root for the SafeWay edge server."""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api.routes import adaptation, building, events, pages, scenarios, simulation, websocket
from .config import FRONTEND_ROOT
from .domain.world import World
from .infrastructure.event_bus import EventBus
from .middleware.error_handler import register_exception_handlers
from .middleware.request_logger import RequestLoggingMiddleware
from .services.context_service import ContextManager
from .services.notification_service import NotificationService
from .services.simulation_service import SimulationService


def create_app() -> FastAPI:
    application = FastAPI(title="SafeWay — Guidage d'évacuation intelligent")
    application.mount(
        "/static",
        StaticFiles(directory=FRONTEND_ROOT),
        name="static",
    )
    application.state.bus = EventBus()
    application.state.world = World()
    application.state.context_manager = ContextManager(
        application.state.world,
        application.state.bus,
    )
    application.state.notifications = NotificationService()
    application.state.simulation = SimulationService(
        application.state.world,
        application.state.bus,
    )
    application.include_router(pages.router)
    application.include_router(building.router)
    application.include_router(events.router)
    application.include_router(adaptation.router)
    application.include_router(scenarios.router)
    application.include_router(simulation.router)
    application.include_router(websocket.router)
    application.add_middleware(RequestLoggingMiddleware)
    register_exception_handlers(application)
    return application


app = create_app()
