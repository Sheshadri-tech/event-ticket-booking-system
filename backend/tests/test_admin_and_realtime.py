from datetime import datetime, timedelta, timezone


def login(client, email, role="USER", name=None, password="Password123"):
    client.post("/api/auth/register", json={"name": name or email.split("@")[0].title(), "email": email, "password": password, "role": role})
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_event(client, admin):
    response = client.post("/api/events", headers=admin, json={
        "title": "Governance Live", "description": "Governance test event", "category": "Music", "venue": "Palace Grounds", "city": "Bengaluru",
        "date": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(), "total_seats": 10, "price": 500,
        "tiers": [{"name": "VIP", "price": 1000, "total_seats": 10, "available_seats": 10}],
    })
    assert response.status_code == 201
    return response.json()


def test_super_admin_governance_endpoints_and_bulk_refund(client):
    organiser = login(client, "gov-organiser@example.com", "ADMIN")
    super_admin = login(client, "superadmin-test@example.com", "SUPER_ADMIN")
    attendee = login(client, "refund-attendee@example.com")
    event = make_event(client, organiser)

    assert client.post("/api/organiser/kyc", headers=organiser, json={"pan": "ABCDE1234F", "gstin": "22ABCDE1234F1Z5", "bank_account": "123", "ifsc": "TEST0001"}).status_code == 201
    organisers = client.get("/api/admin/organisers", headers=super_admin)
    assert organisers.status_code == 200
    organiser_id = next(item["organiser_id"] for item in organisers.json() if item["organiser_id"] != "")
    approved = client.patch(f"/api/admin/organisers/{organiser_id}/status", headers=super_admin, json={"status": "APPROVED"})
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "APPROVED"

    moderated = client.patch(f"/api/admin/events/{event['id']}/moderate", headers=super_admin, json={"status": "FLAGGED", "reason": "Needs venue proof"})
    assert moderated.status_code == 200
    assert moderated.json()["moderation_status"] == "FLAGGED"

    assert client.post("/api/admin/cities", headers=super_admin, json={"name": "Pune"}).status_code == 201
    assert client.get("/api/admin/cities", headers=super_admin).json()[0]["name"] == "Pune"
    assert client.delete("/api/admin/cities/Pune", headers=super_admin).status_code == 204
    assert client.post("/api/admin/categories", headers=super_admin, json={"name": "Theatre"}).status_code == 201
    assert client.get("/api/admin/categories", headers=super_admin).json()[0]["name"] == "Theatre"
    assert client.delete("/api/admin/categories/Theatre", headers=super_admin).status_code == 204

    settings = client.put("/api/admin/settings", headers=super_admin, json={"platform_fee_percent": 6, "gst_percent": 18, "gateway_fee_percent": 2})
    assert settings.status_code == 200
    assert client.get("/api/admin/settings", headers=super_admin).json()["platform_fee_percent"] == 6

    booking = client.post("/api/bookings", headers=attendee, json={"event_id": event["id"], "tier_name": "VIP", "seats_booked": 1})
    assert booking.status_code == 201
    refunded = client.post(f"/api/admin/events/{event['id']}/bulk-refund", headers=super_admin, json={"reason": "Weather cancellation"})
    assert refunded.status_code == 200
    assert refunded.json()["refunded_count"] == 1
    analytics = client.get("/api/admin/analytics", headers=super_admin)
    assert analytics.status_code == 200
    assert {"gmv", "platform_revenue", "active_events", "total_users", "top_cities"}.issubset(analytics.json())


def test_notifications_and_websocket_inventory_broadcast(client):
    admin = login(client, "realtime-admin@example.com", "ADMIN")
    attendee = login(client, "realtime-attendee@example.com")
    event = make_event(client, admin)
    with client.websocket_connect(f"/ws/events/{event['id']}") as websocket:
        hold = client.post("/api/holds", headers=attendee, json={"event_id": event["id"], "seat_numbers": ["A1"]})
        assert hold.status_code == 201
        update = websocket.receive_json()
        assert update["event_id"] == event["id"]
        assert "available_seats" in update
        assert client.delete(f"/api/holds/{hold.json()['hold_id']}", headers=attendee).status_code == 204
        assert websocket.receive_json()["type"] == "INVENTORY_UPDATE"

    booking = client.post("/api/bookings", headers=attendee, json={"event_id": event["id"], "tier_name": "VIP", "seats_booked": 1})
    assert booking.status_code == 201
    notifications = client.get("/api/notifications/me", headers=attendee)
    assert notifications.status_code == 200
    assert any(item["type"] == "BOOKING_CONFIRMED" for item in notifications.json())
    read = client.patch("/api/notifications/read-all", headers=attendee)
    assert read.status_code == 200
    assert read.json()["updated"] >= 1
