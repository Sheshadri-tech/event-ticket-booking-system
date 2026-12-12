import secrets
import string
from datetime import datetime, timezone
from typing import List
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Header, status
from pymongo import ReturnDocument
from app.api.deps import get_current_user, require_admin
from app.db.mongodb import get_database
from app.core.pricing import quote_booking_amounts, tier_for_event
from app.models.booking import BookingCreate, BookingResponse, QuoteRequest, QuoteResponse, TransferRequest
from app.api.routes.payments import get_bin_offer, get_gift_card
from app.services.notifications import create_notification
from app.services.inventory import publish_inventory
from app.services.realtime import user_manager
from app.services.idempotency import begin_request, complete_request

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])
def _parse_oid(raw_id: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail=f"Invalid {label}")

def _serialize_booking(doc: dict) -> BookingResponse:
    return BookingResponse(id=str(doc["_id"]), user_id=doc["user_id"], event_id=doc["event_id"], event_title=doc["event_title"], seats_booked=doc["seats_booked"], seat_numbers=doc.get("seat_numbers", []), total_amount=doc["total_amount"], status=doc["status"], booked_at=doc["booked_at"], base_amount=doc.get("base_amount", doc["total_amount"]), discount_amount=doc.get("discount_amount", 0), convenience_fee=doc.get("convenience_fee", 0), gst_amount=doc.get("gst_amount", 0), grand_total=doc.get("grand_total", doc["total_amount"]), promo_code=doc.get("promo_code"), addons=doc.get("addons", []), attendee_details=doc.get("attendee_details", {}), payment_method=doc.get("payment_method", "UPI"), ticket_hashes=doc.get("ticket_hashes", []), ticket_hash=doc.get("ticket_hash"), payment_split=doc.get("payment_split", {}), fulfillment_type=doc.get("fulfillment_type", "M_TICKET"), pickup_code=doc.get("pickup_code"), pickup_status=doc.get("pickup_status"))

def _pickup_code(db):
    while True:
        code = "PK-" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        if not db["bookings"].find_one({"pickup_code": code}):
            return code

def _resolve_fulfillment_type(event: dict, requested: str) -> str:
    fulfillment_type = "BOX_OFFICE_PICKUP" if event.get("delivery_mode", "BOTH") == "BOX_OFFICE_PICKUP" else requested
    if event.get("delivery_mode", "BOTH") == "M_TICKET" and fulfillment_type == "BOX_OFFICE_PICKUP":
        raise HTTPException(status_code=400, detail="This event only supports M-Ticket delivery")
    return fulfillment_type


def _payment_split(db, user: dict, amounts: dict, payload) -> dict:
    bin_offer = get_bin_offer(payload.card_number)
    bin_discount = 0.0
    if bin_offer:
        bin_discount = min(float(bin_offer["max_discount"]), amounts["base_amount"] * bin_offer["discount_percent"] / 100) if bin_offer["offer_type"] == "PERCENTAGE" else float(bin_offer["flat_discount"])
    remaining = max(0.0, round(amounts["grand_total"] - bin_discount, 2))
    wallet_limit = float(payload.wallet_amount) if payload.wallet_amount is not None else float(user.get("wallet_balance", 0))
    wallet_applied = min(remaining, max(0.0, wallet_limit)) if payload.use_wallet or payload.wallet_amount is not None else 0.0
    remaining = round(remaining - wallet_applied, 2)
    points_limit = int(payload.loyalty_points) if payload.loyalty_points is not None else int(user.get("loyalty_points", 0))
    loyalty_applied = min(remaining, max(0, points_limit)) if payload.use_loyalty_points or payload.loyalty_points is not None else 0.0
    remaining = round(remaining - loyalty_applied, 2)
    gift = get_gift_card(db, payload.gift_card_code)
    gift_card_applied = min(remaining, float(gift["balance"])) if gift else 0.0
    remaining = round(remaining - gift_card_applied, 2)
    return {"bin_discount": round(bin_discount, 2), "wallet_applied": round(wallet_applied, 2), "loyalty_applied": round(loyalty_applied, 2), "gift_card_applied": round(gift_card_applied, 2), "payable_amount": remaining, "payment_split": {"wallet": round(wallet_applied, 2), "loyalty_points": round(loyalty_applied, 2), "gift_card": round(gift_card_applied, 2), "upi_card": remaining}}


