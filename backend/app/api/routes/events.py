from datetime import datetime, timezone
from typing import List, Optional
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.api.deps import require_admin
from app.db.mongodb import get_database
from app.models.event import EventCreate, EventResponse, EventUpdate

router = APIRouter(prefix="/api/events", tags=["Events"])

def _serialize_event(doc: dict) -> EventResponse:
    return EventResponse(
        id=str(doc["_id"]),
        title=doc["title"],
        description=doc["description"],
        category=doc["category"],
        venue=doc["venue"],
        city=doc["city"],
        date=doc["date"],
        total_seats=doc["total_seats"],
        available_seats=doc["available_seats"],
        price=doc["price"],
    )

def _parse_object_id(event_id: str) -> ObjectId:
    try:
        return ObjectId(event_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid event ID")

@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate,
    db=Depends(get_database),
    admin: dict = Depends(require_admin),
):
    doc = payload.model_dump()
    doc["available_seats"] = payload.total_seats
    doc["created_by"] = admin["id"]
    doc["created_at"] = datetime.now(timezone.utc)
    result = db["events"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return _serialize_event(doc)

@router.get("", response_model=List[EventResponse])
def list_events(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    db=Depends(get_database),
):
    query = {}
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
        ]
    if category:
        query["category"] = {"$regex": f"^{category}$", "$options": "i"}
    if city:
        query["city"] = {"$regex": f"^{city}$", "$options": "i"}

    cursor = db["events"].find(query).sort("date", 1)
    return [_serialize_event(doc) for doc in cursor]


@router.get("/{event_id}/seats")
def get_event_seats(event_id: str, db=Depends(get_database)):
    oid = _parse_object_id(event_id)
    event = db["events"].find_one({"_id": oid})
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    bookings = db["bookings"].find(
        {"event_id": event_id, "status": "CONFIRMED"},
        {"seat_numbers": 1},
    )
    booked_seats = sorted({seat for booking in bookings for seat in booking.get("seat_numbers", [])})
    return {
        "event_id": event_id,
        "total_seats": event["total_seats"],
        "available_seats": event["available_seats"],
        "booked_seats": booked_seats,
    }

@router.get("/{event_id}", response_model=EventResponse)
def get_event(event_id: str, db=Depends(get_database)):
    oid = _parse_object_id(event_id)
    doc = db["events"].find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return _serialize_event(doc)

@router.put("/{event_id}", response_model=EventResponse)
def update_event(
    event_id: str,
    payload: EventUpdate,
    db=Depends(get_database),
    _: dict = Depends(require_admin),
):
    oid = _parse_object_id(event_id)
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields provided to update")
    updated = db["events"].find_one_and_update(
        {"_id": oid},
        {"$set": updates},
        return_document=True,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return _serialize_event(updated)

@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: str,
    db=Depends(get_database),
    _: dict = Depends(require_admin),
):
    oid = _parse_object_id(event_id)
    result = db["events"].delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
