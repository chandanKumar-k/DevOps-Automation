from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.events import event_bus


router = APIRouter(tags=["websockets"])
connections: set[WebSocket] = set()


async def broadcast(payload: dict) -> None:
    disconnected = []
    for connection in connections:
        try:
            await connection.send_json(payload)
        except (RuntimeError, WebSocketDisconnect):
            disconnected.append(connection)
    for connection in disconnected:
        connections.discard(connection)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connections.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connections.discard(websocket)


event_bus.listeners.append(broadcast)
