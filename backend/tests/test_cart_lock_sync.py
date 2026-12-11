def _auth_header(client, email, role="USER"):
    client.post("/api/auth/register", json={
        "name": "Cart User",
        "email": email,
        "password": "Password123",
        "role": role,
    })
    login = client.post("/api/auth/login", json={
        "email": email,
        "password": "Password123",
    })
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, login.json()["user"]["id"]


def _event(client, admin_headers):
    response = client.post("/api/events", json={
        "title": "Cart Sync Concert",
        "description": "A cart synchronization test event",
        "category": "Music",
        "venue": "Sync Arena",
        "city": "Bengaluru",
        "date": "2027-01-20T18:00:00Z",
        "total_seats": 20,
        "price": 500,
    }, headers=admin_headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_create_hold_persists_active_cart_state(client):
    admin_headers, _ = _auth_header(client, "cart-admin@example.com", "ADMIN")
    user_headers, user_id = _auth_header(client, "cart-user@example.com")
    event_id = _event(client, admin_headers)

    response = client.post("/api/holds", json={
        "event_id": event_id,
        "seat_numbers": ["A1", "A2"],
        "addons": [{"name": "Parking", "price": 100}],
        "promo_code": "EARLYBIRD",
    }, headers=user_headers)

    assert response.status_code == 201
    hold = response.json()
    assert hold["seat_numbers"] == ["A1", "A2"]
    assert hold["addons"] == [{"name": "Parking", "price": 100}]
    assert hold["promo_code"] == "EARLYBIRD"
    from app.db import mongodb
    from bson import ObjectId
    db = mongodb.get_database()
    stored = db["seat_holds"].find_one({"_id": ObjectId(hold["hold_id"])})
    assert stored["user_id"] == user_id
    assert stored["event_id"] == event_id
    assert db["active_carts"].find_one({"user_id": user_id, "event_id": event_id})["seat_numbers"] == ["A1", "A2"]


def test_active_hold_restores_on_second_device_without_duplicate_seats(client):
    admin_headers, _ = _auth_header(client, "active-admin@example.com", "ADMIN")
    user_headers, user_id = _auth_header(client, "active-user@example.com")
    event_id = _event(client, admin_headers)
    created = client.post("/api/holds", json={
        "event_id": event_id,
        "seat_numbers": ["B1", "B2"],
        "addons": [{"name": "Meal", "price": 150}],
        "promo_code": "SYNC10",
    }, headers=user_headers)
    assert created.status_code == 201

    from fastapi.testclient import TestClient
    from app.main import app
    second_device = TestClient(app)
    restored = second_device.get("/api/holds/active", headers=user_headers)

    assert restored.status_code == 200
    data = restored.json()
    assert len(data) == 1
    assert data[0]["user_id"] == user_id
    assert data[0]["seat_numbers"] == ["B1", "B2"]
    assert data[0]["remaining_seconds"] > 0
    assert data[0]["cart"]["addons"] == [{"name": "Meal", "price": 150}]
    assert data[0]["cart"]["promo_code"] == "SYNC10"


def test_cart_update_broadcasts_user_sync_event(client):
    admin_headers, _ = _auth_header(client, "broadcast-admin@example.com", "ADMIN")
    user_headers, user_id = _auth_header(client, "broadcast-user@example.com")
    event_id = _event(client, admin_headers)
    created = client.post("/api/holds", json={
        "event_id": event_id,
        "seat_numbers": ["C1"],
    }, headers=user_headers)
    hold_id = created.json()["hold_id"]

    with client.websocket_connect(f"/ws/users/{user_id}") as websocket:
        updated = client.put(f"/api/holds/{hold_id}/cart", json={
            "addons": [{"name": "VIP Lounge", "price": 300}],
            "promo_code": "VIP20",
        }, headers=user_headers)
        assert updated.status_code == 200
        assert updated.json()["cart"]["promo_code"] == "VIP20"
        message = websocket.receive_json()

    assert message["type"] == "CART_SYNC"
    assert message["hold_id"] == hold_id
    assert message["cart"]["addons"] == [{"name": "VIP Lounge", "price": 300}]
