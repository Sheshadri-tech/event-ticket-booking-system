import re


def _register(client, email, role="USER"):
    response = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email, "password": "Password123", "role": role})
    assert response.status_code in (200, 201)
    login = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return login.json()["access_token"], login.json()["user"]


def _event(client, token, delivery_mode="BOTH"):
    response = client.post("/api/events", headers={"Authorization": f"Bearer {token}"}, json={"title": "Pickup Festival", "description": "A festival for pickup tests", "category": "Music", "venue": "Arena", "city": "Bengaluru", "date": "2030-01-01T18:00:00Z", "total_seats": 10, "price": 500, "delivery_mode": delivery_mode})
    assert response.status_code == 201
    return response.json()


def test_events_default_to_both_and_accept_delivery_modes(client):
    token, _ = _register(client, "organiser-pickup@example.com", "ADMIN")
    default_event = _event(client, token)
    pickup_event = _event(client, token, "BOX_OFFICE_PICKUP")

    assert default_event["delivery_mode"] == "BOTH"
    assert pickup_event["delivery_mode"] == "BOX_OFFICE_PICKUP"


def test_box_office_booking_requires_pickup_before_gate_entry(client):
    user_token, user = _register(client, "attendee-pickup@example.com")
    admin_token, _ = _register(client, "gate-pickup@example.com", "ADMIN")
    event = _event(client, admin_token, "BOX_OFFICE_PICKUP")
    headers = {"Authorization": f"Bearer {user_token}"}
    booking_response = client.post("/api/bookings", headers=headers, json={"event_id": event["id"], "seats_booked": 1, "seat_numbers": ["A1"], "fulfillment_type": "BOX_OFFICE_PICKUP", "attendee_details": {"name": "Pickup Guest", "email": user["email"]}})

    assert booking_response.status_code == 201
    booking = booking_response.json()
    assert re.fullmatch(r"PK-[A-Z0-9]{6}", booking["pickup_code"])
    assert booking["pickup_status"] == "PENDING_PICKUP"

    scan = client.post("/api/gate/scan", headers={"Authorization": f"Bearer {admin_token}"}, json={"event_id": event["id"], "ticket_hash": booking["ticket_hash"], "action": "CHECK_IN"})
    assert scan.status_code == 403
    assert scan.json()["detail"] == "PICKUP_REQUIRED_BEFORE_ENTRY"

    pickup = client.post("/api/gate/box-office/pickup", headers={"Authorization": f"Bearer {admin_token}"}, json={"pickup_code": booking["pickup_code"], "id_proof_last4": "1234", "verified_by": "counter-1"})
    assert pickup.status_code == 200
    assert pickup.json()["pickup_status"] == "COLLECTED"

    allowed_scan = client.post("/api/gate/scan", headers={"Authorization": f"Bearer {admin_token}"}, json={"event_id": event["id"], "ticket_hash": booking["ticket_hash"], "action": "CHECK_IN"})
    assert allowed_scan.status_code == 200
    assert allowed_scan.json()["status"] == "VALID_ENTRY"
