from bson import ObjectId
from fastapi import HTTPException

def ensure_owned_event(db, event_id: str, organiser_id: str) -> dict:
    try:
        event_oid = ObjectId(event_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid event ID")
    event = db["events"].find_one({"_id": event_oid, "created_by": organiser_id})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event
