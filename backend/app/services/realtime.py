import asyncio
import threading
from fastapi import WebSocket

class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, set[tuple[WebSocket, asyncio.AbstractEventLoop]]] = {}
        self._lock = threading.Lock()

    async def connect(self, event_id: str, websocket: WebSocket):
        await websocket.accept()
        with self._lock:
            self._connections.setdefault(event_id, set()).add((websocket, asyncio.get_running_loop()))

    def disconnect(self, event_id: str, websocket: WebSocket):
        with self._lock:
            connections = self._connections.get(event_id, set())
            connections = {item for item in connections if item[0] is not websocket}
            if connections:
                self._connections[event_id] = connections
            else:
                self._connections.pop(event_id, None)

    async def _send(self, websocket: WebSocket, payload: dict):
        await websocket.send_json(payload)

    def broadcast(self, event_id: str, payload: dict):
        with self._lock:
            connections = list(self._connections.get(event_id, set()))
        for websocket, loop in connections:
            asyncio.run_coroutine_threadsafe(self._send(websocket, payload), loop)

manager = ConnectionManager()

def publish_inventory(db, event_id: str):
    from bson import ObjectId
    event = db["events"].find_one({"_id": ObjectId(event_id)}, {"available_seats": 1, "tiers": 1})
    if event:
        manager.broadcast(event_id, {
            "type": "INVENTORY_UPDATE",
            "event_id": event_id,
            "available_seats": event.get("available_seats", 0),
            "tiers": event.get("tiers", []),
        })
