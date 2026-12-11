from datetime import datetime, timedelta, timezone
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_current_user
from app.db.mongodb import get_database
from app.models.hold import HoldCreate, HoldResponse
from app.services.inventory import publish_inventory

router = APIRouter(prefix="/api/holds", tags=["Seat holds"])

def active_holds(db, event_id: str, exclude_user: str | None = None):
    query = {"event_id": event_id, "expires_at": {"$gt": datetime.now(timezone.utc)}}
    if exclude_user:
        query["user_id"] = {"$ne": exclude_user}
    return list(db["seat_holds"].find(query))

@router.post("", response_model=HoldResponse, status_code=status.HTTP_201_CREATED)
def create_hold(payload: HoldCreate, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    try:
        event = db["events"].find_one({"_id": ObjectId(payload.event_id)})
    except Exception:
        event = None
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    seats = [seat.strip().upper() for seat in payload.seat_numbers]
    if len(set(seats)) != len(seats):
        raise HTTPException(status_code=400, detail="Duplicate seats cannot be held")
    existing = active_holds(db, payload.event_id, current_user["id"])
    if payload.tier_name:
        tier = next((item for item in event.get("tiers", []) if item.get("name") == payload.tier_name), None)
        if not tier or tier.get("available_seats", 0) < payload.quantity:
            raise HTTPException(status_code=400, detail="Tier does not have enough available passes")
        held = sum(item.get("quantity", 0) for item in existing if item.get("tier_name") == payload.tier_name)
        if held + payload.quantity > tier.get("available_seats", 0):
            raise HTTPException(status_code=409, detail="Tier is currently held by another attendee")
    else:
        bookings = db["bookings"].find({"event_id": payload.event_id, "status": "CONFIRMED"}, {"seat_numbers": 1})
        booked = {seat for item in bookings for seat in item.get("seat_numbers", [])}
        held = {seat for item in existing for seat in item.get("seat_numbers", [])}
        if any(seat in booked or seat in held for seat in seats):
            raise HTTPException(status_code=409, detail="One or more seats are unavailable")
    expires = datetime.now(timezone.utc) + timedelta(minutes=10)
    doc = {"event_id": payload.event_id, "user_id": current_user["id"], "seat_numbers": seats,
           "tier_name": payload.tier_name, "quantity": payload.quantity, "expires_at": expires}
    result = db["seat_holds"].insert_one(doc)
    publish_inventory(db, payload.event_id)
    return HoldResponse(hold_id=str(result.inserted_id), **{key: doc[key] for key in ("event_id", "seat_numbers", "tier_name", "quantity", "expires_at")})

@router.delete("/{hold_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hold(hold_id: str, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(hold_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid hold ID")
    hold_event = db["seat_holds"].find_one({"_id": oid, "user_id": current_user["id"]}, {"event_id": 1})
    result = db["seat_holds"].delete_one({"_id": oid, "user_id": current_user["id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Hold not found")
    publish_inventory(db, hold_event["event_id"] if hold_event else "")
