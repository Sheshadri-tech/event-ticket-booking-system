from datetime import datetime, timedelta, timezone
from bson import ObjectId
from pymongo import ReturnDocument
from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_current_user
from app.db.mongodb import get_database
from app.models.hold import CartUpdate, HoldCreate, HoldResponse
from app.services.inventory import publish_inventory
from app.services.realtime import user_manager

router = APIRouter(prefix="/api/holds", tags=["Seat holds"])


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

def active_holds(db, event_id: str, exclude_user: str | None = None):
    query = {"event_id": event_id, "expires_at": {"$gt": datetime.now(timezone.utc)}}
    if exclude_user:
        query["user_id"] = {"$ne": exclude_user}
    return list(db["seat_holds"].find(query))


def extend_hold_payment_window(db, hold_id: str, user_id: str | None = None):
    try:
        oid = ObjectId(hold_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid hold ID")
    hold = db["seat_holds"].find_one({"_id": oid})
    if not hold or (user_id and hold.get("user_id") != user_id):
        raise HTTPException(status_code=404, detail="Hold not found")
    now = datetime.now(timezone.utc)
    expires_at = _as_utc(hold["expires_at"])
    if expires_at <= now:
        raise HTTPException(status_code=410, detail="Hold has expired")
    if not hold.get("grace_extended"):
        updated = db["seat_holds"].find_one_and_update(
            {"_id": oid, "grace_extended": {"$ne": True}, "expires_at": {"$gt": now}},
            {"$set": {"expires_at": expires_at + timedelta(minutes=5), "payment_in_progress": True, "grace_extended": True}},
            return_document=ReturnDocument.AFTER,
        )
        hold = updated or db["seat_holds"].find_one({"_id": oid})
    return hold


def _payment_window_response(hold: dict, hold_id: str) -> dict:
    return {"hold_id": hold_id, "expires_at": hold["expires_at"], "payment_in_progress": bool(hold.get("payment_in_progress")), "grace_extended": bool(hold.get("grace_extended"))}


@router.post("/{hold_id}/extend-payment-window")
def extend_payment_window(hold_id: str, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    hold = extend_hold_payment_window(db, hold_id, current_user["id"])
    return _payment_window_response(hold, hold_id)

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
    db["seat_holds"].delete_many({
        "event_id": payload.event_id,
        "user_id": current_user["id"],
        "expires_at": {"$gt": datetime.now(timezone.utc)},
    })
    doc = {"event_id": payload.event_id, "user_id": current_user["id"], "seat_numbers": seats,
           "tier_name": payload.tier_name, "quantity": payload.quantity, "expires_at": expires,
           "addons": payload.addons, "promo_code": payload.promo_code}
    result = db["seat_holds"].insert_one(doc)
    cart = {"user_id": current_user["id"], "event_id": payload.event_id, "hold_id": str(result.inserted_id),
            "seat_numbers": seats, "tier_name": payload.tier_name, "quantity": payload.quantity,
            "addons": payload.addons, "promo_code": payload.promo_code, "expires_at": expires,
            "updated_at": datetime.now(timezone.utc)}
    db["active_carts"].replace_one({"user_id": current_user["id"], "event_id": payload.event_id}, cart, upsert=True)
    publish_inventory(db, payload.event_id)
    return HoldResponse(hold_id=str(result.inserted_id), **{key: doc[key] for key in ("event_id", "seat_numbers", "tier_name", "quantity", "expires_at", "addons", "promo_code")})


@router.get("/active")
def active_holds_for_user(db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    holds = db["seat_holds"].find({"user_id": current_user["id"], "expires_at": {"$gt": now}}).sort("expires_at", 1)
    result = []
    for hold in holds:
        remaining = max(0, int((_as_utc(hold["expires_at"]) - now).total_seconds()))
        cart = db["active_carts"].find_one({"user_id": current_user["id"], "event_id": hold["event_id"]}) or hold
        result.append({
            "hold_id": str(hold["_id"]),
            "user_id": current_user["id"],
            "event_id": hold["event_id"],
            "seat_numbers": hold.get("seat_numbers", []),
            "tier_name": hold.get("tier_name"),
            "quantity": hold.get("quantity", 0),
            "expires_at": hold["expires_at"],
            "remaining_seconds": remaining,
            "payment_in_progress": bool(hold.get("payment_in_progress")),
            "grace_extended": bool(hold.get("grace_extended")),
            "cart": {"addons": cart.get("addons", []), "promo_code": cart.get("promo_code")},
        })
    return result


@router.put("/{hold_id}/cart")
def update_hold_cart(hold_id: str, payload: CartUpdate, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(hold_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid hold ID")
    hold = db["seat_holds"].find_one({"_id": oid, "user_id": current_user["id"], "expires_at": {"$gt": datetime.now(timezone.utc)}})
    if not hold:
        raise HTTPException(status_code=404, detail="Active hold not found")
    updates = {"addons": payload.addons, "promo_code": payload.promo_code}
    db["seat_holds"].update_one({"_id": oid}, {"$set": updates})
    db["active_carts"].update_one({"user_id": current_user["id"], "event_id": hold["event_id"]}, {"$set": {**updates, "updated_at": datetime.now(timezone.utc)}})
    cart = {"addons": payload.addons, "promo_code": payload.promo_code}
    user_manager.broadcast(current_user["id"], {"type": "CART_SYNC", "hold_id": hold_id, "event_id": hold["event_id"], "cart": cart})
    return {"hold_id": hold_id, "event_id": hold["event_id"], "cart": cart}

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
    if hold_event:
        db["active_carts"].delete_one({"user_id": current_user["id"], "event_id": hold_event["event_id"]})
        user_manager.broadcast(current_user["id"], {"type": "HOLD_RELEASED", "hold_id": hold_id, "event_id": hold_event["event_id"]})
