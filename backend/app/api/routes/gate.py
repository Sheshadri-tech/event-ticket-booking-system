from datetime import datetime, timezone
import secrets
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo import ReturnDocument
from app.api.deps import require_admin
from app.db.mongodb import get_database

router = APIRouter(prefix="/api/gate", tags=["Gate and Box Office"])

def _find_booking(db, event_id: str, ticket_hash: str):
    return db["bookings"].find_one({"event_id": event_id, "status": "CONFIRMED", "$or": [{"ticket_hashes": ticket_hash}, {"ticket_hash": ticket_hash}]})

def _scan(event_id, ticket_hash, gate_name, action, db):
    now = datetime.now(timezone.utc)
    booking = _find_booking(db, event_id, ticket_hash)
    if not booking:
        return {"status": "INVALID", "message": "Invalid ticket or wrong event"}
    previous = db["gate_scans"].find_one({"event_id": event_id, "ticket_hash": ticket_hash, "action": "CHECK_IN", "active": True})
    if action == "CHECK_IN" and previous:
        return {"status": "ALREADY_SCANNED", "scanned_at": previous["scanned_at"], "tier_name": booking.get("tier_name", "General")}
    if action == "CHECK_OUT":
        if not previous:
            return {"status": "NOT_CHECKED_IN", "tier_name": booking.get("tier_name", "General")}
        db["gate_scans"].update_one({"_id": previous["_id"]}, {"$set": {"active": False, "checked_out_at": now}})
        return {"status": "CHECKED_OUT", "checked_out_at": now, "tier_name": booking.get("tier_name", "General")}
    db["gate_scans"].insert_one({"event_id": event_id, "ticket_hash": ticket_hash, "booking_id": str(booking["_id"]), "tier_name": booking.get("tier_name", "General"), "gate_name": gate_name, "action": action, "active": True, "scanned_at": now})
    return {"status": "VALID_ENTRY", "scanned_at": now, "tier_name": booking.get("tier_name", "General")}

@router.post("/scan")
def scan(payload: dict, db=Depends(get_database), _: dict = Depends(require_admin)):
    if payload.get("action") not in {"CHECK_IN", "CHECK_OUT"}:
        raise HTTPException(status_code=422, detail="Invalid scan action")
    return _scan(payload["event_id"], payload["ticket_hash"], payload.get("gate_name", "Main"), payload["action"], db)

@router.get("/events/{event_id}/offline-manifest")
def offline_manifest(event_id: str, db=Depends(get_database), _: dict = Depends(require_admin)):
    tickets = []
    for booking in db["bookings"].find({"event_id": event_id, "status": "CONFIRMED"}):
        for token in booking.get("ticket_hashes", [booking.get("ticket_hash")]):
            if token:
                tickets.append({"ticket_hash": token, "tier_name": booking.get("tier_name", "General"), "booking_id": str(booking["_id"])})
    return {"event_id": event_id, "generated_at": datetime.now(timezone.utc), "tickets": tickets}

@router.post("/sync-offline")
def sync_offline(payload: dict, db=Depends(get_database), _: dict = Depends(require_admin)):
    results = [_scan(item["event_id"], item["ticket_hash"], item.get("gate_name", "Offline"), item.get("action", "CHECK_IN"), db) for item in payload.get("scans", [])]
    return {"synced": len(results), "results": results}

@router.get("/events/{event_id}/footfall")
def footfall(event_id: str, db=Depends(get_database), _: dict = Depends(require_admin)):
    confirmed = list(db["bookings"].find({"event_id": event_id, "status": "CONFIRMED"}))
    active = list(db["gate_scans"].find({"event_id": event_id, "active": True}))
    checked = {}
    for scan in active:
        checked[scan.get("tier_name", "General")] = checked.get(scan.get("tier_name", "General"), 0) + 1
    per_tier = []
    for booking in confirmed:
        tier = booking.get("tier_name", "General")
        item = next((row for row in per_tier if row["tier_name"] == tier), None)
        if not item:
            item = {"tier_name": tier, "checked_in": checked.get(tier, 0), "pending": 0}; per_tier.append(item)
        item["pending"] += booking.get("seats_booked", 0) - (1 if any(scan.get("booking_id") == str(booking["_id"]) for scan in active) else 0)
    return {"checked_in": len(active), "pending": sum(item["pending"] for item in per_tier), "per_tier": per_tier}

@router.post("/box-office", status_code=201)
def box_office(payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    if payload.get("payment_method") not in {"CASH", "UPI", "CARD"}:
        raise HTTPException(status_code=422, detail="Box office accepts Cash, UPI or Card")
    try:
        event = db["events"].find_one({"_id": ObjectId(payload["event_id"])})
    except Exception:
        event = None
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    quantity = int(payload.get("quantity", 1)); tier_name = payload.get("tier_name") or "General"
    tier = next((item for item in event.get("tiers", []) if item.get("name") == tier_name), None)
    if tier and tier.get("available_seats", 0) < quantity:
        raise HTTPException(status_code=400, detail="Not enough tickets available")
    hashes = [secrets.token_urlsafe(32) for _ in range(quantity)]
    if tier:
        tiers = event.get("tiers", []); tier["available_seats"] -= quantity
        db["events"].update_one({"_id": event["_id"]}, {"$inc": {"available_seats": -quantity}, "$set": {"tiers": tiers}})
    total = round(float((tier or {}).get("price", event["price"])) * quantity, 2)
    doc = {"user_id": admin["id"], "event_id": payload["event_id"], "event_title": event["title"], "tier_name": tier_name, "seats_booked": quantity, "seat_numbers": [], "total_amount": total, "grand_total": total, "status": "CONFIRMED", "ticket_type": "BOX_OFFICE", "payment_method": payload["payment_method"], "ticket_hashes": hashes, "ticket_hash": hashes[0], "attendee_details": {"name": payload.get("customer_name", "Walk-in"), "email": payload.get("customer_email", "")}, "booked_at": datetime.now(timezone.utc)}
    result = db["bookings"].insert_one(doc)
    return {"booking_id": str(result.inserted_id), "ticket_hashes": hashes, "payment_method": payload["payment_method"], "total_amount": total}
