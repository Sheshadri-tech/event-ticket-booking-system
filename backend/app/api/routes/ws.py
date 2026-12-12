from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.services.realtime import manager, user_manager, catalog_manager

router = APIRouter(tags=["Realtime"])

@router.websocket("/ws/events/{event_id}")
async def event_inventory_socket(websocket: WebSocket, event_id: str):
    await manager.connect(event_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(event_id, websocket)


@router.websocket("/ws/users/{user_id}")
async def user_cart_socket(websocket: WebSocket, user_id: str):
    await user_manager.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        user_manager.disconnect(user_id, websocket)


@router.websocket("/ws/catalog")
async def catalog_socket(websocket: WebSocket):
    await catalog_manager.connect("catalog", websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        catalog_manager.disconnect("catalog", websocket)
