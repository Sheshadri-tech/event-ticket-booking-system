import hashlib
import hmac
import json

from app.core.config import settings
from app.db.mongodb import get_database


def _auth(client, email, role="USER"):
    client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email, "password": "Password123", "role": role})
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return response.json()["access_token"], response.json()["user"]


def _event(client, token):
    response = client.post("/api/events", headers={"Authorization": f"Bearer {token}"}, json={
        "title": "Idempotent Event", "description": "Checkout retry test", "category": "Music",
        "venue": "Retry Arena", "city": "Bengaluru", "date": "2030-01-01T18:00:00Z",
        "total_seats": 10, "price": 500,
    })
    assert response.status_code == 201
    return response.json()["id"]


def _signature(body):
    return hmac.new(settings.JWT_SECRET.encode(), body, hashlib.sha256).hexdigest()


def _webhook(client, payload, signature=True):
    body = json.dumps(payload, separators=(",", ":")).encode()
    headers = {"Content-Type": "application/json"}
    if signature:
        headers["X-Webhook-Signature"] = _signature(body)
    return client.post("/api/payments/webhook", content=body, headers=headers)


def test_booking_idempotency_replays_without_double_deduction(client):
    admin_token, _ = _auth(client, "idempotent-admin@example.com", "ADMIN")
    token, user = _auth(client, "idempotent-user@example.com")
    event_id = _event(client, admin_token)
    db = get_database()
    db["users"].update_one({"user_id": user["id"]}, {"$set": {"wallet_balance": 100, "loyalty_points": 10}})
    payload = {"event_id": event_id, "seats_booked": 1, "use_wallet": True, "wallet_amount": 50, "use_loyalty_points": True, "loyalty_points": 10}
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "checkout-retry-1"}

    first = client.post("/api/bookings", json=payload, headers=headers)
    second = client.post("/api/bookings", json=payload, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json() == first.json()
    assert db["bookings"].count_documents({"user_id": user["id"]}) == 1
    assert db["events"].find_one({"_id": db["events"].find_one({"title": "Idempotent Event"})["_id"]})["available_seats"] == 9
    balances = db["users"].find_one({"_id": db["users"].find_one({"email": "idempotent-user@example.com"})["_id"]})
    assert balances["wallet_balance"] == 50
    assert balances["loyalty_points"] == 0


def test_idempotency_key_reuse_with_different_payload_conflicts(client):
    admin_token, _ = _auth(client, "idempotent-conflict-admin@example.com", "ADMIN")
    token, _ = _auth(client, "idempotent-conflict-user@example.com")
    event_id = _event(client, admin_token)
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "checkout-conflict-1"}
    first = client.post("/api/bookings", json={"event_id": event_id, "seats_booked": 1}, headers=headers)
    second = client.post("/api/bookings", json={"event_id": event_id, "seats_booked": 2}, headers=headers)
    assert first.status_code == 201
    assert second.status_code == 409


def test_payment_webhook_requires_valid_hmac_signature(client):
    payload = {"gateway_txn_id": "hmac-missing", "hold_id": "hold", "user_id": "user", "event_id": "event", "seat_numbers": ["A1"], "amount": 500, "status": "CAPTURED"}
    missing = _webhook(client, payload, signature=False)
    tampered = client.post("/api/payments/webhook", content=json.dumps(payload, separators=(",", ":")).encode(), headers={"Content-Type": "application/json", "X-Webhook-Signature": "tampered"})
    assert missing.status_code == 401
    assert tampered.status_code == 401
