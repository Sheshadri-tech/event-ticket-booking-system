def _auth_header(client, email, role):
    client.post("/api/auth/register", json={
        "name": f"{role} User",
        "email": email,
        "password": "Password123",
        "role": role
    })
    res = client.post("/api/auth/login", json={
        "email": email,
        "password": "Password123"
    })
    return {"Authorization": f"Bearer {res.json()['access_token']}"}

def _create_sample_event(client, admin_headers, seats=10, price=500.0):
    res = client.post("/api/events", json={
        "title": "Bengaluru Music Fest",
        "description": "Live outdoor festival",
        "category": "Music",
        "venue": "NICE Grounds",
        "city": "Bengaluru",
        "date": "2026-12-30T18:00:00Z",
        "total_seats": seats,
        "price": price
    }, headers=admin_headers)
    return res.json()["id"]

def test_book_tickets_decrements_seats_atomically(client):
    admin_h = _auth_header(client, "admin@book.com", "ADMIN")
    user_h = _auth_header(client, "buyer@book.com", "USER")
    event_id = _create_sample_event(client, admin_h, seats=10, price=250.0)

    res = client.post("/api/bookings", json={
        "event_id": event_id,
        "seats_booked": 3
    }, headers=user_h)
    assert res.status_code == 201
    data = res.json()
    assert data["seats_booked"] == 3
    assert data["total_amount"] == 750.0
    assert data["status"] == "CONFIRMED"

    ev = client.get(f"/api/events/{event_id}").json()
    assert ev["available_seats"] == 7

def test_prevent_overselling_when_insufficient_seats(client):
    admin_h = _auth_header(client, "admin2@book.com", "ADMIN")
    user_h = _auth_header(client, "buyer2@book.com", "USER")
    event_id = _create_sample_event(client, admin_h, seats=2, price=300.0)

    res = client.post("/api/bookings", json={
        "event_id": event_id,
        "seats_booked": 5
    }, headers=user_h)
    assert res.status_code == 400

    ev = client.get(f"/api/events/{event_id}").json()
    assert ev["available_seats"] == 2

def test_list_my_bookings_and_cancel_restores_seats(client):
    admin_h = _auth_header(client, "admin3@book.com", "ADMIN")
    user_h = _auth_header(client, "buyer3@book.com", "USER")
    event_id = _create_sample_event(client, admin_h, seats=10, price=400.0)

    book_res = client.post("/api/bookings", json={
        "event_id": event_id,
        "seats_booked": 4
    }, headers=user_h)
    booking_id = book_res.json()["id"]

    my_res = client.get("/api/bookings/me", headers=user_h)
    assert my_res.status_code == 200
    assert len(my_res.json()) == 1
    assert my_res.json()[0]["id"] == booking_id

    cancel_res = client.post(f"/api/bookings/{booking_id}/cancel", headers=user_h)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    ev = client.get(f"/api/events/{event_id}").json()
    assert ev["available_seats"] == 10
