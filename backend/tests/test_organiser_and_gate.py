from datetime import datetime, timedelta, timezone


def login(client, email, role="USER", name=None):
    client.post("/api/auth/register", json={"name": name or email.split("@")[0].title(), "email": email, "password": "Password123", "role": role})
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def event_for(client, admin):
    response = client.post("/api/events", headers=admin, json={
        "title": "Gate Test Festival", "description": "An event for gate operations", "category": "Music",
        "venue": "Arena", "city": "Bengaluru", "date": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
        "total_seats": 20, "price": 500, "tiers": [{"name": "VIP", "price": 1200, "total_seats": 20, "available_seats": 20}],
        "lineup": [{"artist": "Gate Band"}], "schedule": [{"title": "Show", "time": "18:00"}],
    })
    assert response.status_code == 201
    return response.json()


def test_organiser_kyc_team_lifecycle_promos_and_comp_tickets(client):
    organiser = login(client, "organiser@example.com", "ADMIN", "Organiser")
    event = event_for(client, organiser)

    kyc = client.post("/api/organiser/kyc", headers=organiser, json={"pan": "ABCDE1234F", "gstin": "22ABCDE1234F1Z5", "bank_account": "1234567890", "ifsc": "TEST0001234"})
    assert kyc.status_code == 201
    assert client.get("/api/organiser/kyc/me", headers=organiser).json()["approval_status"] == "PENDING"
    team = client.post("/api/organiser/team", headers=organiser, json={"email": "manager@example.com", "name": "Manager", "role": "MANAGER"})
    assert team.status_code == 201
    assert team.json()["role"] == "MANAGER"

    lifecycle = client.put(f"/api/organiser/events/{event['id']}/lifecycle", headers=organiser, json={"state": "SCHEDULED", "sessions": [{"date": "2027-01-01", "start_time": "18:00", "end_time": "22:00"}]})
    assert lifecycle.status_code == 200
    assert lifecycle.json()["lifecycle_state"] == "SCHEDULED"
    assert lifecycle.json()["sessions"][0]["start_time"] == "18:00"

    promo = client.post("/api/organiser/promos", headers=organiser, json={"code": "ORGANISER25", "discount_percent": 25, "event_id": event["id"], "max_uses": 100})
    assert promo.status_code == 201
    assert client.get("/api/organiser/promos", headers=organiser).json()[0]["code"] == "ORGANISER25"
    comp = client.post("/api/organiser/comp-tickets", headers=organiser, json={"event_id": event["id"], "tier_name": "VIP", "quantity": 2, "recipient_name": "Guest", "recipient_email": "guest@example.com"})
    assert comp.status_code == 201
    assert len(comp.json()["ticket_hashes"]) == 2
    exported = client.get(f"/api/organiser/events/{event['id']}/attendees/export", headers=organiser)
    assert exported.status_code == 200
    assert "email" in exported.text.lower()
    analytics = client.get("/api/organiser/analytics", headers=organiser)
    assert analytics.status_code == 200
    assert "gross_revenue" in analytics.json()


def test_gate_scan_manifest_sync_footfall_and_box_office(client):
    organiser = login(client, "gate-organiser@example.com", "ADMIN")
    attendee = login(client, "gate-attendee@example.com", name="Attendee")
    event = event_for(client, organiser)
    booking = client.post("/api/bookings", headers=attendee, json={"event_id": event["id"], "tier_name": "VIP", "seats_booked": 1})
    assert booking.status_code == 201
    ticket_hash = booking.json()["ticket_hashes"][0]

    scan = client.post("/api/gate/scan", headers=organiser, json={"event_id": event["id"], "ticket_hash": ticket_hash, "gate_name": "North", "action": "CHECK_IN"})
    assert scan.status_code == 200
    assert scan.json()["status"] == "VALID_ENTRY"
    duplicate = client.post("/api/gate/scan", headers=organiser, json={"event_id": event["id"], "ticket_hash": ticket_hash, "gate_name": "North", "action": "CHECK_IN"})
    assert duplicate.json()["status"] == "ALREADY_SCANNED"
    checkout = client.post("/api/gate/scan", headers=organiser, json={"event_id": event["id"], "ticket_hash": ticket_hash, "gate_name": "North", "action": "CHECK_OUT"})
    assert checkout.json()["status"] == "CHECKED_OUT"
    reentry = client.post("/api/gate/scan", headers=organiser, json={"event_id": event["id"], "ticket_hash": ticket_hash, "gate_name": "North", "action": "CHECK_IN"})
    assert reentry.json()["status"] == "VALID_ENTRY"
    invalid = client.post("/api/gate/scan", headers=organiser, json={"event_id": event["id"], "ticket_hash": "bad-token", "gate_name": "North", "action": "CHECK_IN"})
    assert invalid.json()["status"] == "INVALID"

    manifest = client.get(f"/api/gate/events/{event['id']}/offline-manifest", headers=organiser)
    assert manifest.status_code == 200
    assert ticket_hash in [item["ticket_hash"] for item in manifest.json()["tickets"]]
    synced = client.post("/api/gate/sync-offline", headers=organiser, json={"scans": [{"event_id": event["id"], "ticket_hash": ticket_hash, "gate_name": "South", "action": "CHECK_OUT"}]})
    assert synced.status_code == 200
    footfall = client.get(f"/api/gate/events/{event['id']}/footfall", headers=organiser)
    assert footfall.status_code == 200
    assert footfall.json()["checked_in"] == 0
    pos = client.post("/api/gate/box-office", headers=organiser, json={"event_id": event["id"], "tier_name": "VIP", "quantity": 2, "payment_method": "CASH", "customer_name": "Walk In", "customer_email": "walkin@example.com"})
    assert pos.status_code == 201
    assert pos.json()["payment_method"] == "CASH"