def _deduct_split(db, user: dict, payload, split: dict):
    wallet = split["wallet_applied"]
    points = int(split["loyalty_applied"])
    gift = split["gift_card_applied"]
    if wallet:
        updated = db["users"].find_one_and_update({"_id": user["_id"], "wallet_balance": {"$gte": wallet}}, {"$inc": {"wallet_balance": -wallet}}, return_document=ReturnDocument.AFTER)
        if not updated:
            raise HTTPException(status_code=409, detail="Wallet balance changed; please retry")
    if points:
        updated = db["users"].find_one_and_update({"_id": user["_id"], "loyalty_points": {"$gte": points}}, {"$inc": {"loyalty_points": -points}}, return_document=ReturnDocument.AFTER)
        if not updated:
            if wallet:
                db["users"].update_one({"_id": user["_id"]}, {"$inc": {"wallet_balance": wallet}})
            raise HTTPException(status_code=409, detail="Loyalty balance changed; please retry")
    if gift:
        card = get_gift_card(db, payload.gift_card_code)
        updated = db["gift_cards"].find_one_and_update({"_id": card["_id"], "balance": {"$gte": gift}}, {"$inc": {"balance": -gift}}, return_document=ReturnDocument.AFTER)
        if not updated:
            if wallet:
                db["users"].update_one({"_id": user["_id"]}, {"$inc": {"wallet_balance": wallet}})
            if points:
                db["users"].update_one({"_id": user["_id"]}, {"$inc": {"loyalty_points": points}})
            raise HTTPException(status_code=409, detail="Gift card balance changed; please retry")

def _active_other_holds(db, event_id: str, user_id: str):
    return db["seat_holds"].find({"event_id": event_id, "user_id": {"$ne": user_id}, "expires_at": {"$gt": datetime.now(timezone.utc)}})

@router.post("/quote", response_model=QuoteResponse)
def quote_booking(payload: QuoteRequest, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    event = db["events"].find_one({"_id": _parse_oid(payload.event_id, "event ID")})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    amounts = quote_booking_amounts(event, payload.seats_booked, payload.tier_name, payload.promo_code, payload.addons)
    split = _payment_split(db, current_user, amounts, payload)
    return {**amounts, **split}

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate, idempotency_key: str | None = Header(None, alias="Idempotency-Key"), db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    replay = begin_request(db, current_user["id"], idempotency_key, payload)
    if replay:
        return BookingResponse.model_validate(replay)
    event_oid = _parse_oid(payload.event_id, "event ID")
    event = db["events"].find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    fulfillment_type = _resolve_fulfillment_type(event, payload.fulfillment_type)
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
        selected = tier_for_event(updated_event, tier_name)
        if not selected or selected.get("available_seats", 0) < payload.seats_booked:
            db["events"].update_one({"_id": event_oid}, {"$inc": {"available_seats": payload.seats_booked}})
            raise HTTPException(status_code=400, detail="Not enough seats in this tier")
        for item in tiers:
            if item.get("name") == tier_name:
                item["available_seats"] -= payload.seats_booked
        db["events"].update_one({"_id": event_oid}, {"$set": {"tiers": tiers}})
    amounts = quote_booking_amounts(updated_event, payload.seats_booked, tier_name, payload.promo_code, payload.addons)
    split = _payment_split(db, current_user, amounts, payload)
    _deduct_split(db, current_user, payload, split)
    hashes = [secrets.token_urlsafe(32) for _ in range(payload.seats_booked)]
    legacy_pricing = not payload.promo_code and not payload.addons and not payload.hold_id and not payload.attendee_details and not payload.tier_name
    booking_doc = {"user_id": current_user["id"], "event_id": payload.event_id, "event_title": updated_event["title"], "seats_booked": payload.seats_booked, "seat_numbers": seat_numbers, "total_amount": amounts["base_amount"] if legacy_pricing else amounts["grand_total"], "status": "CONFIRMED", "booked_at": datetime.now(timezone.utc), "tier_name": tier_name, "hold_id": payload.hold_id, "promo_code": payload.promo_code, "addons": payload.addons, "attendee_details": payload.attendee_details, "payment_method": payload.payment_method, "ticket_hashes": hashes, "ticket_hash": hashes[0], "payment_split": split["payment_split"], "fulfillment_type": fulfillment_type, **amounts}
    if fulfillment_type == "BOX_OFFICE_PICKUP":
        booking_doc["pickup_code"] = _pickup_code(db)
        booking_doc["pickup_status"] = "PENDING_PICKUP"
    result = db["bookings"].insert_one(booking_doc)
    booking_doc["_id"] = result.inserted_id
    if hold:
        db["seat_holds"].delete_one({"_id": hold["_id"]})
        db["active_carts"].delete_one({"user_id": current_user["id"], "event_id": payload.event_id})
        user_manager.broadcast(current_user["id"], {"type": "HOLD_RELEASED", "hold_id": payload.hold_id, "event_id": payload.event_id})
    create_notification(db, current_user["id"], "BOOKING_CONFIRMED", "Booking confirmed", f"Your booking for {updated_event['title']} is confirmed.", {"booking_id": str(result.inserted_id), "event_id": payload.event_id})
    publish_inventory(db, payload.event_id)
    response = _serialize_booking(booking_doc)
    complete_request(db, current_user["id"], idempotency_key, payload, response.model_dump(mode="json"))
    return response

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
    publish_inventory(db, booking["event_id"])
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
    create_notification(db, str(recipient["_id"]), "TICKET_TRANSFERRED", "Ticket transferred", f"A ticket for {booking['event_title']} was transferred to you.", {"booking_id": booking_id})
    return _serialize_booking(updated)
