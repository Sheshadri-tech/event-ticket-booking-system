import secrets
from datetime import datetime, timezone
from typing import List
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import ReturnDocument
from app.api.deps import get_current_user, require_admin
from app.db.mongodb import get_database
from app.models.booking import BookingCreate, BookingResponse, QuoteRequest, QuoteResponse, TransferRequest

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])
PROMOS = {"WELCOME10": 0.10, "EARLY20": 0.20}

def _parse_oid(raw_id: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail=f"Invalid {label}")

def _money(value: float) -> float:
    return round(value, 2)

def _tier(event: dict, tier_name: str | None):
    return next((item for item in event.get("tiers", []) if item.get("name") == tier_name), None) if tier_name else None

def _addon_total(event: dict, addons: list) -> float:
    catalog = {item.get("name"): float(item.get("price", 0)) for item in event.get("addons", [])}
    return sum(catalog.get(item if isinstance(item, str) else item.get("name"), 0) * (item.get("quantity", 1) if isinstance(item, dict) else 1) for item in addons)

def _quote(event: dict, seats_booked: int, tier_name: str | None, promo_code: str | None, addons: list) -> dict:
    selected_tier = _tier(event, tier_name)
    if tier_name and not selected_tier:
        raise HTTPException(status_code=400, detail="Tier not found")
    base_amount = float((selected_tier or {}).get("price", event["price"])) * seats_booked + _addon_total(event, addons)
    promo = (promo_code or "").upper()
    if promo_code and promo not in PROMOS:
        raise HTTPException(status_code=400, detail="Invalid promo code")
    discount_amount = _money(base_amount * (PROMOS.get(promo, 0) + (0.10 if seats_booked >= 4 else 0)))
    net_amount = max(0, base_amount - discount_amount)
    convenience_fee = _money(net_amount * 0.05)
    gst_amount = _money(convenience_fee * 0.18)
    return {"base_amount": _money(base_amount), "discount_amount": discount_amount, "convenience_fee": convenience_fee, "gst_amount": gst_amount, "grand_total": _money(net_amount + convenience_fee + gst_amount)}

def _serialize_booking(doc: dict) -> BookingResponse:
    return BookingResponse(id=str(doc["_id"]), user_id=doc["user_id"], event_id=doc["event_id"], event_title=doc["event_title"], seats_booked=doc["seats_booked"], seat_numbers=doc.get("seat_numbers", []), total_amount=doc["total_amount"], status=doc["status"], booked_at=doc["booked_at"], base_amount=doc.get("base_amount", doc["total_amount"]), discount_amount=doc.get("discount_amount", 0), convenience_fee=doc.get("convenience_fee", 0), gst_amount=doc.get("gst_amount", 0), grand_total=doc.get("grand_total", doc["total_amount"]), promo_code=doc.get("promo_code"), addons=doc.get("addons", []), attendee_details=doc.get("attendee_details", {}), payment_method=doc.get("payment_method", "UPI"), ticket_hashes=doc.get("ticket_hashes", []), ticket_hash=doc.get("ticket_hash"))

def _active_other_holds(db, event_id: str, user_id: str):
    return db["seat_holds"].find({"event_id": event_id, "user_id": {"$ne": user_id}, "expires_at": {"$gt": datetime.now(timezone.utc)}})

