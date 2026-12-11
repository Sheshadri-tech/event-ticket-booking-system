from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.services.realtime import manager

router = APIRouter(tags=["Realtime"])

@router.websocket("/ws/events/{event_id}")
async def event_inventory_socket(websocket: WebSocket, event_id: str):
    await manager.connect(event_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(event_id, websocket)
