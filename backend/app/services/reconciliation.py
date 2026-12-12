import secrets
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument

from app.services.notifications import create_notification

LATE_WEBHOOK_REASON = "LATE_WEBHOOK_SEAT_UNAVAILABLE"


def _now():
    return datetime.now(timezone.utc)


def _object_id(value):
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


def _split_values(payload):
    split = payload.get("payment_split") or {}
    return {
        "wallet": round(float(split.get("wallet", payload.get("wallet_amount", 0)) or 0), 2),
        "loyalty_points": int(split.get("loyalty_points", payload.get("loyalty_points_used", 0)) or 0),
        "gift_card": round(float(split.get("gift_card", payload.get("gift_card_amount", 0)) or 0), 2),
        "gift_card_code": (split.get("gift_card_code") or payload.get("gift_card_code") or "").strip().upper(),
        "upi_card": round(float(split.get("upi_card", payload.get("amount", 0)) or 0), 2),
    }


def _restore_split(db, payload):
    split = _split_values(payload)
    user_oid = _object_id(payload["user_id"])
    if user_oid and (split["wallet"] or split["loyalty_points"]):
        db["users"].update_one({"_id": user_oid}, {"$inc": {"wallet_balance": split["wallet"], "loyalty_points": split["loyalty_points"]}})
    if split["gift_card"] and split["gift_card_code"]:
        db["gift_cards"].update_one({"code": split["gift_card_code"]}, {"$inc": {"balance": split["gift_card"]}})
    return split


def _seat_unavailable(db, payload, event):
    booked = db["bookings"].find({"event_id": payload["event_id"], "status": "CONFIRMED"}, {"seat_numbers": 1})
    booked_seats = {seat for booking in booked for seat in booking.get("seat_numbers", [])}
    if any(seat in booked_seats for seat in payload["seat_numbers"]):
        return True
    tier_name = payload.get("tier_name")
    if tier_name:
        tier = next((item for item in event.get("tiers", []) if item.get("name") == tier_name), None)
        if not tier or tier.get("available_seats", 0) < len(payload["seat_numbers"]):
            return True
    return event.get("available_seats", 0) < len(payload["seat_numbers"])


def _auto_refund(db, payload, webhook):
    split = _restore_split(db, payload)
    refund = {
        "gateway_txn_id": payload["gateway_txn_id"],
        "hold_id": payload["hold_id"],
        "user_id": payload["user_id"],
        "event_id": payload["event_id"],
        "amount": payload["amount"],
        "payment_split": split,
        "status": "AUTO_REFUNDED",
        "reason": LATE_WEBHOOK_REASON,
        "created_at": _now(),
    }
    result = db["refunds"].insert_one(refund)
    refund["_id"] = result.inserted_id
    create_notification(db, payload["user_id"], "PAYMENT_AUTO_REFUNDED", "Payment auto-refunded", "Your late payment was refunded because the requested seats were no longer available.", {"gateway_txn_id": payload["gateway_txn_id"], "reason": LATE_WEBHOOK_REASON})
    db["payment_webhooks"].update_one({"_id": webhook["_id"]}, {"$set": {"reconciliation_status": "AUTO_REFUNDED", "refund_id": str(result.inserted_id), "processed_at": _now()}})
    return {"status": "AUTO_REFUNDED", "gateway_txn_id": payload["gateway_txn_id"], "refund_id": str(result.inserted_id), "reason": LATE_WEBHOOK_REASON}


def reconcile_webhook(db, payload: dict):
    existing = db["payment_webhooks"].find_one({"gateway_txn_id": payload["gateway_txn_id"]})
    if existing:
        return existing.get("result") or {"status": existing.get("reconciliation_status", existing.get("status")), "gateway_txn_id": payload["gateway_txn_id"], "idempotent": True}
    webhook = {**payload, "received_at": _now(), "reconciliation_status": "RECEIVED"}
    result = db["payment_webhooks"].insert_one(webhook)
    webhook["_id"] = result.inserted_id
    if payload["status"] != "CAPTURED":
        output = {"status": payload["status"], "gateway_txn_id": payload["gateway_txn_id"]}
        db["payment_webhooks"].update_one({"_id": result.inserted_id}, {"$set": {"reconciliation_status": payload["status"], "result": output}})
        return output
    event_oid = _object_id(payload["event_id"])
    event = db["events"].find_one({"_id": event_oid}) if event_oid else None
    hold_oid = _object_id(payload["hold_id"])
    hold = db["seat_holds"].find_one({"_id": hold_oid}) if hold_oid else None
    hold_expired = bool(hold and hold["expires_at"].replace(tzinfo=timezone.utc) <= _now())
    if not event or hold_expired or not hold or _seat_unavailable(db, payload, event):
        output = _auto_refund(db, payload, webhook)
        db["payment_webhooks"].update_one({"_id": result.inserted_id}, {"$set": {"result": output}})
        return output
    updated_event = db["events"].find_one_and_update({"_id": event_oid, "available_seats": {"$gte": len(payload["seat_numbers"])}}, {"$inc": {"available_seats": -len(payload["seat_numbers"])}}, return_document=ReturnDocument.AFTER)
    if not updated_event:
        output = _auto_refund(db, payload, webhook)
        db["payment_webhooks"].update_one({"_id": result.inserted_id}, {"$set": {"result": output}})
        return output
    booking = {"user_id": payload["user_id"], "event_id": payload["event_id"], "event_title": updated_event["title"], "seats_booked": len(payload["seat_numbers"]), "seat_numbers": payload["seat_numbers"], "total_amount": payload["amount"], "grand_total": payload["amount"], "status": "CONFIRMED", "booked_at": _now(), "payment_method": payload.get("payment_method", "UPI"), "ticket_hashes": [secrets.token_urlsafe(32) for _ in payload["seat_numbers"]], "gateway_txn_id": payload["gateway_txn_id"], "payment_split": payload.get("payment_split", {})}
    booking["ticket_hash"] = booking["ticket_hashes"][0]
    booking_result = db["bookings"].insert_one(booking)
    db["seat_holds"].delete_one({"_id": _object_id(payload["hold_id"])})
    output = {"status": "RECONCILED", "gateway_txn_id": payload["gateway_txn_id"], "booking_id": str(booking_result.inserted_id)}
    db["payment_webhooks"].update_one({"_id": result.inserted_id}, {"$set": {"reconciliation_status": "RECONCILED", "booking_id": str(booking_result.inserted_id), "processed_at": _now(), "result": output}})
    return output


def reconciliation_report(db):
    def serialise(doc):
        return {key: str(value) if key == "_id" else value for key, value in doc.items()}

    return {"webhooks": [serialise(doc) for doc in db["payment_webhooks"].find().sort("received_at", -1)], "refunds": [serialise(doc) for doc in db["refunds"].find({"status": "AUTO_REFUNDED"}).sort("created_at", -1)]}
