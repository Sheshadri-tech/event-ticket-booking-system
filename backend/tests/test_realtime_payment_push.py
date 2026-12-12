import hashlib
import hmac
import json

from app.core.config import settings
from app.db.mongodb import get_database


def _auth(client, email, role="USER"):
    client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email, "password": "Password123", "role": role})
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return response.json()["access_token"], response.json()["user"]


def _event(client, admin_token, title="Realtime Event"):
    response = client.post("/api/events", headers={"Authorization": f"Bearer {admin_token}"}, json={
        "title": title, "description": "Realtime payment test", "category": "Music", "venue": "Push Arena",
        "city": "Bengaluru", "date": "2030-01-01T18:00:00Z", "total_seats": 10, "price": 500,
    })
    assert response.status_code == 201
    return response.json()["id"]


def _hold(client, token, event_id, seat="A1"):
    response = client.post("/api/holds", headers={"Authorization": f"Bearer {token}"}, json={"event_id": event_id, "seat_numbers": [seat]})
    assert response.status_code == 201
    return response.json()["hold_id"]


def _signed_webhook(client, payload):
    body = json.dumps(payload, separators=(",", ":")).encode()
    return client.post("/api/payments/webhook", content=body, headers={"Content-Type": "application/json", "X-Webhook-Signature": hmac.new(settings.JWT_SECRET.encode(), body, hashlib.sha256).hexdigest()})


def test_upi_initiate_returns_app_specific_intents(client):
    admin_token, _ = _auth(client, "upi-links-admin@example.com", "ADMIN")
    user_token, _ = _auth(client, "upi-links-user@example.com")
    event_id = _event(client, admin_token)
    hold_id = _hold(client, user_token, event_id)

    response = client.post("/api/payments/upi/initiate", json={"hold_id": hold_id, "amount": 500})

    assert response.status_code == 201
    body = response.json()
    assert body["upi_intent_url"].startswith("upi://pay?")
    assert body["gpay_url"].startswith("tez://upi/pay?")
    assert body["phonepe_url"].startswith("phonepe://pay?")
    assert body["paytm_url"].startswith("paytmmp://pay?")


def test_simulated_payment_confirms_booking_and_pushes_status(client):
    admin_token, _ = _auth(client, "push-admin@example.com", "ADMIN")
    user_token, user = _auth(client, "push-user@example.com")
    event_id = _event(client, admin_token)
    hold_id = _hold(client, user_token, event_id)
    payment = client.post("/api/payments/upi/initiate", json={"hold_id": hold_id, "amount": 500}).json()

    with client.websocket_connect(f"/ws/users/{user['id']}") as websocket:
        response = client.post(f"/api/payments/{payment['payment_intent_id']}/simulate-upi", json={"status": "SUCCESS"})
        assert response.status_code == 200
        pushed = websocket.receive_json()

    assert pushed["type"] == "PAYMENT_STATUS"
    assert pushed["status"] == "CONFIRMED"
    assert pushed["payment_intent_id"] == payment["payment_intent_id"]
    assert pushed["booking"]["status"] == "CONFIRMED"
    assert get_database()["bookings"].count_documents({"user_id": user["id"]}) == 1


def test_signed_expired_webhook_auto_refunds_and_pushes_status(client):
    admin_token, _ = _auth(client, "refund-push-admin@example.com", "ADMIN")
    user_token, user = _auth(client, "refund-push-user@example.com")
    event_id = _event(client, admin_token, "Refund Push Event")
    hold_id = _hold(client, user_token, event_id, "B1")
    db = get_database()
    from bson import ObjectId
    from datetime import datetime, timedelta, timezone
    db["seat_holds"].update_one({"_id": ObjectId(hold_id)}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    payload = {"gateway_txn_id": "push-expired-1", "payment_intent_id": "payment-expired-1", "hold_id": hold_id, "user_id": user["id"], "event_id": event_id, "seat_numbers": ["B1"], "amount": 500, "status": "CAPTURED"}

    with client.websocket_connect(f"/ws/users/{user['id']}") as websocket:
        response = _signed_webhook(client, payload)
        assert response.status_code == 200
        pushed = websocket.receive_json()

    assert pushed["type"] == "PAYMENT_STATUS"
    assert pushed["status"] == "AUTO_REFUNDED"
    assert pushed["booking"] is None
    assert pushed["payment_intent_id"] == "payment-expired-1"


def test_signed_captured_webhook_confirms_booking_and_pushes_status(client):
    admin_token, _ = _auth(client, "captured-admin@example.com", "ADMIN")
    user_token, user = _auth(client, "captured-user@example.com")
    event_id = _event(client, admin_token, "Captured Push Event")
    hold_id = _hold(client, user_token, event_id, "C1")
    payload = {
        "gateway_txn_id": "push-captured-1",
        "payment_intent_id": "payment-captured-1",
        "hold_id": hold_id,
        "user_id": user["id"],
        "event_id": event_id,
        "seat_numbers": ["C1"],
        "amount": 500,
        "status": "CAPTURED",
    }

    with client.websocket_connect(f"/ws/users/{user['id']}") as websocket:
        response = _signed_webhook(client, payload)
        assert response.status_code == 200
        pushed = websocket.receive_json()

    assert pushed["type"] == "PAYMENT_STATUS"
    assert pushed["status"] == "CONFIRMED"
    assert pushed["payment_intent_id"] == "payment-captured-1"
    assert pushed["booking"]["status"] == "CONFIRMED"
