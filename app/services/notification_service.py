"""Manage live WebSocket clients and broadcast current application state."""
import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self):
        self.clients: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket, initial_state: dict):
        await websocket.accept()
        self.clients.add(websocket)
        await websocket.send_text(json.dumps(initial_state))

    def disconnect(self, websocket: WebSocket):
        self.clients.discard(websocket)

    async def broadcast(self, data: dict):
        message = json.dumps(data)
        for websocket in list(self.clients):
            try:
                await websocket.send_text(message)
            except (WebSocketDisconnect, RuntimeError):
                logger.debug("Removing a disconnected WebSocket client.")
                self.disconnect(websocket)
