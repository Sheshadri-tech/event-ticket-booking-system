import csv
import io
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response, status
from bson import ObjectId
from pymongo import ReturnDocument
from app.api.deps import require_admin
from app.db.mongodb import get_database

router = APIRouter(prefix="/api/organiser", tags=["Organiser Studio"])
LIFECYCLE_STATES = {"DRAFT", "SCHEDULED", "PUBLISHED", "CANCELLED"}
TEAM_ROLES = {"MANAGER", "FINANCE", "GATE_STAFF"}

def _event(db, event_id: str, admin: dict):
    try:
        oid = ObjectId(event_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid event ID")
    event = db["events"].find_one({"_id": oid, "created_by": admin["id"]})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event

@router.post("/kyc", status_code=status.HTTP_201_CREATED)
def submit_kyc(payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    required = {"pan", "gstin", "bank_account", "ifsc"}
    if not required.issubset(payload):
        raise HTTPException(status_code=422, detail="PAN, GSTIN, bank account and IFSC are required")
    doc = {**payload, "user_id": admin["id"], "approval_status": "PENDING", "updated_at": datetime.now(timezone.utc)}
    updated = db["organiser_kyc"].find_one_and_update({"user_id": admin["id"]}, {"$set": doc}, upsert=True, return_document=ReturnDocument.AFTER)
    return {key: updated[key] for key in ("pan", "gstin", "bank_account", "ifsc", "approval_status")}

@router.get("/kyc/me")
def get_kyc(db=Depends(get_database), admin: dict = Depends(require_admin)):
    doc = db["organiser_kyc"].find_one({"user_id": admin["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="KYC not submitted")
    return {key: doc.get(key) for key in ("pan", "gstin", "bank_account", "ifsc", "approval_status")}

@router.post("/team", status_code=status.HTTP_201_CREATED)
def invite_team_member(payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    if payload.get("role") not in TEAM_ROLES or not payload.get("email"):
        raise HTTPException(status_code=422, detail="A valid team role and email are required")
    doc = {"organiser_id": admin["id"], "email": payload["email"].lower(), "name": payload.get("name", ""), "role": payload["role"], "status": "INVITED", "created_at": datetime.now(timezone.utc)}
    result = db["organiser_team"].insert_one(doc)
    return {"id": str(result.inserted_id), **{key: doc[key] for key in ("email", "name", "role", "status")}}

def update_lifecycle(event_id: str, payload: dict, db, admin):
    if payload.get("state") not in LIFECYCLE_STATES:
        raise HTTPException(status_code=422, detail="Invalid lifecycle state")
    event = _event(db, event_id, admin)
    updated = db["events"].find_one_and_update({"_id": event["_id"]}, {"$set": {"lifecycle_state": payload["state"], "sessions": payload.get("sessions", event.get("sessions", []))}}, return_document=ReturnDocument.AFTER)
    return {"id": str(updated["_id"]), "lifecycle_state": updated["lifecycle_state"], "sessions": updated.get("sessions", [])}

@router.put("/events/{event_id}/lifecycle")
def put_lifecycle(event_id: str, payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    return update_lifecycle(event_id, payload, db, admin)

@router.post("/events/{event_id}/lifecycle")
def post_lifecycle(event_id: str, payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    return update_lifecycle(event_id, payload, db, admin)

@router.post("/promos", status_code=status.HTTP_201_CREATED)
def create_promo(payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    if not payload.get("code") or not payload.get("discount_percent"):
        raise HTTPException(status_code=422, detail="Code and discount_percent are required")
    if payload.get("event_id"):
        _event(db, payload["event_id"], admin)
    doc = {**payload, "code": payload["code"].upper(), "organiser_id": admin["id"], "created_at": datetime.now(timezone.utc)}
    result = db["organiser_promos"].insert_one(doc)
    return {"id": str(result.inserted_id), **{key: doc[key] for key in payload}}

@router.get("/promos")
def list_promos(db=Depends(get_database), admin: dict = Depends(require_admin)):
    return [{"id": str(doc["_id"]), **{key: doc[key] for key in doc if key not in {"_id", "organiser_id", "created_at"}}} for doc in db["organiser_promos"].find({"organiser_id": admin["id"]}).sort("created_at", -1)]

@router.post("/comp-tickets", status_code=status.HTTP_201_CREATED)
def issue_comp_tickets(payload: dict, db=Depends(get_database), admin: dict = Depends(require_admin)):
    event = _event(db, payload["event_id"], admin)
    quantity = int(payload.get("quantity", 1))
    tier_name = payload.get("tier_name") or (event.get("tiers") or [{"name": "General"}])[0]["name"]
    tier = next((item for item in event.get("tiers", []) if item.get("name") == tier_name), None)
    if not tier or tier.get("available_seats", 0) < quantity:
        raise HTTPException(status_code=400, detail="Not enough tier capacity")
    hashes = [secrets.token_urlsafe(32) for _ in range(quantity)]
    tiers = event.get("tiers", [])
    for item in tiers:
        if item.get("name") == tier_name:
            item["available_seats"] -= quantity
    db["events"].update_one({"_id": event["_id"]}, {"$inc": {"available_seats": -quantity}, "$set": {"tiers": tiers}})
    doc = {"user_id": admin["id"], "event_id": payload["event_id"], "event_title": event["title"], "tier_name": tier_name, "seats_booked": quantity, "seat_numbers": [], "total_amount": 0, "grand_total": 0, "status": "CONFIRMED", "ticket_type": "COMPLIMENTARY", "ticket_hashes": hashes, "ticket_hash": hashes[0], "attendee_details": {"name": payload.get("recipient_name", "Guest"), "email": payload.get("recipient_email", "")}, "booked_at": datetime.now(timezone.utc)}
    result = db["bookings"].insert_one(doc)
    return {"booking_id": str(result.inserted_id), "ticket_hashes": hashes, "ticket_type": "COMPLIMENTARY", "tier_name": tier_name}

@router.get("/events/{event_id}/attendees/export")
def export_attendees(event_id: str, db=Depends(get_database), admin: dict = Depends(require_admin)):
    _event(db, event_id, admin)
    output = io.StringIO(); writer = csv.writer(output); writer.writerow(["booking_id", "name", "email", "tier", "status", "ticket_hash"])
    for booking in db["bookings"].find({"event_id": event_id}):
        attendee = booking.get("attendee_details", {})
        writer.writerow([str(booking["_id"]), attendee.get("name", ""), attendee.get("email", ""), booking.get("tier_name", ""), booking.get("status", ""), booking.get("ticket_hash", "")])
    return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=event-{event_id}-attendees.csv"})

@router.get("/analytics")
def analytics(db=Depends(get_database), admin: dict = Depends(require_admin)):
    event_ids = [str(doc["_id"]) for doc in db["events"].find({"created_by": admin["id"]}, {"_id": 1})]
    bookings = list(db["bookings"].find({"event_id": {"$in": event_ids}, "status": {"$in": ["CONFIRMED", "CANCELLED"]}}))
    tiers = {}
    for booking in bookings:
        if booking["status"] != "CONFIRMED":
            continue
        name = booking.get("tier_name", "General")
        tiers.setdefault(name, {"tier_name": name, "tickets_sold": 0, "gross_revenue": 0})
        tiers[name]["tickets_sold"] += booking.get("seats_booked", 0); tiers[name]["gross_revenue"] += booking.get("grand_total", booking.get("total_amount", 0))
    gross = round(sum(item["gross_revenue"] for item in tiers.values()), 2); commission = round(gross * 0.05, 2)
    return {"per_tier": list(tiers.values()), "gross_revenue": gross, "platform_commission": commission, "net_revenue": round(gross - commission, 2), "payout": {"status": "PENDING", "amount": round(gross - commission, 2)}}
