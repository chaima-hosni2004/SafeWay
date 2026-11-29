"""Live state WebSocket endpoint."""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws")
async def websocket_state(websocket: WebSocket):
    notifications = websocket.app.state.notifications
    try:
        await notifications.connect(
            websocket,
            websocket.app.state.simulation.snapshot(),
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        notifications.disconnect(websocket)
