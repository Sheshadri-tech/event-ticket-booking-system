from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo import ReturnDocument
from app.api.deps import require_super_admin
from app.db.mongodb import get_database
from app.services.notifications import create_notification
from app.services.inventory import publish_inventory

router = APIRouter(prefix="/api/admin", tags=["Super Admin"])

def oid(value):
    try:
        return ObjectId(value)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid ID")

@router.get("/organisers")
def list_organisers(db=Depends(get_database), _: dict = Depends(require_super_admin)):
    result = []
    for doc in db["organiser_kyc"].find().sort("updated_at", -1):
        user = db["users"].find_one({"_id": oid(doc["user_id"])})
        result.append({"organiser_id": doc["user_id"], "name": (user or {}).get("name", ""), "email": (user or {}).get("email", ""), "approval_status": doc.get("approval_status", "PENDING"), "pan": doc.get("pan"), "gstin": doc.get("gstin")})
    return result

@router.patch("/organisers/{organiser_id}/status")
def update_organiser_status(organiser_id: str, payload: dict, db=Depends(get_database), _: dict = Depends(require_super_admin)):
    status = payload.get("status")
    if status not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Status must be APPROVED or REJECTED")
    updated = db["organiser_kyc"].find_one_and_update({"user_id": organiser_id}, {"$set": {"approval_status": status, "reviewed_at": datetime.now(timezone.utc)}}, return_document=ReturnDocument.AFTER)
    if not updated:
        raise HTTPException(status_code=404, detail="Organiser KYC not found")
    return {"organiser_id": organiser_id, "approval_status": status}

@router.patch("/events/{event_id}/moderate")
def moderate_event(event_id: str, payload: dict, db=Depends(get_database), _: dict = Depends(require_super_admin)):
    moderation_status = payload.get("status")
    if moderation_status not in {"APPROVED", "FLAGGED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Invalid moderation status")
    updated = db["events"].find_one_and_update({"_id": oid(event_id)}, {"$set": {"moderation_status": moderation_status, "moderation_reason": payload.get("reason", ""), "moderated_at": datetime.now(timezone.utc)}}, return_document=ReturnDocument.AFTER)
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"event_id": event_id, "status": moderation_status, "moderation_status": moderation_status, "reason": updated.get("moderation_reason", "")}

def master_routes(collection: str, label: str):
    @router.get(f"/{collection}")
    def list_values(db=Depends(get_database), _: dict = Depends(require_super_admin)):
        return [{"id": str(doc["_id"]), "name": doc["name"]} for doc in db[collection].find().sort("name", 1)]
    @router.post(f"/{collection}", status_code=201)
    def add_value(payload: dict, db=Depends(get_database), _: dict = Depends(require_super_admin)):
        name = str(payload.get("name", "")).strip()
        if not name:
            raise HTTPException(status_code=422, detail=f"{label} name is required")
        if db[collection].find_one({"name": {"$regex": f"^{name}$", "$options": "i"}}):
            raise HTTPException(status_code=409, detail=f"{label} already exists")
        result = db[collection].insert_one({"name": name, "created_at": datetime.now(timezone.utc)})
        return {"id": str(result.inserted_id), "name": name}
    @router.delete(f"/{collection}/{{value_id}}", status_code=204)
    def delete_value(value_id: str, db=Depends(get_database), _: dict = Depends(require_super_admin)):
        query = {"name": value_id}
        try:
            query = {"_id": oid(value_id)}
        except HTTPException:
            pass
        if db[collection].delete_one(query).deleted_count == 0:
            raise HTTPException(status_code=404, detail=f"{label} not found")
    return list_values, add_value, delete_value

master_routes("cities", "City")
master_routes("categories", "Category")

@router.get("/settings")
def get_settings(db=Depends(get_database), _: dict = Depends(require_super_admin)):
    return db["platform_settings"].find_one({"_id": "global"}, {"_id": 0}) or {"platform_fee_percent": 5, "gst_percent": 18, "gateway_fee_percent": 0}

@router.put("/settings")
def update_settings(payload: dict, db=Depends(get_database), _: dict = Depends(require_super_admin)):
    values = {key: float(payload.get(key, 0)) for key in ("platform_fee_percent", "gst_percent", "gateway_fee_percent")}
    db["platform_settings"].replace_one({"_id": "global"}, {"_id": "global", **values, "updated_at": datetime.now(timezone.utc)}, upsert=True)
    return values

@router.post("/events/{event_id}/bulk-refund")
def bulk_refund(event_id: str, db=Depends(get_database), _: dict = Depends(require_super_admin)):
    event = db["events"].find_one_and_update({"_id": oid(event_id)}, {"$set": {"lifecycle_state": "CANCELLED"}}, return_document=ReturnDocument.AFTER)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    bookings = list(db["bookings"].find({"event_id": event_id, "status": "CONFIRMED"}))
    restored = sum(item.get("seats_booked", 0) for item in bookings)
    db["bookings"].update_many({"event_id": event_id, "status": "CONFIRMED"}, {"$set": {"status": "REFUNDED", "refund_status": "PROCESSED", "refund_reason": "EVENT_CANCELLED"}})
    tiers = event.get("tiers", [])
    for booking in bookings:
        for tier in tiers:
            if tier.get("name") == booking.get("tier_name"):
                tier["available_seats"] = tier.get("available_seats", 0) + booking.get("seats_booked", 0)
        create_notification(db, booking["user_id"], "EVENT_CANCELLED", "Event cancelled", f"{event['title']} was cancelled and your booking was refunded.", {"event_id": event_id})
    db["events"].update_one({"_id": event["_id"]}, {"$inc": {"available_seats": restored}, "$set": {"tiers": tiers}})
    publish_inventory(db, event_id)
    return {"event_id": event_id, "status": "CANCELLED", "refunded_count": len(bookings), "restored_seats": restored}

@router.get("/analytics")
def analytics(db=Depends(get_database), _: dict = Depends(require_super_admin)):
    bookings = list(db["bookings"].find({"status": "CONFIRMED"}))
    gmv = round(sum(item.get("grand_total", item.get("total_amount", 0)) for item in bookings), 2)
    settings = get_settings(db, {})
    fee = float(settings.get("platform_fee_percent", 5))
    cities = {}
    for event in db["events"].find():
        cities[event.get("city", "Unknown")] = cities.get(event.get("city", "Unknown"), 0) + 1
    return {"gmv": gmv, "platform_revenue": round(gmv * fee / 100, 2), "active_events": db["events"].count_documents({"lifecycle_state": {"$ne": "CANCELLED"}}), "total_users": db["users"].count_documents({}), "top_cities": sorted(({"city": key, "events": value} for key, value in cities.items()), key=lambda item: item["events"], reverse=True)[:5]}
