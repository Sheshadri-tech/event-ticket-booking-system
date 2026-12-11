from bson import ObjectId
from app.services.realtime import manager

def publish_inventory(db, event_id: str):
    event = db["events"].find_one({"_id": ObjectId(event_id)}, {"available_seats": 1, "tiers": 1})
    if event:
        manager.broadcast(event_id, {"type": "INVENTORY_UPDATE", "event_id": event_id, "available_seats": event.get("available_seats", 0), "tiers": event.get("tiers", [])})
