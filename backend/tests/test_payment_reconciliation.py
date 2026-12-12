from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json

from bson import ObjectId
from app.db import mongodb
from app.core.config import settings

test_db = mongodb.get_database()


def _register(client, email, role="USER"):
    response = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email, "password": "Password123", "role": role})
    assert response.status_code in (200, 201)
    login = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return login.json()["access_token"], login.json()["user"]


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _webhook(client, payload):
    body = json.dumps(payload, separators=(",", ":")).encode()
    return client.post("/api/payments/webhook", content=body, headers={"Content-Type": "application/json", "X-Webhook-Signature": hmac.new(settings.JWT_SECRET.encode(), body, hashlib.sha256).hexdigest()})


def _event(client, token):
    response = client.post("/api/events", headers=_headers(token), json={"title": "Reconciliation Event", "description": "testing event", "category": "Music", "venue": "Arena", "city": "Bengaluru", "date": "2030-01-01T18:00:00Z", "total_seats": 10, "price": 500})
    assert response.status_code in (200, 201)
    return response.json()["id"]


def _hold(test_db, user_id, event_id, seat="A1", expired=False):
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    result = test_db["seat_holds"].insert_one({"user_id": user_id, "event_id": event_id, "seat_numbers": [seat], "quantity": 1, "expires_at": expires, "tier_name": None})
    if expired:
        test_db["seat_holds"].update_one({"_id": result.inserted_id}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    return str(result.inserted_id)


def test_webhook_captured_and_duplicate_is_idempotent(client):
    token, user = _register(client, "reconcile@example.com", "ADMIN")
    event_id = _event(client, token)
    hold_id = _hold(test_db, user["id"], event_id)
    payload = {"gateway_txn_id": "txn-duplicate-1", "hold_id": hold_id, "user_id": user["id"], "event_id": event_id, "seat_numbers": ["A1"], "amount": 500, "status": "CAPTURED"}

    first = _webhook(client, payload)
    second = _webhook(client, payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert test_db["bookings"].count_documents({"event_id": event_id}) == 1
    assert test_db["events"].find_one({"_id": ObjectId(event_id)})["available_seats"] == 9


def test_late_webhook_auto_refunds_and_restores_split(client):
    token, user = _register(client, "late@example.com", "ADMIN")
    event_id = _event(client, token)
    hold_id = _hold(test_db, user["id"], event_id, expired=True)
    test_db["users"].update_one({"_id": ObjectId(user["id"])}, {"$set": {"wallet_balance": 100, "loyalty_points": 50}})
    test_db["bookings"].insert_one({"user_id": "another-user", "event_id": event_id, "event_title": "Reconciliation Event", "seats_booked": 1, "seat_numbers": ["A1"], "total_amount": 500, "status": "CONFIRMED", "booked_at": datetime.now(timezone.utc)})
    test_db["events"].update_one({"_id": ObjectId(event_id)}, {"$inc": {"available_seats": -1}})
    payload = {"gateway_txn_id": "txn-late-1", "hold_id": hold_id, "user_id": user["id"], "event_id": event_id, "seat_numbers": ["A1"], "amount": 500, "status": "CAPTURED", "payment_split": {"wallet": 100, "loyalty_points": 50, "upi_card": 350}}

    response = _webhook(client, payload)

    assert response.status_code == 200
    assert response.json()["status"] == "AUTO_REFUNDED"
    refund = test_db["refunds"].find_one({"gateway_txn_id": "txn-late-1"})
    assert refund["status"] == "AUTO_REFUNDED"
    assert refund["reason"] == "LATE_WEBHOOK_SEAT_UNAVAILABLE"
    restored = test_db["users"].find_one({"_id": ObjectId(user["id"])})
    assert restored["wallet_balance"] == 200
    assert restored["loyalty_points"] == 100
    assert test_db["notifications"].count_documents({"user_id": user["id"], "type": "PAYMENT_AUTO_REFUNDED"}) == 1
    assert test_db["bookings"].count_documents({"event_id": event_id}) == 1


def test_reconciliation_admin_view_contains_webhooks_and_refunds(client):
    token, user = _register(client, "audit@example.com", "ADMIN")
    test_db["payment_webhooks"].insert_one({"gateway_txn_id": "txn-audit", "status": "AUTO_REFUNDED"})
    test_db["refunds"].insert_one({"gateway_txn_id": "txn-audit", "status": "AUTO_REFUNDED", "reason": "LATE_WEBHOOK_SEAT_UNAVAILABLE"})

    response = client.get("/api/payments/reconciliation", headers=_headers(token))

    assert response.status_code == 200
    assert response.json()["webhooks"][0]["gateway_txn_id"] == "txn-audit"
    assert response.json()["refunds"][0]["status"] == "AUTO_REFUNDED"
