from datetime import datetime, timedelta, timezone

from app.db import mongodb


def _user_headers(client):
    client.post(
        "/api/auth/register",
        json={"name": "Grace User", "email": "grace@example.com", "password": "Password123"},
    )
    login = client.post(
        "/api/auth/login",
        json={"email": "grace@example.com", "password": "Password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _hold_for_user():
    db = mongodb.get_database()
    user = db["users"].find_one({"email": "grace@example.com"})
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    result = db["seat_holds"].insert_one(
        {
            "event_id": "grace-event",
            "user_id": str(user["_id"]),
            "seat_numbers": ["A1"],
            "quantity": 1,
            "expires_at": expires_at,
        }
    )
    return str(result.inserted_id), expires_at


def test_extend_payment_window_adds_one_five_minute_grace_window(client):
    headers = _user_headers(client)
    hold_id, original_expiry = _hold_for_user()

    response = client.post(f"/api/holds/{hold_id}/extend-payment-window", headers=headers)

    assert response.status_code == 200
    data = response.json()
    assert data["payment_in_progress"] is True
    assert data["grace_extended"] is True
    extended = datetime.fromisoformat(data["expires_at"].replace("Z", "+00:00"))
    original_expiry = original_expiry.replace(tzinfo=extended.tzinfo)
    assert 299 <= (extended - original_expiry).total_seconds() <= 301


def test_extend_payment_window_is_idempotent(client):
    headers = _user_headers(client)
    hold_id, _ = _hold_for_user()

    first = client.post(f"/api/holds/{hold_id}/extend-payment-window", headers=headers).json()
    second = client.post(f"/api/holds/{hold_id}/extend-payment-window", headers=headers).json()

    assert second["expires_at"] == first["expires_at"]
    assert second["payment_in_progress"] is True
    assert second["grace_extended"] is True


def test_expired_hold_cannot_be_extended(client):
    headers = _user_headers(client)
    db = mongodb.get_database()
    db["seat_holds"].drop_index("expires_at_1")
    user = db["users"].find_one({"email": "grace@example.com"})
    hold_id = str(
        db["seat_holds"].insert_one(
            {
                "event_id": "expired-event",
                "user_id": str(user["_id"]),
                "seat_numbers": ["A2"],
                "quantity": 1,
                "expires_at": datetime.now(timezone.utc) - timedelta(seconds=1),
            }
        ).inserted_id
    )

    response = client.post(f"/api/holds/{hold_id}/extend-payment-window", headers=headers)

    assert response.status_code == 410