@router.post("/quote", response_model=QuoteResponse)
def quote_booking(payload: QuoteRequest, db=Depends(get_database), _: dict = Depends(get_current_user)):
    event = db["events"].find_one({"_id": _parse_oid(payload.event_id, "event ID")})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return _quote(event, payload.seats_booked, payload.tier_name, payload.promo_code, payload.addons)

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    event_oid = _parse_oid(payload.event_id, "event ID")
    event = db["events"].find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    hold = None
    if payload.hold_id:
        hold = db["seat_holds"].find_one({"_id": _parse_oid(payload.hold_id, "hold ID"), "user_id": current_user["id"], "event_id": payload.event_id, "expires_at": {"$gt": datetime.now(timezone.utc)}})
        if not hold:
            raise HTTPException(status_code=409, detail="Hold is missing or expired")
    tier_name = payload.tier_name or (hold or {}).get("tier_name") or ((event.get("tiers") or [{}])[0].get("name") if event.get("tiers") else None)
    seat_numbers = [seat.strip().upper() for seat in (hold or {}).get("seat_numbers", [])] or [seat.strip().upper() for seat in payload.seat_numbers]
    if seat_numbers and len(seat_numbers) != payload.seats_booked:
        raise HTTPException(status_code=400, detail="seat_numbers must contain one seat for each ticket")
    booked_docs = db["bookings"].find({"event_id": payload.event_id, "status": "CONFIRMED"}, {"seat_numbers": 1})
    booked_seats = {seat for booking in booked_docs for seat in booking.get("seat_numbers", [])}
    other_hold_docs = list(_active_other_holds(db, payload.event_id, current_user["id"]))
    held_seats = {seat for item in other_hold_docs for seat in item.get("seat_numbers", [])}
    if tier_name and any(item.get("tier_name") == tier_name for item in other_hold_docs):
        raise HTTPException(status_code=409, detail="This tier is currently held by another attendee")
    if seat_numbers:
        if any(seat in booked_seats or seat in held_seats for seat in seat_numbers):
            raise HTTPException(status_code=409, detail="One or more requested seats are unavailable")
        if len(set(seat_numbers)) != len(seat_numbers):
            raise HTTPException(status_code=400, detail="Duplicate seats are not allowed")
    else:
        for row in range(10):
            for number in range(1, 11):
                candidate = f"{chr(65 + row)}{number}"
                if candidate not in booked_seats and candidate not in held_seats:
                    seat_numbers.append(candidate)
                if len(seat_numbers) == payload.seats_booked:
                    break
            if len(seat_numbers) == payload.seats_booked:
                break
    if len(seat_numbers) != payload.seats_booked:
        raise HTTPException(status_code=400, detail="Not enough available seats for this event")
    updated_event = db["events"].find_one_and_update({"_id": event_oid, "available_seats": {"$gte": payload.seats_booked}}, {"$inc": {"available_seats": -payload.seats_booked}}, return_document=ReturnDocument.AFTER)
    if not updated_event:
        raise HTTPException(status_code=400, detail="Not enough available seats for this event")
    if tier_name:
        tiers = updated_event.get("tiers", [])
        selected = _tier(updated_event, tier_name)
        if not selected or selected.get("available_seats", 0) < payload.seats_booked:
            db["events"].update_one({"_id": event_oid}, {"$inc": {"available_seats": payload.seats_booked}})
            raise HTTPException(status_code=400, detail="Not enough seats in this tier")
        for item in tiers:
            if item.get("name") == tier_name:
                item["available_seats"] -= payload.seats_booked
        db["events"].update_one({"_id": event_oid}, {"$set": {"tiers": tiers}})
    amounts = _quote(updated_event, payload.seats_booked, tier_name, payload.promo_code, payload.addons)
    hashes = [secrets.token_urlsafe(32) for _ in range(payload.seats_booked)]
    legacy_pricing = not payload.promo_code and not payload.addons and not payload.hold_id and not payload.attendee_details and not payload.tier_name
    booking_doc = {"user_id": current_user["id"], "event_id": payload.event_id, "event_title": updated_event["title"], "seats_booked": payload.seats_booked, "seat_numbers": seat_numbers, "total_amount": amounts["base_amount"] if legacy_pricing else amounts["grand_total"], "status": "CONFIRMED", "booked_at": datetime.now(timezone.utc), "tier_name": tier_name, "hold_id": payload.hold_id, "promo_code": payload.promo_code, "addons": payload.addons, "attendee_details": payload.attendee_details, "payment_method": payload.payment_method, "ticket_hashes": hashes, "ticket_hash": hashes[0], **amounts}
    result = db["bookings"].insert_one(booking_doc)
    booking_doc["_id"] = result.inserted_id
    if hold:
        db["seat_holds"].delete_one({"_id": hold["_id"]})
    return _serialize_booking(booking_doc)

@router.get("/me", response_model=List[BookingResponse])
def get_my_bookings(db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    return [_serialize_booking(doc) for doc in db["bookings"].find({"user_id": current_user["id"]}).sort("booked_at", -1)]

@router.get("/all", response_model=List[BookingResponse])
def get_all_bookings(db=Depends(get_database), _: dict = Depends(require_admin)):
    return [_serialize_booking(doc) for doc in db["bookings"].find().sort("booked_at", -1)]

@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(booking_id: str, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    booking = db["bookings"].find_one_and_update({"_id": _parse_oid(booking_id, "booking ID"), "user_id": current_user["id"], "status": "CONFIRMED"}, {"$set": {"status": "CANCELLED"}}, return_document=ReturnDocument.AFTER)
    if not booking:
        raise HTTPException(status_code=400, detail="Booking not found or already cancelled")
    db["events"].update_one({"_id": ObjectId(booking["event_id"])}, {"$inc": {"available_seats": booking["seats_booked"]}})
    if booking.get("tier_name"):
        event = db["events"].find_one({"_id": ObjectId(booking["event_id"])})
        for item in event.get("tiers", []):
            if item.get("name") == booking["tier_name"]:
                item["available_seats"] += booking["seats_booked"]
        db["events"].update_one({"_id": ObjectId(booking["event_id"])}, {"$set": {"tiers": event.get("tiers", [])}})
    return _serialize_booking(booking)

@router.post("/{booking_id}/transfer", response_model=BookingResponse)
def transfer_booking(booking_id: str, payload: TransferRequest, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    booking = db["bookings"].find_one({"_id": _parse_oid(booking_id, "booking ID"), "user_id": current_user["id"], "status": "CONFIRMED"})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    recipient = db["users"].find_one({"email": payload.recipient_email.lower()})
    if not recipient:
        raise HTTPException(status_code=404, detail="Recipient is not registered")
    hashes = [secrets.token_urlsafe(32) for _ in range(booking["seats_booked"])]
    updated = db["bookings"].find_one_and_update({"_id": booking["_id"]}, {"$set": {"user_id": str(recipient["_id"]), "ticket_hashes": hashes, "ticket_hash": hashes[0], "attendee_details": {"name": payload.recipient_name, "email": payload.recipient_email.lower()} }}, return_document=ReturnDocument.AFTER)
    return _serialize_booking(updated)
