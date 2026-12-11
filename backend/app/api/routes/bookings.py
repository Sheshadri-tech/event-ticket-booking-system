from datetime import datetime, timezone
from typing import List
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import ReturnDocument
from app.api.deps import get_current_user, require_admin
from app.db.mongodb import get_database
from app.models.booking import BookingCreate, BookingResponse

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])

def _parse_oid(raw_id: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {label}")

def _serialize_booking(doc: dict) -> BookingResponse:
    return BookingResponse(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        event_id=doc["event_id"],
        event_title=doc["event_title"],
        seats_booked=doc["seats_booked"],
        seat_numbers=doc.get("seat_numbers", []),
        total_amount=doc["total_amount"],
        status=doc["status"],
        booked_at=doc["booked_at"],
    )

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    event_oid = _parse_oid(payload.event_id, "event ID")
    event = db["events"].find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    confirmed_bookings = db["bookings"].find(
        {"event_id": payload.event_id, "status": "CONFIRMED"},
        {"seat_numbers": 1},
    )
    booked_seats = {
        seat
        for booking in confirmed_bookings
        for seat in booking.get("seat_numbers", [])
    }
    if "seat_numbers" in payload.model_fields_set:
        seat_numbers = [seat.strip().upper() for seat in payload.seat_numbers]
        if len(seat_numbers) != payload.seats_booked or len(set(seat_numbers)) != len(seat_numbers):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="seat_numbers must contain one unique seat for each booked seat",
            )
        valid_seats = {
            f"{chr(65 + row)}{number}"
            for row in range(10)
            for number in range(1, 11)
        }
        if any(seat not in valid_seats for seat in seat_numbers):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more seat labels are invalid")
        if any(seat in booked_seats for seat in seat_numbers):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="One or more requested seats are already booked")
    else:
        seat_numbers = []
        for row in range(10):
            for number in range(1, 11):
                candidate = f"{chr(65 + row)}{number}"
                if candidate not in booked_seats:
                    seat_numbers.append(candidate)
                if len(seat_numbers) == payload.seats_booked:
                    break
            if len(seat_numbers) == payload.seats_booked:
                break
        if len(seat_numbers) != payload.seats_booked:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Not enough available seats for this event")

    updated_event = db["events"].find_one_and_update(
        {"_id": event_oid, "available_seats": {"$gte": payload.seats_booked}},
        {"$inc": {"available_seats": -payload.seats_booked}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated_event:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not enough available seats for this event",
        )

    booking_doc = {
        "user_id": current_user["id"],
        "event_id": payload.event_id,
        "event_title": updated_event["title"],
        "seats_booked": payload.seats_booked,
        "seat_numbers": seat_numbers,
        "total_amount": round(payload.seats_booked * updated_event["price"], 2),
        "status": "CONFIRMED",
        "booked_at": datetime.now(timezone.utc),
    }
    result = db["bookings"].insert_one(booking_doc)
    booking_doc["_id"] = result.inserted_id
    return _serialize_booking(booking_doc)

@router.get("/me", response_model=List[BookingResponse])
def get_my_bookings(
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    cursor = db["bookings"].find({"user_id": current_user["id"]}).sort("booked_at", -1)
    return [_serialize_booking(doc) for doc in cursor]

@router.get("/all", response_model=List[BookingResponse])
def get_all_bookings(
    db=Depends(get_database),
    _: dict = Depends(require_admin),
):
    cursor = db["bookings"].find().sort("booked_at", -1)
    return [_serialize_booking(doc) for doc in cursor]

@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: str,
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    booking_oid = _parse_oid(booking_id, "booking ID")
    booking = db["bookings"].find_one_and_update(
        {
            "_id": booking_oid,
            "user_id": current_user["id"],
            "status": "CONFIRMED",
        },
        {"$set": {"status": "CANCELLED"}},
        return_document=ReturnDocument.AFTER,
    )
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Booking not found or already cancelled",
        )

    db["events"].update_one(
        {"_id": ObjectId(booking["event_id"])},
        {"$inc": {"available_seats": booking["seats_booked"]}},
    )
    return _serialize_booking(booking)
