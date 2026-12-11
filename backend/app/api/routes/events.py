from datetime import datetime, timezone
from typing import List, Optional
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.api.deps import get_current_user, require_admin
from app.db.mongodb import get_database
from app.models.event import EventCreate, EventResponse, EventUpdate, ReviewCreate, ReviewResponse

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
        banner_url=doc.get("banner_url"), language=doc.get("language"), indoor_outdoor=doc.get("indoor_outdoor"),
        age_limit=doc.get("age_limit"), entry_rule=doc.get("entry_rule", "All"), refund_policy=doc.get("refund_policy"),
        lineup=doc.get("lineup", []), schedule=doc.get("schedule", []), faqs=doc.get("faqs", []),
        tiers=doc.get("tiers", []), addons=doc.get("addons", []),
        delivery_mode=doc.get("delivery_mode", "BOTH"),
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
    if not doc["tiers"]:
        doc["tiers"] = [{"name": "General", "price": payload.price, "total_seats": payload.total_seats, "available_seats": payload.total_seats}]
    else:
        doc["tiers"] = [{**tier, "available_seats": tier.get("available_seats", tier.get("total_seats", 0))} for tier in doc["tiers"]]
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
    language: Optional[str] = Query(None),
    indoor_outdoor: Optional[str] = Query(None),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    db=Depends(get_database),
):
    query = {}
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
            {"venue": {"$regex": search, "$options": "i"}},
            {"lineup.artist": {"$regex": search, "$options": "i"}},
        ]
    if category:
        query["category"] = {"$regex": f"^{category}$", "$options": "i"}
    if city:
        query["city"] = {"$regex": f"^{city}$", "$options": "i"}
    if language:
        query["language"] = {"$regex": f"^{language}$", "$options": "i"}
    if indoor_outdoor:
        query["indoor_outdoor"] = {"$regex": f"^{indoor_outdoor}$", "$options": "i"}
    if min_price is not None or max_price is not None:
        query["price"] = {key: value for key, value in (("$gte", min_price), ("$lte", max_price)) if value is not None}
    if date_from is not None or date_to is not None:
        query["date"] = {key: value for key, value in (("$gte", date_from), ("$lte", date_to)) if value is not None}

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

@router.post("/{event_id}/waitlist", status_code=status.HTTP_201_CREATED)
def join_waitlist(event_id: str, payload: dict | None = None, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    oid = _parse_object_id(event_id)
    event = db["events"].find_one({"_id": oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    tier_name = (payload or {}).get("tier_name")
    if event.get("available_seats", 0) > 0 and not tier_name:
        raise HTTPException(status_code=400, detail="Event is not sold out")
    if tier_name:
        tier = next((item for item in event.get("tiers", []) if item.get("name") == tier_name), None)
        if not tier:
            raise HTTPException(status_code=404, detail="Tier not found")
        if tier.get("available_seats", 0) > 0:
            raise HTTPException(status_code=400, detail="Tier is not sold out")
    doc = {"event_id": event_id, "user_id": current_user["id"], "tier_name": tier_name, "created_at": datetime.now(timezone.utc)}
    try:
        result = db["waitlists"].insert_one(doc)
    except Exception:
        raise HTTPException(status_code=409, detail="Already on the waitlist")
    return {"id": str(result.inserted_id), "event_id": event_id, "tier_name": tier_name}

@router.post("/{event_id}/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def create_review(event_id: str, payload: ReviewCreate, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    oid = _parse_object_id(event_id)
    if not db["events"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Event not found")
    if not db["bookings"].find_one({"event_id": event_id, "user_id": current_user["id"], "status": "CONFIRMED"}):
        raise HTTPException(status_code=403, detail="Only attendees with a confirmed booking can review this event")
    doc = {"event_id": event_id, "user_id": current_user["id"], "user_name": current_user["name"],
           **payload.model_dump(), "created_at": datetime.now(timezone.utc)}
    try:
        result = db["reviews"].insert_one(doc)
    except Exception:
        raise HTTPException(status_code=409, detail="You have already reviewed this event")
    return ReviewResponse(id=str(result.inserted_id), **{key: doc[key] for key in ("rating", "comment", "user_name", "created_at")})

@router.get("/{event_id}/reviews", response_model=list[ReviewResponse])
def list_reviews(event_id: str, db=Depends(get_database)):
    _parse_object_id(event_id)
    return [ReviewResponse(id=str(doc["_id"]), rating=doc["rating"], comment=doc["comment"], user_name=doc["user_name"], created_at=doc["created_at"]) for doc in db["reviews"].find({"event_id": event_id}).sort("created_at", -1)]
